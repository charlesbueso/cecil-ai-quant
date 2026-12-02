"""Request dependencies: bearer-token auth."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from cecil import auth

_bearer = HTTPBearer(auto_error=False)


def bearer_token(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    if not creds or not creds.credentials:
        raise HTTPException(status_code=401, detail="Please sign in.")
    return creds.credentials


def current_user(token: str = Depends(bearer_token)) -> dict[str, Any]:
    user = auth.user_for_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Your session expired. Please sign in again.")
    return user


def owner_user(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    if user["role"] != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can do that.")
    return user


def client_key(request: Request) -> str:
    # Behind Tailscale Funnel / a tunnel the real client IP arrives in a header.
    return (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or (request.client.host if request.client else ""))
