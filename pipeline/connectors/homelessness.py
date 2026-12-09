"""MHCLG Statutory Homelessness (H-CLIC) connector."""

from __future__ import annotations

import logging
from typing import Any, Iterable

from pipeline.config import MHCLG_HOMELESSNESS_URL
from pipeline.connectors.base import (
    BaseConnector,
    compute_sha256,
    fetch_url_bytes,
    log_data_source,
    scrape_download_links,
    upsert_fiscal_metric,
)
from pipeline.connectors.ons_geography import canonicalize_lad_code
from pipeline.db import DatabaseConnection

logger = logging.getLogger(__name__)


def upsert_homelessness_metrics(
    conn: DatabaseConnection,
    rows: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    count = 0
    for rec in rows:
        lad_code = canonicalize_lad_code(str(rec["lad_code"]))
        year = int(rec["year"])
        if "homelessness_owed_duty_per_1000" in rec and rec["homelessness_owed_duty_per_1000"] is not None:
            upsert_fiscal_metric(
                conn,
                year=year,
                lad_code=lad_code,
                metric_key="homelessness_owed_duty_per_1000",
                metric_value=float(rec["homelessness_owed_duty_per_1000"]),
                unit="per_1000_households",
                source_id=source_id,
            )
            count += 1
        if "temporary_accommodation_households" in rec and rec["temporary_accommodation_households"] is not None:
            upsert_fiscal_metric(
                conn,
                year=year,
                lad_code=lad_code,
                metric_key="temporary_accommodation_households",
                metric_value=float(rec["temporary_accommodation_households"]),
                unit="households",
                source_id=source_id,
            )
            count += 1
    return count


class HomelessnessConnector(BaseConnector):
    name = "homelessness"
    source_key = "mhclg_homelessness"
    landing_url = MHCLG_HOMELESSNESS_URL

    def run(self, conn: DatabaseConnection, **kwargs: Any) -> int:
        download_url = self.landing_url
        try:
            raw = fetch_url_bytes(self.landing_url)
            links = scrape_download_links(
                self.landing_url,
                extensions=(".ods", ".xlsx", ".csv"),
                html=raw.decode("utf-8", errors="replace"),
            )
            download_url = links[0] if links else self.landing_url
            digest = compute_sha256(raw)
        except Exception as exc:
            logger.warning("Homelessness page fetch failed (%s); preserving existing rows.", exc)
            digest = compute_sha256(self.landing_url)
        log_data_source(
            conn,
            source_key=self.source_key,
            download_url=download_url,
            file_sha256=digest,
            row_count=0,
        )
        conn.commit()
        return 0
