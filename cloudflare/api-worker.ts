/**
 * Zero-dependency Cloudflare Workers + D1 API engine for the
 * UK Migration, Housing & Local Impact Atlas.
 *
 * Implements 100% response-schema parity with the FastAPI backend (`backend/app/`).
 */

import type { CloudflareApiEnv, D1Database } from "./d1-types";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface Citation {
  source_key: string | null;
  source_title: string;
  source_url: string;
  publication_date: string | null;
  methodology_note: string;
}

interface UnpublishedMetric {
  status: "not_published";
  badge: string;
  reason: string;
  metric_key: string | null;
  metric_label: string | null;
}

interface MapSummaryItem {
  lad_code: string;
  lad_name: string;
  region: string;
  nation: string;
  population: number;
  centroid_lat: number | null;
  centroid_lon: number | null;
  boundary_geojson: Record<string, unknown> | null;
  asylum_support_total: number;
  asylum_support_per_1000: number;
  contingency_hotel_count: number;
  dispersed_count: number;
  hmo_count: number;
  hmo_per_1000: number;
  hmo_bed_capacity: number;
  crime_rate_per_1000_latest_12m: number | null;
}

interface AsylumSupportQuarterPoint {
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

interface MonthlyCrimePoint {
  year_month: string;
  rate_per_1000: number;
}

interface CouncilSearchItem {
  lad_code: string;
  lad_name: string;
  region: string;
  nation: string;
  population: number;
  centroid_lat: number | null;
  centroid_lon: number | null;
  matched_postcode: string | null;
}

type DbRow = Record<string, unknown>;

// ---------------------------------------------------------------------------
// Constants: Unpublished Metrics, Caveats, GDPR Notice, Labels
// ---------------------------------------------------------------------------

const UNPUBLISHED_RELIGION_SMALL_BOATS: UnpublishedMetric = {
  status: "not_published",
  badge: "Not Published in Official Records",
  metric_key: "small_boat_arrivals_religion",
  metric_label: "Religion of Small Boat Arrivals",
  reason:
    "The Home Office does not collect or publish religious affiliation for " +
    "people detected crossing the English Channel in small boats (Irr_D01). " +
    "Local religious composition is shown separately from ONS Census 2021.",
};

const UNPUBLISHED_NHS_IMMIGRATION_STATUS: UnpublishedMetric = {
  status: "not_published",
  badge: "Not Published in Official Records",
  metric_key: "nhs_visits_by_immigration_status",
  metric_label: "Individual NHS Visits by Immigration Status",
  reason:
    "NHS England / NHS Digital does not publish patient-level GP or hospital " +
    "attendance counts disaggregated by immigration or asylum status. " +
    "Local primary-care capacity is contextualized using published GP patients " +
    "per FTE doctor ratios.",
};

const UNPUBLISHED_HOTEL_CONTRACT_INVOICES: UnpublishedMetric = {
  status: "not_published",
  badge: "Not Published in Official Records",
  metric_key: "per_hotel_commercial_invoices",
  metric_label: "Per-Hotel Commercial Contract Invoices",
  reason:
    "Individual asylum contingency hotel contracts and nightly room invoices " +
    "are commercially confidential and are not published by the Home Office. " +
    "National expenditure is reported via Home Office Annual Reports & Accounts " +
    "and FCDO Statistics on International Development.",
};

const UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND: UnpublishedMetric = {
  status: "not_published",
  badge: "Not Published in Official Records",
  metric_key: "english_imd_non_england",
  metric_label: "English Index of Multiple Deprivation (Scotland / Wales / NI)",
  reason:
    "The English Index of Multiple Deprivation (IMD) applies exclusively to " +
    "England. Scotland (SIMD), Wales (WIMD), and Northern Ireland (NIMDM) " +
    "publish separate national indices that are not directly comparable on " +
    "the English IMD scale.",
};

const UNPUBLISHED_GP_WORKFORCE_NON_ENGLAND: UnpublishedMetric = {
  status: "not_published",
  badge: "Not Published in Official Records",
  metric_key: "nhs_gp_workforce_non_england",
  metric_label: "NHS England GP Workforce Ratio (Non-England Council)",
  reason:
    "NHS England General Practice Workforce statistics cover England only; " +
    "devolved health boards in Scotland, Wales, and Northern Ireland publish " +
    "separate workforce series.",
};

const UNPUBLISHED_METRICS_CATALOG: UnpublishedMetric[] = [
  UNPUBLISHED_RELIGION_SMALL_BOATS,
  UNPUBLISHED_NHS_IMMIGRATION_STATUS,
  UNPUBLISHED_HOTEL_CONTRACT_INVOICES,
  UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND,
];

const STATISTICAL_CAVEATS: string[] = [
  "Correlation is not causation: changes in local recorded crime rates before " +
    "and after an anchor quarter may reflect national policing trends, seasonal " +
    "variation, recording-practice changes, or local socio-economic shifts rather " +
    "than any single housing or accommodation factor.",
  "All local authority metrics are normalized per 1,000 residents using ONS " +
    "mid-year population estimates so councils of different sizes can be compared " +
    "on a consistent per-capita basis.",
  "UK Police recorded crime data (data.police.uk) reflects offences reported to " +
    "and recorded by police forces; coverage and categorization can vary slightly " +
    "across forces and over time.",
  "HMO register entries are strictly redacted under UK GDPR: landlord names, " +
    "home addresses, email addresses, and telephone numbers are stripped prior to " +
    "database ingestion.",
  "Devolved nations (Scotland, Wales, Northern Ireland) maintain separate " +
    "deprivation indices and NHS workforce collections; English IMD scores are " +
    "never extrapolated or fabricated for non-England councils.",
];

const GDPR_HMO_NOTICE =
  "UK GDPR Redaction Active: Personal landlord names, licence-holder home " +
  "addresses, email addresses, and telephone numbers are permanently stripped " +
  "during ingestion. Only non-personal property licence attributes are displayed.";

const BEFORE_AFTER_STATISTICAL_CAVEAT =
  "Statistical Caveat — Correlation Does Not Imply Causation: This synchronized " +
  "before/after comparison overlays local authority recorded crime rates per 1,000 " +
  "residents against population-weighted regional and national baselines over the " +
  "exact same calendar months. Observed changes may be driven by seasonal effects, " +
  "broader regional/national crime trends, policing priorities, or local economic " +
  "conditions and cannot by themselves establish a causal link to asylum " +
  "accommodation or HMO density.";

const RELIGION_LABELS: Record<string, string> = {
  census2021_religion_christian_pct: "Christian",
  census2021_religion_no_religion_pct: "No religion",
  census2021_religion_muslim_pct: "Muslim",
  census2021_religion_hindu_pct: "Hindu",
  census2021_religion_sikh_pct: "Sikh",
  census2021_religion_jewish_pct: "Jewish",
  census2021_religion_buddhist_pct: "Buddhist",
  census2021_religion_other_pct: "Other",
  census2021_religion_not_answered_pct: "Not answered",
};

const VALID_SORT_FIELDS = new Set<string>([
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
]);

const METRIC_ALIASES: Record<string, { canonical: string; attr: keyof MapSummaryItem }> = {
  asylum_per_1000: { canonical: "asylum_per_1000", attr: "asylum_support_per_1000" },
  asylum_support_per_1000: { canonical: "asylum_per_1000", attr: "asylum_support_per_1000" },
  hmo_per_1000: { canonical: "hmo_per_1000", attr: "hmo_per_1000" },
  crime_per_1000: { canonical: "crime_per_1000", attr: "crime_rate_per_1000_latest_12m" },
  crime_rate_per_1000_latest_12m: { canonical: "crime_per_1000", attr: "crime_rate_per_1000_latest_12m" },
};

interface DatasetSpec {
  table: string;
  columns: string[];
  orderBy: string;
  hints: string[];
}

const DATASET_SPECS: Record<string, DatasetSpec> = {
  small_boats: {
    table: "small_boat_daily",
    columns: ["date", "daily_arrivals", "daily_boats", "prevented_crossings"],
    orderBy: "date ASC",
    hints: ["small_boat"],
  },
  irregular_demographics: {
    table: "irregular_demographics_quarterly",
    columns: ["year", "quarter", "nationality", "age_bracket", "sex", "entry_route", "count"],
    orderBy: "year ASC, quarter ASC, id ASC",
    hints: ["immigration"],
  },
  asylum_pipeline: {
    table: "asylum_pipeline_quarterly",
    columns: [
      "year",
      "quarter",
      "nationality",
      "applications",
      "initial_grants",
      "initial_refusals",
      "backlog_awaiting_decision",
      "enforced_returns",
      "voluntary_returns",
    ],
    orderBy: "year ASC, quarter ASC, id ASC",
    hints: ["immigration"],
  },
  asylum_support: {
    table: "asylum_support_lad_quarterly",
    columns: ["year", "quarter", "lad_code", "accommodation_type", "supported_count"],
    orderBy: "year ASC, quarter ASC, lad_code ASC",
    hints: ["immigration"],
  },
  hmo_registers: {
    table: "hmo_registers",
    columns: [
      "lad_code",
      "postcode",
      "licence_reference",
      "max_occupants",
      "max_households",
      "bedrooms",
      "issue_date",
      "expiry_date",
    ],
    orderBy: "lad_code ASC, licence_reference ASC",
    hints: ["hmo"],
  },
  local_crime: {
    table: "local_crime_monthly",
    columns: ["year_month", "lad_code", "crime_category", "incident_count", "rate_per_1000"],
    orderBy: "year_month ASC, lad_code ASC, crime_category ASC",
    hints: ["police", "crime"],
  },
  fiscal_and_context: {
    table: "fiscal_and_context_metrics",
    columns: ["year", "lad_code", "metric_key", "metric_value", "unit"],
    orderBy: "year ASC, metric_key ASC",
    hints: ["home_office", "fiscal"],
  },
  local_authorities: {
    table: "local_authorities",
    columns: [
      "lad_code",
      "lad_name",
      "region",
      "nation",
      "centroid_lat",
      "centroid_lon",
      "population_year",
      "population",
    ],
    orderBy: "lad_name ASC",
    hints: ["ons_geography", "geography"],
  },
};

// ---------------------------------------------------------------------------
// In-Memory Isolate TTL Cache
// ---------------------------------------------------------------------------

interface CacheEntry<T> {
  value: T;
  expiresAt: number;
}

const isolateCache = new Map<string, CacheEntry<unknown>>();
const DEFAULT_CACHE_TTL_MS = 300_000;

async function cached<T>(key: string, ttlMs: number, compute: () => Promise<T>): Promise<T> {
  const now = Date.now();
  const hit = isolateCache.get(key);
  if (hit && hit.expiresAt > now) {
    return hit.value as T;
  }
  const value = await compute();
  isolateCache.set(key, { value, expiresAt: now + ttlMs });
  return value;
}

export function clearIsolateCache(): void {
  isolateCache.clear();
}

// ---------------------------------------------------------------------------
// Math & Parsing Helpers
// ---------------------------------------------------------------------------

function num(val: unknown, fallback = 0): number {
  if (val === null || val === undefined || val === "") return fallback;
  const n = Number(val);
  return Number.isFinite(n) ? n : fallback;
}

function numOrNull(val: unknown): number | null {
  if (val === null || val === undefined || val === "") return null;
  const n = Number(val);
  return Number.isFinite(n) ? n : null;
}

function str(val: unknown, fallback = ""): string {
  if (val === null || val === undefined) return fallback;
  return String(val);
}

function strOrNull(val: unknown): string | null {
  if (val === null || val === undefined) return null;
  return String(val);
}

function roundTo(value: number, decimals: number): number {
  const factor = 10 ** decimals;
  return Math.round((value + Number.EPSILON) * factor) / factor;
}

function per1000(value: number, population: number): number {
  if (!population || population <= 0) return 0.0;
  return roundTo((value / population) * 1000.0, 4);
}

function pctChange(before: number, after: number): number | null {
  if (before === 0) return null;
  return roundTo(((after - before) / before) * 100.0, 2);
}

function parseGeoJson(raw: unknown): Record<string, unknown> | null {
  if (raw === null || raw === undefined) return null;
  if (typeof raw === "object" && !Array.isArray(raw)) {
    return raw as Record<string, unknown>;
  }
  if (typeof raw === "string") {
    try {
      const parsed: unknown = JSON.parse(raw);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        return parsed as Record<string, unknown>;
      }
    } catch {
      return null;
    }
  }
  return null;
}

function normalizePostcode(raw: string): string {
  return raw.trim().toUpperCase().replace(/\s+/g, "");
}

function extractOutcode(postcodeNorm: string): string | null {
  if (postcodeNorm.length >= 5) {
    return postcodeNorm.slice(0, -3);
  }
  if (postcodeNorm.length >= 2 && postcodeNorm.length <= 4 && /^[A-Z]{1,2}\d[A-Z\d]?$/.test(postcodeNorm)) {
    return postcodeNorm;
  }
  return null;
}

function looksLikeUkPostcode(postcodeNorm: string): boolean {
  return /^[A-Z]{1,2}\d[A-Z\d]?\d[A-Z]{2}$/.test(postcodeNorm);
}

function looksLikeUkOutcode(postcodeNorm: string): boolean {
  return /^[A-Z]{1,2}\d[A-Z\d]?$/.test(postcodeNorm);
}

function parseAnchorQuarter(anchorQuarter: string): { year: number; quarter: number } | null {
  const m = /^(\d{4})-Q([1-4])$/.exec(anchorQuarter.trim());
  if (!m) return null;
  return { year: Number(m[1]), quarter: Number(m[2]) };
}

function shiftMonth(year: number, month: number, deltaMonths: number): { year: number; month: number } {
  const total = year * 12 + (month - 1) + deltaMonths;
  const newYear = Math.floor(total / 12);
  const zeroMonth = ((total % 12) + 12) % 12;
  return { year: newYear, month: zeroMonth + 1 };
}

function formatYm(year: number, month: number): string {
  return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}`;
}

function buildBeforeAfterMonths(
  year: number,
  quarter: number,
  windowMonths: number
): { before: string[]; after: string[] } {
  const anchorMonth = (quarter - 1) * 3 + 1;
  const before: string[] = [];
  const after: string[] = [];
  for (let i = 0; i < windowMonths; i += 1) {
    const b = shiftMonth(year, anchorMonth, -windowMonths + i);
    before.push(formatYm(b.year, b.month));
    const a = shiftMonth(year, anchorMonth, i);
    after.push(formatYm(a.year, a.month));
  }
  return { before, after };
}

function sanitizeHeaderValue(value: string | null | undefined): string {
  if (!value) return "";
  return value.replace(/[\r\n]+/g, " ").replace(/\s+/g, " ").trim();
}

function escapeCsvCell(val: unknown): string {
  if (val === null || val === undefined) return "";
  const s = String(val);
  if (s.includes(",") || s.includes('"') || s.includes("\n") || s.includes("\r")) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

// ---------------------------------------------------------------------------
// D1 Query Helpers & Citations
// ---------------------------------------------------------------------------

async function queryAll(db: D1Database, sql: string, params: unknown[] = []): Promise<DbRow[]> {
  const stmt = params.length > 0 ? db.prepare(sql).bind(...params) : db.prepare(sql);
  const res = await stmt.all<DbRow>();
  return res.results ?? [];
}

async function queryOne(db: D1Database, sql: string, params: unknown[] = []): Promise<DbRow | null> {
  const stmt = params.length > 0 ? db.prepare(sql).bind(...params) : db.prepare(sql);
  const row = await stmt.first<DbRow>();
  return row ?? null;
}

function rowToCitation(row: DbRow): Citation {
  return {
    source_key: strOrNull(row.source_key),
    source_title: str(row.source_title),
    source_url: str(row.source_url),
    publication_date: strOrNull(row.publication_date),
    methodology_note: str(row.methodology_note),
  };
}

function deduplicateCitations(citations: Citation[]): Citation[] {
  const seen = new Set<string>();
  const out: Citation[] = [];
  for (const c of citations) {
    const key = `${c.source_title}||${c.source_url}`;
    if (!seen.has(key)) {
      seen.add(key);
      out.push(c);
    }
  }
  return out;
}

async function getCitationsByIds(db: D1Database, sourceIds: Array<number | null | undefined>): Promise<Citation[]> {
  const uniqueIds = Array.from(
    new Set(sourceIds.filter((id): id is number => typeof id === "number" && Number.isFinite(id)))
  ).sort((a, b) => a - b);
  if (uniqueIds.length === 0) return [];
  const placeholders = uniqueIds.map(() => "?").join(",");
  const rows = await queryAll(
    db,
    `SELECT source_key, source_title, source_url, publication_date, methodology_note
     FROM data_sources
     WHERE id IN (${placeholders})
     ORDER BY id ASC`,
    uniqueIds
  );
  return rows.map(rowToCitation);
}

const ALLOWED_CITATION_TABLES = new Set<string>([
  "local_authorities",
  "postcode_lad_lookup",
  "small_boat_daily",
  "irregular_demographics_quarterly",
  "asylum_pipeline_quarterly",
  "asylum_support_lad_quarterly",
  "hmo_registers",
  "local_crime_monthly",
  "fiscal_and_context_metrics",
]);

async function getCitationForTable(
  db: D1Database,
  tableName: string,
  fallbackKeyHints: string[] = []
): Promise<Citation> {
  if (ALLOWED_CITATION_TABLES.has(tableName)) {
    const rows = await queryAll(
      db,
      `SELECT DISTINCT ds.id, ds.source_key, ds.source_title, ds.source_url,
              ds.publication_date, ds.methodology_note
       FROM ${tableName} t
       JOIN data_sources ds ON ds.id = t.source_id
       ORDER BY ds.id ASC
       LIMIT 1`
    );
    if (rows.length > 0) return rowToCitation(rows[0]);
  }

  for (const hint of fallbackKeyHints) {
    const rows = await queryAll(
      db,
      `SELECT source_key, source_title, source_url, publication_date, methodology_note
       FROM data_sources
       WHERE LOWER(source_key) LIKE ?
       ORDER BY id ASC
       LIMIT 1`,
      [`%${hint.toLowerCase()}%`]
    );
    if (rows.length > 0) return rowToCitation(rows[0]);
  }

  const anyRows = await queryAll(
    db,
    `SELECT source_key, source_title, source_url, publication_date, methodology_note
     FROM data_sources
     ORDER BY id ASC
     LIMIT 1`
  );
  if (anyRows.length > 0) return rowToCitation(anyRows[0]);

  return {
    source_key: null,
    source_title: "UK Official Government Statistics",
    source_url: "https://www.gov.uk/search/research-and-statistics",
    publication_date: null,
    methodology_note: "Official UK government statistical publication.",
  };
}

// ---------------------------------------------------------------------------
// Shared Council Data Services
// ---------------------------------------------------------------------------

async function getCouncilRow(db: D1Database, ladCode: string): Promise<DbRow | null> {
  return queryOne(
    db,
    `SELECT lad_code, lad_name, region, nation, centroid_lat, centroid_lon,
            boundary_geojson, population_year, population, source_id
     FROM local_authorities
     WHERE UPPER(lad_code) = UPPER(?)`,
    [ladCode.trim()]
  );
}

async function buildMapSummary(
  db: D1Database,
  includeGeoJson: boolean
): Promise<{ items: MapSummaryItem[]; citations: Citation[] }> {
  const geoCol = includeGeoJson ? ", boundary_geojson" : "";
  const [councils, asylumRows, hmoRows, crimeRows] = await Promise.all([
    queryAll(
      db,
      `SELECT lad_code, lad_name, region, nation, centroid_lat, centroid_lon,
              population, source_id${geoCol}
       FROM local_authorities
       ORDER BY lad_name ASC`
    ),
    queryAll(
      db,
      `SELECT a.lad_code,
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
       GROUP BY a.lad_code`
    ),
    queryAll(
      db,
      `SELECT lad_code,
              COUNT(*) AS hmo_count,
              COALESCE(SUM(max_occupants), 0) AS bed_capacity,
              MIN(source_id) AS source_id
       FROM hmo_registers
       GROUP BY lad_code`
    ),
    queryAll(
      db,
      `SELECT lad_code, year_month, SUM(incident_count) AS incidents, MIN(source_id) AS source_id
       FROM local_crime_monthly
       GROUP BY lad_code, year_month
       ORDER BY lad_code ASC, year_month DESC`
    ),
  ]);

  const sourceIds: Array<number | null> = [];
  const asylumByLad = new Map<string, { total: number; hotel: number; dispersed: number }>();
  for (const r of asylumRows) {
    asylumByLad.set(str(r.lad_code), {
      total: num(r.total_supported),
      hotel: num(r.hotel_count),
      dispersed: num(r.dispersed_count),
    });
    sourceIds.push(numOrNull(r.source_id));
  }

  const hmoByLad = new Map<string, { hmo_count: number; bed_capacity: number }>();
  for (const r of hmoRows) {
    hmoByLad.set(str(r.lad_code), {
      hmo_count: num(r.hmo_count),
      bed_capacity: num(r.bed_capacity),
    });
    sourceIds.push(numOrNull(r.source_id));
  }

  const crimeMonthsByLad = new Map<string, number[]>();
  for (const r of crimeRows) {
    const lad = str(r.lad_code);
    let arr = crimeMonthsByLad.get(lad);
    if (!arr) {
      arr = [];
      crimeMonthsByLad.set(lad, arr);
    }
    if (arr.length < 12) {
      arr.push(num(r.incidents));
    }
    sourceIds.push(numOrNull(r.source_id));
  }

  const items: MapSummaryItem[] = [];
  for (const c of councils) {
    const lad = str(c.lad_code);
    const pop = num(c.population);
    sourceIds.push(numOrNull(c.source_id));

    const asylum = asylumByLad.get(lad);
    const asylumTotal = asylum ? asylum.total : 0;
    const hotelCnt = asylum ? asylum.hotel : 0;
    const dispersedCnt = asylum ? asylum.dispersed : 0;

    const hmo = hmoByLad.get(lad) ?? { hmo_count: 0, bed_capacity: 0 };
    const crimeList = crimeMonthsByLad.get(lad);
    const crime12m =
      crimeList && crimeList.length > 0
        ? per1000(
            crimeList.reduce((acc, v) => acc + v, 0),
            pop
          )
        : null;

    items.push({
      lad_code: lad,
      lad_name: str(c.lad_name),
      region: str(c.region),
      nation: str(c.nation),
      population: pop,
      centroid_lat: numOrNull(c.centroid_lat),
      centroid_lon: numOrNull(c.centroid_lon),
      boundary_geojson: includeGeoJson ? parseGeoJson(c.boundary_geojson) : null,
      asylum_support_total: asylumTotal,
      asylum_support_per_1000: per1000(asylumTotal, pop),
      contingency_hotel_count: hotelCnt,
      dispersed_count: dispersedCnt,
      hmo_count: hmo.hmo_count,
      hmo_per_1000: per1000(hmo.hmo_count, pop),
      hmo_bed_capacity: hmo.bed_capacity,
      crime_rate_per_1000_latest_12m: crime12m,
    });
  }

  const citations = deduplicateCitations(await getCitationsByIds(db, sourceIds));
  return { items, citations };
}

async function getCouncilAsylumHistory(
  db: D1Database,
  ladCode: string,
  population: number
): Promise<{ history: AsylumSupportQuarterPoint[]; sourceIds: number[] }> {
  const rows = await queryAll(
    db,
    `SELECT year, quarter, accommodation_type, supported_count, source_id
     FROM asylum_support_lad_quarterly
     WHERE lad_code = ?
     ORDER BY year ASC, quarter ASC`,
    [ladCode]
  );

  const byQuarter = new Map<
    string,
    {
      year: number;
      quarter: number;
      contingency_hotel: number;
      dispersed: number;
      initial_accommodation: number;
      subsistence_only: number;
    }
  >();
  const sourceIds: number[] = [];

  for (const row of rows) {
    const year = num(row.year);
    const q = num(row.quarter);
    const key = `${year}-${q}`;
    let bucket = byQuarter.get(key);
    if (!bucket) {
      bucket = {
        year,
        quarter: q,
        contingency_hotel: 0,
        dispersed: 0,
        initial_accommodation: 0,
        subsistence_only: 0,
      };
      byQuarter.set(key, bucket);
    }
    const accType = str(row.accommodation_type);
    const cnt = num(row.supported_count);
    if (accType === "contingency_hotel") bucket.contingency_hotel += cnt;
    else if (accType === "dispersed") bucket.dispersed += cnt;
    else if (accType === "initial_accommodation") bucket.initial_accommodation += cnt;
    else if (accType === "subsistence_only") bucket.subsistence_only += cnt;

    const sid = numOrNull(row.source_id);
    if (sid !== null) sourceIds.push(sid);
  }

  const sorted = Array.from(byQuarter.values()).sort((a, b) =>
    a.year !== b.year ? a.year - b.year : a.quarter - b.quarter
  );

  const history: AsylumSupportQuarterPoint[] = sorted.map((b) => {
    const total =
      b.contingency_hotel + b.dispersed + b.initial_accommodation + b.subsistence_only;
    return {
      quarter: `${b.year}-Q${b.quarter}`,
      year: b.year,
      quarter_num: b.quarter,
      contingency_hotel: b.contingency_hotel,
      dispersed: b.dispersed,
      initial_accommodation: b.initial_accommodation,
      subsistence_only: b.subsistence_only,
      total,
      per_1000: per1000(total, population),
    };
  });

  return { history, sourceIds };
}

async function getCouncilHmoStats(
  db: D1Database,
  ladCode: string,
  population: number
): Promise<{
  stats: {
    licensed_hmo_count: number;
    hmo_per_1000: number;
    total_max_occupants: number;
    total_bedrooms: number;
  };
  sourceIds: number[];
}> {
  const [agg, srcRows] = await Promise.all([
    queryOne(
      db,
      `SELECT COUNT(*) AS hmo_count,
              COALESCE(SUM(max_occupants), 0) AS total_max_occupants,
              COALESCE(SUM(bedrooms), 0) AS total_bedrooms
       FROM hmo_registers
       WHERE lad_code = ?`,
      [ladCode]
    ),
    queryAll(
      db,
      `SELECT DISTINCT source_id FROM hmo_registers WHERE lad_code = ? AND source_id IS NOT NULL`,
      [ladCode]
    ),
  ]);
  const hmoCount = num(agg?.hmo_count);
  return {
    stats: {
      licensed_hmo_count: hmoCount,
      hmo_per_1000: per1000(hmoCount, population),
      total_max_occupants: num(agg?.total_max_occupants),
      total_bedrooms: num(agg?.total_bedrooms),
    },
    sourceIds: srcRows.map((r) => num(r.source_id)),
  };
}

async function getCouncilContextMetrics(
  db: D1Database,
  ladCode: string
): Promise<{ metrics: Record<string, number>; sourceIds: number[] }> {
  const rows = await queryAll(
    db,
    `SELECT year, metric_key, metric_value, source_id
     FROM fiscal_and_context_metrics
     WHERE lad_code = ?
     ORDER BY year ASC`,
    [ladCode]
  );
  const metrics: Record<string, number> = {};
  const sourceIds: number[] = [];
  for (const r of rows) {
    const val = numOrNull(r.metric_value);
    if (val !== null) {
      metrics[str(r.metric_key)] = val;
    }
    const sid = numOrNull(r.source_id);
    if (sid !== null) sourceIds.push(sid);
  }
  return { metrics, sourceIds };
}

async function buildCouncilBaseline(
  db: D1Database,
  nation: string,
  metrics: Record<string, number>,
  metricSourceIds: number[]
) {
  const religionItems: Array<{ label: string; pct: number }> = [];
  for (const [key, label] of Object.entries(RELIGION_LABELS)) {
    if (key in metrics) {
      religionItems.push({ label, pct: roundTo(metrics[key], 2) });
    }
  }
  religionItems.sort((a, b) => b.pct - a.pct);

  const cobItems: Array<{ label: string; pct: number }> = [];
  if ("census2021_uk_born_pct" in metrics) {
    cobItems.push({ label: "UK born", pct: roundTo(metrics.census2021_uk_born_pct, 2) });
  }
  if ("census2021_non_uk_born_pct" in metrics) {
    cobItems.push({ label: "Non-UK born", pct: roundTo(metrics.census2021_non_uk_born_pct, 2) });
  }

  const isEngland = nation.trim().toLowerCase() === "england";
  const unpublished: UnpublishedMetric[] = [UNPUBLISHED_NHS_IMMIGRATION_STATUS];

  let imdDecile: number | UnpublishedMetric;
  if (isEngland && "imd_decile" in metrics) {
    imdDecile = Math.round(metrics.imd_decile);
  } else {
    imdDecile = UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND;
    if (!unpublished.includes(UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND)) {
      unpublished.push(UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND);
    }
  }

  let imdScore: number | UnpublishedMetric;
  if (isEngland && "imd_score" in metrics) {
    imdScore = roundTo(metrics.imd_score, 2);
  } else {
    imdScore = UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND;
    if (!unpublished.includes(UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND)) {
      unpublished.push(UNPUBLISHED_ENGLISH_IMD_NON_ENGLAND);
    }
  }

  let gpRatio: number | UnpublishedMetric;
  if ("gp_patients_per_fte_doctor" in metrics) {
    gpRatio = roundTo(metrics.gp_patients_per_fte_doctor, 1);
  } else {
    gpRatio = UNPUBLISHED_GP_WORKFORCE_NON_ENGLAND;
    unpublished.push(UNPUBLISHED_GP_WORKFORCE_NON_ENGLAND);
  }

  const citations = deduplicateCitations(await getCitationsByIds(db, metricSourceIds));
  return {
    census_2021_religion: religionItems,
    census_2021_country_of_birth: cobItems,
    imd_decile: imdDecile,
    imd_score: imdScore,
    gp_patients_per_fte_doctor: gpRatio,
    unpublished_metrics: unpublished,
    citations,
  };
}

async function getCouncilMonthlyCrime(
  db: D1Database,
  ladCode: string,
  population: number
): Promise<{ series: MonthlyCrimePoint[]; sourceIds: number[] }> {
  const rows = await queryAll(
    db,
    `SELECT year_month, SUM(incident_count) AS total_incidents, MIN(source_id) AS source_id
     FROM local_crime_monthly
     WHERE lad_code = ?
     GROUP BY year_month
     ORDER BY year_month ASC`,
    [ladCode]
  );
  const series: MonthlyCrimePoint[] = [];
  const sourceIds: number[] = [];
  for (const r of rows) {
    series.push({
      year_month: str(r.year_month),
      rate_per_1000: per1000(num(r.total_incidents), population),
    });
    const sid = numOrNull(r.source_id);
    if (sid !== null) sourceIds.push(sid);
  }
  return { series, sourceIds };
}

async function getLatest12mCrimeRate(
  db: D1Database,
  ladCode: string,
  population: number
): Promise<number | null> {
  const rows = await queryAll(
    db,
    `SELECT year_month, SUM(incident_count) AS total_incidents
     FROM local_crime_monthly
     WHERE lad_code = ?
     GROUP BY year_month
     ORDER BY year_month DESC
     LIMIT 12`,
    [ladCode]
  );
  if (rows.length === 0) return null;
  const totalIncidents = rows.reduce((acc, r) => acc + num(r.total_incidents), 0);
  return per1000(totalIncidents, population);
}

async function getNationalLatest12mCrimeRate(db: D1Database): Promise<number | null> {
  const monthRows = await queryAll(
    db,
    `SELECT DISTINCT year_month FROM local_crime_monthly ORDER BY year_month DESC LIMIT 12`
  );
  if (monthRows.length === 0) return null;
  const months = monthRows.map((r) => str(r.year_month));
  const placeholders = months.map(() => "?").join(",");
  const [agg, popRow] = await Promise.all([
    queryOne(
      db,
      `SELECT SUM(incident_count) AS total_incidents
       FROM local_crime_monthly
       WHERE year_month IN (${placeholders})`,
      months
    ),
    queryOne(
      db,
      `SELECT SUM(la.population) AS total_pop
       FROM local_authorities la
       WHERE la.lad_code IN (
           SELECT DISTINCT lad_code FROM local_crime_monthly WHERE year_month IN (${placeholders})
       )`,
      months
    ),
  ]);
  const totalPop = num(popRow?.total_pop);
  if (!totalPop) return null;
  return per1000(num(agg?.total_incidents), totalPop);
}

// ---------------------------------------------------------------------------
// Postcode Lookup Helpers (Local D1 + Optional postcodes.io Fallback)
// ---------------------------------------------------------------------------

async function fetchJsonWithTimeout(url: string, timeoutMs = 2000): Promise<Record<string, unknown> | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const resp = await fetch(url, { signal: controller.signal });
    if (!resp.ok) return null;
    const data: unknown = await resp.json();
    if (data && typeof data === "object" && !Array.isArray(data)) {
      return data as Record<string, unknown>;
    }
    return null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

async function lookupPostcodesIo(postcodeNorm: string): Promise<string | null> {
  const payload = await fetchJsonWithTimeout(
    `https://api.postcodes.io/postcodes/${encodeURIComponent(postcodeNorm)}`,
    2000
  );
  const result = payload?.result as Record<string, unknown> | undefined;
  const codes = result?.codes as Record<string, unknown> | undefined;
  const adminDistrict = codes?.admin_district;
  return typeof adminDistrict === "string" && adminDistrict ? adminDistrict : null;
}

async function lookupPostcodesIoOutcode(db: D1Database, outcode: string): Promise<string[]> {
  const payload = await fetchJsonWithTimeout(
    `https://api.postcodes.io/outcodes/${encodeURIComponent(outcode)}`,
    2000
  );
  const result = payload?.result as Record<string, unknown> | undefined;
  const codes = result?.codes as Record<string, unknown> | undefined;
  const adminDistricts = codes?.admin_district;
  if (Array.isArray(adminDistricts)) {
    return adminDistricts.filter((c): c is string => typeof c === "string" && c.length > 0);
  }
  if (typeof adminDistricts === "string" && adminDistricts) {
    return [adminDistricts];
  }
  const names = result?.admin_district;
  if (Array.isArray(names) && names.length > 0) {
    const validNames = names.filter((n): n is string => typeof n === "string" && n.length > 0);
    if (validNames.length > 0) {
      const placeholders = validNames.map(() => "?").join(",");
      const rows = await queryAll(
        db,
        `SELECT lad_code FROM local_authorities WHERE lad_name IN (${placeholders})`,
        validNames
      );
      return rows.map((r) => str(r.lad_code));
    }
  }
  return [];
}

async function resolveLocalPostcodeLads(
  db: D1Database,
  norm: string
): Promise<{ matchType: string | null; rows: DbRow[]; matchedPostcode: string | null }> {
  const exactPc = await queryAll(
    db,
    `SELECT la.lad_code, la.lad_name, la.region, la.nation, la.population,
            la.centroid_lat, la.centroid_lon, p.postcode_norm
     FROM postcode_lad_lookup p
     JOIN local_authorities la ON la.lad_code = p.lad_code
     WHERE UPPER(p.postcode_norm) = ?`,
    [norm]
  );
  if (exactPc.length > 0) {
    return {
      matchType: "postcode_exact",
      rows: exactPc,
      matchedPostcode: str(exactPc[0].postcode_norm),
    };
  }

  const outcode = extractOutcode(norm);
  if (outcode) {
    const outcodeExact = await queryAll(
      db,
      `SELECT DISTINCT la.lad_code, la.lad_name, la.region, la.nation, la.population,
              la.centroid_lat, la.centroid_lon, p.postcode_norm
       FROM postcode_lad_lookup p
       JOIN local_authorities la ON la.lad_code = p.lad_code
       WHERE UPPER(p.postcode_norm) = ?
       ORDER BY la.lad_name ASC`,
      [outcode]
    );
    if (outcodeExact.length > 0) {
      return { matchType: "postcode_outcode", rows: outcodeExact, matchedPostcode: outcode };
    }

    const fullLen = outcode.length + 3;
    const outcodeFull = await queryAll(
      db,
      `SELECT DISTINCT la.lad_code, la.lad_name, la.region, la.nation, la.population,
              la.centroid_lat, la.centroid_lon, p.postcode_norm
       FROM postcode_lad_lookup p
       JOIN local_authorities la ON la.lad_code = p.lad_code
       WHERE UPPER(p.postcode_norm) LIKE ?
         AND LENGTH(p.postcode_norm) = ?
       ORDER BY la.lad_name ASC`,
      [`${outcode}%`, fullLen]
    );
    if (outcodeFull.length > 0) {
      return { matchType: "postcode_outcode", rows: outcodeFull, matchedPostcode: outcode };
    }
  }

  return { matchType: null, rows: [], matchedPostcode: null };
}

function rowToSearchItem(row: DbRow, matchedPostcode: string | null = null): CouncilSearchItem {
  return {
    lad_code: str(row.lad_code),
    lad_name: str(row.lad_name),
    region: str(row.region),
    nation: str(row.nation),
    population: num(row.population),
    centroid_lat: numOrNull(row.centroid_lat),
    centroid_lon: numOrNull(row.centroid_lon),
    matched_postcode: matchedPostcode,
  };
}

// ---------------------------------------------------------------------------
// Response / CORS Helpers
// ---------------------------------------------------------------------------

function buildCorsHeaders(request: Request, env?: Partial<CloudflareApiEnv>): Record<string, string> {
  const origin = request.headers.get("Origin");
  const rawAllowed = env?.CORS_ORIGINS;
  let allowOrigin = "*";
  if (rawAllowed && rawAllowed.trim().length > 0) {
    const allowed = rawAllowed
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (origin && allowed.includes(origin)) {
      allowOrigin = origin;
    } else if (allowed.length > 0) {
      allowOrigin = allowed[0];
    }
  } else if (origin) {
    allowOrigin = origin;
  }

  return {
    "Access-Control-Allow-Origin": allowOrigin,
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, X-Admin-Token",
    "Access-Control-Expose-Headers":
      "X-Source-Title, X-Source-Url, X-Publication-Date, Content-Disposition",
  };
}

function jsonResponse(
  body: unknown,
  status: number,
  corsHeaders: Record<string, string>,
  extraHeaders: Record<string, string> = {}
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      ...corsHeaders,
      ...extraHeaders,
    },
  });
}

// ---------------------------------------------------------------------------
// Endpoint Handlers
// ---------------------------------------------------------------------------

async function handleHealth(db: D1Database, cors: Record<string, string>): Promise<Response> {
  const [councilsRow, sourcesRow] = await Promise.all([
    queryOne(db, "SELECT COUNT(*) AS cnt FROM local_authorities"),
    queryOne(db, "SELECT COUNT(*) AS cnt FROM data_sources"),
  ]);
  return jsonResponse(
    {
      status: "ok",
      database_mode: "cloudflare-d1",
      councils_loaded: num(councilsRow?.cnt),
      sources_loaded: num(sourcesRow?.cnt),
    },
    200,
    cors,
    { "Cache-Control": "no-store" }
  );
}

async function handleSources(
  db: D1Database,
  ttlMs: number,
  cors: Record<string, string>
): Promise<Response> {
  const payload = await cached("sources:v1", ttlMs, async () => {
    const rows = await queryAll(
      db,
      `SELECT id, source_key, source_title, source_url, download_url,
              file_sha256, publication_date, ingested_at, row_count,
              methodology_note, update_frequency
       FROM data_sources
       ORDER BY id ASC`
    );
    const sources = rows.map((r) => ({
      id: num(r.id),
      source_key: str(r.source_key),
      source_title: str(r.source_title),
      source_url: str(r.source_url),
      download_url: strOrNull(r.download_url),
      file_sha256: strOrNull(r.file_sha256),
      publication_date: strOrNull(r.publication_date),
      ingested_at: strOrNull(r.ingested_at),
      row_count: num(r.row_count),
      methodology_note: str(r.methodology_note),
      update_frequency: strOrNull(r.update_frequency),
    }));
    const citations: Citation[] = sources.map((s) => ({
      source_key: s.source_key,
      source_title: s.source_title,
      source_url: s.source_url,
      publication_date: s.publication_date,
      methodology_note: s.methodology_note,
    }));
    return {
      sources,
      unpublished_metrics: UNPUBLISHED_METRICS_CATALOG,
      statistical_caveats: STATISTICAL_CAVEATS,
      citations,
    };
  });

  return jsonResponse(payload, 200, cors, { "Cache-Control": "public, max-age=300" });
}

function toLabelCounts(counts: Map<string, number>, limit?: number) {
  let total = 0;
  for (const v of counts.values()) total += v;
  const denom = total || 1;
  let ordered = Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);
  if (limit !== undefined) ordered = ordered.slice(0, limit);
  return ordered.map(([label, count]) => ({
    label,
    count,
    share_pct: roundTo((count / denom) * 100.0, 2),
  }));
}

async function handleOverview(
  db: D1Database,
  ttlMs: number,
  cors: Record<string, string>
): Promise<Response> {
  const payload = await cached("overview:v1", ttlMs, async () => {
    const [sbRows, demoRows, pipeRows, fiscalRows, summaryIndex] = await Promise.all([
      queryAll(
        db,
        `SELECT date, daily_arrivals, daily_boats, prevented_crossings, source_id
         FROM small_boat_daily
         ORDER BY date ASC`
      ),
      queryAll(
        db,
        `SELECT nationality, age_bracket, sex, entry_route, count, source_id
         FROM irregular_demographics_quarterly`
      ),
      queryAll(
        db,
        `SELECT year, quarter,
                SUM(applications) AS applications,
                SUM(initial_grants) AS initial_grants,
                SUM(initial_refusals) AS initial_refusals,
                SUM(backlog_awaiting_decision) AS backlog_awaiting_decision,
                SUM(enforced_returns) AS enforced_returns,
                SUM(voluntary_returns) AS voluntary_returns
         FROM asylum_pipeline_quarterly
         GROUP BY year, quarter
         ORDER BY year ASC, quarter ASC`
      ),
      queryAll(
        db,
        `SELECT year, metric_key, metric_value, source_id
         FROM fiscal_and_context_metrics
         WHERE lad_code IS NULL
         ORDER BY year ASC`
      ),
      cached("council_summary_index:v1", ttlMs, () => buildMapSummary(db, false)),
    ]);

    // 1. Small boats
    const dailySeries = sbRows.map((r) => ({
      date: str(r.date),
      daily_arrivals: num(r.daily_arrivals),
      daily_boats: num(r.daily_boats),
      prevented_crossings: num(r.prevented_crossings),
    }));
    const latestDate = dailySeries.length > 0 ? dailySeries[dailySeries.length - 1].date : null;
    const latestYearPrefix = latestDate ? latestDate.slice(0, 4) : "";
    let ytdArrivals = 0;
    let ytdBoats = 0;
    let cumulativeArrivals = 0;
    for (const p of dailySeries) {
      cumulativeArrivals += p.daily_arrivals;
      if (latestYearPrefix && p.date.startsWith(latestYearPrefix)) {
        ytdArrivals += p.daily_arrivals;
        ytdBoats += p.daily_boats;
      }
    }
    const sbCitation = await getCitationForTable(db, "small_boat_daily", ["small_boat"]);

    // 2. Demographics
    const natCounts = new Map<string, number>();
    const ageCounts = new Map<string, number>();
    const sexCounts = new Map<string, number>();
    const routeCounts = new Map<string, number>();
    for (const r of demoRows) {
      const cnt = num(r.count);
      const nat = strOrNull(r.nationality);
      const age = strOrNull(r.age_bracket);
      const sex = strOrNull(r.sex);
      const route = strOrNull(r.entry_route);
      if (nat) natCounts.set(nat, (natCounts.get(nat) ?? 0) + cnt);
      if (age) ageCounts.set(age, (ageCounts.get(age) ?? 0) + cnt);
      if (sex) sexCounts.set(sex, (sexCounts.get(sex) ?? 0) + cnt);
      if (route) routeCounts.set(route, (routeCounts.get(route) ?? 0) + cnt);
    }
    const demoCitation = await getCitationForTable(db, "irregular_demographics_quarterly", [
      "immigration",
    ]);

    // 3. Asylum pipeline
    const quarterlySeries = pipeRows.map((r) => ({
      quarter: `${num(r.year)}-Q${num(r.quarter)}`,
      year: num(r.year),
      quarter_num: num(r.quarter),
      applications: num(r.applications),
      initial_grants: num(r.initial_grants),
      initial_refusals: num(r.initial_refusals),
      backlog_awaiting_decision: num(r.backlog_awaiting_decision),
      enforced_returns: num(r.enforced_returns),
      voluntary_returns: num(r.voluntary_returns),
    }));
    const latestPipe = quarterlySeries.length > 0 ? quarterlySeries[quarterlySeries.length - 1] : null;
    const latestPipeYear = latestPipe ? latestPipe.year : null;
    const ytdRows =
      latestPipeYear !== null ? quarterlySeries.filter((p) => p.year === latestPipeYear) : [];
    const pipeCitation = await getCitationForTable(db, "asylum_pipeline_quarterly", ["immigration"]);

    // 4. Fiscal
    const byYear = new Map<number, Record<string, number>>();
    const fiscalSourceIds: Array<number | null> = [];
    for (const r of fiscalRows) {
      const yr = num(r.year);
      let vals = byYear.get(yr);
      if (!vals) {
        vals = {};
        byYear.set(yr, vals);
      }
      const val = numOrNull(r.metric_value);
      if (val !== null) vals[str(r.metric_key)] = val;
      fiscalSourceIds.push(numOrNull(r.source_id));
    }
    const annualSeries = Array.from(byYear.entries())
      .sort((a, b) => a[0] - b[0])
      .map(([yr, vals]) => ({
        year: yr,
        home_office_asylum_spend_gbp_m:
          "home_office_asylum_spend_gbp_m" in vals ? vals.home_office_asylum_spend_gbp_m : null,
        fcdo_oda_in_donor_refugee_gbp_m:
          "fcdo_oda_in_donor_refugee_gbp_m" in vals ? vals.fcdo_oda_in_donor_refugee_gbp_m : null,
        net_migration_total: "net_migration_total" in vals ? vals.net_migration_total : null,
        total_uk_population: "total_uk_population" in vals ? vals.total_uk_population : null,
      }));
    const latestFiscalYear = annualSeries.length > 0 ? annualSeries[annualSeries.length - 1].year : null;
    const latestNonNull = (
      attr: "home_office_asylum_spend_gbp_m" | "fcdo_oda_in_donor_refugee_gbp_m" | "net_migration_total"
    ): number | null => {
      for (let i = annualSeries.length - 1; i >= 0; i -= 1) {
        if (annualSeries[i][attr] !== null) return annualSeries[i][attr];
      }
      return null;
    };
    let fiscalCitations = deduplicateCitations(await getCitationsByIds(db, fiscalSourceIds));
    if (fiscalCitations.length === 0) {
      fiscalCitations = [
        await getCitationForTable(db, "fiscal_and_context_metrics", ["home_office", "fiscal"]),
      ];
    }

    const allCitations = deduplicateCitations([
      sbCitation,
      demoCitation,
      pipeCitation,
      ...fiscalCitations,
      ...summaryIndex.citations,
    ]);

    return {
      small_boats: {
        ytd_arrivals: ytdArrivals,
        ytd_boats: ytdBoats,
        cumulative_arrivals: cumulativeArrivals,
        latest_date: latestDate,
        daily_series: dailySeries,
        citation: sbCitation,
      },
      demographics: {
        top_nationalities: toLabelCounts(natCounts, 10),
        age_brackets: toLabelCounts(ageCounts),
        sex_breakdown: toLabelCounts(sexCounts),
        entry_routes: toLabelCounts(routeCounts),
        unpublished_fields: [UNPUBLISHED_RELIGION_SMALL_BOATS],
        citation: demoCitation,
      },
      asylum_pipeline: {
        latest_quarter: latestPipe ? latestPipe.quarter : null,
        total_backlog: latestPipe ? latestPipe.backlog_awaiting_decision : 0,
        ytd_applications: ytdRows.reduce((s, p) => s + p.applications, 0),
        ytd_grants: ytdRows.reduce((s, p) => s + p.initial_grants, 0),
        ytd_refusals: ytdRows.reduce((s, p) => s + p.initial_refusals, 0),
        ytd_enforced_returns: ytdRows.reduce((s, p) => s + p.enforced_returns, 0),
        ytd_voluntary_returns: ytdRows.reduce((s, p) => s + p.voluntary_returns, 0),
        quarterly_series: quarterlySeries,
        citation: pipeCitation,
      },
      fiscal: {
        latest_year: latestFiscalYear,
        home_office_asylum_spend_gbp_m: latestNonNull("home_office_asylum_spend_gbp_m"),
        fcdo_oda_in_donor_refugee_gbp_m: latestNonNull("fcdo_oda_in_donor_refugee_gbp_m"),
        net_migration_total: latestNonNull("net_migration_total"),
        annual_series: annualSeries,
        unpublished_fields: [UNPUBLISHED_HOTEL_CONTRACT_INVOICES],
        citations: fiscalCitations,
      },
      map_summary: summaryIndex.items,
      citations: allCitations,
    };
  });

  return jsonResponse(payload, 200, cors, { "Cache-Control": "public, max-age=300" });
}

async function handleCouncilsPage(
  db: D1Database,
  url: URL,
  ttlMs: number,
  cors: Record<string, string>
): Promise<Response> {
  const limitRaw = url.searchParams.get("limit");
  const offsetRaw = url.searchParams.get("offset");
  const limit = limitRaw !== null ? Number(limitRaw) : 50;
  const offset = offsetRaw !== null ? Number(offsetRaw) : 0;

  if (!Number.isInteger(limit) || limit < 1 || limit > 500) {
    return jsonResponse({ detail: "limit must be an integer between 1 and 500." }, 422, cors);
  }
  if (!Number.isInteger(offset) || offset < 0) {
    return jsonResponse({ detail: "offset must be a non-negative integer." }, 422, cors);
  }

  const nation = url.searchParams.get("nation");
  const region = url.searchParams.get("region");
  const q = url.searchParams.get("q");
  const sortBy = url.searchParams.get("sort_by") || "asylum_support_per_1000";
  const sortDirRaw = (url.searchParams.get("sort_dir") || "desc").toLowerCase();
  if (sortDirRaw !== "asc" && sortDirRaw !== "desc") {
    return jsonResponse({ detail: "sort_dir must be 'asc' or 'desc'." }, 422, cors);
  }

  const summaryIndex = await cached("council_summary_index:v1", ttlMs, () =>
    buildMapSummary(db, false)
  );
  const allItems = summaryIndex.items;
  const nations = Array.from(new Set(allItems.map((i) => i.nation).filter(Boolean))).sort();
  const regions = Array.from(new Set(allItems.map((i) => i.region).filter(Boolean))).sort();

  let filtered = allItems;

  if (nation && nation.trim() && nation.trim().toLowerCase() !== "all") {
    const nTarget = nation.trim().toLowerCase();
    filtered = filtered.filter((i) => i.nation.toLowerCase() === nTarget);
  }
  if (region && region.trim() && region.trim().toLowerCase() !== "all") {
    const rTarget = region.trim().toLowerCase();
    filtered = filtered.filter((i) => i.region.toLowerCase() === rTarget);
  }

  if (q && q.trim()) {
    const query = q.trim();
    const qLower = query.toLowerCase();
    const norm = normalizePostcode(query);
    const postcodeLads = new Set<string>();

    const localPc = await resolveLocalPostcodeLads(db, norm);
    for (const r of localPc.rows) {
      postcodeLads.add(str(r.lad_code).toUpperCase());
    }
    if (postcodeLads.size === 0 && looksLikeUkPostcode(norm)) {
      const remoteLad = await lookupPostcodesIo(norm);
      if (remoteLad) postcodeLads.add(remoteLad.toUpperCase());
    } else if (postcodeLads.size === 0 && looksLikeUkOutcode(norm)) {
      const remoteLads = await lookupPostcodesIoOutcode(db, norm);
      for (const rl of remoteLads) postcodeLads.add(rl.toUpperCase());
    }

    filtered = filtered.filter(
      (i) =>
        i.lad_name.toLowerCase().includes(qLower) ||
        i.lad_code.toLowerCase().includes(qLower) ||
        i.region.toLowerCase().includes(qLower) ||
        postcodeLads.has(i.lad_code.toUpperCase())
    );
  }

  const resolvedSort = (
    VALID_SORT_FIELDS.has(sortBy) ? sortBy : "asylum_support_per_1000"
  ) as keyof MapSummaryItem;
  const reverse = sortDirRaw === "desc";

  const nonNull = filtered.filter((i) => i[resolvedSort] !== null && i[resolvedSort] !== undefined);
  const nulls = filtered.filter((i) => i[resolvedSort] === null || i[resolvedSort] === undefined);

  nonNull.sort((a, b) => {
    const av = a[resolvedSort];
    const bv = b[resolvedSort];
    let cmp = 0;
    if (typeof av === "string" && typeof bv === "string") {
      cmp = av.toLowerCase().localeCompare(bv.toLowerCase());
    } else {
      cmp = Number(av) - Number(bv);
    }
    return reverse ? -cmp : cmp;
  });

  const ordered = [...nonNull, ...nulls];
  const pageItems = ordered.slice(offset, offset + limit);

  return jsonResponse(
    {
      total: ordered.length,
      limit,
      offset,
      nations,
      regions,
      items: pageItems,
      citations: summaryIndex.citations,
    },
    200,
    cors,
    { "Cache-Control": "public, max-age=120" }
  );
}

async function handleCouncilsSearch(
  db: D1Database,
  url: URL,
  cors: Record<string, string>
): Promise<Response> {
  const query = (url.searchParams.get("q") || "").trim();
  const citation = await getCitationForTable(db, "local_authorities", [
    "ons_geography",
    "geography",
    "postcode",
  ]);

  if (!query) {
    const rows = await queryAll(
      db,
      `SELECT lad_code, lad_name, region, nation, population, centroid_lat, centroid_lon
       FROM local_authorities
       ORDER BY lad_name ASC`
    );
    return jsonResponse(
      {
        query: "",
        match_type: "all",
        results: rows.map((r) => rowToSearchItem(r)),
        citation,
      },
      200,
      cors
    );
  }

  const norm = normalizePostcode(query);

  // 1. Exact LAD code
  const exactLad = await queryAll(
    db,
    `SELECT lad_code, lad_name, region, nation, population, centroid_lat, centroid_lon
     FROM local_authorities
     WHERE UPPER(lad_code) = ?`,
    [norm]
  );
  if (exactLad.length > 0) {
    return jsonResponse(
      {
        query,
        match_type: "lad_code",
        results: exactLad.map((r) => rowToSearchItem(r)),
        citation,
      },
      200,
      cors
    );
  }

  // 2 & 3. Local postcode / outcode match
  const localPc = await resolveLocalPostcodeLads(db, norm);
  if (localPc.matchType && localPc.rows.length > 0) {
    const seen = new Set<string>();
    const deduped: CouncilSearchItem[] = [];
    for (const r of localPc.rows) {
      const lad = str(r.lad_code);
      if (!seen.has(lad)) {
        seen.add(lad);
        deduped.push(rowToSearchItem(r, localPc.matchedPostcode));
      }
    }
    return jsonResponse(
      {
        query,
        match_type: localPc.matchType,
        results: deduped,
        citation,
      },
      200,
      cors
    );
  }

  // 4. Name / region / partial LAD match
  const likePattern = `%${query.toLowerCase()}%`;
  const nameRows = await queryAll(
    db,
    `SELECT lad_code, lad_name, region, nation, population, centroid_lat, centroid_lon
     FROM local_authorities
     WHERE LOWER(lad_name) LIKE ?
        OR LOWER(lad_code) LIKE ?
        OR LOWER(region) LIKE ?
     ORDER BY lad_name ASC`,
    [likePattern, likePattern, likePattern]
  );
  if (nameRows.length > 0) {
    return jsonResponse(
      {
        query,
        match_type: "name",
        results: nameRows.map((r) => rowToSearchItem(r)),
        citation,
      },
      200,
      cors
    );
  }

  // 5. Optional postcodes.io fallback
  if (looksLikeUkPostcode(norm)) {
    const remoteLad = await lookupPostcodesIo(norm);
    if (remoteLad) {
      const remoteRow = await getCouncilRow(db, remoteLad);
      if (remoteRow) {
        return jsonResponse(
          {
            query,
            match_type: "postcodes_io",
            results: [rowToSearchItem(remoteRow, norm)],
            citation,
          },
          200,
          cors
        );
      }
    }
  } else if (looksLikeUkOutcode(norm)) {
    const remoteLads = await lookupPostcodesIoOutcode(db, norm);
    if (remoteLads.length > 0) {
      const results: CouncilSearchItem[] = [];
      const seen = new Set<string>();
      for (const rlad of remoteLads) {
        if (!seen.has(rlad)) {
          seen.add(rlad);
          const remoteRow = await getCouncilRow(db, rlad);
          if (remoteRow) results.push(rowToSearchItem(remoteRow, norm));
        }
      }
      if (results.length > 0) {
        return jsonResponse(
          {
            query,
            match_type: "postcodes_io_outcode",
            results,
            citation,
          },
          200,
          cors
        );
      }
    }
  }

  return jsonResponse(
    {
      query,
      match_type: looksLikeUkOutcode(norm) ? "postcode_not_found" : "none",
      results: [],
      citation,
    },
    200,
    cors
  );
}

async function handleCouncilDossier(
  db: D1Database,
  ladCode: string,
  cors: Record<string, string>
): Promise<Response> {
  const row = await getCouncilRow(db, ladCode);
  if (!row) {
    return jsonResponse({ detail: `Local authority '${ladCode}' not found.` }, 404, cors);
  }

  const canonicalLad = str(row.lad_code);
  const population = num(row.population);

  const council = {
    lad_code: canonicalLad,
    lad_name: str(row.lad_name),
    region: str(row.region),
    nation: str(row.nation),
    centroid_lat: numOrNull(row.centroid_lat),
    centroid_lon: numOrNull(row.centroid_lon),
    boundary_geojson: parseGeoJson(row.boundary_geojson),
    population_year: numOrNull(row.population_year),
    population,
  };

  const [
    asylumData,
    contextData,
    hmoData,
    sampleRows,
    homelessSrcRows,
    latest12m,
    national12m,
    monthRows,
    crimeCitation,
    laCitations,
  ] = await Promise.all([
    getCouncilAsylumHistory(db, canonicalLad, population),
    getCouncilContextMetrics(db, canonicalLad),
    getCouncilHmoStats(db, canonicalLad, population),
    queryAll(
      db,
      `SELECT postcode, licence_reference, max_occupants, max_households,
              bedrooms, issue_date, expiry_date
       FROM hmo_registers
       WHERE lad_code = ?
       ORDER BY issue_date DESC, licence_reference ASC
       LIMIT 25`,
      [canonicalLad]
    ),
    queryAll(
      db,
      `SELECT DISTINCT source_id
       FROM fiscal_and_context_metrics
       WHERE lad_code = ?
         AND metric_key IN ('homelessness_owed_duty_per_1000', 'temporary_accommodation_households')
         AND source_id IS NOT NULL`,
      [canonicalLad]
    ),
    getLatest12mCrimeRate(db, canonicalLad, population),
    getNationalLatest12mCrimeRate(db),
    queryAll(
      db,
      `SELECT DISTINCT year_month
       FROM local_crime_monthly
       WHERE lad_code = ?
       ORDER BY year_month ASC`,
      [canonicalLad]
    ),
    getCitationForTable(db, "local_crime_monthly", ["police", "crime"]),
    getCitationsByIds(db, [numOrNull(row.source_id)]),
  ]);

  const latestAsylum =
    asylumData.history.length > 0 ? asylumData.history[asylumData.history.length - 1] : null;
  const asylumCitations = await getCitationsByIds(db, asylumData.sourceIds);
  const asylumCitation =
    asylumCitations.length > 0
      ? asylumCitations[0]
      : await getCitationForTable(db, "asylum_support_lad_quarterly", ["immigration"]);

  const asylumSupport = {
    quarterly_history: asylumData.history,
    latest_contingency_hotel: latestAsylum ? latestAsylum.contingency_hotel : 0,
    latest_dispersed: latestAsylum ? latestAsylum.dispersed : 0,
    latest_total: latestAsylum ? latestAsylum.total : 0,
    latest_per_1000: latestAsylum ? latestAsylum.per_1000 : 0.0,
    citation: asylumCitation,
  };

  const sampleLicences = sampleRows.map((r) => ({
    postcode: strOrNull(r.postcode),
    licence_reference: str(r.licence_reference),
    max_occupants: numOrNull(r.max_occupants),
    max_households: numOrNull(r.max_households),
    bedrooms: numOrNull(r.bedrooms),
    issue_date: strOrNull(r.issue_date),
    expiry_date: strOrNull(r.expiry_date),
  }));

  let housingCitations = deduplicateCitations([
    ...(await getCitationsByIds(db, hmoData.sourceIds)),
    ...(await getCitationsByIds(
      db,
      homelessSrcRows.map((r) => num(r.source_id))
    )),
  ]);
  if (housingCitations.length === 0) {
    housingCitations = [await getCitationForTable(db, "hmo_registers", ["hmo"])];
  }

  const housingHmo = {
    licensed_hmo_count: hmoData.stats.licensed_hmo_count,
    hmo_per_1000: hmoData.stats.hmo_per_1000,
    total_max_occupants: hmoData.stats.total_max_occupants,
    total_bedrooms: hmoData.stats.total_bedrooms,
    homelessness_owed_duty_per_1000:
      "homelessness_owed_duty_per_1000" in contextData.metrics
        ? roundTo(contextData.metrics.homelessness_owed_duty_per_1000, 2)
        : null,
    temporary_accommodation_households:
      "temporary_accommodation_households" in contextData.metrics
        ? roundTo(contextData.metrics.temporary_accommodation_households, 1)
        : null,
    sample_licences: sampleLicences,
    gdpr_notice: GDPR_HMO_NOTICE,
    citations: housingCitations,
  };

  const baseline = await buildCouncilBaseline(
    db,
    council.nation,
    contextData.metrics,
    contextData.sourceIds
  );

  const quartersSet: string[] = [];
  const seenQ = new Set<string>();
  for (const mr of monthRows) {
    const ym = str(mr.year_month);
    if (ym.length >= 7 && ym.includes("-")) {
      const yr = ym.slice(0, 4);
      const mo = Number(ym.slice(5, 7));
      const qLabel = `${yr}-Q${Math.floor((mo - 1) / 3) + 1}`;
      if (!seenQ.has(qLabel)) {
        seenQ.add(qLabel);
        quartersSet.push(qLabel);
      }
    }
  }

  const crimeSummary = {
    latest_12m_rate_per_1000: latest12m,
    national_12m_rate_per_1000: national12m,
    available_quarters: quartersSet,
    citation: crimeCitation,
  };

  const allCitations = deduplicateCitations([
    ...laCitations,
    asylumSupport.citation,
    ...housingHmo.citations,
    ...baseline.citations,
    crimeSummary.citation,
  ]);

  return jsonResponse(
    {
      council,
      asylum_support: asylumSupport,
      housing_hmo: housingHmo,
      baseline,
      crime_summary: crimeSummary,
      citations: allCitations,
    },
    200,
    cors,
    { "Cache-Control": "public, max-age=180" }
  );
}

async function handleBeforeAfter(
  db: D1Database,
  ladCode: string,
  url: URL,
  cors: Record<string, string>
): Promise<Response> {
  const anchorQuarter = (url.searchParams.get("anchor_quarter") || "").trim();
  const parsedQ = parseAnchorQuarter(anchorQuarter);
  if (!parsedQ) {
    return jsonResponse(
      { detail: "anchor_quarter must match 'YYYY-Qn' (e.g. '2023-Q3')." },
      422,
      cors
    );
  }

  const wmRaw = url.searchParams.get("window_months");
  const windowMonths = wmRaw !== null ? Number(wmRaw) : 12;
  if (!Number.isInteger(windowMonths) || windowMonths < 3 || windowMonths > 24) {
    return jsonResponse(
      { detail: "window_months must be an integer between 3 and 24." },
      422,
      cors
    );
  }

  const council = await getCouncilRow(db, ladCode);
  if (!council) {
    return jsonResponse({ detail: `Local authority '${ladCode}' not found.` }, 404, cors);
  }

  const canonicalLad = str(council.lad_code);
  const region = str(council.region);
  const population = num(council.population);

  const { before: beforeMonths, after: afterMonths } = buildBeforeAfterMonths(
    parsedQ.year,
    parsedQ.quarter,
    windowMonths
  );
  const allMonths = [...beforeMonths, ...afterMonths];
  const beforeSet = new Set(beforeMonths);

  const placeholders = allMonths.map(() => "?").join(",");
  const [crimeRows, asylumData, hmoData] = await Promise.all([
    queryAll(
      db,
      `SELECT c.year_month, c.lad_code, c.crime_category, c.incident_count,
              c.source_id, la.region, la.population
       FROM local_crime_monthly c
       JOIN local_authorities la ON la.lad_code = c.lad_code
       WHERE c.year_month IN (${placeholders})`,
      allMonths
    ),
    getCouncilAsylumHistory(db, canonicalLad, population),
    getCouncilHmoStats(db, canonicalLad, population),
  ]);

  const regionalPopsByMonth = new Map<string, Map<string, number>>();
  const nationalPopsByMonth = new Map<string, Map<string, number>>();
  const localMonthlyInc = new Map<string, number>();
  const regionalMonthlyInc = new Map<string, number>();
  const nationalMonthlyInc = new Map<string, number>();

  const categories = new Set<string>();
  const localCatMonth = new Map<string, number>();
  const regionalCatMonth = new Map<string, number>();
  const nationalCatMonth = new Map<string, number>();
  const sourceIds: Array<number | null> = [];

  for (const r of crimeRows) {
    const ym = str(r.year_month);
    const rLad = str(r.lad_code);
    const rRegion = str(r.region);
    const rPop = num(r.population);
    const cat = str(r.crime_category);
    const inc = num(r.incident_count);
    const catKey = `${cat}||${ym}`;

    categories.add(cat);
    let natMap = nationalPopsByMonth.get(ym);
    if (!natMap) {
      natMap = new Map<string, number>();
      nationalPopsByMonth.set(ym, natMap);
    }
    natMap.set(rLad, rPop);
    nationalMonthlyInc.set(ym, (nationalMonthlyInc.get(ym) ?? 0) + inc);
    nationalCatMonth.set(catKey, (nationalCatMonth.get(catKey) ?? 0) + inc);

    if (rRegion === region) {
      let regMap = regionalPopsByMonth.get(ym);
      if (!regMap) {
        regMap = new Map<string, number>();
        regionalPopsByMonth.set(ym, regMap);
      }
      regMap.set(rLad, rPop);
      regionalMonthlyInc.set(ym, (regionalMonthlyInc.get(ym) ?? 0) + inc);
      regionalCatMonth.set(catKey, (regionalCatMonth.get(catKey) ?? 0) + inc);
    }

    if (rLad === canonicalLad) {
      localMonthlyInc.set(ym, (localMonthlyInc.get(ym) ?? 0) + inc);
      localCatMonth.set(catKey, (localCatMonth.get(catKey) ?? 0) + inc);
    }

    sourceIds.push(numOrNull(r.source_id));
  }

  const monthlyRate = (incidents: number, popMap: Map<string, number> | undefined): number => {
    if (!popMap) return 0.0;
    let totalPop = 0;
    for (const p of popMap.values()) totalPop += p;
    return per1000(incidents, totalPop);
  };

  const monthlySeries = allMonths.map((ym) => ({
    year_month: ym,
    local_rate_per_1000: per1000(localMonthlyInc.get(ym) ?? 0, population),
    regional_rate_per_1000: monthlyRate(
      regionalMonthlyInc.get(ym) ?? 0,
      regionalPopsByMonth.get(ym)
    ),
    national_rate_per_1000: monthlyRate(
      nationalMonthlyInc.get(ym) ?? 0,
      nationalPopsByMonth.get(ym)
    ),
    period: beforeSet.has(ym) ? ("before" as const) : ("after" as const),
  }));

  const windowSum = (months: string[], fn: (ym: string) => number): number => {
    let total = 0;
    for (const ym of months) total += fn(ym);
    return roundTo(total, 4);
  };

  const beforeLocal = windowSum(beforeMonths, (ym) =>
    per1000(localMonthlyInc.get(ym) ?? 0, population)
  );
  const afterLocal = windowSum(afterMonths, (ym) =>
    per1000(localMonthlyInc.get(ym) ?? 0, population)
  );
  const beforeReg = windowSum(beforeMonths, (ym) =>
    monthlyRate(regionalMonthlyInc.get(ym) ?? 0, regionalPopsByMonth.get(ym))
  );
  const afterReg = windowSum(afterMonths, (ym) =>
    monthlyRate(regionalMonthlyInc.get(ym) ?? 0, regionalPopsByMonth.get(ym))
  );
  const beforeNat = windowSum(beforeMonths, (ym) =>
    monthlyRate(nationalMonthlyInc.get(ym) ?? 0, nationalPopsByMonth.get(ym))
  );
  const afterNat = windowSum(afterMonths, (ym) =>
    monthlyRate(nationalMonthlyInc.get(ym) ?? 0, nationalPopsByMonth.get(ym))
  );

  const overall = {
    before_local_rate_per_1000: beforeLocal,
    after_local_rate_per_1000: afterLocal,
    local_pct_change: pctChange(beforeLocal, afterLocal),
    before_regional_rate_per_1000: beforeReg,
    after_regional_rate_per_1000: afterReg,
    regional_pct_change: pctChange(beforeReg, afterReg),
    before_national_rate_per_1000: beforeNat,
    after_national_rate_per_1000: afterNat,
    national_pct_change: pctChange(beforeNat, afterNat),
  };

  const byCategory = Array.from(categories)
    .sort()
    .map((cat) => {
      const bLoc = windowSum(beforeMonths, (ym) =>
        per1000(localCatMonth.get(`${cat}||${ym}`) ?? 0, population)
      );
      const aLoc = windowSum(afterMonths, (ym) =>
        per1000(localCatMonth.get(`${cat}||${ym}`) ?? 0, population)
      );
      const bReg = windowSum(beforeMonths, (ym) =>
        monthlyRate(regionalCatMonth.get(`${cat}||${ym}`) ?? 0, regionalPopsByMonth.get(ym))
      );
      const aReg = windowSum(afterMonths, (ym) =>
        monthlyRate(regionalCatMonth.get(`${cat}||${ym}`) ?? 0, regionalPopsByMonth.get(ym))
      );
      const bNat = windowSum(beforeMonths, (ym) =>
        monthlyRate(nationalCatMonth.get(`${cat}||${ym}`) ?? 0, nationalPopsByMonth.get(ym))
      );
      const aNat = windowSum(afterMonths, (ym) =>
        monthlyRate(nationalCatMonth.get(`${cat}||${ym}`) ?? 0, nationalPopsByMonth.get(ym))
      );
      return {
        crime_category: cat,
        before_local_rate_per_1000: bLoc,
        after_local_rate_per_1000: aLoc,
        local_pct_change: pctChange(bLoc, aLoc),
        before_regional_rate_per_1000: bReg,
        after_regional_rate_per_1000: aReg,
        regional_pct_change: pctChange(bReg, aReg),
        before_national_rate_per_1000: bNat,
        after_national_rate_per_1000: aNat,
        national_pct_change: pctChange(bNat, aNat),
      };
    });

  const beforeAsylumPts = asylumData.history.filter(
    (p) => p.year < parsedQ.year || (p.year === parsedQ.year && p.quarter_num < parsedQ.quarter)
  );
  const afterAsylumPts = asylumData.history.filter(
    (p) => p.year > parsedQ.year || (p.year === parsedQ.year && p.quarter_num >= parsedQ.quarter)
  );
  const beforePt =
    beforeAsylumPts.length > 0 ? beforeAsylumPts[beforeAsylumPts.length - 1] : null;
  const afterPt = afterAsylumPts.length > 0 ? afterAsylumPts[afterAsylumPts.length - 1] : null;

  const asylumContext = {
    before_asylum_support_total: beforePt ? beforePt.total : null,
    after_asylum_support_total: afterPt ? afterPt.total : null,
    before_asylum_support_per_1000: beforePt ? beforePt.per_1000 : null,
    after_asylum_support_per_1000: afterPt ? afterPt.per_1000 : null,
    before_contingency_hotel: beforePt ? beforePt.contingency_hotel : null,
    after_contingency_hotel: afterPt ? afterPt.contingency_hotel : null,
    hmo_count: hmoData.stats.licensed_hmo_count,
    hmo_per_1000: hmoData.stats.hmo_per_1000,
  };

  let citations = deduplicateCitations([
    ...(await getCitationsByIds(db, sourceIds)),
    ...(await getCitationsByIds(db, asylumData.sourceIds)),
    ...(await getCitationsByIds(db, hmoData.sourceIds)),
  ]);
  if (citations.length === 0) {
    citations = [await getCitationForTable(db, "local_crime_monthly", ["police", "crime"])];
  }

  return jsonResponse(
    {
      lad_code: canonicalLad,
      lad_name: str(council.lad_name),
      region,
      nation: str(council.nation),
      population,
      anchor_quarter: anchorQuarter,
      window_months: windowMonths,
      before_range: `${beforeMonths[0]} to ${beforeMonths[beforeMonths.length - 1]}`,
      after_range: `${afterMonths[0]} to ${afterMonths[afterMonths.length - 1]}`,
      overall,
      by_category: byCategory,
      monthly_series: monthlySeries,
      asylum_context: asylumContext,
      statistical_caveat: BEFORE_AFTER_STATISTICAL_CAVEAT,
      citations,
    },
    200,
    cors,
    { "Cache-Control": "public, max-age=180" }
  );
}

async function handleCompare(
  db: D1Database,
  url: URL,
  cors: Record<string, string>
): Promise<Response> {
  const ladsParam = url.searchParams.get("lads") || "";
  const rawCodes = ladsParam
    .split(",")
    .map((c) => c.trim().toUpperCase())
    .filter(Boolean);
  const uniqueCodes: string[] = [];
  for (const code of rawCodes) {
    if (!uniqueCodes.includes(code)) uniqueCodes.push(code);
  }

  if (uniqueCodes.length === 0) {
    return jsonResponse(
      { detail: "At least one LAD code must be provided in 'lads'." },
      422,
      cors
    );
  }
  if (uniqueCodes.length > 4) {
    return jsonResponse({ detail: "At most 4 LAD codes may be compared at once." }, 422, cors);
  }

  const councils: Record<string, unknown>[] = [];
  const missingLads: string[] = [];
  const allSourceIds: Array<number | null> = [];

  for (const code of uniqueCodes) {
    const row = await getCouncilRow(db, code);
    if (!row) {
      missingLads.push(code);
      continue;
    }

    const canonicalLad = str(row.lad_code);
    const population = num(row.population);
    allSourceIds.push(numOrNull(row.source_id));

    const [asylumData, hmoData, contextData, crimeData, latestCrime] = await Promise.all([
      getCouncilAsylumHistory(db, canonicalLad, population),
      getCouncilHmoStats(db, canonicalLad, population),
      getCouncilContextMetrics(db, canonicalLad),
      getCouncilMonthlyCrime(db, canonicalLad, population),
      getLatest12mCrimeRate(db, canonicalLad, population),
    ]);

    allSourceIds.push(
      ...asylumData.sourceIds,
      ...hmoData.sourceIds,
      ...contextData.sourceIds,
      ...crimeData.sourceIds
    );
    const latestAsylum =
      asylumData.history.length > 0 ? asylumData.history[asylumData.history.length - 1] : null;
    const baseline = await buildCouncilBaseline(
      db,
      str(row.nation),
      contextData.metrics,
      contextData.sourceIds
    );

    councils.push({
      lad_code: canonicalLad,
      lad_name: str(row.lad_name),
      region: str(row.region),
      nation: str(row.nation),
      population,
      asylum_support_total: latestAsylum ? latestAsylum.total : 0,
      asylum_support_per_1000: latestAsylum ? latestAsylum.per_1000 : 0.0,
      contingency_hotel_count: latestAsylum ? latestAsylum.contingency_hotel : 0,
      dispersed_count: latestAsylum ? latestAsylum.dispersed : 0,
      hmo_count: hmoData.stats.licensed_hmo_count,
      hmo_per_1000: hmoData.stats.hmo_per_1000,
      hmo_bed_capacity: hmoData.stats.total_max_occupants,
      crime_rate_per_1000_latest_12m: latestCrime,
      homelessness_owed_duty_per_1000:
        "homelessness_owed_duty_per_1000" in contextData.metrics
          ? roundTo(contextData.metrics.homelessness_owed_duty_per_1000, 2)
          : null,
      imd_decile: baseline.imd_decile,
      imd_score: baseline.imd_score,
      gp_patients_per_fte_doctor: baseline.gp_patients_per_fte_doctor,
      asylum_trajectory: asylumData.history,
      crime_trajectory: crimeData.series,
    });
  }

  let citations = deduplicateCitations(await getCitationsByIds(db, allSourceIds));
  if (citations.length === 0) {
    citations = [await getCitationForTable(db, "local_authorities", ["ons_geography"])];
  }

  return jsonResponse({ councils, missing_lads: missingLads, citations }, 200, cors, {
    "Cache-Control": "public, max-age=180",
  });
}

async function handleMapChoropleth(
  db: D1Database,
  url: URL,
  ttlMs: number,
  cors: Record<string, string>
): Promise<Response> {
  const metricParam = (url.searchParams.get("metric") || "asylum_per_1000").trim().toLowerCase();
  const resolved = METRIC_ALIASES[metricParam];
  if (!resolved) {
    return jsonResponse(
      {
        detail: `Invalid metric '${metricParam}'. Supported metrics: asylum_per_1000, hmo_per_1000, crime_per_1000.`,
      },
      422,
      cors
    );
  }

  const payload = await cached(`map:choropleth:${resolved.canonical}:v1`, ttlMs, async () => {
    const summaryWithGeo = await cached("map_summary_with_geojson:v1", ttlMs, () =>
      buildMapSummary(db, true)
    );

    const values: number[] = [];
    const features = summaryWithGeo.items.map((item) => {
      const rawVal = item[resolved.attr];
      const val = typeof rawVal === "number" ? rawVal : null;
      if (val !== null) values.push(val);

      return {
        type: "Feature" as const,
        geometry: item.boundary_geojson,
        properties: {
          lad_code: item.lad_code,
          lad_name: item.lad_name,
          region: item.region,
          nation: item.nation,
          population: item.population,
          centroid_lat: item.centroid_lat,
          centroid_lon: item.centroid_lon,
          value: val,
          asylum_support_total: item.asylum_support_total,
          asylum_support_per_1000: item.asylum_support_per_1000,
          contingency_hotel_count: item.contingency_hotel_count,
          dispersed_count: item.dispersed_count,
          hmo_count: item.hmo_count,
          hmo_per_1000: item.hmo_per_1000,
          crime_rate_per_1000_latest_12m: item.crime_rate_per_1000_latest_12m,
        },
      };
    });

    const minVal = values.length > 0 ? Math.min(...values) : 0.0;
    const maxVal = values.length > 0 ? Math.max(...values) : 0.0;

    return {
      type: "FeatureCollection" as const,
      metric: resolved.canonical,
      total_councils: features.length,
      min_value: roundTo(minVal, 4),
      max_value: roundTo(maxVal, 4),
      features,
      citations: summaryWithGeo.citations,
    };
  });

  return jsonResponse(payload, 200, cors, { "Cache-Control": "public, max-age=300" });
}

async function handleExport(
  db: D1Database,
  dataset: string,
  url: URL,
  cors: Record<string, string>
): Promise<Response> {
  const spec = DATASET_SPECS[dataset];
  if (!spec) {
    return jsonResponse(
      {
        detail: `Unknown dataset '${dataset}'. Available datasets: ${Object.keys(DATASET_SPECS).sort().join(", ")}`,
      },
      404,
      cors
    );
  }

  const format = (url.searchParams.get("format") || "csv").trim().toLowerCase();
  if (format !== "csv" && format !== "json") {
    return jsonResponse({ detail: "format must be 'csv' or 'json'." }, 422, cors);
  }

  const ladCode = url.searchParams.get("lad_code");
  const selectCols = [...spec.columns, "source_id"].join(", ");
  const params: unknown[] = [];
  let whereClause = "";
  if (ladCode && ladCode.trim() && spec.columns.includes("lad_code")) {
    whereClause = " WHERE UPPER(lad_code) = UPPER(?)";
    params.push(ladCode.trim());
  }

  const rawRows = await queryAll(
    db,
    `SELECT ${selectCols} FROM ${spec.table}${whereClause} ORDER BY ${spec.orderBy}`,
    params
  );

  const sourceIds = rawRows.map((r) => numOrNull(r.source_id));
  let citations = deduplicateCitations(await getCitationsByIds(db, sourceIds));
  if (citations.length === 0) {
    citations = [await getCitationForTable(db, spec.table, spec.hints)];
  }

  const cleanRows = rawRows.map((r) => {
    const obj: Record<string, unknown> = {};
    for (const col of spec.columns) {
      obj[col] = col in r ? r[col] : null;
    }
    return obj;
  });

  const primary = citations[0];
  const citationHeaders: Record<string, string> = {
    "X-Source-Title": sanitizeHeaderValue(primary.source_title),
    "X-Source-Url": sanitizeHeaderValue(primary.source_url),
    "X-Publication-Date": sanitizeHeaderValue(primary.publication_date),
  };

  if (format === "json") {
    return jsonResponse(
      {
        dataset,
        citations,
        row_count: cleanRows.length,
        data: cleanRows,
      },
      200,
      cors,
      citationHeaders
    );
  }

  const lines: string[] = [];
  for (const c of citations) {
    lines.push(`# source_title: ${sanitizeHeaderValue(c.source_title)}`);
    lines.push(`# source_url: ${sanitizeHeaderValue(c.source_url)}`);
    lines.push(`# publication_date: ${sanitizeHeaderValue(c.publication_date)}`);
    lines.push(`# methodology_note: ${sanitizeHeaderValue(c.methodology_note)}`);
  }
  lines.push(spec.columns.map(escapeCsvCell).join(","));
  for (const row of cleanRows) {
    lines.push(spec.columns.map((col) => escapeCsvCell(row[col])).join(","));
  }
  const csvBody = `${lines.join("\n")}\n`;

  return new Response(csvBody, {
    status: 200,
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="${dataset}.csv"`,
      ...cors,
      ...citationHeaders,
    },
  });
}

function handleAdminCacheClear(
  request: Request,
  env: Partial<CloudflareApiEnv> | undefined,
  cors: Record<string, string>
): Response {
  const expectedToken = env?.ATLAS_ADMIN_TOKEN;
  if (expectedToken && expectedToken.length > 0) {
    const provided = request.headers.get("X-Admin-Token") || "";
    if (provided !== expectedToken) {
      return jsonResponse({ detail: "Invalid or missing X-Admin-Token header." }, 401, cors);
    }
  }
  clearIsolateCache();
  return jsonResponse(
    {
      status: "cleared",
      timestamp: new Date().toISOString(),
    },
    200,
    cors,
    { "Cache-Control": "no-store" }
  );
}

// ---------------------------------------------------------------------------
// Main Router Entry Point
// ---------------------------------------------------------------------------

export async function handleApiRequest(
  request: Request,
  db: D1Database,
  env?: Partial<CloudflareApiEnv>
): Promise<Response> {
  const cors = buildCorsHeaders(request, env);

  if (request.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: cors });
  }

  const ttlSeconds = env?.CACHE_TTL_SECONDS ? Number(env.CACHE_TTL_SECONDS) : 300;
  const ttlMs = Number.isFinite(ttlSeconds) && ttlSeconds > 0 ? ttlSeconds * 1000 : DEFAULT_CACHE_TTL_MS;

  const url = new URL(request.url);
  const path = url.pathname.replace(/\/+$/, "") || "/";

  try {
    if (request.method === "POST" && path === "/api/v1/admin/cache/clear") {
      return handleAdminCacheClear(request, env, cors);
    }

    if (request.method !== "GET") {
      return jsonResponse({ detail: "Method Not Allowed" }, 405, cors);
    }

    if (path === "/api/v1/health") {
      return await handleHealth(db, cors);
    }
    if (path === "/api/v1/sources") {
      return await handleSources(db, ttlMs, cors);
    }
    if (path === "/api/v1/overview") {
      return await handleOverview(db, ttlMs, cors);
    }
    if (path === "/api/v1/councils") {
      return await handleCouncilsPage(db, url, ttlMs, cors);
    }
    if (path === "/api/v1/councils/search") {
      return await handleCouncilsSearch(db, url, cors);
    }
    if (path === "/api/v1/compare") {
      return await handleCompare(db, url, cors);
    }
    if (path === "/api/v1/map/choropleth") {
      return await handleMapChoropleth(db, url, ttlMs, cors);
    }

    const beforeAfterMatch = /^\/api\/v1\/councils\/([^/]+)\/before-after$/.exec(path);
    if (beforeAfterMatch) {
      return await handleBeforeAfter(db, decodeURIComponent(beforeAfterMatch[1]), url, cors);
    }

    const councilMatch = /^\/api\/v1\/councils\/([^/]+)$/.exec(path);
    if (councilMatch) {
      return await handleCouncilDossier(db, decodeURIComponent(councilMatch[1]), cors);
    }

    const exportMatch = /^\/api\/v1\/export\/([^/]+)$/.exec(path);
    if (exportMatch) {
      return await handleExport(db, decodeURIComponent(exportMatch[1]), url, cors);
    }

    return jsonResponse({ detail: `Not found: ${path}` }, 404, cors);
  } catch (err) {
    const message = err instanceof Error ? err.message : "Internal Server Error";
    return jsonResponse({ detail: message }, 500, cors);
  }
}

const worker = {
  async fetch(request: Request, env: CloudflareApiEnv): Promise<Response> {
    return handleApiRequest(request, env.DB, env);
  },
};

export default worker;
