"""Export SQLite `data/uk_atlas.db` to Cloudflare D1-safe idempotent SQL chunks.

Usage:
    python -m pipeline.export_d1_sql \
        --db data/uk_atlas.db \
        --out-dir cloudflare/d1_export \
        --max-bytes 200000

Cloudflare D1 safety guarantees:
- Strictly omits PRAGMA, BEGIN, and COMMIT statements (rejected by remote D1 --file).
- Orders tables strictly by foreign-key dependency (`00_schema.sql` -> `01_data_sources` -> ...).
- Uses `INSERT OR REPLACE INTO <table> (...) VALUES (...);` preserving `id` / FK references
  so replaying all chunks repeatedly is 100% idempotent.
- Enforces every individual SQL statement < 90 KB and every chunk file <= `max_bytes`.
- Writes `manifest.json` with ordered filenames, per-table row counts, max statement size,
  and SHA-256 checksums.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pipeline.config import DEFAULT_SQLITE_PATH, MIGRATIONS_DIR, REPO_ROOT

DEFAULT_OUT_DIR = REPO_ROOT / "cloudflare" / "d1_export"
DEFAULT_MAX_CHUNK_BYTES = 200_000
DEFAULT_MAX_STATEMENT_BYTES = 90_000

# Strictly FK-dependency-ordered tables matching db/migrations/001_init_sqlite.sql
EXPORT_TABLES: tuple[tuple[str, str], ...] = (
    ("01", "data_sources"),
    ("02", "local_authorities"),
    ("03", "postcode_lad_lookup"),
    ("04", "small_boat_daily"),
    ("05", "irregular_demographics_quarterly"),
    ("06", "asylum_pipeline_quarterly"),
    ("07", "asylum_support_lad_quarterly"),
    ("08", "hmo_registers"),
    ("09", "local_crime_monthly"),
    ("10", "fiscal_and_context_metrics"),
)

_FORBIDDEN_D1_LINE_RE = re.compile(
    r"^\s*(PRAGMA|BEGIN(?:\s+TRANSACTION)?|COMMIT(?:\s+TRANSACTION)?|END(?:\s+TRANSACTION)?)\b",
    re.IGNORECASE,
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sql_literal(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, (bytes, bytearray)):
        return f"X'{value.hex()}'"
    escaped = str(value).replace("'", "''")
    return f"'{escaped}'"


def build_d1_schema_sql(migration_path: Path | None = None) -> str:
    """Read `001_init_sqlite.sql` and strip PRAGMA / BEGIN / COMMIT lines for D1."""
    mig = migration_path or (MIGRATIONS_DIR / "001_init_sqlite.sql")
    raw_lines = mig.read_text(encoding="utf-8").splitlines()
    clean_lines = [ln for ln in raw_lines if not _FORBIDDEN_D1_LINE_RE.match(ln)]
    text = "\n".join(clean_lines).strip() + "\n"
    return text


def export_d1_sql(
    db_path: Path | str = DEFAULT_SQLITE_PATH,
    out_dir: Path | str = DEFAULT_OUT_DIR,
    max_bytes: int = DEFAULT_MAX_CHUNK_BYTES,
    max_statement_bytes: int = DEFAULT_MAX_STATEMENT_BYTES,
) -> dict[str, Any]:
    """Export SQLite database into D1-safe chunked SQL files and write `manifest.json`."""
    db_file = Path(db_path)
    if not db_file.exists():
        raise FileNotFoundError(f"SQLite database not found: {db_file}")
    if max_bytes < 10_000:
        raise ValueError(f"max_bytes must be >= 10000, got {max_bytes}")
    if max_statement_bytes >= 100_000:
        raise ValueError("max_statement_bytes must be strictly < 100000 for Cloudflare D1")

    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    # Remove stale generated SQL files so old chunks never linger
    for old_sql in target_dir.glob("*.sql"):
        old_sql.unlink()

    files_manifest: list[dict[str, Any]] = []
    table_row_counts: dict[str, int] = {}
    max_stmt_seen = 0
    total_bytes = 0

    # 1. Write 00_schema.sql
    schema_sql = build_d1_schema_sql()
    schema_bytes = schema_sql.encode("utf-8")
    schema_path = target_dir / "00_schema.sql"
    schema_path.write_bytes(schema_bytes)
    files_manifest.append(
        {
            "filename": schema_path.name,
            "table": None,
            "rows": 0,
            "bytes": len(schema_bytes),
            "sha256": _sha256_bytes(schema_bytes),
        }
    )
    total_bytes += len(schema_bytes)

    # 2. Export each table in strict FK dependency order
    conn = sqlite3.connect(str(db_file))
    try:
        for prefix, table in EXPORT_TABLES:
            cols_info = conn.execute(f"PRAGMA table_info({table})").fetchall()
            if not cols_info:
                raise RuntimeError(f"Table '{table}' not found in {db_file}")
            col_names = [str(c[1]) for c in cols_info]
            col_list_sql = ", ".join(col_names)

            # Deterministic ordering by primary key / first column
            order_col = col_names[0]
            rows = conn.execute(
                f"SELECT {col_list_sql} FROM {table} ORDER BY {order_col}"
            ).fetchall()
            table_row_counts[table] = len(rows)

            if not rows:
                continue

            chunk_idx = 1
            buf_lines: list[str] = []
            buf_bytes = 0
            buf_rows = 0

            def _flush_chunk() -> None:
                nonlocal chunk_idx, buf_lines, buf_bytes, buf_rows, total_bytes
                if not buf_lines:
                    return
                fname = f"{prefix}_{table}_{chunk_idx:03d}.sql"
                content = "\n".join(buf_lines) + "\n"
                raw = content.encode("utf-8")
                if len(raw) > max_bytes:
                    raise ValueError(
                        f"Chunk {fname} exceeded max_bytes ({len(raw)} > {max_bytes})"
                    )
                (target_dir / fname).write_bytes(raw)
                files_manifest.append(
                    {
                        "filename": fname,
                        "table": table,
                        "rows": buf_rows,
                        "bytes": len(raw),
                        "sha256": _sha256_bytes(raw),
                    }
                )
                total_bytes += len(raw)
                chunk_idx += 1
                buf_lines = []
                buf_bytes = 0
                buf_rows = 0

            stmt_prefix = f"INSERT OR REPLACE INTO {table} ({col_list_sql}) VALUES\n"
            stmt_prefix_bytes = len(stmt_prefix.encode("utf-8"))
            batch_target_bytes = min(max_statement_bytes, 60_000)
            max_rows_per_stmt = 250

            cur_tuples: list[str] = []
            cur_stmt_bytes = stmt_prefix_bytes

            def _emit_stmt() -> None:
                nonlocal cur_tuples, cur_stmt_bytes, max_stmt_seen, buf_bytes, buf_rows
                if not cur_tuples:
                    return
                stmt = stmt_prefix + ",\n".join(cur_tuples) + ";"
                stmt_len = len(stmt.encode("utf-8"))
                if stmt_len > max_statement_bytes:
                    raise ValueError(
                        f"Statement in table '{table}' exceeds D1 limit: "
                        f"{stmt_len} bytes > {max_statement_bytes} bytes"
                    )
                if stmt_len > max_stmt_seen:
                    max_stmt_seen = stmt_len

                projected = buf_bytes + stmt_len + (1 if buf_lines else 0) + 1
                if buf_lines and projected > max_bytes:
                    _flush_chunk()

                buf_lines.append(stmt)
                buf_bytes += stmt_len + (1 if len(buf_lines) > 1 else 0)
                buf_rows += len(cur_tuples)
                cur_tuples = []
                cur_stmt_bytes = stmt_prefix_bytes

            for row in rows:
                tup = "(" + ", ".join(_sql_literal(v) for v in row) + ")"
                tup_bytes = len(tup.encode("utf-8"))
                single_len = stmt_prefix_bytes + tup_bytes + 1
                if single_len > max_statement_bytes:
                    raise ValueError(
                        f"Single row in table '{table}' exceeds D1 limit: "
                        f"{single_len} bytes > {max_statement_bytes} bytes"
                    )

                extra = tup_bytes + (2 if cur_tuples else 0)
                if cur_tuples and (
                    len(cur_tuples) >= max_rows_per_stmt
                    or cur_stmt_bytes + extra + 1 > batch_target_bytes
                ):
                    _emit_stmt()

                cur_tuples.append(tup)
                cur_stmt_bytes += tup_bytes + (2 if len(cur_tuples) > 1 else 0)

            _emit_stmt()
            _flush_chunk()
    finally:
        conn.close()

    manifest: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_db": str(db_file),
        "max_chunk_bytes": int(max_bytes),
        "max_statement_bytes_limit": int(max_statement_bytes),
        "max_statement_bytes_observed": int(max_stmt_seen),
        "chunk_count": len(files_manifest),
        "total_bytes": int(total_bytes),
        "table_row_counts": table_row_counts,
        "files": files_manifest,
    }
    manifest_path = target_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export SQLite database to Cloudflare D1-safe idempotent SQL chunks."
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_SQLITE_PATH,
        help=f"Source SQLite database path (default: {DEFAULT_SQLITE_PATH})",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"Output directory for SQL chunks and manifest.json (default: {DEFAULT_OUT_DIR})",
    )
    parser.add_argument(
        "--max-bytes",
        type=int,
        default=DEFAULT_MAX_CHUNK_BYTES,
        help=f"Maximum byte size per SQL chunk file (default: {DEFAULT_MAX_CHUNK_BYTES})",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    manifest = export_d1_sql(
        db_path=args.db,
        out_dir=args.out_dir,
        max_bytes=args.max_bytes,
    )
    print(
        f"Exported {manifest['chunk_count']} D1 SQL files "
        f"({manifest['total_bytes']:,} bytes, max stmt {manifest['max_statement_bytes_observed']:,} bytes) "
        f"to {args.out_dir}"
    )
    for tbl, cnt in manifest["table_row_counts"].items():
        print(f"  {tbl}: {cnt}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
