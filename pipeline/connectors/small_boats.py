"""Home Office Small Boat Crossings daily connector."""

from __future__ import annotations

import io
import logging
from typing import Any, Iterable

from pipeline.config import SMALL_BOATS_URL
from pipeline.connectors.base import (
    BaseConnector,
    compute_sha256,
    fetch_url_bytes,
    log_data_source,
    scrape_download_links,
)
from pipeline.db import DatabaseConnection

logger = logging.getLogger(__name__)


def _safe_int(value: Any) -> int:
    if value is None:
        return 0
    s = str(value).strip().replace(",", "")
    if not s or s in ("-", "..", "nan", "NaN", "None", "N/A"):
        return 0
    try:
        return int(float(s))
    except ValueError:
        return 0


def upsert_small_boat_daily(
    conn: DatabaseConnection,
    rows: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    """Idempotently upsert daily small boat arrival and prevented-crossing records."""
    count = 0
    for rec in rows:
        conn.execute(
            """
            INSERT INTO small_boat_daily (
                date, daily_arrivals, daily_boats, prevented_crossings, source_id
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(date) DO UPDATE SET
                daily_arrivals = excluded.daily_arrivals,
                daily_boats = excluded.daily_boats,
                prevented_crossings = excluded.prevented_crossings,
                source_id = excluded.source_id
            """,
            (
                str(rec["date"]),
                int(rec.get("daily_arrivals", 0)),
                int(rec.get("daily_boats", 0)),
                int(rec.get("prevented_crossings", 0)),
                int(source_id),
            ),
        )
        count += 1
    return count


def _find_header_and_parse(raw_bytes: bytes, engine: str | None, sheet_name: str) -> Any:
    import pandas as pd  # type: ignore[import-not-found]

    preview = pd.read_excel(io.BytesIO(raw_bytes), sheet_name=sheet_name, engine=engine, header=None, nrows=15)
    header_row = 0
    for idx, row in preview.iterrows():
        cells = [str(v).strip().lower() for v in row.tolist() if not pd.isna(v)]
        if any("date" in c or "week ending" in c for c in cells) and any(
            "migrant" in c or "arrival" in c for c in cells
        ):
            header_row = int(idx)
            break
    return pd.read_excel(io.BytesIO(raw_bytes), sheet_name=sheet_name, engine=engine, header=header_row)


class SmallBoatsConnector(BaseConnector):
    name = "small_boats"
    source_key = "home_office_small_boats"
    landing_url = SMALL_BOATS_URL

    def run(self, conn: DatabaseConnection, **kwargs: Any) -> int:
        links = scrape_download_links(self.landing_url, extensions=(".ods", ".xlsx", ".csv"))
        if not links:
            logger.warning("No downloadable links found at %s", self.landing_url)
            return 0

        download_url = links[0]
        raw_bytes = fetch_url_bytes(download_url)
        digest = compute_sha256(raw_bytes)

        import pandas as pd  # type: ignore[import-not-found]

        prevented_by_date: dict[str, int] = {}
        if download_url.lower().endswith(".csv"):
            df = pd.read_csv(io.BytesIO(raw_bytes))
        else:
            engine = "odf" if download_url.lower().endswith(".ods") else None
            xl = pd.ExcelFile(io.BytesIO(raw_bytes), engine=engine)
            daily_sheet = next(
                (s for s in xl.sheet_names if s.lower() == "sb_01" or "daily" in s.lower()),
                xl.sheet_names[-1],
            )
            df = _find_header_and_parse(raw_bytes, engine, daily_sheet)

            # Optional official weekly prevented crossings on SB_02 (mapped to exact week-ending date)
            weekly_sheet = next((s for s in xl.sheet_names if s.lower() == "sb_02"), None)
            if weekly_sheet:
                wdf = _find_header_and_parse(raw_bytes, engine, weekly_sheet)
                wmap = {str(c).strip().lower(): c for c in wdf.columns}
                w_date_col = next((wmap[k] for k in wmap if "week" in k or "date" in k), None)
                w_prev_col = next((wmap[k] for k in wmap if "migrants prevented" in k or "prevented" in k), None)
                if w_date_col and w_prev_col:
                    for _, wrow in wdf.iterrows():
                        dt = pd.to_datetime(wrow[w_date_col], errors="coerce")
                        if pd.isna(dt):
                            continue
                        prevented_by_date[dt.strftime("%Y-%m-%d")] = _safe_int(wrow[w_prev_col])

        col_map = {str(c).strip().lower(): c for c in df.columns}
        date_col = next((col_map[k] for k in col_map if "date" in k), None)
        arr_col = next((col_map[k] for k in col_map if "migrant" in k or "arrival" in k), None)
        boat_col = next((col_map[k] for k in col_map if k.startswith("boats") or k == "boats arrived"), None)

        records: list[dict[str, Any]] = []
        if date_col and arr_col:
            for _, row in df.iterrows():
                raw_date = row[date_col]
                if pd.isna(raw_date):
                    continue
                iso_date = pd.to_datetime(raw_date, errors="coerce")
                if pd.isna(iso_date):
                    continue
                date_str = iso_date.strftime("%Y-%m-%d")
                records.append(
                    {
                        "date": date_str,
                        "daily_arrivals": _safe_int(row[arr_col]),
                        "daily_boats": _safe_int(row[boat_col]) if boat_col else 0,
                        "prevented_crossings": prevented_by_date.get(date_str, 0),
                    }
                )

        latest_date = max((r["date"] for r in records), default=None)
        source_id = log_data_source(
            conn,
            source_key=self.source_key,
            download_url=download_url,
            file_sha256=digest,
            publication_date=latest_date,
            row_count=len(records),
        )
        inserted = upsert_small_boat_daily(conn, records, source_id)
        conn.commit()
        logger.info("SmallBoatsConnector upserted %d live daily rows (latest=%s).", inserted, latest_date)
        return inserted
