"""Home Office Immigration System Statistics Quarterly connector.

Covers official Home Office tables: Irr_D01 (irregular demographics), Asy_D01
(applications/decisions), Asy_D03 (backlog awaiting decision), Asy_D11 (asylum
support by Local Authority), and Ret_D01 (enforced & voluntary returns).
"""

from __future__ import annotations

import io
import logging
from typing import Any, Iterable

from pipeline.config import IMMIGRATION_STATS_URL
from pipeline.connectors.base import (
    BaseConnector,
    compute_sha256,
    fetch_url_bytes,
    log_data_source,
    scrape_download_links,
)
from pipeline.connectors.ons_geography import canonicalize_lad_code
from pipeline.db import DatabaseConnection

logger = logging.getLogger(__name__)

VALID_ACCOMMODATION_TYPES = frozenset(
    {"contingency_hotel", "dispersed", "initial_accommodation", "subsistence_only"}
)

_ACCOMMODATION_MAP: dict[str, str] = {
    "contingency accommodation - hotel": "contingency_hotel",
    "dispersal accommodation": "dispersed",
    "initial accommodation": "initial_accommodation",
    "subsistence only": "subsistence_only",
}


def upsert_irregular_demographics(
    conn: DatabaseConnection,
    rows: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    count = 0
    for rec in rows:
        conn.execute(
            """
            INSERT INTO irregular_demographics_quarterly (
                year, quarter, nationality, age_bracket, sex, entry_route, count, source_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(year, quarter, nationality, age_bracket, sex, entry_route) DO UPDATE SET
                count = excluded.count,
                source_id = excluded.source_id
            """,
            (
                int(rec["year"]),
                int(rec["quarter"]),
                str(rec["nationality"]),
                str(rec["age_bracket"]),
                str(rec["sex"]),
                str(rec["entry_route"]),
                int(rec["count"]),
                int(source_id),
            ),
        )
        count += 1
    return count


def upsert_asylum_pipeline(
    conn: DatabaseConnection,
    rows: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    count = 0
    for rec in rows:
        conn.execute(
            """
            INSERT INTO asylum_pipeline_quarterly (
                year, quarter, nationality, applications, initial_grants, initial_refusals,
                backlog_awaiting_decision, enforced_returns, voluntary_returns, source_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(year, quarter, nationality) DO UPDATE SET
                applications = excluded.applications,
                initial_grants = excluded.initial_grants,
                initial_refusals = excluded.initial_refusals,
                backlog_awaiting_decision = excluded.backlog_awaiting_decision,
                enforced_returns = excluded.enforced_returns,
                voluntary_returns = excluded.voluntary_returns,
                source_id = excluded.source_id
            """,
            (
                int(rec["year"]),
                int(rec["quarter"]),
                str(rec["nationality"]),
                int(rec.get("applications", 0)),
                int(rec.get("initial_grants", 0)),
                int(rec.get("initial_refusals", 0)),
                int(rec.get("backlog_awaiting_decision", 0)),
                int(rec.get("enforced_returns", 0)),
                int(rec.get("voluntary_returns", 0)),
                int(source_id),
            ),
        )
        count += 1
    return count


def upsert_asylum_support_lad(
    conn: DatabaseConnection,
    rows: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    count = 0
    for rec in rows:
        accom_type = str(rec["accommodation_type"])
        if accom_type not in VALID_ACCOMMODATION_TYPES:
            raise ValueError(f"Invalid accommodation_type: {accom_type!r}")
        lad_code = canonicalize_lad_code(str(rec["lad_code"]))
        conn.execute(
            """
            INSERT INTO asylum_support_lad_quarterly (
                year, quarter, lad_code, accommodation_type, supported_count, source_id
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(year, quarter, lad_code, accommodation_type) DO UPDATE SET
                supported_count = excluded.supported_count,
                source_id = excluded.source_id
            """,
            (
                int(rec["year"]),
                int(rec["quarter"]),
                lad_code,
                accom_type,
                int(rec["supported_count"]),
                int(source_id),
            ),
        )
        count += 1
    return count


class ImmigrationStatsConnector(BaseConnector):
    name = "immigration_stats"
    source_key = "home_office_immigration_stats"
    landing_url = IMMIGRATION_STATS_URL

    def run(self, conn: DatabaseConnection, **kwargs: Any) -> int:
        links = scrape_download_links(self.landing_url, extensions=(".ods", ".xlsx"))
        target_tokens = (
            "support-local-authority",
            "illegal-entry-routes",
            "asylum-claims",
            "returns-datasets",
            "irr-d01",
            "asy-d11",
        )
        matched = [u for u in links if any(tok in u.lower() for tok in target_tokens)]
        supp_url = next((u for u in matched if "support-local-authority" in u.lower()), None)

        if not supp_url:
            digest = compute_sha256("\n".join(sorted(matched or links)) or self.landing_url)
            log_data_source(
                conn,
                source_key=self.source_key,
                download_url=matched[0] if matched else self.landing_url,
                file_sha256=digest,
                row_count=0,
            )
            conn.commit()
            logger.info("Immigration stats matched %d dataset tables (no Asy_D11 XLSX).", len(matched))
            return 0

        raw_bytes = fetch_url_bytes(supp_url)
        digest = compute_sha256(raw_bytes)

        import pandas as pd  # type: ignore[import-not-found]

        known_lads = {
            str(r[0]) for r in conn.fetchall("SELECT lad_code FROM local_authorities")
        }
        xl = pd.ExcelFile(io.BytesIO(raw_bytes))
        sheet_name = next((s for s in xl.sheet_names if "data_asy_d11" in s.lower()), None)
        if not sheet_name:
            logger.warning("Data_Asy_D11 sheet not found in %s", supp_url)
            return 0

        df = pd.read_excel(io.BytesIO(raw_bytes), sheet_name=sheet_name, header=1)
        col_map = {str(c).strip().lower(): c for c in df.columns}
        date_col = next((col_map[k] for k in col_map if "date" in k), None)
        lad_col = next((col_map[k] for k in col_map if "lad code" in k), None)
        acc_col = next((col_map[k] for k in col_map if "accommodation type" in k), None)
        ppl_col = next((col_map[k] for k in col_map if "people" in k), None)

        if not all((date_col, lad_col, acc_col, ppl_col)):
            logger.warning("Unexpected columns in %s: %s", sheet_name, list(df.columns))
            return 0

        agg: dict[tuple[int, int, str, str], int] = {}
        latest_dt: str | None = None

        for _, row in df.iterrows():
            raw_lad = str(row[lad_col]).strip()
            if not raw_lad or raw_lad.lower() in ("nan", "none"):
                continue
            lad_code = canonicalize_lad_code(raw_lad)
            if lad_code not in known_lads:
                continue

            acc_raw = str(row[acc_col]).strip().lower()
            accom_type = _ACCOMMODATION_MAP.get(acc_raw)
            if not accom_type:
                continue

            dt = pd.to_datetime(row[date_col], errors="coerce")
            if pd.isna(dt) or dt.year < 2021:
                continue
            iso_d = dt.strftime("%Y-%m-%d")
            if latest_dt is None or iso_d > latest_dt:
                latest_dt = iso_d

            quarter = (dt.month - 1) // 3 + 1
            val = row[ppl_col]
            people = int(float(val)) if not pd.isna(val) else 0
            key = (int(dt.year), int(quarter), lad_code, accom_type)
            agg[key] = agg.get(key, 0) + people

        records = [
            {
                "year": y,
                "quarter": q,
                "lad_code": lad,
                "accommodation_type": acc,
                "supported_count": cnt,
            }
            for (y, q, lad, acc), cnt in sorted(agg.items())
        ]

        source_id = log_data_source(
            conn,
            source_key=self.source_key,
            download_url=supp_url,
            file_sha256=digest,
            publication_date=latest_dt,
            row_count=len(records),
        )
        inserted = upsert_asylum_support_lad(conn, records, source_id)
        conn.commit()
        logger.info(
            "ImmigrationStatsConnector upserted %d live Asy_D11 rows across %d councils (latest=%s).",
            inserted,
            len({r["lad_code"] for r in records}),
            latest_dt,
        )
        return inserted
