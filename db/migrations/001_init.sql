-- UK Migration, Housing & Local Impact Atlas
-- PostgreSQL 16 + PostGIS initial schema (idempotent)

CREATE EXTENSION IF NOT EXISTS postgis;

-- 1. Provenance & ingestion audit log
CREATE TABLE IF NOT EXISTS data_sources (
    id BIGSERIAL PRIMARY KEY,
    source_key TEXT NOT NULL UNIQUE,
    source_title TEXT NOT NULL,
    source_url TEXT NOT NULL,
    download_url TEXT,
    file_sha256 TEXT NOT NULL,
    publication_date TEXT,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    row_count INTEGER NOT NULL DEFAULT 0,
    methodology_note TEXT,
    update_frequency TEXT
);

-- 2. ONS Local Authority Districts (LAD)
CREATE TABLE IF NOT EXISTS local_authorities (
    lad_code TEXT PRIMARY KEY,
    lad_name TEXT NOT NULL,
    region TEXT NOT NULL,
    nation TEXT NOT NULL,
    centroid_lat DOUBLE PRECISION NOT NULL,
    centroid_lon DOUBLE PRECISION NOT NULL,
    boundary_geojson TEXT NOT NULL,
    geom GEOMETRY(MultiPolygon, 4326),
    population_year INTEGER NOT NULL,
    population INTEGER NOT NULL,
    source_id BIGINT NOT NULL REFERENCES data_sources(id)
);

CREATE INDEX IF NOT EXISTS idx_local_authorities_nation ON local_authorities(nation);
CREATE INDEX IF NOT EXISTS idx_local_authorities_region ON local_authorities(region);
CREATE INDEX IF NOT EXISTS idx_local_authorities_geom ON local_authorities USING GIST (geom);

-- 3. Offline postcode & outcode -> LAD lookup
CREATE TABLE IF NOT EXISTS postcode_lad_lookup (
    postcode_norm TEXT PRIMARY KEY,
    lad_code TEXT NOT NULL REFERENCES local_authorities(lad_code),
    source_id BIGINT NOT NULL REFERENCES data_sources(id)
);

CREATE INDEX IF NOT EXISTS idx_postcode_lad_code ON postcode_lad_lookup(lad_code);

-- 4. Home Office daily small boat crossings
CREATE TABLE IF NOT EXISTS small_boat_daily (
    date TEXT PRIMARY KEY,
    daily_arrivals INTEGER NOT NULL DEFAULT 0,
    daily_boats INTEGER NOT NULL DEFAULT 0,
    prevented_crossings INTEGER NOT NULL DEFAULT 0,
    source_id BIGINT NOT NULL REFERENCES data_sources(id)
);

-- 5. Home Office irregular migration demographics (quarterly, Irr_D01)
CREATE TABLE IF NOT EXISTS irregular_demographics_quarterly (
    id BIGSERIAL PRIMARY KEY,
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    nationality TEXT NOT NULL,
    age_bracket TEXT NOT NULL,
    sex TEXT NOT NULL,
    entry_route TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    source_id BIGINT NOT NULL REFERENCES data_sources(id),
    UNIQUE(year, quarter, nationality, age_bracket, sex, entry_route)
);

CREATE INDEX IF NOT EXISTS idx_irregular_demo_yq ON irregular_demographics_quarterly(year, quarter);
CREATE INDEX IF NOT EXISTS idx_irregular_demo_nat ON irregular_demographics_quarterly(nationality);

-- 6. Home Office asylum pipeline & returns (quarterly, Asy_D01, Asy_D03, Ret_D01)
CREATE TABLE IF NOT EXISTS asylum_pipeline_quarterly (
    id BIGSERIAL PRIMARY KEY,
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    nationality TEXT NOT NULL,
    applications INTEGER NOT NULL DEFAULT 0,
    initial_grants INTEGER NOT NULL DEFAULT 0,
    initial_refusals INTEGER NOT NULL DEFAULT 0,
    backlog_awaiting_decision INTEGER NOT NULL DEFAULT 0,
    enforced_returns INTEGER NOT NULL DEFAULT 0,
    voluntary_returns INTEGER NOT NULL DEFAULT 0,
    source_id BIGINT NOT NULL REFERENCES data_sources(id),
    UNIQUE(year, quarter, nationality)
);

CREATE INDEX IF NOT EXISTS idx_asylum_pipeline_yq ON asylum_pipeline_quarterly(year, quarter);

-- 7. Home Office asylum support by Local Authority (quarterly, Asy_D11)
CREATE TABLE IF NOT EXISTS asylum_support_lad_quarterly (
    id BIGSERIAL PRIMARY KEY,
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    lad_code TEXT NOT NULL REFERENCES local_authorities(lad_code),
    accommodation_type TEXT NOT NULL CHECK (
        accommodation_type IN (
            'contingency_hotel',
            'dispersed',
            'initial_accommodation',
            'subsistence_only'
        )
    ),
    supported_count INTEGER NOT NULL DEFAULT 0,
    source_id BIGINT NOT NULL REFERENCES data_sources(id),
    UNIQUE(year, quarter, lad_code, accommodation_type)
);

CREATE INDEX IF NOT EXISTS idx_asylum_support_lad_yq ON asylum_support_lad_quarterly(lad_code, year, quarter);

-- 8. Council HMO registers (STRICT UK GDPR: NO landlord name, home address, email, or phone)
CREATE TABLE IF NOT EXISTS hmo_registers (
    id BIGSERIAL PRIMARY KEY,
    lad_code TEXT NOT NULL REFERENCES local_authorities(lad_code),
    postcode TEXT NOT NULL,
    licence_reference TEXT NOT NULL,
    max_occupants INTEGER,
    max_households INTEGER,
    bedrooms INTEGER,
    issue_date TEXT,
    expiry_date TEXT,
    source_id BIGINT NOT NULL REFERENCES data_sources(id),
    UNIQUE(lad_code, licence_reference)
);

CREATE INDEX IF NOT EXISTS idx_hmo_registers_lad ON hmo_registers(lad_code);
CREATE INDEX IF NOT EXISTS idx_hmo_registers_postcode ON hmo_registers(postcode);

-- 9. data.police.uk monthly local crime counts & per-1,000 population rates
CREATE TABLE IF NOT EXISTS local_crime_monthly (
    id BIGSERIAL PRIMARY KEY,
    year_month TEXT NOT NULL,
    lad_code TEXT NOT NULL REFERENCES local_authorities(lad_code),
    crime_category TEXT NOT NULL,
    incident_count INTEGER NOT NULL DEFAULT 0,
    rate_per_1000 DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    source_id BIGINT NOT NULL REFERENCES data_sources(id),
    UNIQUE(year_month, lad_code, crime_category)
);

CREATE INDEX IF NOT EXISTS idx_local_crime_lad_ym ON local_crime_monthly(lad_code, year_month);

-- 10. National & council-level fiscal, IMD, NHS, homelessness & Census context metrics
CREATE TABLE IF NOT EXISTS fiscal_and_context_metrics (
    id BIGSERIAL PRIMARY KEY,
    year INTEGER NOT NULL,
    lad_code TEXT REFERENCES local_authorities(lad_code),
    metric_key TEXT NOT NULL,
    metric_value DOUBLE PRECISION NOT NULL,
    unit TEXT NOT NULL,
    source_id BIGINT NOT NULL REFERENCES data_sources(id)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_fiscal_unique
    ON fiscal_and_context_metrics(year, COALESCE(lad_code, '__NATIONAL__'), metric_key);

CREATE INDEX IF NOT EXISTS idx_fiscal_lad_metric
    ON fiscal_and_context_metrics(lad_code, metric_key);
