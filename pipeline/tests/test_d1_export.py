"""Audit suite for Cloudflare D1 SQL chunk exporter (`pipeline.export_d1_sql`)."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
LIVE_DB_PATH = REPO_ROOT / "data" / "uk_atlas.db"

REQUIRED_TABLES = (
    "data_sources",
    "local_authorities",
    "postcode_lad_lookup",
    "small_boat_daily",
    "irregular_demographics_quarterly",
    "asylum_pipeline_quarterly",
    "asylum_support_lad_quarterly",
    "hmo_registers",
    "local_crime_monthly",
    "fiscal_and_context_metrics",
)

FORBIDDEN_D1_LINE_RE = re.compile(
    r"^\s*(?:BEGIN(?:\s+TRANSACTION)?|COMMIT|ROLLBACK|PRAGMA\b)",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
UK_PHONE_RE = re.compile(r"(?:\+44\s?|0)(?:7\d{3}|1\d{3}|2\d{3})[\s-]?\d{3}[\s-]?\d{3}")


def _split_sql_statements(sql_text: str) -> list[str]:
    """Split a SQL script into individual statements using SQLite's own statement boundary checker."""
    statements: list[str] = []
    buf = ""
    for line in sql_text.splitlines(keepends=True):
        if not buf.strip() and line.strip().startswith("--"):
            continue
        buf += line
        if buf.strip() and sqlite3.complete_statement(buf):
            statements.append(buf.strip())
            buf = ""
    if buf.strip():
        statements.append(buf.strip())
    return statements


def test_d1_sql_export_limits_idempotency_and_parity(tmp_path: Path) -> None:
    """Export data/uk_atlas.db into D1-safe SQL chunks, verify D1 limits, and replay twice into fresh SQLite."""
    assert LIVE_DB_PATH.exists(), f"Seeded/live SQLite DB missing at {LIVE_DB_PATH}"

    out_dir = tmp_path / "d1_export"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pipeline.export_d1_sql",
            "--db",
            str(LIVE_DB_PATH),
            "--out-dir",
            str(out_dir),
            "--max-bytes",
            "200000",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, (
        f"pipeline.export_d1_sql failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )

    manifest_path = out_dir / "manifest.json"
    assert manifest_path.exists(), "manifest.json was not written by export_d1_sql"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    sql_files = sorted(out_dir.glob("*.sql"))
    assert len(sql_files) >= 2, f"Expected schema + data SQL chunks, found {sql_files}"
    assert sql_files[0].name == "00_schema.sql", f"First chunk must be 00_schema.sql, got {sql_files[0].name}"

    # Verify manifest lists matching files and checksums
    manifest_files = manifest.get("files") or manifest.get("chunks") or []
    assert len(manifest_files) == len(sql_files), (
        f"manifest file count ({len(manifest_files)}) != actual .sql files ({len(sql_files)})"
    )
    listed_names = [
        entry["file"] if isinstance(entry, dict) and "file" in entry
        else entry["filename"] if isinstance(entry, dict) and "filename" in entry
        else str(entry)
        for entry in manifest_files
    ]
    assert listed_names == [f.name for f in sql_files], (
        f"manifest order mismatch: {listed_names} != {[f.name for f in sql_files]}"
    )

    for entry, sql_path in zip(manifest_files, sql_files):
        raw_bytes = sql_path.read_bytes()
        assert len(raw_bytes) <= 250_000, (
            f"Chunk {sql_path.name} exceeds 250 KB Cloudflare D1 upload budget: {len(raw_bytes):,} bytes"
        )
        if isinstance(entry, dict) and "sha256" in entry:
            actual_sha = hashlib.sha256(raw_bytes).hexdigest()
            assert entry["sha256"] == actual_sha, f"SHA-256 mismatch in manifest for {sql_path.name}"

        text = raw_bytes.decode("utf-8")
        for line_no, line in enumerate(text.splitlines(), start=1):
            assert not FORBIDDEN_D1_LINE_RE.match(line), (
                f"Forbidden D1 statement in {sql_path.name}:{line_no}: {line!r}"
            )

        stmts = _split_sql_statements(text)
        assert len(stmts) > 0, f"No executable SQL statements in {sql_path.name}"
        for stmt in stmts:
            stmt_bytes = len(stmt.encode("utf-8"))
            assert stmt_bytes < 95_000, (
                f"Single SQL statement in {sql_path.name} is {stmt_bytes:,} bytes (must be < 95 KB for D1)"
            )

    # Replay ALL SQL chunks sequentially into a brand-new SQLite DB TWICE to prove idempotency
    replay_db = tmp_path / "replayed_d1.db"
    conn = sqlite3.connect(str(replay_db))
    try:
        def replay_all() -> None:
            for sql_path in sql_files:
                conn.executescript(sql_path.read_text(encoding="utf-8"))
            conn.commit()

        replay_all()
        counts_first = {
            t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in REQUIRED_TABLES
        }

        replay_all()
        counts_second = {
            t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in REQUIRED_TABLES
        }
        assert counts_first == counts_second, (
            f"D1 SQL replay is NOT idempotent!\nFirst:  {counts_first}\nSecond: {counts_second}"
        )

        # Verify exact row-count parity with source data/uk_atlas.db across all 10 tables
        src_conn = sqlite3.connect(str(LIVE_DB_PATH))
        try:
            source_counts = {
                t: src_conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                for t in REQUIRED_TABLES
            }
        finally:
            src_conn.close()

        assert counts_second == source_counts, (
            f"D1 replayed row counts do not match data/uk_atlas.db!\n"
            f"Replayed: {counts_second}\nSource:   {source_counts}"
        )
        assert counts_second["local_authorities"] == 361

        # Verify GDPR cleanliness on replayed hmo_registers
        hmo_rows = conn.execute("SELECT * FROM hmo_registers").fetchall()
        for row in hmo_rows:
            row_text = " ".join(str(v) for v in row if v is not None)
            assert not EMAIL_RE.search(row_text), f"Email PII leak in replayed hmo_registers: {row}"
            assert not UK_PHONE_RE.search(row_text), f"Phone PII leak in replayed hmo_registers: {row}"

        # Verify zero fabricated English IMD / GP rows for Scotland, Wales, Northern Ireland
        non_eng_imd = conn.execute(
            """
            SELECT f.lad_code, la.nation, f.metric_key
            FROM fiscal_and_context_metrics f
            JOIN local_authorities la ON la.lad_code = f.lad_code
            WHERE f.metric_key IN ('imd_score', 'imd_decile', 'gp_patients_per_fte_doctor')
              AND LOWER(la.nation) != 'england'
            """
        ).fetchall()
        assert not non_eng_imd, f"Non-England IMD/GP rows found in replayed D1 DB: {non_eng_imd}"
    finally:
        conn.close()
