"""Pydantic v2 response schemas for the UK Migration, Housing & Local Impact Atlas API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class Citation(BaseModel):
    source_key: str | None = None
    source_title: str
    source_url: str
    publication_date: str | None = None
    methodology_note: str


class UnpublishedMetric(BaseModel):
    status: Literal["not_published"] = "not_published"
    badge: str = "Not Published in Official Records"
    reason: str
    metric_key: str | None = None
    metric_label: str | None = None


class HealthResponse(BaseModel):
    status: str
    database_mode: str
    councils_loaded: int
    sources_loaded: int


class DataSourceRecord(BaseModel):
    id: int
    source_key: str
    source_title: str
    source_url: str
    download_url: str | None = None
    file_sha256: str | None = None
    publication_date: str | None = None
    ingested_at: str | None = None
    row_count: int = 0
    methodology_note: str
    update_frequency: str | None = None


class SourcesResponse(BaseModel):
    sources: list[DataSourceRecord]
    unpublished_metrics: list[UnpublishedMetric]
    statistical_caveats: list[str]
    citations: list[Citation]


class SmallBoatDailyPoint(BaseModel):
    date: str
    daily_arrivals: int
    daily_boats: int
    prevented_crossings: int = 0


class SmallBoatsOverview(BaseModel):
    ytd_arrivals: int
    ytd_boats: int
    cumulative_arrivals: int
    latest_date: str | None = None
    daily_series: list[SmallBoatDailyPoint]
    citation: Citation


class LabelCountItem(BaseModel):
    label: str
    count: int
    share_pct: float


class DemographicsOverview(BaseModel):
    top_nationalities: list[LabelCountItem]
    age_brackets: list[LabelCountItem]
    sex_breakdown: list[LabelCountItem]
    entry_routes: list[LabelCountItem]
    unpublished_fields: list[UnpublishedMetric]
    citation: Citation


class AsylumPipelineQuarterPoint(BaseModel):
    quarter: str
    year: int
    quarter_num: int
    applications: int
    initial_grants: int
    initial_refusals: int
    backlog_awaiting_decision: int
    enforced_returns: int
    voluntary_returns: int


class AsylumPipelineOverview(BaseModel):
    latest_quarter: str | None = None
    total_backlog: int
    ytd_applications: int
    ytd_grants: int
    ytd_refusals: int
    ytd_enforced_returns: int
    ytd_voluntary_returns: int
    quarterly_series: list[AsylumPipelineQuarterPoint]
    citation: Citation


class FiscalAnnualPoint(BaseModel):
    year: int
    home_office_asylum_spend_gbp_m: float | None = None
    fcdo_oda_in_donor_refugee_gbp_m: float | None = None
    net_migration_total: float | None = None
    total_uk_population: float | None = None


class FiscalOverview(BaseModel):
    latest_year: int | None = None
    home_office_asylum_spend_gbp_m: float | None = None
    fcdo_oda_in_donor_refugee_gbp_m: float | None = None
    net_migration_total: float | None = None
    annual_series: list[FiscalAnnualPoint]
    unpublished_fields: list[UnpublishedMetric]
    citations: list[Citation]


class MapSummaryItem(BaseModel):
    lad_code: str
    lad_name: str
    region: str
    nation: str
    population: int
    centroid_lat: float | None = None
    centroid_lon: float | None = None
    boundary_geojson: dict[str, Any] | None = None
    asylum_support_total: int
    asylum_support_per_1000: float
    contingency_hotel_count: int
    dispersed_count: int
    hmo_count: int
    hmo_per_1000: float
    hmo_bed_capacity: int
    crime_rate_per_1000_latest_12m: float | None = None


class OverviewResponse(BaseModel):
    small_boats: SmallBoatsOverview
    demographics: DemographicsOverview
    asylum_pipeline: AsylumPipelineOverview
    fiscal: FiscalOverview
    map_summary: list[MapSummaryItem]
    citations: list[Citation]


class CouncilSearchItem(BaseModel):
    lad_code: str
    lad_name: str
    region: str
    nation: str
    population: int
    centroid_lat: float | None = None
    centroid_lon: float | None = None
    matched_postcode: str | None = None


class CouncilSearchResponse(BaseModel):
    query: str
    match_type: str
    results: list[CouncilSearchItem]
    citation: Citation


class CouncilIdentity(BaseModel):
    lad_code: str
    lad_name: str
    region: str
    nation: str
    centroid_lat: float | None = None
    centroid_lon: float | None = None
    boundary_geojson: dict[str, Any] | None = None
    population_year: int | None = None
    population: int


class AsylumSupportQuarterPoint(BaseModel):
    quarter: str
    year: int
    quarter_num: int
    contingency_hotel: int
    dispersed: int
    initial_accommodation: int
    subsistence_only: int
    total: int
    per_1000: float


class CouncilAsylumSupport(BaseModel):
    quarterly_history: list[AsylumSupportQuarterPoint]
    latest_contingency_hotel: int
    latest_dispersed: int
    latest_total: int
    latest_per_1000: float
    citation: Citation


class SampleHmoLicence(BaseModel):
    postcode: str | None = None
    licence_reference: str
    max_occupants: int | None = None
    max_households: int | None = None
    bedrooms: int | None = None
    issue_date: str | None = None
    expiry_date: str | None = None


class CouncilHousingHmo(BaseModel):
    licensed_hmo_count: int
    hmo_per_1000: float
    total_max_occupants: int
    total_bedrooms: int
    homelessness_owed_duty_per_1000: float | None = None
    temporary_accommodation_households: float | None = None
    sample_licences: list[SampleHmoLicence]
    gdpr_notice: str
    citations: list[Citation]


class LabelPctItem(BaseModel):
    label: str
    pct: float


class CouncilBaseline(BaseModel):
    census_2021_religion: list[LabelPctItem]
    census_2021_country_of_birth: list[LabelPctItem]
    imd_decile: int | float | UnpublishedMetric
    imd_score: float | UnpublishedMetric
    gp_patients_per_fte_doctor: float | UnpublishedMetric
    unpublished_metrics: list[UnpublishedMetric]
    citations: list[Citation]


class CouncilCrimeSummary(BaseModel):
    latest_12m_rate_per_1000: float | None = None
    national_12m_rate_per_1000: float | None = None
    available_quarters: list[str]
    citation: Citation


class CouncilDossierResponse(BaseModel):
    council: CouncilIdentity
    asylum_support: CouncilAsylumSupport
    housing_hmo: CouncilHousingHmo
    baseline: CouncilBaseline
    crime_summary: CouncilCrimeSummary
    citations: list[Citation]


class BeforeAfterWindowStats(BaseModel):
    before_local_rate_per_1000: float
    after_local_rate_per_1000: float
    local_pct_change: float | None = None
    before_regional_rate_per_1000: float
    after_regional_rate_per_1000: float
    regional_pct_change: float | None = None
    before_national_rate_per_1000: float
    after_national_rate_per_1000: float
    national_pct_change: float | None = None


class BeforeAfterCategoryRow(BeforeAfterWindowStats):
    crime_category: str


class BeforeAfterMonthlyPoint(BaseModel):
    year_month: str
    local_rate_per_1000: float
    regional_rate_per_1000: float
    national_rate_per_1000: float
    period: Literal["before", "after"]


class BeforeAfterAsylumContext(BaseModel):
    before_asylum_support_total: int | None = None
    after_asylum_support_total: int | None = None
    before_asylum_support_per_1000: float | None = None
    after_asylum_support_per_1000: float | None = None
    before_contingency_hotel: int | None = None
    after_contingency_hotel: int | None = None
    hmo_count: int
    hmo_per_1000: float


class BeforeAfterResponse(BaseModel):
    lad_code: str
    lad_name: str
    region: str
    nation: str
    population: int
    anchor_quarter: str
    window_months: int
    before_range: str
    after_range: str
    overall: BeforeAfterWindowStats
    by_category: list[BeforeAfterCategoryRow]
    monthly_series: list[BeforeAfterMonthlyPoint]
    asylum_context: BeforeAfterAsylumContext
    statistical_caveat: str
    citations: list[Citation]


class MonthlyCrimePoint(BaseModel):
    year_month: str
    rate_per_1000: float


class CompareCouncilItem(BaseModel):
    lad_code: str
    lad_name: str
    region: str
    nation: str
    population: int
    asylum_support_total: int
    asylum_support_per_1000: float
    contingency_hotel_count: int
    dispersed_count: int
    hmo_count: int
    hmo_per_1000: float
    hmo_bed_capacity: int
    crime_rate_per_1000_latest_12m: float | None = None
    homelessness_owed_duty_per_1000: float | None = None
    imd_decile: int | float | UnpublishedMetric
    imd_score: float | UnpublishedMetric
    gp_patients_per_fte_doctor: float | UnpublishedMetric
    asylum_trajectory: list[AsylumSupportQuarterPoint]
    crime_trajectory: list[MonthlyCrimePoint]


class CompareResponse(BaseModel):
    councils: list[CompareCouncilItem]
    missing_lads: list[str] = Field(default_factory=list)
    citations: list[Citation]


class ExportJsonResponse(BaseModel):
    dataset: str
    citations: list[Citation]
    row_count: int
    data: list[dict[str, Any]]


class CouncilsPageResponse(BaseModel):
    total: int
    limit: int
    offset: int
    nations: list[str]
    regions: list[str]
    items: list[MapSummaryItem]
    citations: list[Citation]


class ChoroplethFeatureProperties(BaseModel):
    lad_code: str
    lad_name: str
    region: str
    nation: str
    population: int
    centroid_lat: float | None = None
    centroid_lon: float | None = None
    value: float | None = None
    asylum_support_total: int
    asylum_support_per_1000: float
    contingency_hotel_count: int
    dispersed_count: int
    hmo_count: int
    hmo_per_1000: float
    crime_rate_per_1000_latest_12m: float | None = None


class ChoroplethFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    geometry: dict[str, Any] | None = None
    properties: ChoroplethFeatureProperties


class ChoroplethResponse(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    metric: str
    total_councils: int
    min_value: float
    max_value: float
    features: list[ChoroplethFeature]
    citations: list[Citation]


class CacheClearResponse(BaseModel):
    status: Literal["cleared"] = "cleared"
    timestamp: str
