"""Citation lookup helpers and authoritative catalog of unpublished UK government metrics."""

from __future__ import annotations

from typing import Iterable

from app.db import fetch_all
from app.schemas import Citation, UnpublishedMetric

UNPUBLISHED_RELIGION_SMALL_BOATS = UnpublishedMetric(
    metric_key="small_boat_arrivals_religion",
    metric_label="Religion of Small Boat Arrivals",
    reason=(
        "The Home Office does not collect or publish religious affiliation for "
        "people detected crossing the English Channel in small boats (Irr_D01). "
        "Local religious composition is shown separately from ONS Census 2021."
    ),
)

UNPUBLISHED_NHS_IMMIGRATION_STATUS = UnpublishedMetric(
    metric_key="nhs_visits_by_immigration_status",
    metric_label="Individual NHS Visits by Immigration Status",
    reason=(
        "NHS England / NHS Digital does not publish patient-level GP or hospital "
        "attendance counts disaggregated by immigration or asylum status. "
        "Local primary-care capacity is contextualized using published GP patients "
        "per FTE doctor ratios."
    ),
)

UNPUBLISHED_HOTEL_CONTRACT_INVOICES = UnpublishedMetric(
    metric_key="per_hotel_commercial_invoices",
    metric_label="Per-Hotel Commercial Contract Invoices",
    reason=(
        "Individual asylum contingency hotel contracts and nightly room invoices "
        "are commercially confidential and are not published by the Home Office. "
        "National expenditure is reported via Home Office Annual Reports & Accounts "
        "and FCDO Statistics on International Development."
    ),
)

UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND = UnpublishedMetric(
    metric_key="english_imd_non_england",
    metric_label="English Index of Multiple Deprivation (Scotland / Wales / NI)",
    reason=(
        "The English Index of Multiple Deprivation (IMD) applies exclusively to "
        "England. Scotland (SIMD), Wales (WIMD), and Northern Ireland (NIMDM) "
        "publish separate national indices that are not directly comparable on "
        "the English IMD scale."
    ),
)

UNPUBLISHED_GP_WORKFORCE_NON_ENGLAND = UnpublishedMetric(
    metric_key="nhs_gp_workforce_non_england",
    metric_label="NHS England GP Workforce Ratio (Non-England Council)",
    reason=(
        "NHS England General Practice Workforce statistics cover England only; "
        "devolved health boards in Scotland, Wales, and Northern Ireland publish "
        "separate workforce series."
    ),
)

UNPUBLISHED_METRICS_CATALOG: list[UnpublishedMetric] = [
    UNPUBLISHED_RELIGION_SMALL_BOATS,
    UNPUBLISHED_NHS_IMMIGRATION_STATUS,
    UNPUBLISHED_HOTEL_CONTRACT_INVOICES,
    UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND,
]

STATISTICAL_CAVEATS: list[str] = [
    (
        "Correlation is not causation: changes in local recorded crime rates before "
        "and after an anchor quarter may reflect national policing trends, seasonal "
        "variation, recording-practice changes, or local socio-economic shifts rather "
        "than any single housing or accommodation factor."
    ),
    (
        "All local authority metrics are normalized per 1,000 residents using ONS "
        "mid-year population estimates so councils of different sizes can be compared "
        "on a consistent per-capita basis."
    ),
    (
        "UK Police recorded crime data (data.police.uk) reflects offences reported to "
        "and recorded by police forces; coverage and categorization can vary slightly "
        "across forces and over time."
    ),
    (
        "HMO register entries are strictly redacted under UK GDPR: landlord names, "
        "home addresses, email addresses, and telephone numbers are stripped prior to "
        "database ingestion."
    ),
    (
        "Devolved nations (Scotland, Wales, Northern Ireland) maintain separate "
        "deprivation indices and NHS workforce collections; English IMD scores are "
        "never extrapolated or fabricated for non-England councils."
    ),
]

GDPR_HMO_NOTICE = (
    "UK GDPR Redaction Active: Personal landlord names, licence-holder home "
    "addresses, email addresses, and telephone numbers are permanently stripped "
    "during ingestion. Only non-personal property licence attributes are displayed."
)

BEFORE_AFTER_STATISTICAL_CAVEAT = (
    "Statistical Caveat — Correlation Does Not Imply Causation: This synchronized "
    "before/after comparison overlays local authority recorded crime rates per 1,000 "
    "residents against population-weighted regional and national baselines over the "
    "exact same calendar months. Observed changes may be driven by seasonal effects, "
    "broader regional/national crime trends, policing priorities, or local economic "
    "conditions and cannot by themselves establish a causal link to asylum "
    "accommodation or HMO density."
)


def _row_to_citation(row: dict) -> Citation:
    return Citation(
        source_key=row.get("source_key"),
        source_title=row["source_title"],
        source_url=row["source_url"],
        publication_date=row.get("publication_date"),
        methodology_note=row.get("methodology_note") or "",
    )


def get_all_source_rows() -> list[dict]:
    return fetch_all(
        """
        SELECT id, source_key, source_title, source_url, download_url,
               file_sha256, publication_date, ingested_at, row_count,
               methodology_note, update_frequency
        FROM data_sources
        ORDER BY id ASC
        """
    )


def get_citations_by_ids(source_ids: Iterable[int | None]) -> list[Citation]:
    unique_ids = sorted({int(sid) for sid in source_ids if sid is not None})
    if not unique_ids:
        return []
    placeholders = ",".join("?" for _ in unique_ids)
    rows = fetch_all(
        f"""
        SELECT source_key, source_title, source_url, publication_date, methodology_note
        FROM data_sources
        WHERE id IN ({placeholders})
        ORDER BY id ASC
        """,
        unique_ids,
    )
    return [_row_to_citation(r) for r in rows]


def get_citation_for_table(table_name: str, fallback_key_hints: tuple[str, ...] = ()) -> Citation:
    """Resolve the primary citation for a table from its rows' source_id, or by source_key hints."""
    allowed_tables = {
        "local_authorities",
        "postcode_lad_lookup",
        "small_boat_daily",
        "irregular_demographics_quarterly",
        "asylum_pipeline_quarterly",
        "asylum_support_lad_quarterly",
        "hmo_registers",
        "local_crime_monthly",
        "fiscal_and_context_metrics",
    }
    if table_name in allowed_tables:
        rows = fetch_all(
            f"""
            SELECT DISTINCT ds.id, ds.source_key, ds.source_title, ds.source_url,
                   ds.publication_date, ds.methodology_note
            FROM {table_name} t
            JOIN data_sources ds ON ds.id = t.source_id
            ORDER BY ds.id ASC
            LIMIT 1
            """
        )
        if rows:
            return _row_to_citation(rows[0])

    for hint in fallback_key_hints:
        rows = fetch_all(
            """
            SELECT source_key, source_title, source_url, publication_date, methodology_note
            FROM data_sources
            WHERE LOWER(source_key) LIKE ?
            ORDER BY id ASC
            LIMIT 1
            """,
            (f"%{hint.lower()}%",),
        )
        if rows:
            return _row_to_citation(rows[0])

    any_rows = fetch_all(
        """
        SELECT source_key, source_title, source_url, publication_date, methodology_note
        FROM data_sources
        ORDER BY id ASC
        LIMIT 1
        """
    )
    if any_rows:
        return _row_to_citation(any_rows[0])

    return Citation(
        source_title="UK Official Government Statistics",
        source_url="https://www.gov.uk/search/research-and-statistics",
        publication_date=None,
        methodology_note="Official UK government statistical publication.",
    )


def deduplicate_citations(citations: Iterable[Citation]) -> list[Citation]:
    seen: set[tuple[str, str]] = set()
    result: list[Citation] = []
    for c in citations:
        key = (c.source_title, c.source_url)
        if key not in seen:
            seen.add(key)
            result.append(c)
    return result
