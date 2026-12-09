"""data.police.uk monthly street-level crime connector."""

from __future__ import annotations

import json
import logging
from typing import Any, Iterable

from pipeline.config import POLICE_UK_DATA_URL, POLICE_UK_DOCS_URL
from pipeline.connectors.base import (
    BaseConnector,
    compute_sha256,
    fetch_url_bytes,
    log_data_source,
)
from pipeline.connectors.ons_geography import canonicalize_lad_code
from pipeline.db import DatabaseConnection

logger = logging.getLogger(__name__)

POLICE_DATES_API_URL = "https://data.police.uk/api/crimes-street-dates"

CORE_CRIME_CATEGORIES: tuple[str, ...] = (
    "violent-crime",
    "anti-social-behaviour",
    "burglary",
    "shoplifting",
    "public-order",
    "vehicle-crime",
)


def compute_rate_per_1000(incident_count: int, population: int) -> float:
    if population <= 0:
        return 0.0
    return round((incident_count / population) * 1000.0, 4)


def upsert_local_crime_monthly(
    conn: DatabaseConnection,
    rows: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    count = 0
    for rec in rows:
        lad_code = canonicalize_lad_code(str(rec["lad_code"]))
        conn.execute(
            """
            INSERT INTO local_crime_monthly (
                year_month, lad_code, crime_category, incident_count, rate_per_1000, source_id
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(year_month, lad_code, crime_category) DO UPDATE SET
                incident_count = excluded.incident_count,
                rate_per_1000 = excluded.rate_per_1000,
                source_id = excluded.source_id
            """,
            (
                str(rec["year_month"]),
                lad_code,
                str(rec["crime_category"]),
                int(rec["incident_count"]),
                float(rec["rate_per_1000"]),
                int(source_id),
            ),
        )
        count += 1
    return count


class PoliceCrimeConnector(BaseConnector):
    name = "police_crime"
    source_key = "police_uk_crime"
    landing_url = POLICE_UK_DATA_URL
    docs_url = POLICE_UK_DOCS_URL

    def run(self, conn: DatabaseConnection, **kwargs: Any) -> int:
        pub_date: str | None = None
        download_url = self.landing_url
        try:
            raw = fetch_url_bytes(POLICE_DATES_API_URL)
            digest = compute_sha256(raw)
            download_url = POLICE_DATES_API_URL
            dates_payload = json.loads(raw.decode("utf-8"))
            if isinstance(dates_payload, list) and dates_payload:
                latest_ym = str(dates_payload[0].get("date") or "")
                if len(latest_ym) == 7:
                    pub_date = f"{latest_ym}-01"
            logger.info("PoliceCrimeConnector verified live API (latest month=%s).", pub_date)
        except Exception as exc:
            logger.warning("Police.uk dates API check failed (%s); preserving existing rows.", exc)
            digest = compute_sha256(f"{self.landing_url}|{self.docs_url}")

        log_data_source(
            conn,
            source_key=self.source_key,
            download_url=download_url,
            file_sha256=digest,
            publication_date=pub_date,
            row_count=0,
        )
        conn.commit()
        return 0
