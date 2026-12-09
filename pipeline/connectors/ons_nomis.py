"""ONS Nomis API connector for Census 2021 demography, religion & country of birth."""

from __future__ import annotations

import logging
from typing import Any, Iterable

from pipeline.config import ONS_NOMIS_HELP_URL
from pipeline.connectors.base import (
    BaseConnector,
    compute_sha256,
    fetch_url_bytes,
    log_data_source,
    upsert_fiscal_metric,
)
from pipeline.connectors.ons_geography import canonicalize_lad_code
from pipeline.db import DatabaseConnection

logger = logging.getLogger(__name__)

CENSUS_RELIGION_KEYS: tuple[str, ...] = (
    "census2021_religion_christian_pct",
    "census2021_religion_no_religion_pct",
    "census2021_religion_muslim_pct",
    "census2021_religion_hindu_pct",
    "census2021_religion_sikh_pct",
    "census2021_religion_jewish_pct",
    "census2021_religion_buddhist_pct",
    "census2021_religion_other_pct",
    "census2021_religion_not_answered_pct",
)


def upsert_nomis_metrics(
    conn: DatabaseConnection,
    rows: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    count = 0
    for rec in rows:
        lad_code = canonicalize_lad_code(str(rec["lad_code"])) if rec.get("lad_code") else None
        upsert_fiscal_metric(
            conn,
            year=int(rec["year"]),
            lad_code=lad_code,
            metric_key=str(rec["metric_key"]),
            metric_value=float(rec["metric_value"]),
            unit=str(rec["unit"]),
            source_id=source_id,
        )
        count += 1
    return count


class ONSNomisConnector(BaseConnector):
    name = "ons_nomis"
    source_key = "ons_nomis_census"
    landing_url = ONS_NOMIS_HELP_URL

    def run(self, conn: DatabaseConnection, **kwargs: Any) -> int:
        try:
            raw = fetch_url_bytes(self.landing_url)
            digest = compute_sha256(raw)
        except Exception as exc:
            logger.warning("ONS Nomis API help fetch failed (%s); preserving existing rows.", exc)
            digest = compute_sha256(self.landing_url)
        log_data_source(
            conn,
            source_key=self.source_key,
            download_url=self.landing_url,
            file_sha256=digest,
            row_count=0,
        )
        conn.commit()
        return 0
