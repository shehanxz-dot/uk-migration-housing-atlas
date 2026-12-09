"""Council HMO Registers connector via data.gov.uk CKAN API.

Applies strict UK GDPR redaction (`pipeline.gdpr.redact_hmo_record`) to every
record before database persistence.
"""

from __future__ import annotations

import csv
import io
import json
import logging
from typing import Any, Iterable

from pipeline.config import HMO_CKAN_SEARCH_URL
from pipeline.connectors.base import (
    BaseConnector,
    compute_sha256,
    fetch_url_bytes,
    log_data_source,
)
from pipeline.connectors.ons_geography import canonicalize_lad_code
from pipeline.db import DatabaseConnection
from pipeline.gdpr import redact_hmo_record

logger = logging.getLogger(__name__)

# Known council title/domain -> canonical ONS LAD code for live CKAN HMO CSV ingestion
_COUNCIL_DOMAIN_LAD_MAP: dict[str, str] = {
    "opendata.camden.gov.uk": "E09000007",
}


def upsert_hmo_registers(
    conn: DatabaseConnection,
    raw_rows: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    """GDPR-redact and idempotently upsert HMO register rows."""
    count = 0
    for raw in raw_rows:
        safe = redact_hmo_record(raw)
        if not safe["lad_code"] or not safe["licence_reference"]:
            continue
        lad_code = canonicalize_lad_code(safe["lad_code"])
        conn.execute(
            """
            INSERT INTO hmo_registers (
                lad_code, postcode, licence_reference, max_occupants,
                max_households, bedrooms, issue_date, expiry_date, source_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(lad_code, licence_reference) DO UPDATE SET
                postcode = excluded.postcode,
                max_occupants = excluded.max_occupants,
                max_households = excluded.max_households,
                bedrooms = excluded.bedrooms,
                issue_date = excluded.issue_date,
                expiry_date = excluded.expiry_date,
                source_id = excluded.source_id
            """,
            (
                lad_code,
                safe["postcode"],
                safe["licence_reference"],
                safe["max_occupants"],
                safe["max_households"],
                safe["bedrooms"],
                safe["issue_date"],
                safe["expiry_date"],
                int(source_id),
            ),
        )
        count += 1
    return count


class HMORegistersConnector(BaseConnector):
    name = "hmo_registers"
    source_key = "data_gov_uk_hmo_registers"
    landing_url = HMO_CKAN_SEARCH_URL

    def run(self, conn: DatabaseConnection, **kwargs: Any) -> int:
        raw_bytes = fetch_url_bytes(self.landing_url)
        digest = compute_sha256(raw_bytes)
        payload = json.loads(raw_bytes.decode("utf-8"))
        packages = payload.get("result", {}).get("results", [])

        known_lads = {str(r[0]) for r in conn.fetchall("SELECT lad_code FROM local_authorities")}
        csv_targets: list[tuple[str, str]] = []
        for pkg in packages:
            for res in pkg.get("resources", []):
                url = str(res.get("url") or "").strip()
                if not url:
                    continue
                for domain, lad_code in _COUNCIL_DOMAIN_LAD_MAP.items():
                    if domain in url.lower() and lad_code in known_lads and "csv" in url.lower():
                        csv_targets.append((lad_code, url))

        if not csv_targets:
            log_data_source(
                conn,
                source_key=self.source_key,
                download_url=self.landing_url,
                file_sha256=digest,
                row_count=0,
            )
            conn.commit()
            logger.info("HMO CKAN search returned %d dataset packages (0 matched CSVs).", len(packages))
            return 0

        total_upserted = 0
        last_url = self.landing_url
        last_digest = digest
        for lad_code, csv_url in csv_targets:
            try:
                csv_bytes = fetch_url_bytes(csv_url, timeout=45.0)
                last_digest = compute_sha256(csv_bytes)
                last_url = csv_url
                reader = csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig", errors="replace")))
                raw_rows: list[dict[str, Any]] = []
                for row in reader:
                    row["lad_code"] = lad_code
                    raw_rows.append(row)
                source_id = log_data_source(
                    conn,
                    source_key=self.source_key,
                    download_url=last_url,
                    file_sha256=last_digest,
                    row_count=len(raw_rows),
                )
                upserted = upsert_hmo_registers(conn, raw_rows, source_id)
                total_upserted += upserted
                logger.info(
                    "HMORegistersConnector GDPR-redacted and upserted %d live rows for %s.",
                    upserted,
                    lad_code,
                )
            except Exception as exc:
                logger.warning("Failed to ingest live HMO CSV %s: %s", csv_url, exc)

        conn.commit()
        return total_upserted
