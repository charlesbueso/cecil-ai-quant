"""Cecil HTTP API (FastAPI). Runs on the Pi Zero 2W behind Tailscale Funnel."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cecil import (
    __version__,
    alerts,
    analytics,
    auth,
    budget,
    db,
    finance,
    ideas,
    notifications,
    profile,
    push,
    security,
    today,
)
from cecil.api import media
from cecil.api.deps import bearer_token, client_key, current_user, owner_user
from cecil.config import get_settings, web_link
from cecil.engine.turn import Attachment, run_turn

log = logging.getLogger("cecil.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.connect(get_settings().db_path)
    try:
        n = analytics.backfill_turns()  # attach pre-analytics usage to turns (idempotent)
        if n:
            log.info("analytics: backfilled %d turns", n)
    except Exception:
        log.exception("analytics backfill failed")
    notifications.bind_loop(asyncio.get_running_loop())
    security.install_error_alerts()
    if not os.environ.get("CECIL_NO_BACKGROUND"):
        today.start_background()
        alerts.start_background()
        finance.resume_pending()
    yield
    db.close()


app = FastAPI(title="Cecil", version=__version__, lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    path = request.url.path
    response = security.reject_early(request.method, path, request.headers.get("content-length"),
                                     client_key(request))
    if response is None:
        response = await call_next(request)
    security.apply_headers(path, response.headers)
    return response


@app.exception_handler(security.RateLimited)
async def rate_limited(request: Request, exc: security.RateLimited) -> JSONResponse:
    return JSONResponse({"detail": security.RATE_LIMIT_MSG}, status_code=429,
                        headers={"Retry-After": str(exc.retry_after)})


def _bad(exc: Exception, code: int = 400) -> HTTPException:
    return HTTPException(status_code=code, detail=str(exc))


# ── Health ───────────────────────────────────────────────────────────


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "version": __version__, "time": datetime.now(UTC).isoformat()}


# ── Auth ─────────────────────────────────────────────────────────────


class LoginBody(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class AcceptInviteBody(BaseModel):
    token: str = Field(max_length=200)
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)
    display_name: str = Field(max_length=80)
    lang: Literal["en", "es"] = "en"


class ResetBody(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=200)
    email: str | None = Field(default=None, max_length=200)


class RecoverBody(BaseModel):
    email: str = Field(max_length=200)


class PasswordBody(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(max_length=200)


class EmailBody(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


def _me(user: dict[str, Any]) -> dict[str, Any]:
    from_v1 = db.query_one("SELECT 1 FROM v1_imports WHERE kind = 'user' AND v2_id = ?",
                           (user["id"],)) is not None
    return {**auth.public_user(user), "budget": budget.summary(user),
            "unread": notifications.unread_count(user["id"]), "from_v1": from_v1,
            "fx_usdmxn": today.usd_mxn()}


@app.post("/api/auth/login")
def login(body: LoginBody, request: Request) -> dict[str, Any]:
    ip = client_key(request)
    try:
        token, user = auth.login(body.email, body.password, ip)
    except auth.AuthError as exc:
        security.audit("login_failed", target=body.email.strip().lower(), ip=ip)
        raise _bad(exc, 401) from exc
    security.audit("login", actor_id=user["id"], ip=ip)
    return {"token": token, "user": _me(user)}


@app.post("/api/auth/logout")
def logout(token: str = Depends(bearer_token)) -> dict[str, str]:
    auth.logout(token)
    return {"status": "ok"}


@app.get("/api/auth/invite/{token}")
def check_invite(token: str) -> dict[str, Any]:
    try:
        inv = auth.check_invite(token)
    except auth.AuthError as exc:
        raise _bad(exc, 404) from exc
    return {"valid": True, "role": inv["role"], "note": inv["note"]}


@app.post("/api/auth/accept-invite")
def accept_invite(body: AcceptInviteBody) -> dict[str, Any]:
    try:
        token, user = auth.accept_invite(body.token, body.email, body.password,
                                         body.display_name, body.lang)
    except auth.AuthError as exc:
        raise _bad(exc) from exc
    notifications.notify(user["id"], "system",
                         "Bienvenido a Cecil" if body.lang == "es" else "Welcome to Cecil",
                         "Pregúntame lo que quieras sobre inversiones." if body.lang == "es"
                         else "Ask me anything about investing.")
    notifications.notify_owners("system", f"{user['display_name']} joined Cecil", user["email"])
    return {"token": token, "user": _me(user)}


@app.get("/api/auth/reset/{token}")
def check_reset(token: str) -> dict[str, Any]:
    try:
        return auth.check_reset(token)
    except auth.AuthError as exc:
        raise _bad(exc, 404) from exc


@app.post("/api/auth/reset")
def reset(body: ResetBody) -> dict[str, Any]:
    try:
        token, user = auth.reset_password(body.token, body.password, body.email or None)
    except auth.AuthError as exc:
        raise _bad(exc) from exc
    security.audit("password_reset", actor_id=user["id"],
                   detail="email changed" if body.email else None)
    return {"token": token, "user": _me(user)}


@app.post("/api/auth/recover")
def recover(body: RecoverBody, request: Request) -> dict[str, str]:
    """Forgot password / first time in 2.0. Same answer whether or not the email exists."""
    try:
        rid = auth.request_access(body.email, client_key(request))
    except auth.AuthError as exc:
        raise _bad(exc, 429) from exc
    security.audit("access_requested", target=body.email.strip().lower(), ip=client_key(request),
                   detail="known" if rid else "unknown or duplicate")
    if rid:
        u = db.query_one("SELECT u.display_name, u.lang FROM access_requests r JOIN users u ON "
                         "u.id = r.user_id WHERE r.id = ?", (rid,))
        if u:
            notifications.notify_owners("access", f"{u['display_name']} pidió acceso a Cecil",
                                        body.email.strip().lower(), f"/admin/?req={rid}")
    return {"status": "ok"}


# ── Me ───────────────────────────────────────────────────────────────


class MePatch(BaseModel):
    lang: Literal["en", "es"] | None = None
    display_name: str | None = Field(default=None, max_length=80)
    currency: Literal["MXN", "USD"] | None = None
    onboarded: bool | None = None


class ProfileBody(BaseModel):
    answers: dict[str, list[str] | str] = Field(default_factory=dict)


@app.get("/api/me")
def me(user: dict = Depends(current_user)) -> dict[str, Any]:
    return _me(user)


@app.patch("/api/me")
def patch_me(body: MePatch, user: dict = Depends(current_user)) -> dict[str, Any]:
    if body.lang:
        db.execute("UPDATE users SET lang = ? WHERE id = ?", (body.lang, user["id"]))
    if body.currency:
        db.execute("UPDATE users SET currency = ? WHERE id = ?", (body.currency, user["id"]))
    if body.onboarded is not None:
        db.execute("UPDATE users SET onboarded_at = CASE WHEN ? THEN "
                   "strftime('%Y-%m-%dT%H:%M:%fZ','now') ELSE NULL END WHERE id = ?",
                   (int(body.onboarded), user["id"]))
    if body.display_name and body.display_name.strip():
        db.execute("UPDATE users SET display_name = ? WHERE id = ?",
                   (body.display_name.strip(), user["id"]))
    fresh = db.query_one("SELECT * FROM users WHERE id = ?", (user["id"],))
    return _me(fresh)  # type: ignore[arg-type]


@app.post("/api/me/password")
def change_password(body: PasswordBody, user: dict = Depends(current_user),
                    token: str = Depends(bearer_token)) -> dict[str, str]:
    try:
        auth.change_password(user, body.current, body.new, token)
    except auth.AuthError as exc:
        security.audit("password_change_failed", actor_id=user["id"])
        raise _bad(exc) from exc
    security.audit("password_changed", actor_id=user["id"])
    return {"status": "ok"}


@app.post("/api/me/email")
def change_email(body: EmailBody, user: dict = Depends(current_user)) -> dict[str, Any]:
    try:
        auth.change_email(user, body.password, body.email)
    except auth.AuthError as exc:
        raise _bad(exc) from exc
    security.audit("email_changed", actor_id=user["id"], target=body.email.strip().lower())
    fresh = db.query_one("SELECT * FROM users WHERE id = ?", (user["id"],))
    return _me(fresh)  # type: ignore[arg-type]


@app.post("/api/me/logout-all")
def logout_all(user: dict = Depends(current_user)) -> dict[str, str]:
    auth.logout_everywhere(user["id"])
    security.audit("logout_everywhere", actor_id=user["id"])
    return {"status": "ok"}


@app.get("/api/me/profile")
def get_profile(user: dict = Depends(current_user)) -> dict[str, Any]:
    return {"answers": profile.get(user["id"])}


@app.put("/api/me/profile")
def put_profile(body: ProfileBody, user: dict = Depends(current_user)) -> dict[str, Any]:
    return {"answers": profile.save(user["id"], body.answers)}


# ── Conversations ────────────────────────────────────────────────────


def _own_conversation(conversation_id: int, user_id: int) -> dict[str, Any]:
    conv = db.query_one("SELECT * FROM conversations WHERE id = ? AND user_id = ?",
                        (conversation_id, user_id))
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conv


@app.get("/api/conversations")
def list_conversations(user: dict = Depends(current_user)) -> list[dict[str, Any]]:
    return db.query("SELECT id, title, lang, created_at, updated_at FROM conversations "
                    "WHERE user_id = ? ORDER BY updated_at DESC LIMIT 200", (user["id"],))


@app.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: int, user: dict = Depends(current_user)) -> dict[str, Any]:
    conv = _own_conversation(conversation_id, user["id"])
    rows = db.query("SELECT id, role, display, created_at FROM messages WHERE "
                    "conversation_id = ? AND display != '{}' ORDER BY id", (conversation_id,))
    msgs = [{"id": r["id"], "role": r["role"], "created_at": r["created_at"],
             **json.loads(r["display"])} for r in rows]
    return {"id": conv["id"], "title": conv["title"], "lang": conv["lang"], "messages": msgs}


class ConvPatch(BaseModel):
    title: str = Field(max_length=120)


@app.patch("/api/conversations/{conversation_id}")
def rename_conversation(conversation_id: int, body: ConvPatch,
                        user: dict = Depends(current_user)) -> dict[str, str]:
    _own_conversation(conversation_id, user["id"])
    db.execute("UPDATE conversations SET title = ? WHERE id = ?", (body.title, conversation_id))
    return {"status": "ok"}


@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, user: dict = Depends(current_user)) -> dict[str, str]:
    _own_conversation(conversation_id, user["id"])
    db.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
    return {"status": "ok"}


# ── Chat (Server-Sent Events) ────────────────────────────────────────


class ChatBody(BaseModel):
    conversation_id: int | None = None
    text: str = Field(min_length=1, max_length=8000)
    attachments: list[str] = Field(default_factory=list, max_length=6)
    deep_dive: bool = False


def _sse(ev: dict[str, Any]) -> bytes:
    return f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode()


@app.post("/api/chat")
async def chat(body: ChatBody, user: dict = Depends(current_user)) -> StreamingResponse:
    security.check_chat(user)
    if body.conversation_id is not None:
        _own_conversation(body.conversation_id, user["id"])
    atts = []
    for upload_id in body.attachments:
        up = db.query_one("SELECT * FROM uploads WHERE id = ? AND user_id = ?",
                          (upload_id, user["id"]))
        if not up or up["kind"] != "image":
            raise HTTPException(status_code=400, detail="Attachment not found.")
        atts.append(Attachment(upload_id=up["id"], kind="image", mime=up["mime"]))

    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
    listener = {"connected": True}

    async def produce() -> None:
        last: dict[str, Any] = {}
        try:
            async for ev in run_turn(user=user, conversation_id=body.conversation_id,
                                     text=body.text.strip(), attachments=atts,
                                     deep_dive=body.deep_dive):
                last = ev
                await queue.put(ev)
        except Exception:
            log.exception("turn crashed")
            await queue.put({"type": "error", "message": "Something went wrong. Please try "
                                                          "again."})
        finally:
            await queue.put(None)
            if not listener["connected"] and last.get("type") == "done" and last.get("message_id"):
                es = user.get("lang") == "es"
                notifications.notify(
                    user["id"], "system",
                    "Tu respuesta está lista" if es else "Your answer is ready",
                    (last.get("title") or "")[:120],
                    f"/chat/?c={last.get('conversation_id')}",
                )

    # The turn runs to completion even if the browser disconnects, so history stays
    # consistent and the answer is waiting when the user comes back.
    task = asyncio.create_task(produce())

    async def stream():
        try:
            while True:
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=5)
                except TimeoutError:
                    yield _sse({"type": "ping"})
                    continue
                if ev is None:
                    break
                yield _sse(ev)
        finally:
            if not task.done():
                listener["connected"] = False

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── Media ────────────────────────────────────────────────────────────


@app.post("/api/uploads")
async def upload(file: UploadFile = File(...), user: dict = Depends(current_user)) -> dict:
    security.check_media(user)
    data = await file.read(security.MAX_BODY_BYTES + 1)  # bounded: never buffer more
    try:  # off the event loop: decoding takes seconds on the Pi and must not stall everyone
        return await run_in_threadpool(media.save_image, user["id"], data,
                                       file.content_type or "", file.filename)
    except media.MediaError as exc:
        raise _bad(exc) from exc


@app.get("/api/uploads/{upload_id}")
def get_upload(upload_id: str, user: dict = Depends(current_user)) -> FileResponse:
    up = db.query_one("SELECT * FROM uploads WHERE id = ? AND user_id = ?", (upload_id, user["id"]))
    if not up:
        raise HTTPException(status_code=404, detail="Not found.")
    return FileResponse(get_settings().uploads_dir / up["id"], media_type=up["mime"])


@app.post("/api/transcribe")
async def transcribe(file: UploadFile = File(...), lang: str | None = Form(None),
                     user: dict = Depends(current_user)) -> dict[str, str]:
    security.check_media(user)
    data = await file.read(security.MAX_BODY_BYTES + 1)  # bounded: never buffer more
    try:
        text = await media.transcribe(user["id"], data, file.content_type or "", lang)
    except media.MediaError as exc:
        raise _bad(exc) from exc
    return {"text": text}


# ── Ideas ────────────────────────────────────────────────────────────


class FollowBody(BaseModel):
    rec_id: int | None = None
    ticker: str | None = Field(default=None, max_length=15)
    entry: float | None = None
    target: float | None = None
    stop: float | None = None
    horizon_days: int = Field(default=10, ge=2, le=260)
    win_pct: float | None = None
    # "today:<strategy>" for Today's ideas, so Cecil knows which rules picked it
    source: str = Field(default="today", pattern=r"^(today(:[a-z]{2,20})?|chat|manual)$")


@app.get("/api/ideas")
def list_ideas(user: dict = Depends(current_user)) -> dict[str, Any]:
    return ideas.for_user(user["id"])


@app.post("/api/ideas/follow")
def follow_idea(body: FollowBody, user: dict = Depends(current_user)) -> dict[str, Any]:
    try:
        idea = ideas.follow(user["id"], rec_id=body.rec_id, ticker=body.ticker, entry=body.entry,
                            target=body.target, stop=body.stop, horizon_days=body.horizon_days,
                            win_pct=body.win_pct, source=body.source)
    except Exception as exc:  # DataError / bad ticker
        raise _bad(exc) from exc
    # price it right away instead of waiting for the 10-minute refresh
    threading.Thread(target=ideas.monitor, name="ideas-now", daemon=True).start()
    return idea


@app.delete("/api/ideas/{idea_id}")
def unfollow_idea(idea_id: int, user: dict = Depends(current_user)) -> dict[str, str]:
    try:
        ideas.unfollow(user["id"], idea_id)
    except Exception as exc:
        raise _bad(exc, 404) from exc
    return {"status": "ok"}


class AlertBody(BaseModel):
    ticker: str = Field(min_length=1, max_length=15)
    kind: Literal["above", "below", "news"]
    price: float | None = Field(default=None, gt=0)
    note: str = Field(default="", max_length=140)


@app.get("/api/alerts")
def list_alerts(user: dict = Depends(current_user)) -> list[dict[str, Any]]:
    return alerts.for_user(user["id"])


@app.post("/api/alerts")
def create_alert(body: AlertBody, user: dict = Depends(current_user)) -> dict[str, Any]:
    try:
        return alerts.create(user["id"], ticker=body.ticker, kind=body.kind, price=body.price,
                             note=body.note or None, source="manual")
    except Exception as exc:  # DataError / bad ticker
        raise _bad(exc) from exc


@app.delete("/api/alerts/{alert_id}")
def cancel_alert(alert_id: int, user: dict = Depends(current_user)) -> dict[str, Any]:
    try:
        return alerts.cancel(user["id"], alert_id)
    except Exception as exc:
        raise _bad(exc, 404) from exc


# ── Mis finanzas (owner only) ────────────────────────────────────────

class FactBody(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    amount: float | None = None
    currency: Literal["MXN", "USD"] = "MXN"
    frequency: Literal["monthly", "yearly", "once", "none"] = "monthly"
    starts_on: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}(-\d{2})?$")
    ends_on: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}(-\d{2})?$")
    note: str = Field(default="", max_length=300)


@app.post("/api/finance/files")
async def finance_upload(files: list[UploadFile] = File(...),
                         owner: dict = Depends(owner_user)) -> list[dict]:
    out = []
    for f in files[:20]:
        data = await f.read(finance.MAX_FILE_BYTES + 1)  # bounded: never buffer more
        try:
            doc = finance.add_file(owner["id"], f.filename or "archivo", data)
        except finance.FinanceError as exc:
            out.append({"filename": f.filename, "status": "error", "note": str(exc)})
            continue
        if not doc.get("duplicate"):
            finance.start(doc["id"])
            security.audit("finance_upload", actor_id=owner["id"], target=str(doc["id"]))
        out.append(doc)
    return out


@app.get("/api/finance/files")
def finance_files(owner: dict = Depends(owner_user)) -> list[dict[str, Any]]:
    return finance.docs(owner["id"])


@app.delete("/api/finance/files/{doc_id}")
def finance_delete_file(doc_id: int, owner: dict = Depends(owner_user)) -> dict[str, str]:
    try:
        finance.delete_doc(owner["id"], doc_id)
    except finance.FinanceError as exc:
        raise _bad(exc, 404) from exc
    return {"status": "deleted"}


@app.get("/api/finance/summary")
def finance_summary(year: int | None = None, owner: dict = Depends(owner_user)) -> dict[str, Any]:
    return finance.summary(owner["id"], year)


@app.get("/api/finance/entries")
def finance_entries(q: str = "", source: str = "", kind: str = "", date_from: str = "", date_to: str = "",
                    limit: int = 100, offset: int = 0, owner: dict = Depends(owner_user)) -> dict[str, Any]:
    return finance.entries(owner["id"], q=q[:80], source=source[:20], kind=kind[:30],
                           date_from=date_from[:10], date_to=date_to[:10], limit=limit, offset=offset)


@app.post("/api/finance/facts")
def finance_add_fact(body: FactBody, owner: dict = Depends(owner_user)) -> dict[str, Any]:
    return finance.add_fact(owner["id"], body.model_dump())


@app.delete("/api/finance/facts/{fact_id}")
def finance_delete_fact(fact_id: int, owner: dict = Depends(owner_user)) -> dict[str, str]:
    finance.delete_fact(owner["id"], fact_id)
    return {"status": "deleted"}


@app.get("/api/track-record")
def get_track_record(user: dict = Depends(current_user)) -> dict[str, Any]:
    return ideas.track_record()


# ── Web Push ─────────────────────────────────────────────────────────


class PushSub(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: dict[str, str] = Field(default_factory=dict)


class PushUnsub(BaseModel):
    endpoint: str = Field(max_length=1000)


@app.get("/api/push/key")
def push_key(user: dict = Depends(current_user)) -> dict[str, Any]:
    s = get_settings()
    return {"public_key": s.vapid_public_key or None, "devices": push.count(user["id"])}


@app.post("/api/push/subscribe")
def push_subscribe(body: PushSub, request: Request,
                   user: dict = Depends(current_user)) -> dict[str, Any]:
    try:
        push.subscribe(user["id"], body.model_dump(), request.headers.get("user-agent", ""))
    except ValueError as exc:
        raise _bad(exc) from exc
    return {"devices": push.count(user["id"])}


@app.post("/api/push/unsubscribe")
def push_unsubscribe(body: PushUnsub, user: dict = Depends(current_user)) -> dict[str, Any]:
    push.unsubscribe(user["id"], body.endpoint)
    return {"devices": push.count(user["id"])}


@app.post("/api/push/test")
def push_test(user: dict = Depends(current_user)) -> dict[str, str]:
    es = (user.get("lang") or "es") == "es"
    notifications.notify(user["id"], "system",
                         "🔔 Notificaciones activadas" if es else "🔔 Notifications are on",
                         "Así te aviso cuando tus ideas se muevan." if es
                         else "This is how I'll tell you when your ideas move.", "/ideas/")
    return {"status": "ok"}


# ── Today ────────────────────────────────────────────────────────────


@app.get("/api/today")
def get_today(user: dict = Depends(current_user)) -> dict[str, Any]:
    return today.snapshot(user.get("lang") or "en")


# ── Notifications ────────────────────────────────────────────────────


class ReadBody(BaseModel):
    ids: list[int] | None = None


@app.get("/api/notifications")
def get_notifications(before: int | None = None,
                      user: dict = Depends(current_user)) -> dict[str, Any]:
    return {"items": notifications.list_for(user["id"], 50, before),
            "unread": notifications.unread_count(user["id"])}


@app.post("/api/notifications/read")
def read_notifications(body: ReadBody, user: dict = Depends(current_user)) -> dict[str, int]:
    notifications.mark_read(user["id"], body.ids)
    return {"unread": notifications.unread_count(user["id"])}


@app.get("/api/notifications/stream")
async def notification_stream(user: dict = Depends(current_user)) -> StreamingResponse:
    q = notifications.subscribe(user["id"])

    async def stream():
        try:
            yield _sse({"type": "hello", "unread": notifications.unread_count(user["id"])})
            while True:
                try:
                    item = await asyncio.wait_for(q.get(), timeout=25)
                    yield _sse({"type": "notification", "item": item})
                except TimeoutError:
                    yield _sse({"type": "ping"})
        finally:
            notifications.unsubscribe(user["id"], q)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── Admin (owner only) ───────────────────────────────────────────────


class InviteBody(BaseModel):
    role: Literal["friend", "owner"] = "friend"
    note: str = Field(default="", max_length=120)


class UserPatch(BaseModel):
    monthly_cap_usd: float | None = Field(default=None, ge=0, le=1000)
    disabled: bool | None = None


@app.post("/api/admin/invites")
def make_invite(body: InviteBody, owner: dict = Depends(owner_user)) -> dict[str, str]:
    token = auth.create_invite(owner["id"], body.role, body.note)
    security.audit("invite_created", actor_id=owner["id"], detail=body.note)
    return {"url": web_link("invite", token)}


@app.get("/api/admin/users")
def admin_users(owner: dict = Depends(owner_user)) -> dict[str, Any]:
    users = db.query("SELECT * FROM users ORDER BY id")
    s = get_settings()
    v1 = {r["v2_id"] for r in db.query("SELECT v2_id FROM v1_imports WHERE kind = 'user'")}
    last = {r["user_id"]: r["at"] for r in db.query(
        "SELECT user_id, MAX(started_at) AS at FROM turns GROUP BY user_id")}
    pending = {r["user_id"]: r["id"] for r in db.query(
        "SELECT user_id, MAX(id) AS id FROM access_requests WHERE handled_at IS NULL "
        "GROUP BY user_id")}
    return {
        "users": [{**auth.public_user(u), "disabled": bool(u["disabled"]),
                   "monthly_cap_usd": u["monthly_cap_usd"],
                   "spent_this_month_usd": round(budget.spent_this_month(u["id"]), 4),
                   "has_password": not u["password_hash"].startswith("!"),
                   "from_v1": u["id"] in v1, "last_active": last.get(u["id"]),
                   "access_request_id": pending.get(u["id"])}
                  for u in users],
        "friends": {"spent_usd": round(budget.friends_spent_this_month(), 4),
                    "default_cap_usd": s.friend_default_monthly_usd},
    }


@app.patch("/api/admin/users/{user_id}")
def admin_patch_user(user_id: int, body: UserPatch,
                     owner: dict = Depends(owner_user)) -> dict[str, str]:
    if user_id == owner["id"] and body.disabled:
        raise HTTPException(status_code=400, detail="You can't disable yourself.")
    security.audit("user_updated", actor_id=owner["id"], target=str(user_id),
                   detail=body.model_dump_json(exclude_none=True))
    if body.monthly_cap_usd is not None:
        db.execute("UPDATE users SET monthly_cap_usd = ? WHERE id = ?",
                   (body.monthly_cap_usd, user_id))
    if body.disabled is not None:
        db.execute("UPDATE users SET disabled = ? WHERE id = ?", (int(body.disabled), user_id))
        if body.disabled:
            db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    return {"status": "ok"}


@app.post("/api/admin/users/{user_id}/reset")
def admin_reset_link(user_id: int, owner: dict = Depends(owner_user)) -> dict[str, Any]:
    u = db.query_one("SELECT id, display_name, password_hash, lang FROM users WHERE id = ?",
                     (user_id,))
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")
    first_time = u["password_hash"].startswith("!")
    token = auth.create_reset(user_id, owner["id"], hours=24 * 7 if first_time else 48)
    security.audit("access_link_created", actor_id=owner["id"], target=str(user_id))
    db.execute("UPDATE access_requests SET handled_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') "
               "WHERE user_id = ? AND handled_at IS NULL", (user_id,))
    return {"url": web_link("reset", token), "display_name": u["display_name"],
            "first_time": first_time, "lang": u["lang"], "valid_hours": 24 * 7 if first_time else 48}


@app.get("/api/admin/audit")
def admin_audit(owner: dict = Depends(owner_user)) -> dict[str, Any]:
    return security.recent_audit(100)


@app.get("/api/admin/access-requests")
def admin_access_requests(owner: dict = Depends(owner_user)) -> list[dict[str, Any]]:
    return db.query("SELECT r.id, r.user_id, r.email, r.created_at, u.display_name FROM "
                    "access_requests r JOIN users u ON u.id = r.user_id WHERE r.handled_at IS NULL "
                    "ORDER BY r.id DESC")


@app.get("/api/admin/analytics")
def admin_analytics(days: int = 30, owner: dict = Depends(owner_user)) -> dict[str, Any]:
    return analytics.dashboard(days, owner.get("lang") or "en")


@app.get("/api/admin/analytics/users/{user_id}")
def admin_analytics_user(user_id: int, days: int = 30,
                         owner: dict = Depends(owner_user)) -> dict[str, Any]:
    return analytics.user_detail(user_id, days)


@app.get("/api/admin/analytics/conversations/{conversation_id}")
def admin_analytics_conversation(conversation_id: int,
                                 owner: dict = Depends(owner_user)) -> dict[str, Any]:
    return analytics.conversation_detail(conversation_id)


@app.get("/api/admin/usage")
def admin_usage(owner: dict = Depends(owner_user)) -> dict[str, Any]:
    rows = db.query(
        """SELECT COALESCE(x.display_name, 'system') AS who, u.purpose, u.model,
                  COUNT(*) AS calls, ROUND(SUM(u.cost_usd), 4) AS cost_usd
           FROM usage u LEFT JOIN users x ON x.id = u.user_id
           WHERE u.created_at >= ? GROUP BY who, u.purpose, u.model ORDER BY cost_usd DESC""",
        (budget.month_start_iso(),))
    return {"month_start": budget.month_start_iso(), "rows": rows}


# ── Web UI (optional) ────────────────────────────────────────────────
# On the Pi, the static web export (web/out) can be served from this same process,
# so the site keeps working without Vercel. Mounted last so /api/* wins.

_web_dir = get_settings().web_dir
if _web_dir is not None:
    if (_web_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=_web_dir, html=True), name="web")
    else:
        log.warning("WEB_DIR %s has no index.html - not serving the web UI", _web_dir)
