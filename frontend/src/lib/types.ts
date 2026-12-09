export interface Citation {
  source_key?: string | null;
  source_title: string;
  source_url: string;
  download_url?: string | null;
  publication_date: string | null;
  methodology_note: string;
  update_frequency?: string | null;
  file_sha256?: string | null;
  ingested_at?: string | null;
  row_count?: number | null;
}

export interface UnpublishedMetric {
  status: "not_published";
  badge: string;
  reason: string;
  metric_key?: string | null;
  metric_label?: string | null;
}

export function isUnpublishedMetric(
  value: unknown
): value is UnpublishedMetric {
  return (
    typeof value === "object" &&
    value !== null &&
    "status" in value &&
    (value as { status?: unknown }).status === "not_published"
  );
}

export interface HealthResponse {
  status: string;
  database_mode: string;
  councils_loaded: number;
  sources_loaded: number;
}

export interface SourcesResponse {
  sources: Citation[];
  unpublished_metrics: UnpublishedMetric[];
  statistical_caveats: string[];
  citations?: Citation[];
}

export interface SmallBoatDailyPoint {
  date: string;
  daily_arrivals: number;
  daily_boats: number;
  prevented_crossings: number;
}

export interface BreakdownItem {
  label: string;
  count: number;
  share_pct: number;
}

export interface AsylumPipelineQuarterPoint {
  quarter: string;
  year: number;
  quarter_num: number;
  applications: number;
  initial_grants: number;
  initial_refusals: number;
  backlog_awaiting_decision: number;
  enforced_returns: number;
  voluntary_returns: number;
}

export interface FiscalAnnualPoint {
  year: number;
  home_office_asylum_spend_gbp_m: number | null;
  fcdo_oda_in_donor_refugee_gbp_m: number | null;
  net_migration_total: number | null;
  total_uk_population: number | null;
}

export interface MapSummaryCouncil {
  lad_code: string;
  lad_name: string;
  region: string;
  nation: string;
  population: number;
  centroid_lat: number | null;
  centroid_lon: number | null;
  boundary_geojson: Record<string, unknown> | string | null;
  asylum_support_total: number;
  asylum_support_per_1000: number;
  contingency_hotel_count: number;
  dispersed_count: number;
  hmo_count: number;
  hmo_per_1000: number;
  hmo_bed_capacity: number;
  crime_rate_per_1000_latest_12m: number | null;
}

export interface OverviewResponse {
  small_boats: {
    ytd_arrivals: number;
    ytd_boats: number;
    cumulative_arrivals: number;
    latest_date: string | null;
    daily_series: SmallBoatDailyPoint[];
    citation: Citation;
  };
  demographics: {
    top_nationalities: BreakdownItem[];
    age_brackets: BreakdownItem[];
    sex_breakdown: BreakdownItem[];
    entry_routes: BreakdownItem[];
    unpublished_fields: UnpublishedMetric[];
    citation: Citation;
  };
  asylum_pipeline: {
    latest_quarter: string | null;
    total_backlog: number;
    ytd_applications: number;
    ytd_grants: number;
    ytd_refusals: number;
    ytd_enforced_returns: number;
    ytd_voluntary_returns: number;
    quarterly_series: AsylumPipelineQuarterPoint[];
    citation: Citation;
  };
  fiscal: {
    latest_year: number | null;
    home_office_asylum_spend_gbp_m: number | null;
    fcdo_oda_in_donor_refugee_gbp_m: number | null;
    net_migration_total: number | null;
    annual_series: FiscalAnnualPoint[];
    unpublished_fields: UnpublishedMetric[];
    citations: Citation[];
  };
  map_summary: MapSummaryCouncil[];
  citations: Citation[];
}

export interface CouncilSearchItem {
  lad_code: string;
  lad_name: string;
  region: string;
  nation: string;
  population: number;
  centroid_lat?: number | null;
  centroid_lon?: number | null;
  matched_postcode?: string | null;
}

export interface CouncilSearchResponse {
  query: string;
  match_type: string;
  results: CouncilSearchItem[];
  citation: Citation;
}

export interface AsylumSupportQuarterPoint {
  quarter: string;
  year: number;
  quarter_num: number;
  contingency_hotel: number;
  dispersed: number;
  initial_accommodation: number;
  subsistence_only: number;
  total: number;
  per_1000: number;
}

export interface HmoSampleLicence {
  postcode: string | null;
  licence_reference: string;
  max_occupants: number | null;
  max_households: number | null;
  bedrooms: number | null;
  issue_date: string | null;
  expiry_date: string | null;
}

export interface CensusBreakdownItem {
  label: string;
  pct: number;
}

export interface CouncilDossierResponse {
  council: {
    lad_code: string;
    lad_name: string;
    region: string;
    nation: string;
    population: number;
    population_year: number | null;
    centroid_lat: number | null;
    centroid_lon: number | null;
    boundary_geojson?: Record<string, unknown> | string | null;
  };
  asylum_support: {
    quarterly_history: AsylumSupportQuarterPoint[];
    latest_contingency_hotel: number;
    latest_dispersed: number;
    latest_total: number;
    latest_per_1000: number;
    citation: Citation;
  };
  housing_hmo: {
    licensed_hmo_count: number;
    hmo_per_1000: number;
    total_max_occupants: number;
    total_bedrooms: number;
    homelessness_owed_duty_per_1000: number | null;
    temporary_accommodation_households: number | null;
    sample_licences: HmoSampleLicence[];
    gdpr_notice: string;
    citations: Citation[];
  };
  baseline: {
    census_2021_religion: CensusBreakdownItem[];
    census_2021_country_of_birth: CensusBreakdownItem[];
    imd_decile: number | UnpublishedMetric;
    imd_score: number | UnpublishedMetric;
    gp_patients_per_fte_doctor: number | UnpublishedMetric;
    unpublished_metrics: UnpublishedMetric[];
    citations: Citation[];
  };
  crime_summary: {
    latest_12m_rate_per_1000: number | null;
    national_12m_rate_per_1000: number | null;
    available_quarters: string[];
    citation: Citation;
  };
  citations?: Citation[];
}

export interface BeforeAfterWindowStats {
  before_local_rate_per_1000: number;
  after_local_rate_per_1000: number;
  local_pct_change: number | null;
  before_regional_rate_per_1000: number;
  after_regional_rate_per_1000: number;
  regional_pct_change: number | null;
  before_national_rate_per_1000: number;
  after_national_rate_per_1000: number;
  national_pct_change: number | null;
}

export interface BeforeAfterCategoryDelta extends BeforeAfterWindowStats {
  crime_category: string;
}

export interface BeforeAfterMonthlyPoint {
  year_month: string;
  local_rate_per_1000: number;
  regional_rate_per_1000: number;
  national_rate_per_1000: number;
  period: "before" | "after";
}

export interface BeforeAfterResponse {
  lad_code: string;
  lad_name: string;
  region: string;
  nation: string;
  population: number;
  anchor_quarter: string;
  window_months: number;
  before_range: string;
  after_range: string;
  overall: BeforeAfterWindowStats;
  by_category: BeforeAfterCategoryDelta[];
  monthly_series: BeforeAfterMonthlyPoint[];
  asylum_context: {
    before_asylum_support_total: number | null;
    after_asylum_support_total: number | null;
    before_asylum_support_per_1000: number | null;
    after_asylum_support_per_1000: number | null;
    before_contingency_hotel: number | null;
    after_contingency_hotel: number | null;
    hmo_count: number;
    hmo_per_1000: number;
  };
  statistical_caveat: string;
  citations: Citation[];
}

export interface MonthlyCrimePoint {
  year_month: string;
  rate_per_1000: number;
}

export interface CompareCouncilItem {
  lad_code: string;
  lad_name: string;
  region: string;
  nation: string;
  population: number;
  asylum_support_total: number;
  asylum_support_per_1000: number;
  contingency_hotel_count: number;
  dispersed_count: number;
  hmo_count: number;
  hmo_per_1000: number;
  hmo_bed_capacity: number;
  crime_rate_per_1000_latest_12m: number | null;
  homelessness_owed_duty_per_1000: number | null;
  imd_decile: number | UnpublishedMetric;
  imd_score: number | UnpublishedMetric;
  gp_patients_per_fte_doctor: number | UnpublishedMetric;
  asylum_trajectory: AsylumSupportQuarterPoint[];
  crime_trajectory: MonthlyCrimePoint[];
}

export interface CompareResponse {
  councils: CompareCouncilItem[];
  missing_lads: string[];
  citations: Citation[];
}

export type ChoroplethMetricParam =
  | "asylum_per_1000"
  | "hmo_per_1000"
  | "crime_per_1000";

export interface MapChoroplethFeatureProperties {
  lad_code: string;
  lad_name: string;
  region: string;
  nation: string;
  population: number;
  centroid_lat: number | null;
  centroid_lon: number | null;
  value: number;
  asylum_support_total: number;
  asylum_support_per_1000: number;
  contingency_hotel_count: number;
  dispersed_count: number;
  hmo_count: number;
  hmo_per_1000: number;
  crime_rate_per_1000_latest_12m: number | null;
}

export interface MapChoroplethFeature {
  type: "Feature";
  geometry: GeoJSON.Geometry | null;
  properties: MapChoroplethFeatureProperties;
}

export interface MapChoroplethResponse {
  type: "FeatureCollection";
  metric: string;
  total_councils: number;
  min_value: number;
  max_value: number;
  features: MapChoroplethFeature[];
  citations: Citation[];
}

export interface CouncilsPageParams {
  limit?: number;
  offset?: number;
  nation?: string;
  region?: string;
  q?: string;
  sort_by?: string;
  sort_dir?: "asc" | "desc";
}

export interface CouncilsPageResponse {
  total: number;
  limit: number;
  offset: number;
  nations: string[];
  regions: string[];
  items: MapSummaryCouncil[];
  citations: Citation[];
}
