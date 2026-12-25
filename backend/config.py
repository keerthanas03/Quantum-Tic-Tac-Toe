"""Environment-driven application configuration."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DEV_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)

DEFAULT_ANALYTICS_DB_PATH = str(
    Path(__file__).resolve().parent.parent / "data" / "analytics.db"
)


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from environment variables."""

    app_env: str
    cors_origins: list[str]
    cors_allow_credentials: bool
    analytics_db_path: str


def load_settings() -> Settings:
    """Load CORS, database path, and environment settings from environment variables."""
    app_env = os.getenv("APP_ENV", "development").strip().lower() or "development"
    raw_origins = os.getenv("CORS_ORIGINS", "").strip()
    env_db_path = os.getenv("ANALYTICS_DB_PATH", "").strip()
    if env_db_path:
        analytics_db_path = env_db_path
    elif "PYTEST_CURRENT_TEST" in os.environ or "pytest" in sys.modules:
        analytics_db_path = ":memory:"
    else:
        analytics_db_path = DEFAULT_ANALYTICS_DB_PATH

    if raw_origins:
        parsed = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    elif app_env == "production":
        parsed = []
    else:
        parsed = list(DEFAULT_DEV_ORIGINS)

    if app_env == "production":
        # Never allow wildcard origins in production.
        parsed = [origin for origin in parsed if origin != "*"]

    has_wildcard = "*" in parsed
    return Settings(
        app_env=app_env,
        cors_origins=parsed,
        cors_allow_credentials=bool(parsed) and not has_wildcard,
        analytics_db_path=analytics_db_path,
    )
