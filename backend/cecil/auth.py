"""Accounts without an email service: invite links, password login, bearer sessions,
and owner-generated password-reset links."""

from __future__ import annotations

import hashlib
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from cecil import db
from cecil.config import get_settings

_ph = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)  # OWASP minimum; Pi-friendly

MIN_PASSWORD_LEN = 10


class AuthError(Exception):
    """Raised for any failed authentication step (message is safe to show)."""


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ── Passwords ────────────────────────────────────────────────────────


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD_LEN:
        raise AuthError(f"Password must be at least {MIN_PASSWORD_LEN} characters.")
    return _ph.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    # Accounts imported from Cecil v1 (Supabase Auth) keep their bcrypt hash until the
    # first successful login, which re-hashes with argon2.
    if stored_hash.startswith(("$2a$", "$2b$", "$2y$")):
        import bcrypt

        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("ascii"))
        except ValueError:
            return False
    try:
        return _ph.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _needs_rehash(stored_hash: str) -> bool:
    if stored_hash.startswith("$2"):
        return True
    try:
        return _ph.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return False


# ── Login throttling (in-memory; single process) ─────────────────────

_failures: dict[str, list[float]] = {}
_WINDOW_S = 15 * 60
_MAX_FAILURES = 8


def _throttled(key: str) -> bool:
    now = time.monotonic()
    recent = [t for t in _failures.get(key, []) if now - t < _WINDOW_S]
    _failures[key] = recent
    return len(recent) >= _MAX_FAILURES


def _record_failure(key: str) -> None:
    _failures.setdefault(key, []).append(time.monotonic())


# ── Users ────────────────────────────────────────────────────────────


def create_user(email: str, password: str, display_name: str, role: str, lang: str = "en") -> int:
    email = email.strip().lower()
    if "@" not in email:
        raise AuthError("Please use a valid email address.")
    if db.query_one("SELECT id FROM users WHERE email = ?", (email,)):
        raise AuthError("An account with that email already exists.")
    return db.execute(
        "INSERT INTO users (email, password_hash, display_name, role, lang) VALUES (?,?,?,?,?)",
        (email, hash_password(password), display_name.strip() or email.split("@")[0], role, lang),
    )


def public_user(u: dict[str, Any]) -> dict[str, Any]:
    out = {k: u[k] for k in ("id", "email", "display_name", "role", "lang", "created_at")}
    out["currency"] = u.get("currency") or "MXN"
    out["onboarded"] = bool(u.get("onboarded_at"))
    return out


# ── Sessions ─────────────────────────────────────────────────────────


def login(email: str, password: str, client_key: str = "") -> tuple[str, dict[str, Any]]:
    key = f"{client_key}|{email.strip().lower()}"
    if _throttled(key):
        raise AuthError("Too many attempts. Please wait 15 minutes and try again.")
    user = db.query_one("SELECT * FROM users WHERE email = ? AND disabled = 0", (email.strip(),))
    if not user or not verify_password(user["password_hash"], password):
        _record_failure(key)
        raise AuthError("Email or password is incorrect.")
    if _needs_rehash(user["password_hash"]):
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                   (_ph.hash(password), user["id"]))
    return new_session(user["id"]), user


def new_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires = _now() + timedelta(days=get_settings().session_days)
    db.execute("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?,?,?)",
               (_hash_token(token), user_id, _iso(expires)))
    return token


def user_for_token(token: str) -> dict[str, Any] | None:
    if not token:
        return None
    row = db.query_one(
        """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = ? AND s.expires_at > ? AND u.disabled = 0""",
        (_hash_token(token), _iso(_now())),
    )
    return row


def logout(token: str) -> None:
    db.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))


# ── Invite and reset links ───────────────────────────────────────────


def create_invite(created_by: int | None, role: str = "friend", note: str = "",
                  days: int = 14) -> str:
    token = secrets.token_urlsafe(24)
    db.execute(
        "INSERT INTO tokens (token_hash, kind, role, note, created_by, expires_at) "
        "VALUES (?,?,?,?,?,?)",
        (_hash_token(token), "invite", role, note, created_by,
         _iso(_now() + timedelta(days=days))),
    )
    return token


def create_reset(user_id: int, created_by: int, hours: int = 48) -> str:
    """A one-time access link. Any earlier unused link for the same person stops working."""
    db.execute("DELETE FROM tokens WHERE kind = 'reset' AND user_id = ? AND used_at IS NULL", (user_id,))
    token = secrets.token_urlsafe(24)
    db.execute(
        "INSERT INTO tokens (token_hash, kind, user_id, created_by, expires_at) VALUES (?,?,?,?,?)",
        (_hash_token(token), "reset", user_id, created_by, _iso(_now() + timedelta(hours=hours))),
    )
    return token


def _take_token(token: str, kind: str) -> dict[str, Any]:
    row = db.query_one(
        "SELECT * FROM tokens WHERE token_hash = ? AND kind = ? AND used_at IS NULL "
        "AND expires_at > ?",
        (_hash_token(token), kind, _iso(_now())),
    )
    if not row:
        raise AuthError("This link is invalid or has expired. Ask the owner for a new one.")
    return row


def check_invite(token: str) -> dict[str, Any]:
    return _take_token(token, "invite")


def accept_invite(token: str, email: str, password: str, display_name: str,
                  lang: str) -> tuple[str, dict[str, Any]]:
    invite = _take_token(token, "invite")
    with db.transaction():
        user_id = create_user(email, password, display_name, invite["role"] or "friend", lang)
        db.execute("UPDATE tokens SET used_at = ? WHERE token_hash = ?",
                   (_iso(_now()), invite["token_hash"]))
    user = db.query_one("SELECT * FROM users WHERE id = ?", (user_id,))
    if user is None:
        raise AuthError("Account not found.")
    return new_session(user_id), user


def check_reset(token: str) -> dict[str, Any]:
    """Who a reset link is for (to greet them by name)."""
    row = _take_token(token, "reset")
    user = db.query_one("SELECT display_name, email, password_hash FROM users WHERE id = ?",
                        (row["user_id"],))
    if not user:
        raise AuthError("This link is invalid or has expired. Ask the owner for a new one.")
    return {"display_name": user["display_name"], "email": user["email"],
            "first_time": user["password_hash"].startswith("!")}


def _check_email(email: str, user_id: int) -> str:
    email = email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1] or len(email) > 200:
        raise AuthError("Please use a valid email address.")
    other = db.query_one("SELECT id FROM users WHERE email = ? AND id != ?", (email, user_id))
    if other:
        raise AuthError("An account with that email already exists.")
    return email


def reset_password(token: str, new_password: str, new_email: str | None = None
                   ) -> tuple[str, dict[str, Any]]:
    """Set a new password (and optionally a new email); returns a fresh session."""
    row = _take_token(token, "reset")
    uid = row["user_id"]
    email = _check_email(new_email, uid) if new_email else None
    with db.transaction():
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                   (hash_password(new_password), uid))
        if email:
            db.execute("UPDATE users SET email = ? WHERE id = ?", (email, uid))
        db.execute("UPDATE tokens SET used_at = ? WHERE token_hash = ?",
                   (_iso(_now()), row["token_hash"]))
        db.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        db.execute("UPDATE access_requests SET handled_at = ? WHERE user_id = ? AND "
                   "handled_at IS NULL", (_iso(_now()), uid))
    user = db.query_one("SELECT * FROM users WHERE id = ?", (uid,))
    if user is None:
        raise AuthError("Account not found.")
    return new_session(uid), user


def change_password(user: dict[str, Any], current: str, new: str, keep_token: str) -> None:
    if not verify_password(user["password_hash"], current):
        raise AuthError("Your current password is incorrect.")
    with db.transaction():
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                   (hash_password(new), user["id"]))
        # sign out other devices, keep this one
        db.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                   (user["id"], _hash_token(keep_token)))


def change_email(user: dict[str, Any], password: str, new_email: str) -> None:
    if not verify_password(user["password_hash"], password):
        raise AuthError("Your password is incorrect.")
    db.execute("UPDATE users SET email = ? WHERE id = ?",
               (_check_email(new_email, user["id"]), user["id"]))


def logout_everywhere(user_id: int) -> None:
    db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def request_access(email: str, client_key: str) -> int | None:
    """Forgot password / first time: record a request for the owner. Never reveals
    whether the email exists. Returns the request id (or None)."""
    key = f"recover|{client_key}"
    if _throttled(key):
        raise AuthError("Too many requests. Please wait 15 minutes and try again.")
    _record_failure(key)  # counts every request, not only failures
    user = db.query_one("SELECT id FROM users WHERE email = ? AND disabled = 0",
                        (email.strip().lower(),))
    if not user:
        return None
    recent = db.query_one("SELECT id FROM access_requests WHERE user_id = ? AND handled_at IS NULL "
                          "AND created_at > ?", (user["id"], _iso(_now() - timedelta(hours=24))))
    if recent:
        return None
    return db.execute("INSERT INTO access_requests (user_id, email) VALUES (?,?)",
                      (user["id"], email.strip().lower()))
