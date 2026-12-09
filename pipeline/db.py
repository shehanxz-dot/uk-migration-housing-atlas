"""Database connectivity and idempotent schema migration runner.

Connects to PostgreSQL via DATABASE_URL when configured and reachable, and
automatically falls back to SQLite at SQLITE_DB_PATH (default: data/uk_atlas.db).
"""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Sequence

from pipeline.config import MIGRATIONS_DIR, get_database_url, get_sqlite_path

logger = logging.getLogger(__name__)


class DatabaseConnection:
    """Thin dual-dialect (PostgreSQL / SQLite) DB wrapper for the ETL pipeline."""

    def __init__(self, raw_conn: Any, dialect: str, location: str) -> None:
        if dialect not in ("postgres", "sqlite"):
            raise ValueError(f"Unsupported dialect: {dialect}")
        self._conn = raw_conn
        self.dialect = dialect
        self.location = location

    def _adapt_sql(self, sql: str) -> str:
        if self.dialect == "postgres":
            return sql.replace("?", "%s")
        return sql.replace("%s", "?")

    def execute(self, sql: str, params: Sequence[Any] | None = None) -> Any:
        adapted = self._adapt_sql(sql)
        cur = self._conn.cursor()
        if params is not None:
            cur.execute(adapted, params)
        else:
            cur.execute(adapted)
        return cur

    def executemany(self, sql: str, seq_of_params: Iterable[Sequence[Any]]) -> Any:
        adapted = self._adapt_sql(sql)
        cur = self._conn.cursor()
        cur.executemany(adapted, seq_of_params)
        return cur

    def fetchone(self, sql: str, params: Sequence[Any] | None = None) -> tuple[Any, ...] | None:
        cur = self.execute(sql, params)
        row = cur.fetchone()
        cur.close()
        return row

    def fetchall(self, sql: str, params: Sequence[Any] | None = None) -> list[tuple[Any, ...]]:
        cur = self.execute(sql, params)
        rows = cur.fetchall()
        cur.close()
        return list(rows)

    def executescript(self, script: str) -> None:
        if self.dialect == "sqlite":
            self._conn.executescript(script)
        else:
            with self._conn.cursor() as cur:
                cur.execute(script)
            self._conn.commit()

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "DatabaseConnection":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if exc_type is not None:
            self.rollback()
        else:
            self.commit()
        self.close()


def apply_migrations(conn: DatabaseConnection, migrations_dir: Path | None = None) -> Path:
    """Apply the dialect-appropriate SQL migration script idempotently."""
    mdir = migrations_dir or MIGRATIONS_DIR
    migration_file = (
        mdir / "001_init.sql" if conn.dialect == "postgres" else mdir / "001_init_sqlite.sql"
    )
    if not migration_file.exists():
        raise FileNotFoundError(f"Migration script not found: {migration_file}")
    sql = migration_file.read_text(encoding="utf-8")
    conn.executescript(sql)
    if conn.dialect == "sqlite":
        conn.execute("PRAGMA foreign_keys = ON;")
    conn.commit()
    return migration_file


def _connect_postgres(database_url: str) -> DatabaseConnection | None:
    try:
        import psycopg  # type: ignore[import-not-found]
    except ImportError:
        logger.warning("psycopg not installed; falling back to SQLite.")
        return None

    try:
        raw = psycopg.connect(database_url, connect_timeout=5)
        return DatabaseConnection(raw, dialect="postgres", location=database_url)
    except Exception as exc:
        logger.warning("PostgreSQL unreachable (%s); falling back to SQLite.", exc)
        return None


def _connect_sqlite(sqlite_path: Path) -> DatabaseConnection:
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(str(sqlite_path))
    raw.execute("PRAGMA foreign_keys = ON;")
    raw.execute("PRAGMA journal_mode = WAL;")
    return DatabaseConnection(raw, dialect="sqlite", location=str(sqlite_path))


def get_connection(
    database_url: str | None = None,
    sqlite_path: Path | str | None = None,
    run_migrations: bool = True,
) -> DatabaseConnection:
    """Return a PostgreSQL connection if DATABASE_URL is set and reachable, else SQLite."""
    db_url = database_url if database_url is not None else get_database_url()
    conn: DatabaseConnection | None = None

    if db_url and (db_url.startswith("postgres://") or db_url.startswith("postgresql://")):
        conn = _connect_postgres(db_url)

    if conn is None:
        path = Path(sqlite_path) if sqlite_path is not None else get_sqlite_path()
        conn = _connect_sqlite(path)

    if run_migrations:
        apply_migrations(conn)

    return conn
