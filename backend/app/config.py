"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_PATH = REPO_ROOT / "data" / "uk_atlas.db"


def _parse_bool(value: str | None, default: bool = True) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_cors_origins(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return ["http://localhost:3000", "http://127.0.0.1:3000", "http://[::1]:3000"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def resolve_sqlite_path(raw_path: str | None) -> Path:
    """Resolve SQLite path reliably regardless of working directory."""
    if not raw_path or not raw_path.strip():
        return DEFAULT_SQLITE_PATH
    candidate = Path(raw_path.strip())
    if candidate.is_absolute():
        return candidate
    if candidate.exists():
        return candidate.resolve()
    repo_candidate = REPO_ROOT / candidate
    if repo_candidate.exists():
        return repo_candidate.resolve()
    return repo_candidate


@dataclass(frozen=True)
class Settings:
    database_url: str | None
    sqlite_db_path: Path
    db_auto_fallback: bool
    cors_origins: list[str]
    cache_ttl_seconds: int
    postcodes_io_timeout: float
    admin_token: str | None = None


def get_settings() -> Settings:
    """Read current settings from environment (supports test monkeypatching)."""
    return Settings(
        database_url=os.getenv("DATABASE_URL") or None,
        sqlite_db_path=resolve_sqlite_path(os.getenv("SQLITE_DB_PATH")),
        db_auto_fallback=_parse_bool(os.getenv("DB_AUTO_FALLBACK"), default=True),
        cors_origins=_parse_cors_origins(os.getenv("CORS_ORIGINS")),
        cache_ttl_seconds=int(os.getenv("CACHE_TTL_SECONDS", "300")),
        postcodes_io_timeout=float(os.getenv("POSTCODES_IO_TIMEOUT", "2.0")),
        admin_token=os.getenv("ATLAS_ADMIN_TOKEN") or None,
    )
