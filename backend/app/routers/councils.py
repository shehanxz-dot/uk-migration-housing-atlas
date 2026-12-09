"""Council search, dossier, and synchronized before/after crime analysis endpoints."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Literal

import httpx
from fastapi import APIRouter, HTTPException, Query

from app.config import get_settings
from app.db import fetch_all
from app.schemas import (
    BeforeAfterAsylumContext,
    BeforeAfterCategoryRow,
    BeforeAfterMonthlyPoint,
    BeforeAfterResponse,
    BeforeAfterWindowStats,
    CouncilAsylumSupport,
    CouncilCrimeSummary,
    CouncilDossierResponse,
    CouncilHousingHmo,
    CouncilIdentity,
    CouncilSearchItem,
    CouncilSearchResponse,
    CouncilsPageResponse,
    SampleHmoLicence,
)
from app.services.analytics import (
    build_before_after_months,
    extract_outcode,
    looks_like_uk_outcode,
    looks_like_uk_postcode,
    normalize_postcode,
    parse_anchor_quarter,
    parse_geojson,
    pct_change,
    per_1000,
)
from app.services.citations import (
    BEFORE_AFTER_STATISTICAL_CAVEAT,
    GDPR_HMO_NOTICE,
    deduplicate_citations,
    get_citation_for_table,
    get_citations_by_ids,
)
from app.services.council_service import (
    build_council_baseline,
    get_cached_council_summary_index,
    get_council_asylum_history,
    get_council_context_metrics,
    get_council_hmo_stats,
    get_council_row,
    get_latest_12m_crime_rate,
    get_national_latest_12m_crime_rate,
)

router = APIRouter(prefix="/api/v1/councils", tags=["Councils"])

VALID_SORT_FIELDS = {
    "lad_name",
    "lad_code",
    "region",
    "nation",
    "population",
    "asylum_support_total",
    "asylum_support_per_1000",
    "contingency_hotel_count",
    "dispersed_count",
    "hmo_count",
    "hmo_per_1000",
    "hmo_bed_capacity",
    "crime_rate_per_1000_latest_12m",
}


def _row_to_search_item(row: dict[str, Any], matched_postcode: str | None = None) -> CouncilSearchItem:
    return CouncilSearchItem(
        lad_code=str(row["lad_code"]),
        lad_name=str(row["lad_name"]),
        region=str(row["region"]),
        nation=str(row["nation"]),
        population=int(row["population"] or 0),
        centroid_lat=float(row["centroid_lat"]) if row.get("centroid_lat") is not None else None,
        centroid_lon=float(row["centroid_lon"]) if row.get("centroid_lon") is not None else None,
        matched_postcode=matched_postcode,
    )


def _lookup_postcodes_io(postcode_norm: str) -> str | None:
    """Optional external fallback to api.postcodes.io for full postcodes (swallows network errors)."""
    timeout = get_settings().postcodes_io_timeout
    try:
        resp = httpx.get(
            f"https://api.postcodes.io/postcodes/{postcode_norm}",
            timeout=timeout,
            follow_redirects=True,
        )
        if resp.status_code != 200:
            return None
        payload = resp.json()
        result = payload.get("result") or {}
        codes = result.get("codes") or {}
        admin_district = codes.get("admin_district")
        return str(admin_district) if admin_district else None
    except Exception:
        return None


def _lookup_postcodes_io_outcode(outcode: str) -> list[str]:
    """Optional external fallback to api.postcodes.io/outcodes/{outcode} (swallows network errors)."""
    timeout = get_settings().postcodes_io_timeout
    try:
        resp = httpx.get(
            f"https://api.postcodes.io/outcodes/{outcode}",
            timeout=timeout,
            follow_redirects=True,
        )
        if resp.status_code != 200:
            return []
        payload = resp.json()
        result = payload.get("result") or {}
        codes = result.get("codes") or {}
        admin_districts = codes.get("admin_district")
        if isinstance(admin_districts, list):
            return [str(c) for c in admin_districts if c]
        if isinstance(admin_districts, str) and admin_districts:
            return [admin_districts]
        # Fallback: match by admin_district names if codes absent
        names = result.get("admin_district")
        if isinstance(names, list) and names:
            placeholders = ",".join("?" for _ in names)
            rows = fetch_all(
                f"SELECT lad_code FROM local_authorities WHERE lad_name IN ({placeholders})",
                names,
            )
            return [str(r["lad_code"]) for r in rows]
        return []
    except Exception:
        return []


def _resolve_local_postcode_lads(norm: str) -> tuple[str | None, list[dict[str, Any]], str | None]:
    """Resolve a normalized postcode/outcode against local postcode_lad_lookup."""
    exact_pc = fetch_all(
        """
        SELECT la.lad_code, la.lad_name, la.region, la.nation, la.population,
               la.centroid_lat, la.centroid_lon, p.postcode_norm
        FROM postcode_lad_lookup p
        JOIN local_authorities la ON la.lad_code = p.lad_code
        WHERE UPPER(p.postcode_norm) = ?
        """,
        (norm,),
    )
    if exact_pc:
        return "postcode_exact", exact_pc, str(exact_pc[0]["postcode_norm"])

    outcode = extract_outcode(norm)
    if outcode:
        # 1. Exact outcode match first (avoids M1 matching M10/M11)
        outcode_exact = fetch_all(
            """
            SELECT DISTINCT la.lad_code, la.lad_name, la.region, la.nation, la.population,
                   la.centroid_lat, la.centroid_lon, p.postcode_norm
            FROM postcode_lad_lookup p
            JOIN local_authorities la ON la.lad_code = p.lad_code
            WHERE UPPER(p.postcode_norm) = ?
            ORDER BY la.lad_name ASC
            """,
            (outcode,),
        )
        if outcode_exact:
            return "postcode_outcode", outcode_exact, outcode

        # 2. Full postcodes stored under this exact outcode (length = len(outcode) + 3)
        full_len = len(outcode) + 3
        outcode_full = fetch_all(
            """
            SELECT DISTINCT la.lad_code, la.lad_name, la.region, la.nation, la.population,
                   la.centroid_lat, la.centroid_lon, p.postcode_norm
            FROM postcode_lad_lookup p
            JOIN local_authorities la ON la.lad_code = p.lad_code
            WHERE UPPER(p.postcode_norm) LIKE ?
              AND LENGTH(p.postcode_norm) = ?
            ORDER BY la.lad_name ASC
            """,
            (f"{outcode}%", full_len),
        )
        if outcode_full:
            return "postcode_outcode", outcode_full, outcode

    return None, [], None


@router.get("", response_model=CouncilsPageResponse)
def list_councils(
    limit: int = Query(default=50, ge=1, le=500, description="Max councils to return"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    nation: str | None = Query(default=None, description="Filter by UK nation"),
    region: str | None = Query(default=None, description="Filter by region"),
    q: str | None = Query(default=None, description="Filter by name, region, LAD code, or UK postcode/outcode"),
    sort_by: str = Query(default="asylum_support_per_1000", description="Sort field"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc", description="Sort direction"),
) -> CouncilsPageResponse:
    all_items, citations = get_cached_council_summary_index()

    nations = sorted({item.nation for item in all_items if item.nation})
    regions = sorted({item.region for item in all_items if item.region})

    filtered = all_items

    if nation and nation.strip() and nation.strip().lower() != "all":
        n_target = nation.strip().lower()
        filtered = [item for item in filtered if item.nation.lower() == n_target]

    if region and region.strip() and region.strip().lower() != "all":
        r_target = region.strip().lower()
        filtered = [item for item in filtered if item.region.lower() == r_target]

    if q and q.strip():
        query = q.strip()
        q_lower = query.lower()
        norm = normalize_postcode(query)

        # Collect postcode-resolved LAD codes (local + optional postcodes.io fallback)
        postcode_lads: set[str] = set()
        _mtype, pc_rows, _matched = _resolve_local_postcode_lads(norm)
        for r in pc_rows:
            postcode_lads.add(str(r["lad_code"]).upper())

        if not postcode_lads and looks_like_uk_postcode(norm):
            remote_lad = _lookup_postcodes_io(norm)
            if remote_lad:
                postcode_lads.add(remote_lad.upper())
        elif not postcode_lads and looks_like_uk_outcode(norm):
            for remote_lad in _lookup_postcodes_io_outcode(norm):
                postcode_lads.add(remote_lad.upper())

        filtered = [
            item
            for item in filtered
            if q_lower in item.lad_name.lower()
            or q_lower in item.lad_code.lower()
            or q_lower in item.region.lower()
            or item.lad_code.upper() in postcode_lads
        ]

    resolved_sort = sort_by if sort_by in VALID_SORT_FIELDS else "asylum_support_per_1000"
    reverse = sort_dir == "desc"

    def _sort_key(item):
        val = getattr(item, resolved_sort)
        if isinstance(val, str):
            return val.lower()
        return val if val is not None else 0.0

    # Keep None values at the bottom regardless of asc/desc
    non_null = [item for item in filtered if getattr(item, resolved_sort) is not None]
    nulls = [item for item in filtered if getattr(item, resolved_sort) is None]
    non_null.sort(key=_sort_key, reverse=reverse)
    ordered = non_null + nulls

    total = len(ordered)
    page_items = ordered[offset : offset + limit]

    return CouncilsPageResponse(
        total=total,
        limit=limit,
        offset=offset,
        nations=nations,
        regions=regions,
        items=page_items,
        citations=citations,
    )


@router.get("/search", response_model=CouncilSearchResponse)
def search_councils(q: str = Query(default="", description="Council name, LAD code, or UK postcode")) -> CouncilSearchResponse:
    query = q.strip()
    citation = get_citation_for_table("local_authorities", ("ons_geography", "geography", "postcode"))

    if not query:
        rows = fetch_all(
            """
            SELECT lad_code, lad_name, region, nation, population, centroid_lat, centroid_lon
            FROM local_authorities
            ORDER BY lad_name ASC
            """
        )
        return CouncilSearchResponse(
            query="",
            match_type="all",
            results=[_row_to_search_item(r) for r in rows],
            citation=citation,
        )

    norm = normalize_postcode(query)

    # 1. Exact LAD code match
    exact_lad = fetch_all(
        """
        SELECT lad_code, lad_name, region, nation, population, centroid_lat, centroid_lon
        FROM local_authorities
        WHERE UPPER(lad_code) = ?
        """,
        (norm,),
    )
    if exact_lad:
        return CouncilSearchResponse(
            query=query,
            match_type="lad_code",
            results=[_row_to_search_item(r) for r in exact_lad],
            citation=citation,
        )

    # 2 & 3. Local postcode_lad_lookup exact + outcode match
    match_type_pc, pc_rows, matched_pc = _resolve_local_postcode_lads(norm)
    if match_type_pc and pc_rows:
        seen_lads: set[str] = set()
        deduped: list[CouncilSearchItem] = []
        for r in pc_rows:
            lad = str(r["lad_code"])
            if lad not in seen_lads:
                seen_lads.add(lad)
                deduped.append(_row_to_search_item(r, matched_postcode=matched_pc))
        return CouncilSearchResponse(
            query=query,
            match_type=match_type_pc,
            results=deduped,
            citation=citation,
        )

    # 4. Name / region / partial LAD code match
    like_pattern = f"%{query.lower()}%"
    name_rows = fetch_all(
        """
        SELECT lad_code, lad_name, region, nation, population, centroid_lat, centroid_lon
        FROM local_authorities
        WHERE LOWER(lad_name) LIKE ?
           OR LOWER(lad_code) LIKE ?
           OR LOWER(region) LIKE ?
        ORDER BY lad_name ASC
        """,
        (like_pattern, like_pattern, like_pattern),
    )
    if name_rows:
        return CouncilSearchResponse(
            query=query,
            match_type="name",
            results=[_row_to_search_item(r) for r in name_rows],
            citation=citation,
        )

    # 5. Optional postcodes.io fallback for full postcodes AND outcodes
    if looks_like_uk_postcode(norm):
        remote_lad = _lookup_postcodes_io(norm)
        if remote_lad:
            remote_row = get_council_row(remote_lad)
            if remote_row:
                return CouncilSearchResponse(
                    query=query,
                    match_type="postcodes_io",
                    results=[_row_to_search_item(remote_row, matched_postcode=norm)],
                    citation=citation,
                )
    elif looks_like_uk_outcode(norm):
        remote_lads = _lookup_postcodes_io_outcode(norm)
        if remote_lads:
            results: list[CouncilSearchItem] = []
            seen: set[str] = set()
            for rlad in remote_lads:
                if rlad not in seen:
                    seen.add(rlad)
                    remote_row = get_council_row(rlad)
                    if remote_row:
                        results.append(_row_to_search_item(remote_row, matched_postcode=norm))
            if results:
                return CouncilSearchResponse(
                    query=query,
                    match_type="postcodes_io_outcode",
                    results=results,
                    citation=citation,
                )

    match_type = "none" if not looks_like_uk_outcode(norm) else "postcode_not_found"
    return CouncilSearchResponse(
        query=query,
        match_type=match_type,
        results=[],
        citation=citation,
    )


@router.get("/{lad_code}", response_model=CouncilDossierResponse)
def get_council_dossier(lad_code: str) -> CouncilDossierResponse:
    row = get_council_row(lad_code)
    if not row:
        raise HTTPException(status_code=404, detail=f"Local authority '{lad_code}' not found.")

    canonical_lad = str(row["lad_code"])
    population = int(row["population"] or 0)

    council = CouncilIdentity(
        lad_code=canonical_lad,
        lad_name=str(row["lad_name"]),
        region=str(row["region"]),
        nation=str(row["nation"]),
        centroid_lat=float(row["centroid_lat"]) if row.get("centroid_lat") is not None else None,
        centroid_lon=float(row["centroid_lon"]) if row.get("centroid_lon") is not None else None,
        boundary_geojson=parse_geojson(row.get("boundary_geojson")),
        population_year=int(row["population_year"]) if row.get("population_year") is not None else None,
        population=population,
    )

    # Asylum support
    history, asylum_src_ids = get_council_asylum_history(canonical_lad, population)
    latest_asylum = history[-1] if history else None
    asylum_citations = get_citations_by_ids(asylum_src_ids)
    asylum_citation = (
        asylum_citations[0]
        if asylum_citations
        else get_citation_for_table("asylum_support_lad_quarterly", ("immigration",))
    )
    asylum_support = CouncilAsylumSupport(
        quarterly_history=history,
        latest_contingency_hotel=latest_asylum.contingency_hotel if latest_asylum else 0,
        latest_dispersed=latest_asylum.dispersed if latest_asylum else 0,
        latest_total=latest_asylum.total if latest_asylum else 0,
        latest_per_1000=latest_asylum.per_1000 if latest_asylum else 0.0,
        citation=asylum_citation,
    )

    # Context metrics (used by housing & baseline)
    metrics, metric_src_ids = get_council_context_metrics(canonical_lad)

    # Housing & HMO (strictly GDPR-redacted columns only)
    hmo_stats, hmo_src_ids = get_council_hmo_stats(canonical_lad, population)
    sample_rows = fetch_all(
        """
        SELECT postcode, licence_reference, max_occupants, max_households,
               bedrooms, issue_date, expiry_date
        FROM hmo_registers
        WHERE lad_code = ?
        ORDER BY issue_date DESC, licence_reference ASC
        LIMIT 25
        """,
        (canonical_lad,),
    )
    sample_licences = [
        SampleHmoLicence(
            postcode=r.get("postcode"),
            licence_reference=str(r["licence_reference"]),
            max_occupants=int(r["max_occupants"]) if r.get("max_occupants") is not None else None,
            max_households=int(r["max_households"]) if r.get("max_households") is not None else None,
            bedrooms=int(r["bedrooms"]) if r.get("bedrooms") is not None else None,
            issue_date=str(r["issue_date"]) if r.get("issue_date") is not None else None,
            expiry_date=str(r["expiry_date"]) if r.get("expiry_date") is not None else None,
        )
        for r in sample_rows
    ]
    housing_citations = deduplicate_citations(
        [
            *get_citations_by_ids(hmo_src_ids),
            *get_citations_by_ids(
                [
                    int(r["source_id"])
                    for r in fetch_all(
                        """
                        SELECT DISTINCT source_id
                        FROM fiscal_and_context_metrics
                        WHERE lad_code = ?
                          AND metric_key IN ('homelessness_owed_duty_per_1000', 'temporary_accommodation_households')
                          AND source_id IS NOT NULL
                        """,
                        (canonical_lad,),
                    )
                ]
            ),
        ]
    )
    if not housing_citations:
        housing_citations = [get_citation_for_table("hmo_registers", ("hmo",))]

    housing_hmo = CouncilHousingHmo(
        licensed_hmo_count=hmo_stats["licensed_hmo_count"],
        hmo_per_1000=hmo_stats["hmo_per_1000"],
        total_max_occupants=hmo_stats["total_max_occupants"],
        total_bedrooms=hmo_stats["total_bedrooms"],
        homelessness_owed_duty_per_1000=(
            round(metrics["homelessness_owed_duty_per_1000"], 2)
            if "homelessness_owed_duty_per_1000" in metrics
            else None
        ),
        temporary_accommodation_households=(
            round(metrics["temporary_accommodation_households"], 1)
            if "temporary_accommodation_households" in metrics
            else None
        ),
        sample_licences=sample_licences,
        gdpr_notice=GDPR_HMO_NOTICE,
        citations=housing_citations,
    )

    # Local Baseline
    baseline = build_council_baseline(canonical_lad, council.nation, metrics, metric_src_ids)

    # Crime summary
    latest_12m = get_latest_12m_crime_rate(canonical_lad, population)
    national_12m = get_national_latest_12m_crime_rate()
    month_rows = fetch_all(
        """
        SELECT DISTINCT year_month
        FROM local_crime_monthly
        WHERE lad_code = ?
        ORDER BY year_month ASC
        """,
        (canonical_lad,),
    )
    quarters_set: list[str] = []
    seen_q: set[str] = set()
    for mr in month_rows:
        ym = str(mr["year_month"])
        if len(ym) >= 7 and "-" in ym:
            yr, mo = ym[:4], int(ym[5:7])
            q_label = f"{yr}-Q{((mo - 1) // 3) + 1}"
            if q_label not in seen_q:
                seen_q.add(q_label)
                quarters_set.append(q_label)

    crime_citation = get_citation_for_table("local_crime_monthly", ("police", "crime"))
    crime_summary = CouncilCrimeSummary(
        latest_12m_rate_per_1000=latest_12m,
        national_12m_rate_per_1000=national_12m,
        available_quarters=quarters_set,
        citation=crime_citation,
    )

    la_citations = get_citations_by_ids([row.get("source_id")])
    all_citations = deduplicate_citations(
        [
            *la_citations,
            asylum_support.citation,
            *housing_hmo.citations,
            *baseline.citations,
            crime_summary.citation,
        ]
    )

    return CouncilDossierResponse(
        council=council,
        asylum_support=asylum_support,
        housing_hmo=housing_hmo,
        baseline=baseline,
        crime_summary=crime_summary,
        citations=all_citations,
    )


@router.get("/{lad_code}/before-after", response_model=BeforeAfterResponse)
def get_before_after_analysis(
    lad_code: str,
    anchor_quarter: str = Query(..., description="Anchor quarter in YYYY-Qn format (e.g. 2023-Q3)"),
    window_months: int = Query(default=12, ge=3, le=24, description="Number of months before and after anchor"),
) -> BeforeAfterResponse:
    try:
        anchor_year, anchor_q = parse_anchor_quarter(anchor_quarter)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    council = get_council_row(lad_code)
    if not council:
        raise HTTPException(status_code=404, detail=f"Local authority '{lad_code}' not found.")

    canonical_lad = str(council["lad_code"])
    region = str(council["region"])
    population = int(council["population"] or 0)

    before_months, after_months = build_before_after_months(anchor_quarter, window_months)
    all_months = before_months + after_months
    before_set = set(before_months)
    after_set = set(after_months)

    placeholders = ",".join("?" for _ in all_months)
    crime_rows = fetch_all(
        f"""
        SELECT c.year_month, c.lad_code, c.crime_category, c.incident_count,
               c.source_id, la.region, la.population
        FROM local_crime_monthly c
        JOIN local_authorities la ON la.lad_code = c.lad_code
        WHERE c.year_month IN ({placeholders})
        """,
        all_months,
    )

    # Track populations per month so population-weighted regional/national rates are exact
    regional_pops_by_month: dict[str, dict[str, int]] = defaultdict(dict)
    national_pops_by_month: dict[str, dict[str, int]] = defaultdict(dict)

    local_monthly_inc: dict[str, int] = defaultdict(int)
    regional_monthly_inc: dict[str, int] = defaultdict(int)
    national_monthly_inc: dict[str, int] = defaultdict(int)

    # Category-level monthly sums
    categories: set[str] = set()
    local_cat_month: dict[tuple[str, str], int] = defaultdict(int)
    regional_cat_month: dict[tuple[str, str], int] = defaultdict(int)
    national_cat_month: dict[tuple[str, str], int] = defaultdict(int)

    source_ids: list[int] = []
    for r in crime_rows:
        ym = str(r["year_month"])
        r_lad = str(r["lad_code"])
        r_region = str(r["region"])
        r_pop = int(r["population"] or 0)
        cat = str(r["crime_category"])
        inc = int(r["incident_count"] or 0)

        categories.add(cat)
        national_pops_by_month[ym][r_lad] = r_pop
        national_monthly_inc[ym] += inc
        national_cat_month[(cat, ym)] += inc

        if r_region == region:
            regional_pops_by_month[ym][r_lad] = r_pop
            regional_monthly_inc[ym] += inc
            regional_cat_month[(cat, ym)] += inc

        if r_lad == canonical_lad:
            local_monthly_inc[ym] += inc
            local_cat_month[(cat, ym)] += inc

        if r.get("source_id") is not None:
            source_ids.append(int(r["source_id"]))

    def _monthly_rate(incidents: int, pop_map: dict[str, int]) -> float:
        total_pop = sum(pop_map.values())
        return per_1000(incidents, total_pop)

    monthly_series: list[BeforeAfterMonthlyPoint] = []
    for ym in all_months:
        period = "before" if ym in before_set else "after"
        local_r = per_1000(local_monthly_inc.get(ym, 0), population)
        reg_r = _monthly_rate(regional_monthly_inc.get(ym, 0), regional_pops_by_month.get(ym, {}))
        nat_r = _monthly_rate(national_monthly_inc.get(ym, 0), national_pops_by_month.get(ym, {}))
        monthly_series.append(
            BeforeAfterMonthlyPoint(
                year_month=ym,
                local_rate_per_1000=local_r,
                regional_rate_per_1000=reg_r,
                national_rate_per_1000=nat_r,
                period=period,
            )
        )

    def _window_sum(months: list[str], fn) -> float:
        return round(sum(fn(ym) for ym in months), 4)

    before_local = _window_sum(before_months, lambda ym: per_1000(local_monthly_inc.get(ym, 0), population))
    after_local = _window_sum(after_months, lambda ym: per_1000(local_monthly_inc.get(ym, 0), population))
    before_reg = _window_sum(
        before_months, lambda ym: _monthly_rate(regional_monthly_inc.get(ym, 0), regional_pops_by_month.get(ym, {}))
    )
    after_reg = _window_sum(
        after_months, lambda ym: _monthly_rate(regional_monthly_inc.get(ym, 0), regional_pops_by_month.get(ym, {}))
    )
    before_nat = _window_sum(
        before_months, lambda ym: _monthly_rate(national_monthly_inc.get(ym, 0), national_pops_by_month.get(ym, {}))
    )
    after_nat = _window_sum(
        after_months, lambda ym: _monthly_rate(national_monthly_inc.get(ym, 0), national_pops_by_month.get(ym, {}))
    )

    overall = BeforeAfterWindowStats(
        before_local_rate_per_1000=before_local,
        after_local_rate_per_1000=after_local,
        local_pct_change=pct_change(before_local, after_local),
        before_regional_rate_per_1000=before_reg,
        after_regional_rate_per_1000=after_reg,
        regional_pct_change=pct_change(before_reg, after_reg),
        before_national_rate_per_1000=before_nat,
        after_national_rate_per_1000=after_nat,
        national_pct_change=pct_change(before_nat, after_nat),
    )

    by_category: list[BeforeAfterCategoryRow] = []
    for cat in sorted(categories):
        b_loc = _window_sum(before_months, lambda ym, c=cat: per_1000(local_cat_month.get((c, ym), 0), population))
        a_loc = _window_sum(after_months, lambda ym, c=cat: per_1000(local_cat_month.get((c, ym), 0), population))
        b_reg = _window_sum(
            before_months,
            lambda ym, c=cat: _monthly_rate(regional_cat_month.get((c, ym), 0), regional_pops_by_month.get(ym, {})),
        )
        a_reg = _window_sum(
            after_months,
            lambda ym, c=cat: _monthly_rate(regional_cat_month.get((c, ym), 0), regional_pops_by_month.get(ym, {})),
        )
        b_nat = _window_sum(
            before_months,
            lambda ym, c=cat: _monthly_rate(national_cat_month.get((c, ym), 0), national_pops_by_month.get(ym, {})),
        )
        a_nat = _window_sum(
            after_months,
            lambda ym, c=cat: _monthly_rate(national_cat_month.get((c, ym), 0), national_pops_by_month.get(ym, {})),
        )
        by_category.append(
            BeforeAfterCategoryRow(
                crime_category=cat,
                before_local_rate_per_1000=b_loc,
                after_local_rate_per_1000=a_loc,
                local_pct_change=pct_change(b_loc, a_loc),
                before_regional_rate_per_1000=b_reg,
                after_regional_rate_per_1000=a_reg,
                regional_pct_change=pct_change(b_reg, a_reg),
                before_national_rate_per_1000=b_nat,
                after_national_rate_per_1000=a_nat,
                national_pct_change=pct_change(b_nat, a_nat),
            )
        )

    # Asylum support context before vs after anchor quarter
    history, asylum_src_ids = get_council_asylum_history(canonical_lad, population)
    before_asylum_pts = [p for p in history if (p.year, p.quarter_num) < (anchor_year, anchor_q)]
    after_asylum_pts = [p for p in history if (p.year, p.quarter_num) >= (anchor_year, anchor_q)]
    before_pt = before_asylum_pts[-1] if before_asylum_pts else None
    after_pt = after_asylum_pts[-1] if after_asylum_pts else None

    hmo_stats, hmo_src_ids = get_council_hmo_stats(canonical_lad, population)
    asylum_context = BeforeAfterAsylumContext(
        before_asylum_support_total=before_pt.total if before_pt else None,
        after_asylum_support_total=after_pt.total if after_pt else None,
        before_asylum_support_per_1000=before_pt.per_1000 if before_pt else None,
        after_asylum_support_per_1000=after_pt.per_1000 if after_pt else None,
        before_contingency_hotel=before_pt.contingency_hotel if before_pt else None,
        after_contingency_hotel=after_pt.contingency_hotel if after_pt else None,
        hmo_count=hmo_stats["licensed_hmo_count"],
        hmo_per_1000=hmo_stats["hmo_per_1000"],
    )

    citations = deduplicate_citations(
        [
            *get_citations_by_ids(source_ids),
            *get_citations_by_ids(asylum_src_ids),
            *get_citations_by_ids(hmo_src_ids),
        ]
    )
    if not citations:
        citations = [get_citation_for_table("local_crime_monthly", ("police", "crime"))]

    return BeforeAfterResponse(
        lad_code=canonical_lad,
        lad_name=str(council["lad_name"]),
        region=region,
        nation=str(council["nation"]),
        population=population,
        anchor_quarter=anchor_quarter.strip(),
        window_months=window_months,
        before_range=f"{before_months[0]} to {before_months[-1]}",
        after_range=f"{after_months[0]} to {after_months[-1]}",
        overall=overall,
        by_category=by_category,
        monthly_series=monthly_series,
        asylum_context=asylum_context,
        statistical_caveat=BEFORE_AFTER_STATISTICAL_CAVEAT,
        citations=citations,
    )
