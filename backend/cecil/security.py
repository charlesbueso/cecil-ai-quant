"""Security plumbing: rate limits, response headers, audit log, and error alerts.

Everything is in-process and dependency-free: Cecil runs as one worker on a Pi, so an
in-memory sliding window is exact and costs nothing.
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from collections import defaultdict, deque
from typing import Any

from cecil import db

log = logging.getLogger(__name__)

# ── Rate limits ──────────────────────────────────────────────────────

_hits: dict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()
RATE_LIMIT_MSG = "Too many requests. Please slow down."


class RateLimited(Exception):
    def __init__(self, retry_after: int, message: str):
        super().__init__(message)
        self.retry_after = retry_after


def hit(key: str, limit: int, window_s: int) -> None:
    """Record one hit for `key`; raise RateLimited when over `limit` per `window_s`."""
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and now - q[0] > window_s:
            q.popleft()
        if len(q) >= limit:
            raise RateLimited(int(window_s - (now - q[0])) + 1, RATE_LIMIT_MSG)
        q.append(now)


def reset_limits() -> None:  # tests
    with _lock:
        _hits.clear()


# Biggest body we accept (a 24 MB voice note + multipart overhead). The Pi has 512 MB of RAM.
MAX_BODY_BYTES = 26 * 1024 * 1024

# limits per (scope, role): (count, window seconds)
CHAT_LIMITS = {"owner": [(200, 3600)], "friend": [(20, 3600), (100, 86400)]}
MEDIA_LIMITS = [(30, 3600)]
AUTH_IP_LIMITS = [(30, 900)]
# X-Forwarded-For can be forged by anyone who reaches the Funnel URL directly, so a
# global ceiling backs the per-IP one (and per-email lockout lives in auth.py).
AUTH_GLOBAL_LIMITS = [(300, 900)]


def check_chat(user: dict[str, Any]) -> None:
    for n, w in CHAT_LIMITS.get(user["role"], CHAT_LIMITS["friend"]):
        hit(f"chat:{user['id']}:{w}", n, w)


def check_media(user: dict[str, Any]) -> None:
    for n, w in MEDIA_LIMITS:
        hit(f"media:{user['id']}:{w}", n, w)


def check_auth_ip(ip: str) -> None:
    for n, w in AUTH_IP_LIMITS:
        hit(f"auth-ip:{ip}:{w}", n, w)
    for n, w in AUTH_GLOBAL_LIMITS:
        hit(f"auth-all:{w}", n, w)


# ── Response headers ─────────────────────────────────────────────────

CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; media-src 'self' blob:; "
       "worker-src 'self'; manifest-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
       "form-action 'self'; object-src 'none'")

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), geolocation=(), payment=(), usb=(), microphone=(self)",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}


def reject_early(method: str, path: str, content_length: str | None, ip: str) -> Any:
    """A response for requests refused before routing (too big, auth flood), else None."""
    from fastapi.responses import JSONResponse

    try:
        size = int(content_length or 0)
    except ValueError:
        return JSONResponse({"detail": "Bad Content-Length."}, status_code=400)
    if size > MAX_BODY_BYTES:
        return JSONResponse({"detail": "Request too large."}, status_code=413)
    if method == "POST" and path.startswith("/api/auth/"):
        try:
            check_auth_ip(ip or "?")
        except RateLimited as exc:
            return JSONResponse({"detail": RATE_LIMIT_MSG}, status_code=429,
                                headers={"Retry-After": str(exc.retry_after)})
    return None


def apply_headers(path: str, headers: Any) -> None:
    for k, v in HEADERS.items():
        headers.setdefault(k, v)
    if path.startswith("/api/"):
        headers.setdefault("Cache-Control", "no-store")
    else:
        headers.setdefault("Content-Security-Policy", CSP)


# ── Audit log ────────────────────────────────────────────────────────


def audit(action: str, *, actor_id: int | None = None, target: str | None = None,
          ip: str | None = None, detail: str | None = None) -> None:
    try:
        db.execute("INSERT INTO audit_log (action, actor_id, target, ip, detail) VALUES (?,?,?,?,?)",
                   (action, actor_id, (target or "")[:200], (ip or "")[:64], (detail or "")[:300]))
    except Exception:  # auditing must never break the request
        log.exception("audit write failed")


def recent_audit(limit: int = 100) -> dict[str, Any]:
    rows = db.query("SELECT a.*, u.display_name AS actor FROM audit_log a LEFT JOIN users u ON "
                    "u.id = a.actor_id ORDER BY a.id DESC LIMIT ?", (limit,))
    failed = db.query_one("SELECT COUNT(*) n FROM audit_log WHERE action = 'login_failed' AND "
                          "at >= strftime('%Y-%m-%dT%H:%M:%fZ','now','-1 day')")
    return {"events": rows, "failed_logins_24h": int(failed["n"]) if failed else 0}


# ── Error alerts to the owner's inbox ────────────────────────────────


class OwnerAlertHandler(logging.Handler):
    """ERROR logs become one inbox note per distinct problem per hour (never a flood)."""

    def __init__(self) -> None:
        super().__init__(level=logging.ERROR)
        self._last: dict[str, float] = {}
        self._busy = threading.local()

    def emit(self, record: logging.LogRecord) -> None:
        if getattr(self._busy, "on", False):
            return  # an error while alerting must not recurse
        msg = record.getMessage()[:300]
        sig = hashlib.sha256(f"{record.name}:{record.msg}".encode()).hexdigest()
        now = time.monotonic()
        if now - self._last.get(sig, -1e9) < 3600:
            return
        self._last[sig] = now
        self._busy.on = True
        try:
            from cecil import notifications

            exc = f" ({record.exc_info[0].__name__})" if record.exc_info and record.exc_info[0] else ""
            notifications.notify_owners("alert", f"⚠️ Error en Cecil: {record.name}{exc}", msg,
                                        "/analytics/")
        except Exception:  # noqa: S110 - alerting is best effort; logging here would recurse
            pass
        finally:
            self._busy.on = False


_installed = False


def install_error_alerts() -> None:
    global _installed
    if not _installed:
        logging.getLogger("cecil").addHandler(OwnerAlertHandler())
        _installed = True
