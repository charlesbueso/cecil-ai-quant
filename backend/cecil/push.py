"""Web Push: every inbox notification also reaches the user's phone/desktop.

VAPID keys live in $CECIL_DATA_DIR/.env (VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY);
create them with `cecil vapid-keys` (writes to the .env, prints nothing secret).
Sends run in a background thread so a slow push service never delays a request.
"""

from __future__ import annotations

import base64
import json
import logging
import threading
from pathlib import Path
from typing import Any

from cecil import db
from cecil.config import get_settings

log = logging.getLogger(__name__)
SUBJECT = "https://cecil.carlosbuesojr.com"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def generate_keys() -> tuple[str, str]:
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    key = ec.generate_private_key(ec.SECP256R1())
    private = _b64(key.private_numbers().private_value.to_bytes(32, "big"))
    public = _b64(key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))
    return public, private


def write_keys_to_env(env_path: Path) -> str:
    """Append fresh keys to the .env (only if missing). Returns the public key."""
    text = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    if "VAPID_PRIVATE_KEY=" in text:
        for line in text.splitlines():
            if line.startswith("VAPID_PUBLIC_KEY="):
                return line.split("=", 1)[1]
    public, private = generate_keys()
    with env_path.open("a", encoding="utf-8") as f:
        f.write(f"\nVAPID_PUBLIC_KEY={public}\nVAPID_PRIVATE_KEY={private}\n")
    env_path.chmod(0o600)
    return public


def enabled() -> bool:
    s = get_settings()
    return bool(s.vapid_public_key and s.vapid_private_key)


def subscribe(user_id: int, sub: dict[str, Any], user_agent: str = "") -> None:
    endpoint = sub.get("endpoint", "")
    keys = sub.get("keys") or {}
    if not endpoint.startswith("https://") or not keys.get("p256dh") or not keys.get("auth"):
        raise ValueError("Invalid push subscription.")
    db.execute(
        "INSERT INTO push_subscriptions (user_id, endpoint, p256dh, auth, user_agent) "
        "VALUES (?,?,?,?,?) ON CONFLICT(endpoint) DO UPDATE SET user_id = excluded.user_id, "
        "p256dh = excluded.p256dh, auth = excluded.auth",
        (user_id, endpoint, keys["p256dh"], keys["auth"], user_agent[:200]))


def unsubscribe(user_id: int, endpoint: str) -> None:
    db.execute("DELETE FROM push_subscriptions WHERE user_id = ? AND endpoint = ?",
               (user_id, endpoint))


def count(user_id: int) -> int:
    row = db.query_one("SELECT COUNT(*) n FROM push_subscriptions WHERE user_id = ?", (user_id,))
    return int(row["n"]) if row else 0


def _send(user_id: int, payload: dict[str, Any]) -> None:
    from pywebpush import WebPushException, webpush

    s = get_settings()
    for sub in db.query("SELECT * FROM push_subscriptions WHERE user_id = ?", (user_id,)):
        try:
            webpush(
                subscription_info={"endpoint": sub["endpoint"],
                                   "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}},
                data=json.dumps(payload, ensure_ascii=False),
                vapid_private_key=s.vapid_private_key,
                vapid_claims={"sub": SUBJECT},
                ttl=24 * 3600,
                timeout=10,
            )
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):  # subscription expired / revoked on the device
                db.execute("DELETE FROM push_subscriptions WHERE id = ?", (sub["id"],))
            else:
                log.warning("push to user %s failed: %s", user_id, exc)
        except Exception as exc:
            log.warning("push to user %s failed: %s", user_id, exc)


def send_async(user_id: int, title: str, body: str, link: str | None) -> None:
    if not enabled():
        return
    payload = {"title": title, "body": body, "url": link or "/inbox/"}
    threading.Thread(target=_send, args=(user_id, payload), name="push", daemon=True).start()
