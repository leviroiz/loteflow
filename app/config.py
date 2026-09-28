"""Safe, demo-only application settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _read_bool(name: str, default: bool) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    return raw_value.strip().lower() in {"1", "true", "yes", "on"}


def _read_int(name: str, default: int, *, minimum: int, maximum: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        parsed = int(raw_value)
    except ValueError:
        return default
    return min(max(parsed, minimum), maximum)


def _database_path(raw_path: str) -> str:
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return str(path.resolve())


@dataclass(frozen=True, slots=True)
class Settings:
    """Configuration intentionally limited to the local synthetic demo."""

    app_name: str = "LoteFlow"
    app_env: str = "development"
    auth_db_path: str = str(PROJECT_ROOT / "data" / "loteflow-demo.db")
    auth_session_ttl_seconds: int = 28_800
    auth_cookie_name: str = "loteflow_session"
    auth_cookie_secure: bool = False
    demo_seed_users: bool = True
    mock_delay_ms: int = 650
    mock_max_delay_ms: int = 5_000

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        app_env = os.getenv("APP_ENV", "development").strip().lower()
        cookie_secure = app_env == "production" or _read_bool(
            "AUTH_COOKIE_SECURE", False
        )
        return cls(
            app_env=app_env,
            auth_db_path=_database_path(
                os.getenv("AUTH_DB_PATH", "data/loteflow-demo.db")
            ),
            auth_session_ttl_seconds=_read_int(
                "AUTH_SESSION_TTL_SECONDS",
                28_800,
                minimum=300,
                maximum=86_400,
            ),
            auth_cookie_name=(
                os.getenv("AUTH_COOKIE_NAME", "loteflow_session").strip()
                or "loteflow_session"
            ),
            auth_cookie_secure=cookie_secure,
            demo_seed_users=_read_bool("DEMO_SEED_USERS", True),
            mock_delay_ms=_read_int(
                "MOCK_DELAY_MS", 650, minimum=0, maximum=5_000
            ),
        )

