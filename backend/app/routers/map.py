"""Compact GeoJSON choropleth endpoint for all UK Local Authority Districts."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.cache import api_cache
from app.schemas import ChoroplethFeature, ChoroplethFeatureProperties, ChoroplethResponse
from app.services.council_service import build_map_summary

router = APIRouter(prefix="/api/v1/map", tags=["Map"])

METRIC_ALIASES: dict[str, tuple[str, str]] = {
    "asylum_per_1000": ("asylum_per_1000", "asylum_support_per_1000"),
    "asylum_support_per_1000": ("asylum_per_1000", "asylum_support_per_1000"),
    "hmo_per_1000": ("hmo_per_1000", "hmo_per_1000"),
    "crime_per_1000": ("crime_per_1000", "crime_rate_per_1000_latest_12m"),
    "crime_rate_per_1000_latest_12m": ("crime_per_1000", "crime_rate_per_1000_latest_12m"),
}


def _build_choropleth(canonical_metric: str, attr_name: str) -> ChoroplethResponse:
    items, citations = api_cache.get_or_compute(
        "map_summary_with_geojson:v1",
        lambda: build_map_summary(include_geojson=True),
    )

    features: list[ChoroplethFeature] = []
    values: list[float] = []

    for item in items:
        raw_val = getattr(item, attr_name)
        val = float(raw_val) if raw_val is not None else None
        if val is not None:
            values.append(val)

        features.append(
            ChoroplethFeature(
                type="Feature",
                geometry=item.boundary_geojson,
                properties=ChoroplethFeatureProperties(
                    lad_code=item.lad_code,
                    lad_name=item.lad_name,
                    region=item.region,
                    nation=item.nation,
                    population=item.population,
                    centroid_lat=item.centroid_lat,
                    centroid_lon=item.centroid_lon,
                    value=val,
                    asylum_support_total=item.asylum_support_total,
                    asylum_support_per_1000=item.asylum_support_per_1000,
                    contingency_hotel_count=item.contingency_hotel_count,
                    dispersed_count=item.dispersed_count,
                    hmo_count=item.hmo_count,
                    hmo_per_1000=item.hmo_per_1000,
                    crime_rate_per_1000_latest_12m=item.crime_rate_per_1000_latest_12m,
                ),
            )
        )

    min_val = min(values) if values else 0.0
    max_val = max(values) if values else 0.0

    return ChoroplethResponse(
        type="FeatureCollection",
        metric=canonical_metric,
        total_councils=len(features),
        min_value=round(min_val, 4),
        max_value=round(max_val, 4),
        features=features,
        citations=citations,
    )


@router.get("/choropleth", response_model=ChoroplethResponse)
def get_map_choropleth(
    metric: str = Query(
        default="asylum_per_1000",
        description="Metric to visualize: asylum_per_1000, hmo_per_1000, or crime_per_1000",
    ),
) -> ChoroplethResponse:
    key = metric.strip().lower()
    resolved = METRIC_ALIASES.get(key)
    if not resolved:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Invalid metric '{metric}'. Supported metrics: "
                "asylum_per_1000, hmo_per_1000, crime_per_1000."
            ),
        )
    canonical_metric, attr_name = resolved
    return api_cache.get_or_compute(
        f"map:choropleth:{canonical_metric}:v1",
        lambda: _build_choropleth(canonical_metric, attr_name),
    )
