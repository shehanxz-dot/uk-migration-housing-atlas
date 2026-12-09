"""NHS Digital / NHS England General Practice Workforce connector (England)."""

from __future__ import annotations

import logging
from typing import Any, Iterable

from pipeline.config import NHS_GP_WORKFORCE_URL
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


def upsert_nhs_gp_metrics(
    conn: DatabaseConnection,
    rows: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    """Upsert NHS England GP patients-per-FTE-doctor metrics (England LADs only)."""
    count = 0
    for rec in rows:
        lad_code = canonicalize_lad_code(str(rec["lad_code"]))
        if not lad_code.startswith("E"):
            continue
        upsert_fiscal_metric(
            conn,
            year=int(rec["year"]),
            lad_code=lad_code,
            metric_key="gp_patients_per_fte_doctor",
            metric_value=float(rec["gp_patients_per_fte_doctor"]),
            unit="patients_per_fte_gp",
            source_id=source_id,
        )
        count += 1
    return count


class NHSWorkforceConnector(BaseConnector):
    name = "nhs_workforce"
    source_key = "nhs_digital_gp_workforce"
    landing_url = NHS_GP_WORKFORCE_URL

    def run(self, conn: DatabaseConnection, **kwargs: Any) -> int:
        download_url = self.landing_url
        try:
            raw = fetch_url_bytes(self.landing_url)
            links = scrape_download_links(
                self.landing_url,
                extensions=(".xlsx", ".csv", ".zip"),
                html=raw.decode("utf-8", errors="replace"),
            )
            download_url = links[0] if links else self.landing_url
            digest = compute_sha256(raw)
        except Exception as exc:
            logger.warning("NHS GP Workforce page fetch failed (%s); preserving existing rows.", exc)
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
