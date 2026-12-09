"""Data sources, methodology, and unpublished metrics transparency endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from app.cache import api_cache
from app.schemas import Citation, DataSourceRecord, SourcesResponse
from app.services.citations import (
    STATISTICAL_CAVEATS,
    UNPUBLISHED_METRICS_CATALOG,
    get_all_source_rows,
)

router = APIRouter(prefix="/api/v1", tags=["Sources & Methodology"])


def _build_sources_response() -> SourcesResponse:
    rows = get_all_source_rows()
    sources = [
        DataSourceRecord(
            id=int(r["id"]),
            source_key=str(r["source_key"]),
            source_title=str(r["source_title"]),
            source_url=str(r["source_url"]),
            download_url=r.get("download_url"),
            file_sha256=r.get("file_sha256"),
            publication_date=r.get("publication_date"),
            ingested_at=str(r["ingested_at"]) if r.get("ingested_at") is not None else None,
            row_count=int(r.get("row_count") or 0),
            methodology_note=str(r.get("methodology_note") or ""),
            update_frequency=r.get("update_frequency"),
        )
        for r in rows
    ]
    citations = [
        Citation(
            source_key=s.source_key,
            source_title=s.source_title,
            source_url=s.source_url,
            publication_date=s.publication_date,
            methodology_note=s.methodology_note,
        )
        for s in sources
    ]
    return SourcesResponse(
        sources=sources,
        unpublished_metrics=UNPUBLISHED_METRICS_CATALOG,
        statistical_caveats=STATISTICAL_CAVEATS,
        citations=citations,
    )


@router.get("/sources", response_model=SourcesResponse)
def get_sources() -> SourcesResponse:
    return api_cache.get_or_compute("sources:v1", _build_sources_response)
