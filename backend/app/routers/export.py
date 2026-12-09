"""CSV and JSON dataset export endpoints with embedded citation metadata."""

from __future__ import annotations

import csv
import io
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse

from app.db import fetch_all
from app.schemas import ExportJsonResponse
from app.services.citations import deduplicate_citations, get_citation_for_table, get_citations_by_ids

router = APIRouter(prefix="/api/v1/export", tags=["Export"])

DATASET_SPECS: dict[str, dict[str, Any]] = {
    "small_boats": {
        "table": "small_boat_daily",
        "columns": ["date", "daily_arrivals", "daily_boats", "prevented_crossings"],
        "order_by": "date ASC",
        "hints": ("small_boat",),
    },
    "irregular_demographics": {
        "table": "irregular_demographics_quarterly",
        "columns": ["year", "quarter", "nationality", "age_bracket", "sex", "entry_route", "count"],
        "order_by": "year ASC, quarter ASC, id ASC",
        "hints": ("immigration",),
    },
    "asylum_pipeline": {
        "table": "asylum_pipeline_quarterly",
        "columns": [
            "year",
            "quarter",
            "nationality",
            "applications",
            "initial_grants",
            "initial_refusals",
            "backlog_awaiting_decision",
            "enforced_returns",
            "voluntary_returns",
        ],
        "order_by": "year ASC, quarter ASC, id ASC",
        "hints": ("immigration",),
    },
    "asylum_support": {
        "table": "asylum_support_lad_quarterly",
        "columns": ["year", "quarter", "lad_code", "accommodation_type", "supported_count"],
        "order_by": "year ASC, quarter ASC, lad_code ASC",
        "hints": ("immigration",),
    },
    "hmo_registers": {
        "table": "hmo_registers",
        # Strict UK GDPR column whitelist — zero PII
        "columns": [
            "lad_code",
            "postcode",
            "licence_reference",
            "max_occupants",
            "max_households",
            "bedrooms",
            "issue_date",
            "expiry_date",
        ],
        "order_by": "lad_code ASC, licence_reference ASC",
        "hints": ("hmo",),
    },
    "local_crime": {
        "table": "local_crime_monthly",
        "columns": ["year_month", "lad_code", "crime_category", "incident_count", "rate_per_1000"],
        "order_by": "year_month ASC, lad_code ASC, crime_category ASC",
        "hints": ("police", "crime"),
    },
    "fiscal_and_context": {
        "table": "fiscal_and_context_metrics",
        "columns": ["year", "lad_code", "metric_key", "metric_value", "unit"],
        "order_by": "year ASC, metric_key ASC",
        "hints": ("home_office", "fiscal"),
    },
    "local_authorities": {
        "table": "local_authorities",
        "columns": [
            "lad_code",
            "lad_name",
            "region",
            "nation",
            "centroid_lat",
            "centroid_lon",
            "population_year",
            "population",
        ],
        "order_by": "lad_name ASC",
        "hints": ("ons_geography", "geography"),
    },
}


def _sanitize_header_value(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.replace("\r", " ").replace("\n", " ").split())


@router.get("/{dataset}")
def export_dataset(
    dataset: str,
    format: Literal["csv", "json"] = Query(default="csv", description="Export format: csv or json"),
    lad_code: str | None = Query(default=None, description="Optional LAD code filter for council-level datasets"),
):
    spec = DATASET_SPECS.get(dataset)
    if not spec:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown dataset '{dataset}'. Available datasets: {', '.join(sorted(DATASET_SPECS))}",
        )

    columns: list[str] = spec["columns"]
    table: str = spec["table"]
    order_by: str = spec["order_by"]

    select_cols = ", ".join([*columns, "source_id"])
    params: list[Any] = []
    where_clause = ""
    if lad_code and "lad_code" in columns:
        where_clause = " WHERE UPPER(lad_code) = UPPER(?)"
        params.append(lad_code.strip())

    raw_rows = fetch_all(
        f"SELECT {select_cols} FROM {table}{where_clause} ORDER BY {order_by}",
        params,
    )

    source_ids = [int(r["source_id"]) for r in raw_rows if r.get("source_id") is not None]
    citations = deduplicate_citations(get_citations_by_ids(source_ids))
    if not citations:
        citations = [get_citation_for_table(table, spec["hints"])]

    clean_rows = [{col: r.get(col) for col in columns} for r in raw_rows]
    primary = citations[0]

    response_headers = {
        "X-Source-Title": _sanitize_header_value(primary.source_title),
        "X-Source-Url": _sanitize_header_value(primary.source_url),
        "X-Publication-Date": _sanitize_header_value(primary.publication_date),
    }

    if format == "json":
        payload = ExportJsonResponse(
            dataset=dataset,
            citations=citations,
            row_count=len(clean_rows),
            data=clean_rows,
        )
        return JSONResponse(content=payload.model_dump(), headers=response_headers)

    buf = io.StringIO()
    for c in citations:
        buf.write(f"# source_title: {_sanitize_header_value(c.source_title)}\n")
        buf.write(f"# source_url: {_sanitize_header_value(c.source_url)}\n")
        buf.write(f"# publication_date: {_sanitize_header_value(c.publication_date)}\n")
        buf.write(f"# methodology_note: {_sanitize_header_value(c.methodology_note)}\n")

    writer = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for row in clean_rows:
        writer.writerow(row)

    response_headers["Content-Disposition"] = f'attachment; filename="{dataset}.csv"'
    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers=response_headers,
    )
