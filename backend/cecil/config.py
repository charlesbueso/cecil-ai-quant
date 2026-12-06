"""Settings, read from environment variables or ``$CECIL_DATA_DIR/.env``.

Secrets (API keys, the SEC contact email) live only in the server's .env file,
never in the repository - the repo is public.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_DATA_DIR = Path(os.environ.get("CECIL_DATA_DIR", Path.home() / "cecil-data"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="",
        env_file=(str(_DEFAULT_DATA_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Paths ────────────────────────────────────────────────────────
    cecil_data_dir: Path = _DEFAULT_DATA_DIR

    # ── Provider keys ────────────────────────────────────────────────
    anthropic_api_key: str = ""
    groq_api_key: str = ""  # speech-to-text only (Whisper)

    # ── Models per role (change here, nowhere else) ──────────────────
    model_judge: str = "claude-haiku-5-5"
    model_instant: str = "claude-haiku-5-5"
    model_main: str = "claude-sonnet-5-5"
    model_deep_dive: str = "claude-opus-5-5"  # owner only
    model_worker: str = "claude-haiku-5-5"  # translation, extraction

    # ── Budgets (USD) ────────────────────────────────────────────────
    friend_default_monthly_usd: float = 5.0  # per-friend ceiling unless Admin sets another
    owner_monthly_notice_usd: float = 25.0  # owner is never blocked, only notified

    # ── HTTP ─────────────────────────────────────────────────────────
    allowed_origins: str = "http://localhost:3000"  # comma-separated
    session_days: int = 30
    timezone: str = "America/Mexico_City"
    public_web_url: str = "http://localhost:3000"  # used to build invite/reset links
    # Folder with the static web export (web/out) to serve at "/". Unset = API only.
    web_dir: Path | None = None

    # ── Data sources ─────────────────────────────────────────────────
    sec_contact_email: str = ""  # SEC EDGAR requires a contact in the User-Agent

    # ── Web Push (create with `cecil vapid-keys`) ────────────────────
    vapid_public_key: str = ""
    vapid_private_key: str = ""

    # ── Backups: age public key ("age1..."). The private key never lives on this machine.
    backup_age_recipient: str = ""

    # ── Limits ───────────────────────────────────────────────────────
    max_upload_mb: int = Field(default=12, ge=1, le=50)
    max_tool_rounds: int = Field(default=8, ge=1, le=20)

    @property
    def db_path(self) -> Path:
        return self.cecil_data_dir / "cecil.sqlite3"

    @property
    def uploads_dir(self) -> Path:
        return self.cecil_data_dir / "uploads"

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.cecil_data_dir.mkdir(parents=True, exist_ok=True)
    s.uploads_dir.mkdir(parents=True, exist_ok=True)
    return s


def web_link(kind: str, token: str) -> str:
    """Invite/reset link for the static web UI (query params: no server-side routing needed)."""
    return f"{get_settings().public_web_url.rstrip('/')}/{kind}/?t={token}"
