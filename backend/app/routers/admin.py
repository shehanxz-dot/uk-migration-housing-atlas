"""Administrative endpoints for cache management."""

from __future__ import annotations

import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Header, HTTPException

from app.cache import api_cache
from app.config import get_settings
from app.schemas import CacheClearResponse

router = APIRouter(prefix="/api/v1/admin", tags=["Admin"])


@router.post("/cache/clear", response_model=CacheClearResponse)
def clear_cache(
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> CacheClearResponse:
    expected_token = get_settings().admin_token
    if expected_token:
        if not x_admin_token or not hmac.compare_digest(x_admin_token, expected_token):
            raise HTTPException(status_code=401, detail="Invalid or missing X-Admin-Token header.")

    api_cache.clear()
    return CacheClearResponse(
        status="cleared",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
