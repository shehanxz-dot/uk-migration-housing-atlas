"""MHCLG English Indices of Deprivation (IMD) connector.

Strictly England-only: Scottish (S), Welsh (W), and Northern Ireland (N) councils
are NEVER populated with English IMD scores or deciles.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable

from pipeline.config import ENGLISH_IMD_URL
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


def upsert_english_imd_metrics(
    conn: DatabaseConnection,
    rows: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    """Upsert English IMD metrics, strictly skipping non-England LAD codes."""
    count = 0
    for rec in rows:
        lad_code = canonicalize_lad_code(str(rec["lad_code"]))
        if not lad_code.startswith("E"):
            logger.debug("Skipping non-England LAD %s for English IMD.", lad_code)
            continue
        year = int(rec.get("year", 2019))
        if rec.get("imd_score") is not None:
            upsert_fiscal_metric(
                conn,
                year=year,
                lad_code=lad_code,
                metric_key="imd_score",
                metric_value=float(rec["imd_score"]),
                unit="index_score",
                source_id=source_id,
            )
            count += 1
        if rec.get("imd_decile") is not None:
            upsert_fiscal_metric(
                conn,
                year=year,
                lad_code=lad_code,
                metric_key="imd_decile",
                metric_value=float(rec["imd_decile"]),
                unit="decile_1_most_deprived",
                source_id=source_id,
            )
            count += 1
    return count


class IMDDeprivationConnector(BaseConnector):
    name = "imd_deprivation"
    source_key = "mhclg_english_imd"
    landing_url = ENGLISH_IMD_URL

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
            logger.warning("English IMD page fetch failed (%s); preserving existing rows.", exc)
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
