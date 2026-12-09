"""Health check endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from app.db import fetch_one, get_database_mode
from app.schemas import HealthResponse

router = APIRouter(prefix="/api/v1", tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    mode = get_database_mode()
    councils_row = fetch_one("SELECT COUNT(*) AS cnt FROM local_authorities") or {"cnt": 0}
    sources_row = fetch_one("SELECT COUNT(*) AS cnt FROM data_sources") or {"cnt": 0}
    return HealthResponse(
        status="ok",
        database_mode=mode,
        councils_loaded=int(councils_row["cnt"] or 0),
        sources_loaded=int(sources_row["cnt"] or 0),
    )
