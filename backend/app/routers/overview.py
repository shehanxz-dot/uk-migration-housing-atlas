"""National overview KPIs and UK choropleth map summary endpoint."""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter

from app.cache import api_cache
from app.db import fetch_all
from app.schemas import (
    AsylumPipelineOverview,
    AsylumPipelineQuarterPoint,
    DemographicsOverview,
    FiscalAnnualPoint,
    FiscalOverview,
    LabelCountItem,
    OverviewResponse,
    SmallBoatDailyPoint,
    SmallBoatsOverview,
)
from app.services.citations import (
    UNPUBLISHED_HOTEL_CONTRACT_INVOICES,
    UNPUBLISHED_RELIGION_SMALL_BOATS,
    deduplicate_citations,
    get_citation_for_table,
    get_citations_by_ids,
)
from app.services.council_service import get_cached_council_summary_index

router = APIRouter(prefix="/api/v1", tags=["Overview"])


def _to_label_counts(counts: dict[str, int], limit: int | None = None) -> list[LabelCountItem]:
    total = sum(counts.values()) or 1
    ordered = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    if limit is not None:
        ordered = ordered[:limit]
    return [
        LabelCountItem(
            label=label,
            count=count,
            share_pct=round((count / total) * 100.0, 2),
        )
        for label, count in ordered
    ]


def _build_small_boats() -> SmallBoatsOverview:
    rows = fetch_all(
        """
        SELECT date, daily_arrivals, daily_boats, prevented_crossings, source_id
        FROM small_boat_daily
        ORDER BY date ASC
        """
    )
    series = [
        SmallBoatDailyPoint(
            date=str(r["date"]),
            daily_arrivals=int(r["daily_arrivals"] or 0),
            daily_boats=int(r["daily_boats"] or 0),
            prevented_crossings=int(r["prevented_crossings"] or 0),
        )
        for r in rows
    ]
    latest_date = series[-1].date if series else None
    latest_year_prefix = latest_date[:4] if latest_date else ""
    ytd_arrivals = sum(p.daily_arrivals for p in series if p.date.startswith(latest_year_prefix))
    ytd_boats = sum(p.daily_boats for p in series if p.date.startswith(latest_year_prefix))
    cumulative_arrivals = sum(p.daily_arrivals for p in series)
    citation = get_citation_for_table("small_boat_daily", ("small_boat",))
    return SmallBoatsOverview(
        ytd_arrivals=ytd_arrivals,
        ytd_boats=ytd_boats,
        cumulative_arrivals=cumulative_arrivals,
        latest_date=latest_date,
        daily_series=series,
        citation=citation,
    )


def _build_demographics() -> DemographicsOverview:
    rows = fetch_all(
        """
        SELECT nationality, age_bracket, sex, entry_route, count, source_id
        FROM irregular_demographics_quarterly
        """
    )
    nat_counts: dict[str, int] = defaultdict(int)
    age_counts: dict[str, int] = defaultdict(int)
    sex_counts: dict[str, int] = defaultdict(int)
    route_counts: dict[str, int] = defaultdict(int)

    for r in rows:
        cnt = int(r["count"] or 0)
        if r.get("nationality"):
            nat_counts[str(r["nationality"])] += cnt
        if r.get("age_bracket"):
            age_counts[str(r["age_bracket"])] += cnt
        if r.get("sex"):
            sex_counts[str(r["sex"])] += cnt
        if r.get("entry_route"):
            route_counts[str(r["entry_route"])] += cnt

    citation = get_citation_for_table("irregular_demographics_quarterly", ("immigration",))
    return DemographicsOverview(
        top_nationalities=_to_label_counts(nat_counts, limit=10),
        age_brackets=_to_label_counts(age_counts),
        sex_breakdown=_to_label_counts(sex_counts),
        entry_routes=_to_label_counts(route_counts),
        unpublished_fields=[UNPUBLISHED_RELIGION_SMALL_BOATS],
        citation=citation,
    )


def _build_asylum_pipeline() -> AsylumPipelineOverview:
    rows = fetch_all(
        """
        SELECT year, quarter,
               SUM(applications) AS applications,
               SUM(initial_grants) AS initial_grants,
               SUM(initial_refusals) AS initial_refusals,
               SUM(backlog_awaiting_decision) AS backlog_awaiting_decision,
               SUM(enforced_returns) AS enforced_returns,
               SUM(voluntary_returns) AS voluntary_returns
        FROM asylum_pipeline_quarterly
        GROUP BY year, quarter
        ORDER BY year ASC, quarter ASC
        """
    )
    series = [
        AsylumPipelineQuarterPoint(
            quarter=f"{int(r['year'])}-Q{int(r['quarter'])}",
            year=int(r["year"]),
            quarter_num=int(r["quarter"]),
            applications=int(r["applications"] or 0),
            initial_grants=int(r["initial_grants"] or 0),
            initial_refusals=int(r["initial_refusals"] or 0),
            backlog_awaiting_decision=int(r["backlog_awaiting_decision"] or 0),
            enforced_returns=int(r["enforced_returns"] or 0),
            voluntary_returns=int(r["voluntary_returns"] or 0),
        )
        for r in rows
    ]
    latest = series[-1] if series else None
    latest_year = latest.year if latest else None
    ytd_rows = [p for p in series if p.year == latest_year] if latest_year is not None else []
    citation = get_citation_for_table("asylum_pipeline_quarterly", ("immigration",))
    return AsylumPipelineOverview(
        latest_quarter=latest.quarter if latest else None,
        total_backlog=latest.backlog_awaiting_decision if latest else 0,
        ytd_applications=sum(p.applications for p in ytd_rows),
        ytd_grants=sum(p.initial_grants for p in ytd_rows),
        ytd_refusals=sum(p.initial_refusals for p in ytd_rows),
        ytd_enforced_returns=sum(p.enforced_returns for p in ytd_rows),
        ytd_voluntary_returns=sum(p.voluntary_returns for p in ytd_rows),
        quarterly_series=series,
        citation=citation,
    )


def _build_fiscal() -> FiscalOverview:
    rows = fetch_all(
        """
        SELECT year, metric_key, metric_value, source_id
        FROM fiscal_and_context_metrics
        WHERE lad_code IS NULL
        ORDER BY year ASC
        """
    )
    by_year: dict[int, dict[str, float]] = defaultdict(dict)
    source_ids: list[int] = []
    for r in rows:
        yr = int(r["year"])
        if r["metric_value"] is not None:
            by_year[yr][str(r["metric_key"])] = float(r["metric_value"])
        if r.get("source_id") is not None:
            source_ids.append(int(r["source_id"]))

    annual_series = [
        FiscalAnnualPoint(
            year=yr,
            home_office_asylum_spend_gbp_m=vals.get("home_office_asylum_spend_gbp_m"),
            fcdo_oda_in_donor_refugee_gbp_m=vals.get("fcdo_oda_in_donor_refugee_gbp_m"),
            net_migration_total=vals.get("net_migration_total"),
            total_uk_population=vals.get("total_uk_population"),
        )
        for yr, vals in sorted(by_year.items())
    ]

    latest_year = annual_series[-1].year if annual_series else None

    def _latest_non_null(attr: str) -> float | None:
        for point in reversed(annual_series):
            val = getattr(point, attr)
            if val is not None:
                return val
        return None

    citations = deduplicate_citations(get_citations_by_ids(source_ids))
    if not citations:
        citations = [get_citation_for_table("fiscal_and_context_metrics", ("home_office", "fiscal"))]

    return FiscalOverview(
        latest_year=latest_year,
        home_office_asylum_spend_gbp_m=_latest_non_null("home_office_asylum_spend_gbp_m"),
        fcdo_oda_in_donor_refugee_gbp_m=_latest_non_null("fcdo_oda_in_donor_refugee_gbp_m"),
        net_migration_total=_latest_non_null("net_migration_total"),
        annual_series=annual_series,
        unpublished_fields=[UNPUBLISHED_HOTEL_CONTRACT_INVOICES],
        citations=citations,
    )


def _build_overview_response() -> OverviewResponse:
    small_boats = _build_small_boats()
    demographics = _build_demographics()
    asylum_pipeline = _build_asylum_pipeline()
    fiscal = _build_fiscal()
    map_summary, map_citations = get_cached_council_summary_index()

    all_citations = deduplicate_citations(
        [
            small_boats.citation,
            demographics.citation,
            asylum_pipeline.citation,
            *fiscal.citations,
            *map_citations,
        ]
    )
    return OverviewResponse(
        small_boats=small_boats,
        demographics=demographics,
        asylum_pipeline=asylum_pipeline,
        fiscal=fiscal,
        map_summary=map_summary,
        citations=all_citations,
    )


@router.get("/overview", response_model=OverviewResponse)
def get_overview() -> OverviewResponse:
    return api_cache.get_or_compute("overview:v1", _build_overview_response)
