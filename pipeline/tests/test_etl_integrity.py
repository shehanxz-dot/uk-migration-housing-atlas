"""Adversarial ETL, GDPR, and data-integrity audit suite for the UK Migration & Housing Atlas pipeline."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
LIVE_DB_PATH = REPO_ROOT / "data" / "uk_atlas.db"

REQUIRED_TABLES = {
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
}

EXPECTED_12_LADS = {
    "E07000108",  # Dover
    "E09000033",  # Westminster
    "E09000007",  # Camden
    "E08000003",  # Manchester
    "E08000025",  # Birmingham
    "S12000049",  # Glasgow City
    "W06000015",  # Cardiff
    "E08000012",  # Liverpool
    "E08000035",  # Leeds
    "E06000023",  # Bristol, City of
    "E08000021",  # Newcastle upon Tyne
    "N09000003",  # Belfast
}

NON_ENGLAND_LADS = {"S12000049", "W06000015", "N09000003"}

EXPECTED_POSTCODES = {
    "CT161AA": "E07000108",
    "SW1A1AA": "E09000033",
    "NW12DB": "E09000007",
    "M11AE": "E08000003",
    "B11BB": "E08000025",
    "G11XQ": "S12000049",
    "CF101EP": "W06000015",
    "L18JQ": "E08000012",
    "LS11UR": "E08000035",
    "BS14TR": "E06000023",
    "NE17RU": "E08000021",
    "BT15GS": "N09000003",
}

REQUIRED_OFFICIAL_URLS = [
    "https://www.gov.uk/government/publications/migrants-detected-crossing-the-english-channel-in-small-boats",
    "https://www.gov.uk/government/statistical-data-sets/immigration-system-statistics-data-tables",
    "https://data.police.uk/",
    "https://www.data.gov.uk/api/3/action/package_search?q=HMO+register",
    "https://www.gov.uk/government/collections/homelessness-statistics",
    "https://geoportal.statistics.gov.uk/",
    "https://www.nomisweb.co.uk/api/v01/help",
    "https://www.gov.uk/government/collections/english-indices-of-deprivation",
    "https://www.gov.uk/government/collections/home-office-annual-reports-and-accounts",
    "https://www.gov.uk/government/collections/statistics-on-international-development",
    "https://digital.nhs.uk/data-and-information/publications/statistical/general-and-personal-medical-services",
]

ALLOWED_HMO_RECORD_KEYS = {
    "lad_code",
    "postcode",
    "licence_reference",
    "max_occupants",
    "max_households",
    "bedrooms",
    "issue_date",
    "expiry_date",
}

FORBIDDEN_PII_COLUMN_TOKENS = (
    "landlord",
    "holder",
    "owner",
    "manager",
    "applicant",
    "email",
    "phone",
    "mobile",
    "telephone",
    "home_address",
    "correspondence_address",
    "address",
    "person",
    "first_name",
    "last_name",
    "surname",
    "full_name",
)

EMAIL_REGEX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
UK_PHONE_REGEX = re.compile(r"(?:\+44\s?|0)(?:7\d{3}|1\d{3}|2\d{3})[\s-]?\d{3}[\s-]?\d{3}")
SHA256_REGEX = re.compile(r"^[0-9a-f]{64}$")


def _connect_sqlite(path: Path) -> sqlite3.Connection:
    assert path.exists(), f"Seeded SQLite database not found at {path}"
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# 1. Reconciliation Tests (0% Discrepancy Tolerance)
# ---------------------------------------------------------------------------


def test_reconcile_spreadsheet_totals_exact_match_dataframe() -> None:
    from pipeline.connectors.base import reconcile_spreadsheet_totals

    df = pd.DataFrame(
        {
            "lad_code": ["E09000033", "E08000003", "S12000049"],
            "supported_count": [412, 1285, 903],
        }
    )
    # Must pass silently (no exception) on exact total 2600
    result = reconcile_spreadsheet_totals(df, "supported_count", 2600)
    assert result is None or result is True or result == 2600


def test_reconcile_spreadsheet_totals_fixture_xlsx(tmp_path: Path) -> None:
    """Load an actual Excel spreadsheet fixture and verify exact match & +/-1 rejection."""
    from pipeline.connectors.base import reconcile_spreadsheet_totals

    xlsx_path = tmp_path / "fixture_asylum_totals.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["lad_code", "supported_count"])
    ws.append(["E09000033", 500])
    ws.append(["E09000007", 325])
    ws.append(["E08000003", 1175])
    wb.save(xlsx_path)

    df = pd.read_excel(xlsx_path)
    reconcile_spreadsheet_totals(df, "supported_count", 2000)

    with pytest.raises(ValueError):
        reconcile_spreadsheet_totals(df, "supported_count", 2001)

    with pytest.raises(ValueError):
        reconcile_spreadsheet_totals(df, "supported_count", 1999)


def test_reconcile_spreadsheet_totals_rejects_plus_minus_one() -> None:
    from pipeline.connectors.base import reconcile_spreadsheet_totals

    df = pd.DataFrame({"arrivals": [100, 250, 150]})

    with pytest.raises(ValueError):
        reconcile_spreadsheet_totals(df, "arrivals", 501)

    with pytest.raises(ValueError):
        reconcile_spreadsheet_totals(df, "arrivals", 499)


def test_reconcile_spreadsheet_totals_rejects_small_float_mismatch() -> None:
    from pipeline.connectors.base import reconcile_spreadsheet_totals

    df = pd.DataFrame({"spend_gbp_m": [100.5, 200.25, 49.25]})
    reconcile_spreadsheet_totals(df, "spend_gbp_m", 350.0)

    with pytest.raises(ValueError):
        reconcile_spreadsheet_totals(df, "spend_gbp_m", 350.5)


def test_reconcile_spreadsheet_totals_polars_dataframe() -> None:
    import polars as pl
    from pipeline.connectors.base import reconcile_spreadsheet_totals

    pl_df = pl.DataFrame({"lad_code": ["E09000033", "E08000003"], "count": [410, 590]})
    reconcile_spreadsheet_totals(pl_df, "count", 1000)

    with pytest.raises(ValueError):
        reconcile_spreadsheet_totals(pl_df, "count", 1001)


def test_historical_lad_canonicalization_and_link_scraper() -> None:
    from pipeline.connectors.base import scrape_download_links
    from pipeline.connectors.ons_geography import canonicalize_lad_code

    assert canonicalize_lad_code("S12000046") == "S12000049"  # Glasgow historical -> current
    assert canonicalize_lad_code("E06000028") == "E06000058"  # Bournemouth -> BCP
    assert canonicalize_lad_code("e09000033") == "E09000033"

    sample_html = """
    <html><body>
      <a href="/uploads/asylum_Asy_D11.ods">Asy_D11</a>
      <a href="https://assets.publishing.service.gov.uk/data/small_boats.xlsx?v=1">Small Boats</a>
      <a href="/about-us">About</a>
    </body></html>
    """
    links = scrape_download_links("https://www.gov.uk/government/statistics", html=sample_html)
    assert links == [
        "https://www.gov.uk/uploads/asylum_Asy_D11.ods",
        "https://assets.publishing.service.gov.uk/data/small_boats.xlsx?v=1",
    ]


def test_compute_sha256_valid_digest(tmp_path: Path) -> None:
    from pipeline.connectors.base import compute_sha256

    sample_file = tmp_path / "sample.csv"
    sample_file.write_bytes(b"lad_code,count\nE09000033,42\n")
    digest = compute_sha256(sample_file)
    assert isinstance(digest, str)
    assert SHA256_REGEX.match(digest), f"Invalid SHA-256 hex digest: {digest}"


# ---------------------------------------------------------------------------
# 2. GDPR Redaction Unit Tests & Live Database PII Audit
# ---------------------------------------------------------------------------


def test_redact_hmo_record_strips_all_pii_fields() -> None:
    from pipeline.gdpr import redact_hmo_record

    adversarial_raw: dict[str, Any] = {
        "lad_code": "E09000033",
        "postcode": " sw1a 1aa ",
        "licence_reference": "HMO-WCC-2024-0001",
        "max_occupants": 6,
        "max_households": 4,
        "bedrooms": 5,
        "issue_date": "2023-04-01",
        "expiry_date": "2028-03-31",
        # Forbidden PII fields that MUST be stripped:
        "landlord_name": "Mr John Alistair Smith",
        "licence_holder_name": "Mrs Jane Elizabeth Doe",
        "license_holder": "Dr Robert Brown",
        "owner_name": "Sarah Connor",
        "manager_name": "David Patel",
        "landlord_home_address": "14 Private Close, Kensington, London W8 4AB",
        "home_address": "99 Secret Lane, Surrey GU1 2BC",
        "correspondence_address": "Flat 2, 10 Personal Road, London SW7 1AA",
        "email": "john.smith.landlord@example.co.uk",
        "landlord_email": "jane.doe@private-mail.org",
        "phone": "07700 900123",
        "telephone": "+44 20 7946 0958",
        "mobile": "07911123456",
        "notes": "Contact John at john.smith@example.co.uk or 07700900123",
    }

    cleaned = redact_hmo_record(adversarial_raw)

    assert set(cleaned.keys()).issubset(ALLOWED_HMO_RECORD_KEYS), (
        f"Unexpected keys survived GDPR redaction: {set(cleaned.keys()) - ALLOWED_HMO_RECORD_KEYS}"
    )

    assert cleaned["lad_code"] == "E09000033"
    assert cleaned["licence_reference"] == "HMO-WCC-2024-0001"
    assert cleaned["max_occupants"] == 6
    assert cleaned["max_households"] == 4
    assert cleaned["bedrooms"] == 5
    assert cleaned["issue_date"] == "2023-04-01"
    assert cleaned["expiry_date"] == "2028-03-31"
    assert isinstance(cleaned["postcode"], str)
    assert cleaned["postcode"] == cleaned["postcode"].strip().upper()
    assert "SW1A" in cleaned["postcode"]

    serialized = json.dumps(cleaned)
    for forbidden_value in (
        "John",
        "Alistair",
        "Smith",
        "Jane",
        "Doe",
        "Connor",
        "Patel",
        "Private Close",
        "Secret Lane",
        "Personal Road",
        "example.co.uk",
        "private-mail.org",
        "07700",
        "7946",
        "07911",
    ):
        assert forbidden_value.lower() not in serialized.lower(), (
            f"PII leak detected in redacted HMO record: {forbidden_value}"
        )


def test_redact_hmo_record_scrubs_pii_embedded_in_allowed_fields() -> None:
    """Even if an upstream council CSV puts an email/phone in licence_reference, it must not leak raw PII."""
    from pipeline.gdpr import redact_hmo_record

    dirty = {
        "lad_code": "E08000003",
        "postcode": "m1 1ae",
        "licence_reference": "HMO-001 john.doe@landlord.uk 07700 900456",
        "max_occupants": "5",
        "max_households": "3",
        "bedrooms": "4",
        "issue_date": "2024-01-15",
        "expiry_date": "2029-01-14",
        "landlord_name": "Alice Landlord",
    }
    cleaned = redact_hmo_record(dirty)
    serialized = json.dumps(cleaned)
    assert not EMAIL_REGEX.search(serialized), f"Email leaked in redacted output: {serialized}"
    assert not UK_PHONE_REGEX.search(serialized), f"UK phone leaked in redacted output: {serialized}"
    assert "Alice Landlord" not in serialized


def test_live_hmo_registers_table_gdpr_clean() -> None:
    """Inspect the live seeded hmo_registers schema and every row for any PII columns or leaks."""
    conn = _connect_sqlite(LIVE_DB_PATH)
    try:
        cols = [row["name"].lower() for row in conn.execute("PRAGMA table_info(hmo_registers)")]
        assert len(cols) > 0, "hmo_registers table missing"

        for col in cols:
            for forbidden in FORBIDDEN_PII_COLUMN_TOKENS:
                assert forbidden not in col, (
                    f"GDPR violation: forbidden PII column '{col}' found in hmo_registers"
                )

        rows = conn.execute("SELECT * FROM hmo_registers").fetchall()
        assert len(rows) > 0, "hmo_registers table is empty in seeded database"

        for row in rows:
            row_text = " ".join(str(v) for v in dict(row).values() if v is not None)
            assert not EMAIL_REGEX.search(row_text), f"Email PII leak in hmo_registers row: {dict(row)}"
            assert not UK_PHONE_REGEX.search(row_text), f"Phone PII leak in hmo_registers row: {dict(row)}"
            assert not re.search(r"\b(?:Mr|Mrs|Ms|Miss|Dr)\s+[A-Z][a-z]+", row_text), (
                f"Personal name PII leak in hmo_registers row: {dict(row)}"
            )
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 3. Seeded Database Schema, Official Sources, Idempotency & Data Integrity
# ---------------------------------------------------------------------------


def test_live_database_schema_and_nationwide_340_plus_councils() -> None:
    conn = _connect_sqlite(LIVE_DB_PATH)
    try:
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        missing_tables = REQUIRED_TABLES - tables
        assert not missing_tables, f"Missing required SQLite tables: {missing_tables}"

        councils = conn.execute("SELECT * FROM local_authorities").fetchall()
        assert len(councils) > 340, (
            f"Expected > 340 nationwide UK local authorities, found {len(councils)}"
        )

        lad_codes = {row["lad_code"] for row in councils}
        assert EXPECTED_12_LADS.issubset(lad_codes), (
            f"Missing expected flagship councils: {EXPECTED_12_LADS - lad_codes}"
        )

        nations = {row["nation"] for row in councils}
        assert {"England", "Scotland", "Wales", "Northern Ireland"}.issubset(nations), (
            f"Expected all 4 UK nations in local_authorities, found {nations}"
        )

        total_geojson_bytes = 0
        for row in councils:
            assert row["population"] is not None and row["population"] > 0, (
                f"Invalid population for {row['lad_code']}: {row['population']}"
            )
            assert 49.0 <= row["centroid_lat"] <= 61.5, f"Invalid UK lat for {row['lad_code']}"
            assert -9.0 <= row["centroid_lon"] <= 2.5, f"Invalid UK lon for {row['lad_code']}"
            raw_geojson = row["boundary_geojson"]
            total_geojson_bytes += len(raw_geojson.encode("utf-8"))
            geojson = json.loads(raw_geojson)
            assert geojson.get("type") in {"Polygon", "MultiPolygon", "Feature"}, (
                f"Invalid boundary_geojson for {row['lad_code']}: {geojson.get('type')}"
            )

        assert total_geojson_bytes < 1_500_000, (
            f"GeoJSON payload too large across {len(councils)} councils: {total_geojson_bytes:,} bytes"
        )

        # Verify nationwide asylum support coverage (>= 300 UK councils)
        asylum_lads = conn.execute(
            "SELECT COUNT(DISTINCT lad_code) FROM asylum_support_lad_quarterly"
        ).fetchone()[0]
        assert asylum_lads >= 300, (
            f"Expected >= 300 councils in asylum_support_lad_quarterly, found {asylum_lads}"
        )

        # Verify representative + 4-nation postcodes exist and map to valid councils
        pc_rows = {
            row["postcode_norm"]: row["lad_code"]
            for row in conn.execute("SELECT postcode_norm, lad_code FROM postcode_lad_lookup")
        }
        assert len(pc_rows) >= 500, (
            f"Expected nationwide UK postcode/outcode coverage in postcode_lad_lookup, found {len(pc_rows)}"
        )
        for postcode, expected_lad in EXPECTED_POSTCODES.items():
            assert postcode in pc_rows, f"Representative postcode {postcode} missing from postcode_lad_lookup"
            assert pc_rows[postcode] == expected_lad, (
                f"Postcode {postcode} mapped to {pc_rows[postcode]}, expected {expected_lad}"
            )

        # Verify postcode lookup covers all 4 UK nations
        pc_nations = {
            row[0]
            for row in conn.execute(
                """
                SELECT DISTINCT la.nation
                FROM postcode_lad_lookup p
                JOIN local_authorities la ON la.lad_code = p.lad_code
                """
            )
        }
        assert {"England", "Scotland", "Wales", "Northern Ireland"}.issubset(pc_nations), (
            f"Expected postcode_lad_lookup to cover all 4 UK nations, found {pc_nations}"
        )
    finally:
        conn.close()


def test_all_11_official_sources_logged_with_valid_sha256() -> None:
    conn = _connect_sqlite(LIVE_DB_PATH)
    try:
        rows = conn.execute("SELECT * FROM data_sources").fetchall()
        assert len(rows) >= 11, f"Expected at least 11 official data sources, found {len(rows)}"

        urls = [row["source_url"] for row in rows]
        for required_url in REQUIRED_OFFICIAL_URLS:
            assert any(u.startswith(required_url) for u in urls), (
                f"Official source URL missing from data_sources: {required_url}"
            )

        for row in rows:
            assert row["source_key"] and row["source_key"].strip()
            assert row["source_title"] and row["source_title"].strip()
            assert row["source_url"] and row["source_url"].startswith("https://")
            assert row["publication_date"] and row["publication_date"].strip()
            assert row["methodology_note"] and row["methodology_note"].strip()
            assert row["update_frequency"] and row["update_frequency"].strip()
            sha = row["file_sha256"]
            assert sha and SHA256_REGEX.match(sha), (
                f"Invalid 64-char hex SHA-256 for source '{row['source_key']}': {sha!r}"
            )
    finally:
        conn.close()


def test_no_fabricated_english_imd_for_non_england_councils() -> None:
    """Glasgow (S12000049), Cardiff (W06000015), Belfast (N09000003) MUST NOT have English IMD scores."""
    conn = _connect_sqlite(LIVE_DB_PATH)
    try:
        rows = conn.execute(
            """
            SELECT f.lad_code, la.lad_name, la.nation, f.metric_key, f.metric_value
            FROM fiscal_and_context_metrics f
            JOIN local_authorities la ON la.lad_code = f.lad_code
            WHERE f.metric_key IN ('imd_score', 'imd_decile')
            """
        ).fetchall()

        non_england_imd = [
            dict(r)
            for r in rows
            if r["lad_code"] in NON_ENGLAND_LADS or (r["nation"] or "").lower() != "england"
        ]
        assert not non_england_imd, (
            f"DATA INTEGRITY VIOLATION: Fabricated English IMD found for non-England councils: {non_england_imd}"
        )

        # Conversely, England councils SHOULD have IMD metrics populated
        england_imd_lads = {r["lad_code"] for r in rows if (r["nation"] or "").lower() == "england"}
        assert "E09000033" in england_imd_lads, "Expected England council Westminster to have IMD data"
        assert "E08000003" in england_imd_lads, "Expected England council Manchester to have IMD data"

        # Verify England-only NHS GP workforce metric is also not fabricated for devolved nations
        gp_non_england = conn.execute(
            """
            SELECT f.lad_code, la.nation, f.metric_key, f.metric_value
            FROM fiscal_and_context_metrics f
            JOIN local_authorities la ON la.lad_code = f.lad_code
            WHERE f.metric_key = 'gp_patients_per_fte_doctor'
              AND LOWER(la.nation) != 'england'
            """
        ).fetchall()
        assert not gp_non_england, (
            f"DATA INTEGRITY VIOLATION: England-only GP workforce metric populated for devolved nations: "
            f"{[dict(r) for r in gp_non_england]}"
        )
    finally:
        conn.close()


def test_asylum_support_and_crime_rate_math_consistency() -> None:
    conn = _connect_sqlite(LIVE_DB_PATH)
    try:
        # Check asylum support accommodation_type enum integrity
        allowed_types = {
            "contingency_hotel",
            "dispersed",
            "initial_accommodation",
            "subsistence_only",
        }
        types = {
            r["accommodation_type"]
            for r in conn.execute("SELECT DISTINCT accommodation_type FROM asylum_support_lad_quarterly")
        }
        assert types.issubset(allowed_types), f"Unexpected accommodation_type values: {types - allowed_types}"
        assert {"contingency_hotel", "dispersed"}.issubset(types)

        # Check local_crime_monthly rate_per_1000 matches (incident_count / population) * 1000
        crime_rows = conn.execute(
            """
            SELECT c.lad_code, c.year_month, c.crime_category, c.incident_count, c.rate_per_1000, la.population
            FROM local_crime_monthly c
            JOIN local_authorities la ON la.lad_code = c.lad_code
            LIMIT 500
            """
        ).fetchall()
        assert len(crime_rows) > 0, "local_crime_monthly table is empty"
        for row in crime_rows:
            expected_rate = (row["incident_count"] / row["population"]) * 1000.0
            assert abs(row["rate_per_1000"] - expected_rate) <= 0.05, (
                f"Crime rate_per_1000 mismatch for {row['lad_code']} {row['year_month']} "
                f"{row['crime_category']}: stored={row['rate_per_1000']}, expected={expected_rate:.4f}"
            )
    finally:
        conn.close()


def test_seed_sample_snapshot_idempotency(tmp_path: Path) -> None:
    """Running pipeline.seed_sample_snapshot twice against the same SQLite DB must yield identical row counts."""
    temp_db = tmp_path / "idempotency_test.db"
    env = os.environ.copy()
    env.pop("DATABASE_URL", None)
    env["SQLITE_DB_PATH"] = str(temp_db)
    env["DB_AUTO_FALLBACK"] = "true"

    def run_seed() -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "pipeline.seed_sample_snapshot"],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc.returncode == 0, (
            f"seed_sample_snapshot failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )

    def snapshot_counts() -> dict[str, int]:
        conn = _connect_sqlite(temp_db)
        try:
            counts: dict[str, int] = {}
            for table in sorted(REQUIRED_TABLES):
                counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            return counts
        finally:
            conn.close()

    run_seed()
    counts_first = snapshot_counts()
    for table, count in counts_first.items():
        assert count > 0, f"Table '{table}' has 0 rows after initial seed"

    run_seed()
    counts_second = snapshot_counts()
    assert counts_first == counts_second, (
        f"seed_sample_snapshot is NOT idempotent!\nFirst run:  {counts_first}\nSecond run: {counts_second}"
    )
