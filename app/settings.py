"""Runtime settings from the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    session_secret: str
    turso_database_url: str | None
    turso_auth_token: str | None
    database_path: str

    @classmethod
    def from_env(cls) -> Settings:
        secret = os.environ.get("SESSION_SECRET", "").strip() or "dev-session-secret"
        url = os.environ.get("TURSO_DATABASE_URL", "").strip() or None
        token = os.environ.get("TURSO_AUTH_TOKEN", "").strip() or None
        path = os.environ.get("DATABASE_PATH", "").strip()
        if not path:
            path = str(ROOT / "data" / "common-time.db")
        return cls(
            session_secret=secret,
            turso_database_url=url,
            turso_auth_token=token,
            database_path=path,
        )
