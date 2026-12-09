"""Shared ETL connector utilities: link scraping, SHA-256 hashing, reconciliation, provenance logging."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urljoin

from pipeline.config import HTTP_TIMEOUT_SECONDS, HTTP_USER_AGENT, OFFICIAL_SOURCES
from pipeline.db import DatabaseConnection

logger = logging.getLogger(__name__)


class _HrefParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            for key, value in attrs:
                if key.lower() == "href" and value:
                    self.hrefs.append(value)


def fetch_url_bytes(url: str, client: Any = None, timeout: float = HTTP_TIMEOUT_SECONDS) -> bytes:
    """Download raw bytes from an official URL using httpx."""
    import httpx  # type: ignore[import-not-found]

    headers = {"User-Agent": HTTP_USER_AGENT}
    if client is not None:
        resp = client.get(url, headers=headers, timeout=timeout, follow_redirects=True)
        resp.raise_for_status()
        return bytes(resp.content)

    with httpx.Client(headers=headers, timeout=timeout, follow_redirects=True) as http:
        resp = http.get(url)
        resp.raise_for_status()
        return bytes(resp.content)


def scrape_download_links(
    landing_url: str,
    extensions: tuple[str, ...] = (".ods", ".xlsx", ".xls", ".csv", ".zip", ".geojson", ".json"),
    html: str | None = None,
    client: Any = None,
) -> list[str]:
    """Scrape absolute file download URLs matching `extensions` from a GOV.UK / ONS landing page."""
    if html is None:
        html = fetch_url_bytes(landing_url, client=client).decode("utf-8", errors="replace")

    raw_hrefs: list[str] = []
    try:
        from bs4 import BeautifulSoup  # type: ignore[import-not-found]

        soup = BeautifulSoup(html, "html.parser")
        for anchor in soup.find_all("a", href=True):
            href = anchor.get("href")
            if isinstance(href, str):
                raw_hrefs.append(href)
    except ImportError:
        parser = _HrefParser()
        parser.feed(html)
        raw_hrefs = parser.hrefs

    lower_exts = tuple(ext.lower() for ext in extensions)
    seen: set[str] = set()
    matches: list[str] = []
    for href in raw_hrefs:
        abs_url = urljoin(landing_url, href.strip())
        path_only = abs_url.split("?", 1)[0].split("#", 1)[0].lower()
        if any(path_only.endswith(ext) for ext in lower_exts):
            if abs_url not in seen:
                seen.add(abs_url)
                matches.append(abs_url)
    return matches


def compute_sha256(payload: bytes | str | Path) -> str:
    """Compute a lowercase 64-character SHA-256 hex digest for bytes, a file path, or UTF-8 text."""
    digest = hashlib.sha256()
    if isinstance(payload, Path):
        with payload.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                digest.update(chunk)
    elif isinstance(payload, bytes):
        digest.update(payload)
    elif isinstance(payload, str):
        digest.update(payload.encode("utf-8"))
    else:
        raise TypeError(f"Unsupported payload type for SHA-256: {type(payload)!r}")
    return digest.hexdigest()


def reconcile_spreadsheet_totals(
    df: Any,
    value_col: str,
    expected_total: int | float,
) -> float:
    """Verify that the sum of `value_col` matches `expected_total` with zero tolerance.

    Supports pandas DataFrame, polars DataFrame, or an iterable of row dicts.
    Raises ValueError on any >0 discrepancy between computed sum and expected_total.
    """
    actual_total: float
    if isinstance(df, Iterable) and not hasattr(df, "columns"):
        actual_total = float(sum(float(row[value_col]) for row in df))
    else:
        col = df[value_col]
        if hasattr(col, "sum"):
            val = col.sum()
            actual_total = float(val) if val is not None else 0.0
        else:
            actual_total = float(sum(col))

    expected_f = float(expected_total)
    discrepancy = abs(actual_total - expected_f)
    if discrepancy > 1e-9:
        raise ValueError(
            f"Spreadsheet reconciliation failed for column '{value_col}': "
            f"computed sum={actual_total} != expected_total={expected_f} "
            f"(discrepancy={discrepancy})"
        )
    return actual_total


def log_data_source(
    conn: DatabaseConnection,
    *,
    source_key: str,
    source_title: str | None = None,
    source_url: str | None = None,
    download_url: str | None = None,
    file_sha256: str,
    publication_date: str | None = None,
    row_count: int = 0,
    methodology_note: str | None = None,
    update_frequency: str | None = None,
) -> int:
    """Idempotently upsert a data provenance record in `data_sources` and return its id."""
    if len(file_sha256) != 64:
        raise ValueError(f"file_sha256 must be a 64-character hex digest, got length {len(file_sha256)}")

    default_def = OFFICIAL_SOURCES.get(source_key)
    title = source_title or (default_def.source_title if default_def else source_key)
    url = source_url or (default_def.source_url if default_def else "")
    note = methodology_note if methodology_note is not None else (
        default_def.methodology_note if default_def else None
    )
    freq = update_frequency if update_frequency is not None else (
        default_def.update_frequency if default_def else None
    )
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn.execute(
        """
        INSERT INTO data_sources (
            source_key, source_title, source_url, download_url, file_sha256,
            publication_date, ingested_at, row_count, methodology_note, update_frequency
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source_key) DO UPDATE SET
            source_title = excluded.source_title,
            source_url = excluded.source_url,
            download_url = COALESCE(excluded.download_url, data_sources.download_url),
            file_sha256 = excluded.file_sha256,
            publication_date = COALESCE(excluded.publication_date, data_sources.publication_date),
            ingested_at = excluded.ingested_at,
            row_count = CASE
                WHEN excluded.row_count > 0 THEN excluded.row_count
                ELSE data_sources.row_count
            END,
            methodology_note = COALESCE(excluded.methodology_note, data_sources.methodology_note),
            update_frequency = COALESCE(excluded.update_frequency, data_sources.update_frequency)
        """,
        (
            source_key,
            title,
            url,
            download_url,
            file_sha256,
            publication_date,
            now_iso,
            int(row_count),
            note,
            freq,
        ),
    )
    row = conn.fetchone("SELECT id FROM data_sources WHERE source_key = ?", (source_key,))
    if row is None:
        raise RuntimeError(f"Failed to retrieve data_sources.id for {source_key}")
    return int(row[0])


def upsert_fiscal_metric(
    conn: DatabaseConnection,
    *,
    year: int,
    lad_code: str | None,
    metric_key: str,
    metric_value: float,
    unit: str,
    source_id: int,
) -> None:
    """Idempotently upsert a row into `fiscal_and_context_metrics` across PG and SQLite."""
    conn.execute(
        """
        INSERT INTO fiscal_and_context_metrics (year, lad_code, metric_key, metric_value, unit, source_id)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (year, COALESCE(lad_code, '__NATIONAL__'), metric_key) DO UPDATE SET
            metric_value = excluded.metric_value,
            unit = excluded.unit,
            source_id = excluded.source_id
        """,
        (int(year), lad_code, metric_key, float(metric_value), unit, int(source_id)),
    )


class BaseConnector:
    """Base interface for all UK official data connectors."""

    name: str = "base"
    source_key: str = ""
    landing_url: str = ""

    def run(self, conn: DatabaseConnection, **kwargs: Any) -> int:
        raise NotImplementedError
