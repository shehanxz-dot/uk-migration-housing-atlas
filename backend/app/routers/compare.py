"""Side-by-side local authority comparison endpoint (up to 4 councils)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas import CompareCouncilItem, CompareResponse
from app.services.citations import deduplicate_citations, get_citation_for_table, get_citations_by_ids
from app.services.council_service import (
    build_council_baseline,
    get_council_asylum_history,
    get_council_context_metrics,
    get_council_hmo_stats,
    get_council_monthly_crime,
    get_council_row,
    get_latest_12m_crime_rate,
)

router = APIRouter(prefix="/api/v1", tags=["Compare"])


@router.get("/compare", response_model=CompareResponse)
def compare_councils(
    lads: str = Query(..., description="Comma-separated list of up to 4 LAD codes (e.g. E09000007,E08000003)"),
) -> CompareResponse:
    raw_codes = [code.strip().upper() for code in lads.split(",") if code.strip()]
    unique_codes: list[str] = []
    for code in raw_codes:
        if code not in unique_codes:
            unique_codes.append(code)

    if not unique_codes:
        raise HTTPException(status_code=422, detail="At least one LAD code must be provided in 'lads'.")
    if len(unique_codes) > 4:
        raise HTTPException(status_code=422, detail="At most 4 LAD codes may be compared at once.")

    items: list[CompareCouncilItem] = []
    missing_lads: list[str] = []
    all_source_ids: list[int] = []

    for code in unique_codes:
        row = get_council_row(code)
        if not row:
            missing_lads.append(code)
            continue

        canonical_lad = str(row["lad_code"])
        population = int(row["population"] or 0)
        if row.get("source_id") is not None:
            all_source_ids.append(int(row["source_id"]))

        asylum_history, asylum_src_ids = get_council_asylum_history(canonical_lad, population)
        all_source_ids.extend(asylum_src_ids)
        latest_asylum = asylum_history[-1] if asylum_history else None

        hmo_stats, hmo_src_ids = get_council_hmo_stats(canonical_lad, population)
        all_source_ids.extend(hmo_src_ids)

        metrics, metric_src_ids = get_council_context_metrics(canonical_lad)
        all_source_ids.extend(metric_src_ids)
        baseline = build_council_baseline(canonical_lad, str(row["nation"]), metrics, metric_src_ids)

        crime_series, crime_src_ids = get_council_monthly_crime(canonical_lad, population)
        all_source_ids.extend(crime_src_ids)
        latest_crime = get_latest_12m_crime_rate(canonical_lad, population)

        items.append(
            CompareCouncilItem(
                lad_code=canonical_lad,
                lad_name=str(row["lad_name"]),
                region=str(row["region"]),
                nation=str(row["nation"]),
                population=population,
                asylum_support_total=latest_asylum.total if latest_asylum else 0,
                asylum_support_per_1000=latest_asylum.per_1000 if latest_asylum else 0.0,
                contingency_hotel_count=latest_asylum.contingency_hotel if latest_asylum else 0,
                dispersed_count=latest_asylum.dispersed if latest_asylum else 0,
                hmo_count=hmo_stats["licensed_hmo_count"],
                hmo_per_1000=hmo_stats["hmo_per_1000"],
                hmo_bed_capacity=hmo_stats["total_max_occupants"],
                crime_rate_per_1000_latest_12m=latest_crime,
                homelessness_owed_duty_per_1000=(
                    round(metrics["homelessness_owed_duty_per_1000"], 2)
                    if "homelessness_owed_duty_per_1000" in metrics
                    else None
                ),
                imd_decile=baseline.imd_decile,
                imd_score=baseline.imd_score,
                gp_patients_per_fte_doctor=baseline.gp_patients_per_fte_doctor,
                asylum_trajectory=asylum_history,
                crime_trajectory=crime_series,
            )
        )

    citations = deduplicate_citations(get_citations_by_ids(all_source_ids))
    if not citations:
        citations = [get_citation_for_table("local_authorities", ("ons_geography",))]

    return CompareResponse(
        councils=items,
        missing_lads=missing_lads,
        citations=citations,
    )
