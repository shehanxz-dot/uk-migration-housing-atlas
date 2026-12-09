"""Shared council-level data retrieval and metric normalization helpers."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.db import fetch_all, fetch_one
from app.schemas import (
    AsylumSupportQuarterPoint,
    Citation,
    CouncilBaseline,
    LabelPctItem,
    MapSummaryItem,
    MonthlyCrimePoint,
    UnpublishedMetric,
)
from app.services.analytics import parse_geojson, per_1000
from app.services.citations import (
    UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND,
    UNPUBLISHED_GP_WORKFORCE_NON_ENGLAND,
    UNPUBLISHED_NHS_IMMIGRATION_STATUS,
    deduplicate_citations,
    get_citations_by_ids,
)

RELIGION_LABELS: dict[str, str] = {
    "census2021_religion_christian_pct": "Christian",
    "census2021_religion_no_religion_pct": "No religion",
    "census2021_religion_muslim_pct": "Muslim",
    "census2021_religion_hindu_pct": "Hindu",
    "census2021_religion_sikh_pct": "Sikh",
    "census2021_religion_jewish_pct": "Jewish",
    "census2021_religion_buddhist_pct": "Buddhist",
    "census2021_religion_other_pct": "Other",
    "census2021_religion_not_answered_pct": "Not answered",
}


def get_council_row(lad_code: str) -> dict[str, Any] | None:
    return fetch_one(
        """
        SELECT lad_code, lad_name, region, nation, centroid_lat, centroid_lon,
               boundary_geojson, population_year, population, source_id
        FROM local_authorities
        WHERE UPPER(lad_code) = UPPER(?)
        """,
        (lad_code.strip(),),
    )


def get_council_asylum_history(lad_code: str, population: int) -> tuple[list[AsylumSupportQuarterPoint], list[int]]:
    rows = fetch_all(
        """
        SELECT year, quarter, accommodation_type, supported_count, source_id
        FROM asylum_support_lad_quarterly
        WHERE lad_code = ?
        ORDER BY year ASC, quarter ASC
        """,
        (lad_code,),
    )
    by_quarter: dict[tuple[int, int], dict[str, int]] = defaultdict(
        lambda: {
            "contingency_hotel": 0,
            "dispersed": 0,
            "initial_accommodation": 0,
            "subsistence_only": 0,
        }
    )
    source_ids: list[int] = []
    for row in rows:
        key = (int(row["year"]), int(row["quarter"]))
        acc_type = str(row["accommodation_type"])
        count = int(row["supported_count"] or 0)
        if acc_type in by_quarter[key]:
            by_quarter[key][acc_type] += count
        if row.get("source_id") is not None:
            source_ids.append(int(row["source_id"]))

    history: list[AsylumSupportQuarterPoint] = []
    for (year, q_num), counts in sorted(by_quarter.items()):
        total = (
            counts["contingency_hotel"]
            + counts["dispersed"]
            + counts["initial_accommodation"]
            + counts["subsistence_only"]
        )
        history.append(
            AsylumSupportQuarterPoint(
                quarter=f"{year}-Q{q_num}",
                year=year,
                quarter_num=q_num,
                contingency_hotel=counts["contingency_hotel"],
                dispersed=counts["dispersed"],
                initial_accommodation=counts["initial_accommodation"],
                subsistence_only=counts["subsistence_only"],
                total=total,
                per_1000=per_1000(total, population),
            )
        )
    return history, source_ids


def get_council_hmo_stats(lad_code: str, population: int) -> tuple[dict[str, Any], list[int]]:
    agg = fetch_one(
        """
        SELECT COUNT(*) AS hmo_count,
               COALESCE(SUM(max_occupants), 0) AS total_max_occupants,
               COALESCE(SUM(bedrooms), 0) AS total_bedrooms
        FROM hmo_registers
        WHERE lad_code = ?
        """,
        (lad_code,),
    ) or {"hmo_count": 0, "total_max_occupants": 0, "total_bedrooms": 0}
    src_rows = fetch_all(
        "SELECT DISTINCT source_id FROM hmo_registers WHERE lad_code = ? AND source_id IS NOT NULL",
        (lad_code,),
    )
    source_ids = [int(r["source_id"]) for r in src_rows]
    hmo_count = int(agg["hmo_count"] or 0)
    return {
        "licensed_hmo_count": hmo_count,
        "hmo_per_1000": per_1000(hmo_count, population),
        "total_max_occupants": int(agg["total_max_occupants"] or 0),
        "total_bedrooms": int(agg["total_bedrooms"] or 0),
    }, source_ids


def get_council_context_metrics(lad_code: str) -> tuple[dict[str, float], list[int]]:
    """Return latest value per metric_key for a council plus associated source_ids."""
    rows = fetch_all(
        """
        SELECT year, metric_key, metric_value, source_id
        FROM fiscal_and_context_metrics
        WHERE lad_code = ?
        ORDER BY year ASC
        """,
        (lad_code,),
    )
    metrics: dict[str, float] = {}
    source_ids: list[int] = []
    for row in rows:
        if row["metric_value"] is not None:
            metrics[str(row["metric_key"])] = float(row["metric_value"])
        if row.get("source_id") is not None:
            source_ids.append(int(row["source_id"]))
    return metrics, source_ids


def build_council_baseline(
    lad_code: str,
    nation: str,
    metrics: dict[str, float],
    metric_source_ids: list[int],
) -> CouncilBaseline:
    religion_items: list[LabelPctItem] = []
    for key, label in RELIGION_LABELS.items():
        if key in metrics:
            religion_items.append(LabelPctItem(label=label, pct=round(metrics[key], 2)))
    religion_items.sort(key=lambda item: item.pct, reverse=True)

    cob_items: list[LabelPctItem] = []
    if "census2021_uk_born_pct" in metrics:
        cob_items.append(LabelPctItem(label="UK born", pct=round(metrics["census2021_uk_born_pct"], 2)))
    if "census2021_non_uk_born_pct" in metrics:
        cob_items.append(LabelPctItem(label="Non-UK born", pct=round(metrics["census2021_non_uk_born_pct"], 2)))

    is_england = nation.strip().lower() == "england"
    unpublished: list[UnpublishedMetric] = [UNPUBLISHED_NHS_IMMIGRATION_STATUS]

    if is_england and "imd_decile" in metrics:
        imd_decile: int | float | UnpublishedMetric = int(round(metrics["imd_decile"]))
    else:
        imd_decile = UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND
        if UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND not in unpublished:
            unpublished.append(UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND)

    if is_england and "imd_score" in metrics:
        imd_score: float | UnpublishedMetric = round(metrics["imd_score"], 2)
    else:
        imd_score = UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND
        if UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND not in unpublished:
            unpublished.append(UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND)

    if "gp_patients_per_fte_doctor" in metrics:
        gp_ratio: float | UnpublishedMetric = round(metrics["gp_patients_per_fte_doctor"], 1)
    else:
        gp_ratio = UNPUBLISHED_GP_WORKFORCE_NON_ENGLAND
        unpublished.append(UNPUBLISHED_GP_WORKFORCE_NON_ENGLAND)

    citations = deduplicate_citations(get_citations_by_ids(metric_source_ids))
    return CouncilBaseline(
        census_2021_religion=religion_items,
        census_2021_country_of_birth=cob_items,
        imd_decile=imd_decile,
        imd_score=imd_score,
        gp_patients_per_fte_doctor=gp_ratio,
        unpublished_metrics=unpublished,
        citations=citations,
    )


def get_council_monthly_crime(lad_code: str, population: int) -> tuple[list[MonthlyCrimePoint], list[int]]:
    rows = fetch_all(
        """
        SELECT year_month, SUM(incident_count) AS total_incidents, MIN(source_id) AS source_id
        FROM local_crime_monthly
        WHERE lad_code = ?
        GROUP BY year_month
        ORDER BY year_month ASC
        """,
        (lad_code,),
    )
    series: list[MonthlyCrimePoint] = []
    source_ids: list[int] = []
    for row in rows:
        incidents = int(row["total_incidents"] or 0)
        series.append(
            MonthlyCrimePoint(
                year_month=str(row["year_month"]),
                rate_per_1000=per_1000(incidents, population),
            )
        )
        if row.get("source_id") is not None:
            source_ids.append(int(row["source_id"]))
    return series, source_ids


def get_latest_12m_crime_rate(lad_code: str, population: int) -> float | None:
    rows = fetch_all(
        """
        SELECT year_month, SUM(incident_count) AS total_incidents
        FROM local_crime_monthly
        WHERE lad_code = ?
        GROUP BY year_month
        ORDER BY year_month DESC
        LIMIT 12
        """,
        (lad_code,),
    )
    if not rows:
        return None
    total_incidents = sum(int(r["total_incidents"] or 0) for r in rows)
    return per_1000(total_incidents, population)


def get_national_latest_12m_crime_rate() -> float | None:
    month_rows = fetch_all(
        """
        SELECT DISTINCT year_month
        FROM local_crime_monthly
        ORDER BY year_month DESC
        LIMIT 12
        """
    )
    if not month_rows:
        return None
    months = [str(r["year_month"]) for r in month_rows]
    placeholders = ",".join("?" for _ in months)
    agg = fetch_one(
        f"""
        SELECT SUM(c.incident_count) AS total_incidents
        FROM local_crime_monthly c
        WHERE c.year_month IN ({placeholders})
        """,
        months,
    )
    pop_row = fetch_one(
        f"""
        SELECT SUM(la.population) AS total_pop
        FROM local_authorities la
        WHERE la.lad_code IN (
            SELECT DISTINCT lad_code FROM local_crime_monthly WHERE year_month IN ({placeholders})
        )
        """,
        months,
    )
    if not agg or not pop_row or not pop_row["total_pop"]:
        return None
    return per_1000(int(agg["total_incidents"] or 0), int(pop_row["total_pop"]))


def build_map_summary(include_geojson: bool = False) -> tuple[list[MapSummaryItem], list[Citation]]:
    """Build normalized summary metrics for all councils using bulk GROUP BY queries (zero N+1)."""
    geojson_col = ", boundary_geojson" if include_geojson else ""
    councils = fetch_all(
        f"""
        SELECT lad_code, lad_name, region, nation, centroid_lat, centroid_lon,
               population, source_id{geojson_col}
        FROM local_authorities
        ORDER BY lad_name ASC
        """
    )

    # Bulk latest-quarter asylum support per lad_code (single grouped SQL query)
    asylum_rows = fetch_all(
        """
        SELECT a.lad_code,
               SUM(a.supported_count) AS total_supported,
               SUM(CASE WHEN a.accommodation_type = 'contingency_hotel' THEN a.supported_count ELSE 0 END) AS hotel_count,
               SUM(CASE WHEN a.accommodation_type = 'dispersed' THEN a.supported_count ELSE 0 END) AS dispersed_count,
               MIN(a.source_id) AS source_id
        FROM asylum_support_lad_quarterly a
        JOIN (
            SELECT lad_code, MAX(year * 10 + quarter) AS max_yq
            FROM asylum_support_lad_quarterly
            GROUP BY lad_code
        ) latest ON latest.lad_code = a.lad_code AND (a.year * 10 + a.quarter) = latest.max_yq
        GROUP BY a.lad_code
        """
    )
    asylum_by_lad: dict[str, dict[str, int]] = {}
    source_ids: list[int] = []
    for r in asylum_rows:
        asylum_by_lad[str(r["lad_code"])] = {
            "total": int(r["total_supported"] or 0),
            "contingency_hotel": int(r["hotel_count"] or 0),
            "dispersed": int(r["dispersed_count"] or 0),
        }
        if r.get("source_id") is not None:
            source_ids.append(int(r["source_id"]))

    hmo_rows = fetch_all(
        """
        SELECT lad_code,
               COUNT(*) AS hmo_count,
               COALESCE(SUM(max_occupants), 0) AS bed_capacity,
               MIN(source_id) AS source_id
        FROM hmo_registers
        GROUP BY lad_code
        """
    )
    hmo_by_lad: dict[str, dict[str, int]] = {}
    for r in hmo_rows:
        hmo_by_lad[str(r["lad_code"])] = {
            "hmo_count": int(r["hmo_count"] or 0),
            "bed_capacity": int(r["bed_capacity"] or 0),
        }
        if r.get("source_id") is not None:
            source_ids.append(int(r["source_id"]))

    # Bulk latest 12 months crime per council
    crime_rows = fetch_all(
        """
        SELECT lad_code, year_month, SUM(incident_count) AS incidents, MIN(source_id) AS source_id
        FROM local_crime_monthly
        GROUP BY lad_code, year_month
        ORDER BY lad_code ASC, year_month DESC
        """
    )
    crime_months_by_lad: dict[str, list[int]] = defaultdict(list)
    for r in crime_rows:
        lad = str(r["lad_code"])
        if len(crime_months_by_lad[lad]) < 12:
            crime_months_by_lad[lad].append(int(r["incidents"] or 0))
        if r.get("source_id") is not None:
            source_ids.append(int(r["source_id"]))

    items: list[MapSummaryItem] = []
    for c in councils:
        lad = str(c["lad_code"])
        pop = int(c["population"] or 0)
        if c.get("source_id") is not None:
            source_ids.append(int(c["source_id"]))

        asylum = asylum_by_lad.get(lad)
        asylum_total = asylum["total"] if asylum else 0
        hotel_cnt = asylum["contingency_hotel"] if asylum else 0
        dispersed_cnt = asylum["dispersed"] if asylum else 0

        hmo = hmo_by_lad.get(lad, {"hmo_count": 0, "bed_capacity": 0})
        crime_list = crime_months_by_lad.get(lad)
        crime_12m = per_1000(sum(crime_list), pop) if crime_list else None

        items.append(
            MapSummaryItem(
                lad_code=lad,
                lad_name=str(c["lad_name"]),
                region=str(c["region"]),
                nation=str(c["nation"]),
                population=pop,
                centroid_lat=float(c["centroid_lat"]) if c.get("centroid_lat") is not None else None,
                centroid_lon=float(c["centroid_lon"]) if c.get("centroid_lon") is not None else None,
                boundary_geojson=parse_geojson(c.get("boundary_geojson")) if include_geojson else None,
                asylum_support_total=asylum_total,
                asylum_support_per_1000=per_1000(asylum_total, pop),
                contingency_hotel_count=hotel_cnt,
                dispersed_count=dispersed_cnt,
                hmo_count=hmo["hmo_count"],
                hmo_per_1000=per_1000(hmo["hmo_count"], pop),
                hmo_bed_capacity=hmo["bed_capacity"],
                crime_rate_per_1000_latest_12m=crime_12m,
            )
        )

    return items, deduplicate_citations(get_citations_by_ids(source_ids))


def get_cached_council_summary_index() -> tuple[list[MapSummaryItem], list[Citation]]:
    """Return TTL-cached lightweight council summary index (without boundary_geojson)."""
    from app.cache import api_cache

    return api_cache.get_or_compute("council_summary_index:v1", lambda: build_map_summary(include_geojson=False))
