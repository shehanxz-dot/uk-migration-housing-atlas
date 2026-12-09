"""Database access layer supporting PostgreSQL (psycopg) with automatic SQLite fallback."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator, Sequence

from app.config import get_settings

logger = logging.getLogger(__name__)

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover - psycopg is in requirements.txt
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]


class DatabaseUnavailableError(RuntimeError):
    """Raised when neither PostgreSQL nor SQLite database is accessible."""


def _is_postgres_url(url: str | None) -> bool:
    if not url:
        return False
    lower = url.strip().lower()
    return lower.startswith("postgresql://") or lower.startswith("postgres://")


def _try_postgres_connection(url: str):
    if psycopg is None:
        raise DatabaseUnavailableError("psycopg is not installed")
    return psycopg.connect(url, connect_timeout=2, row_factory=dict_row)


def _open_sqlite_connection(db_path) -> sqlite3.Connection:
    if not db_path.exists():
        raise DatabaseUnavailableError(
            f"SQLite database not found at {db_path}. Run `python -m pipeline.seed_sample_snapshot` first."
        )
    conn = sqlite3.connect(str(db_path), timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_db_connection() -> Iterator[tuple[str, Any]]:
    """Yield `(database_mode, connection)` using PostgreSQL or falling back to SQLite."""
    settings = get_settings()
    if _is_postgres_url(settings.database_url):
        try:
            conn = _try_postgres_connection(settings.database_url or "")
            try:
                yield ("postgresql", conn)
            finally:
                conn.close()
            return
        except Exception as exc:
            if not settings.db_auto_fallback:
                raise DatabaseUnavailableError(
                    f"PostgreSQL connection failed and DB_AUTO_FALLBACK is false: {exc}"
                ) from exc
            logger.info("PostgreSQL unreachable (%s); falling back to SQLite at %s", exc, settings.sqlite_db_path)

    conn = _open_sqlite_connection(settings.sqlite_db_path)
    try:
        yield ("sqlite", conn)
    finally:
        conn.close()


def _adapt_sql(sql: str, mode: str) -> str:
    if mode == "postgresql":
        return sql.replace("?", "%s")
    return sql


def fetch_all(sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
    """Execute a read-only SELECT query and return rows as dictionaries."""
    with get_db_connection() as (mode, conn):
        adapted = _adapt_sql(sql, mode)
        cur = conn.cursor()
        try:
            cur.execute(adapted, tuple(params))
            rows = cur.fetchall()
            if mode == "sqlite":
                return [dict(row) for row in rows]
            return [dict(row) for row in rows]
        finally:
            cur.close()


def fetch_one(sql: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
    """Execute a read-only SELECT query and return the first row as a dict, or None."""
    with get_db_connection() as (mode, conn):
        adapted = _adapt_sql(sql, mode)
        cur = conn.cursor()
        try:
            cur.execute(adapted, tuple(params))
            row = cur.fetchone()
            if row is None:
                return None
            return dict(row)
        finally:
            cur.close()


def get_database_mode() -> str:
    """Return active database mode: 'postgresql' or 'sqlite'."""
    with get_db_connection() as (mode, _conn):
        return mode
