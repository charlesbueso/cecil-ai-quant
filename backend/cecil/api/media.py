"""Uploads (images) and speech-to-text (Groq Whisper)."""

from __future__ import annotations

import io
import logging
import threading
import uuid

import httpx
from PIL import Image, ImageOps

from cecil import budget, db
from cecil.config import get_settings
from cecil.llm.pricing import GROQ_WHISPER_USD_PER_HOUR

log = logging.getLogger(__name__)

MAX_IMAGE_SIDE = 1568  # larger images cost more tokens without helping
# Decoding is what costs memory: a 50 MP phone photo is ~150 MB of pixels, and on the Pi Zero
# (415 MB RAM) decoding that whole froze the machine until the hardware watchdog rebooted it.
# JPEGs are decoded already scaled down (draft mode, any size is fine); other formats can't
# be, so they're capped by pixel count. One image at a time keeps the peak predictable.
MAX_DECODE_PIXELS = 24_000_000
_decode_lock = threading.Lock()
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
AUDIO_TYPES = {"audio/webm", "audio/ogg", "audio/mpeg", "audio/mp4", "audio/m4a", "audio/x-m4a",
               "audio/wav", "audio/x-wav", "video/webm"}
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"


class MediaError(Exception):
    pass


def save_image(user_id: int, data: bytes, mime: str, name: str | None) -> dict:
    s = get_settings()
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise MediaError(f"Images must be under {s.max_upload_mb} MB.")
    if mime not in IMAGE_TYPES:
        raise MediaError("Please upload a JPEG, PNG, WebP or GIF image.")
    with _decode_lock:
        img = _decode(data)
    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    out = io.BytesIO()
    if has_alpha:
        img.save(out, format="PNG", optimize=True)
        out_mime = "image/png"
    else:
        img.convert("RGB").save(out, format="JPEG", quality=85, optimize=True)
        out_mime = "image/jpeg"
    upload_id = uuid.uuid4().hex
    blob = out.getvalue()
    (s.uploads_dir / upload_id).write_bytes(blob)
    db.execute("INSERT INTO uploads (id, user_id, kind, mime, size_bytes, original_name) "
               "VALUES (?,?,?,?,?,?)",
               (upload_id, user_id, "image", out_mime, len(blob), (name or "")[:120]))
    return {"id": upload_id, "mime": out_mime, "size": len(blob)}


def _decode(data: bytes) -> Image.Image:
    """Open, shrink to MAX_IMAGE_SIDE and fix the phone rotation, without ever holding the
    full-size pixels of a big JPEG in memory."""
    try:
        img = Image.open(io.BytesIO(data))
        w, h = img.size
    except Exception as exc:
        raise MediaError("That file doesn't look like a valid image.") from exc
    if img.format == "JPEG":
        img.draft("RGB", (MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))  # decode at 1/2, 1/4 or 1/8 size
    elif w * h > MAX_DECODE_PIXELS:
        raise MediaError("That image is too large. Please send a smaller one or a screenshot.")
    try:
        img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        return ImageOps.exif_transpose(img)  # respect phone rotation, then drop EXIF
    except MediaError:
        raise
    except Exception as exc:
        raise MediaError("That file doesn't look like a valid image.") from exc


async def transcribe(user_id: int, data: bytes, mime: str, lang_hint: str | None) -> str:
    s = get_settings()
    if not s.groq_api_key:
        raise MediaError("Voice notes aren't set up on this server yet.")
    if len(data) > 24 * 1024 * 1024:
        raise MediaError("Voice notes must be under about 25 minutes.")
    base_mime = mime.split(";")[0].strip()
    if base_mime not in AUDIO_TYPES:
        raise MediaError("Unsupported audio format.")
    ext = {"audio/webm": "webm", "video/webm": "webm", "audio/ogg": "ogg", "audio/mpeg": "mp3",
           "audio/mp4": "m4a", "audio/m4a": "m4a", "audio/x-m4a": "m4a", "audio/wav": "wav",
           "audio/x-wav": "wav"}[base_mime]
    form = {"model": "whisper-large-v3-turbo", "response_format": "verbose_json",
            "temperature": "0"}
    if lang_hint in ("en", "es"):
        form["language"] = lang_hint
    async with httpx.AsyncClient(timeout=60) as http:
        r = await http.post(GROQ_URL, headers={"Authorization": f"Bearer {s.groq_api_key}"},
                            data=form, files={"file": (f"voice.{ext}", data, base_mime)})
    if r.status_code != 200:
        log.warning("groq transcription failed %s: %s", r.status_code, r.text[:300])
        raise MediaError("I couldn't understand that recording. Please try again.")
    body = r.json()
    seconds = max(float(body.get("duration") or 0), 10.0)  # Groq bills a 10 s minimum
    budget.record_cost(user_id, "transcribe", "whisper-large-v3-turbo",
                       seconds / 3600 * GROQ_WHISPER_USD_PER_HOUR)
    return (body.get("text") or "").strip()
