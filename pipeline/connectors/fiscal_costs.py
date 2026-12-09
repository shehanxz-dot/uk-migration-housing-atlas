"""Home Office Annual Report & Accounts and FCDO ODA In-Donor Refugee Costs connector."""

from __future__ import annotations

import json
import logging
from typing import Any, Iterable

from pipeline.config import FCDO_SID_URL, HOME_OFFICE_ANNUAL_REPORTS_URL
from pipeline.connectors.base import (
    BaseConnector,
    compute_sha256,
    fetch_url_bytes,
    log_data_source,
    scrape_download_links,
    upsert_fiscal_metric,
)
from pipeline.db import DatabaseConnection

logger = logging.getLogger(__name__)

GOVUK_HO_SEARCH_FALLBACK = (
    "https://www.gov.uk/api/search.json?q=home+office+annual+report+and+accounts&count=5"
)


def upsert_national_fiscal_metrics(
    conn: DatabaseConnection,
    rows: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    count = 0
    for rec in rows:
        upsert_fiscal_metric(
            conn,
            year=int(rec["year"]),
            lad_code=None,
            metric_key=str(rec["metric_key"]),
            metric_value=float(rec["metric_value"]),
            unit=str(rec["unit"]),
            source_id=source_id,
        )
        count += 1
    return count


class FiscalCostsConnector(BaseConnector):
    name = "fiscal_costs"
    source_key = "home_office_annual_accounts"
    landing_url = HOME_OFFICE_ANNUAL_REPORTS_URL
    fcdo_url = FCDO_SID_URL

    def run(self, conn: DatabaseConnection, **kwargs: Any) -> int:
        # 1. Home Office Annual Report & Accounts (handle 404 on legacy collection slug gracefully)
        ho_download = self.landing_url
        ho_pub_date: str | None = None
        try:
            ho_links = scrape_download_links(self.landing_url, extensions=(".pdf", ".ods", ".xlsx", ".csv"))
            ho_download = ho_links[0] if ho_links else self.landing_url
            ho_digest = compute_sha256("\n".join(sorted(ho_links)) or self.landing_url)
        except Exception as exc:
            logger.warning(
                "Home Office collection URL %s unavailable (%s); querying GOV.UK Search API.",
                self.landing_url,
                exc,
            )
            try:
                search_raw = fetch_url_bytes(GOVUK_HO_SEARCH_FALLBACK)
                ho_digest = compute_sha256(search_raw)
                results = json.loads(search_raw.decode("utf-8")).get("results", [])
                if results:
                    top = results[0]
                    link = str(top.get("link") or "")
                    if link.startswith("/"):
                        ho_download = f"https://www.gov.uk{link}"
                    ts = str(top.get("public_timestamp") or "")
                    if len(ts) >= 10:
                        ho_pub_date = ts[:10]
            except Exception as fallback_exc:
                logger.warning("GOV.UK Search API fallback failed (%s); preserving existing rows.", fallback_exc)
                ho_digest = compute_sha256(self.landing_url)

        log_data_source(
            conn,
            source_key="home_office_annual_accounts",
            download_url=ho_download,
            file_sha256=ho_digest,
            publication_date=ho_pub_date,
            row_count=0,
        )

        # 2. FCDO Statistics on International Development
        fcdo_download = self.fcdo_url
        try:
            fcdo_bytes = fetch_url_bytes(self.fcdo_url)
            fcdo_links = scrape_download_links(
                self.fcdo_url,
                extensions=(".ods", ".xlsx", ".csv"),
                html=fcdo_bytes.decode("utf-8", errors="replace"),
            )
            fcdo_download = fcdo_links[0] if fcdo_links else self.fcdo_url
            fcdo_digest = compute_sha256(fcdo_bytes)
        except Exception as exc:
            logger.warning("FCDO SID page fetch failed (%s); preserving existing rows.", exc)
            fcdo_digest = compute_sha256(self.fcdo_url)

        log_data_source(
            conn,
            source_key="fcdo_international_development",
            download_url=fcdo_download,
            file_sha256=fcdo_digest,
            row_count=0,
        )
        conn.commit()
        return 0
