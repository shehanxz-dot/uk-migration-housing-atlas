"""Idempotent offline seed generator for the UK Migration, Housing & Local Impact Atlas.

Seeds `data/uk_atlas.db` (or PostgreSQL when DATABASE_URL is configured) with an
accurately structured, deterministic snapshot across 12 major UK councils and all
11 official UK government / ONS / Police / NHS data sources.
"""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from pipeline.config import OFFICIAL_SOURCES
from pipeline.connectors.base import compute_sha256, log_data_source
from pipeline.connectors.fiscal_costs import upsert_national_fiscal_metrics
from pipeline.connectors.hmo_registers import upsert_hmo_registers
from pipeline.connectors.homelessness import upsert_homelessness_metrics
from pipeline.connectors.imd_deprivation import upsert_english_imd_metrics
from pipeline.connectors.immigration_stats import (
    upsert_asylum_pipeline,
    upsert_asylum_support_lad,
    upsert_irregular_demographics,
)
from pipeline.connectors.nhs_workforce import upsert_nhs_gp_metrics
from pipeline.connectors.ons_geography import (
    upsert_local_authorities,
    upsert_postcode_lookups,
)
from pipeline.connectors.ons_nomis import upsert_nomis_metrics
from pipeline.connectors.police_crime import (
    CORE_CRIME_CATEGORIES,
    compute_rate_per_1000,
    upsert_local_crime_monthly,
)
from pipeline.connectors.small_boats import upsert_small_boat_daily
from pipeline.db import DatabaseConnection, get_connection


def _make_polygon(lat: float, lon: float, dlat: float, dlon: float) -> dict[str, Any]:
    """Build a valid simplified 8-vertex closed WGS84 GeoJSON Polygon around a centroid."""
    ring = [
        [round(lon - dlon, 5), round(lat + dlat * 0.6, 5)],
        [round(lon - dlon * 0.4, 5), round(lat + dlat, 5)],
        [round(lon + dlon * 0.5, 5), round(lat + dlat * 0.9, 5)],
        [round(lon + dlon, 5), round(lat + dlat * 0.2, 5)],
        [round(lon + dlon * 0.8, 5), round(lat - dlat * 0.7, 5)],
        [round(lon + dlon * 0.1, 5), round(lat - dlat, 5)],
        [round(lon - dlon * 0.7, 5), round(lat - dlat * 0.8, 5)],
        [round(lon - dlon, 5), round(lat - dlat * 0.1, 5)],
        [round(lon - dlon, 5), round(lat + dlat * 0.6, 5)],
    ]
    return {"type": "Polygon", "coordinates": [ring]}


COUNCILS: list[dict[str, Any]] = [
    {
        "lad_code": "E07000108",
        "lad_name": "Dover",
        "region": "South East",
        "nation": "England",
        "centroid_lat": 51.1279,
        "centroid_lon": 1.3134,
        "dlat": 0.06,
        "dlon": 0.09,
        "population_year": 2023,
        "population": 118500,
        "postcodes": ["CT161AA", "CT179EU", "CT157AA", "CT16", "CT17", "CT15", "CT14"],
        "hmo_postcodes": ["CT16 1AA", "CT16 1BP", "CT17 0AL", "CT17 9EU", "CT16 2EQ"],
        "imd": (21.9, 4),
        "gp_base": 2180.0,
        "homelessness_base": (14.2, 310),
        "support_base": (185, 95, 110, 20),
        "crime_scale": 0.88,
        "religion": (52.4, 38.7, 1.3, 0.7, 0.2, 0.1, 0.6, 0.5, 5.5),
        "uk_born": 89.4,
    },
    {
        "lad_code": "E09000033",
        "lad_name": "Westminster",
        "region": "London",
        "nation": "England",
        "centroid_lat": 51.4975,
        "centroid_lon": -0.1357,
        "dlat": 0.025,
        "dlon": 0.045,
        "population_year": 2023,
        "population": 211365,
        "postcodes": ["SW1A1AA", "W1D3QU", "W21NY", "SW1A", "SW1", "W1", "W2", "NW8"],
        "hmo_postcodes": ["SW1A 1AA", "W2 1NY", "W9 2AA", "W1H 5HT", "SW1V 1DE", "NW8 7AA"],
        "imd": (20.3, 5),
        "gp_base": 2340.0,
        "homelessness_base": (19.6, 3250),
        "support_base": (1620, 140, 45, 35),
        "crime_scale": 2.15,
        "religion": (37.3, 25.9, 20.0, 2.2, 0.2, 3.2, 1.5, 0.8, 8.9),
        "uk_born": 44.4,
    },
    {
        "lad_code": "E09000007",
        "lad_name": "Camden",
        "region": "London",
        "nation": "England",
        "centroid_lat": 51.5416,
        "centroid_lon": -0.1432,
        "dlat": 0.024,
        "dlon": 0.042,
        "population_year": 2023,
        "population": 218049,
        "postcodes": ["NW12DB", "WC1H9JE", "NW32QG", "NW1", "WC1", "NW3", "NW5", "N1C"],
        "hmo_postcodes": ["NW1 2DB", "NW1 8NP", "WC1H 9JE", "NW5 2AT", "NW6 2AB", "NW3 2QG"],
        "imd": (20.1, 5),
        "gp_base": 2110.0,
        "homelessness_base": (15.4, 980),
        "support_base": (940, 210, 35, 30),
        "crime_scale": 1.65,
        "religion": (31.4, 34.6, 16.1, 1.8, 0.2, 4.8, 1.4, 0.7, 9.0),
        "uk_born": 54.6,
    },
    {
        "lad_code": "E08000003",
        "lad_name": "Manchester",
        "region": "North West",
        "nation": "England",
        "centroid_lat": 53.4808,
        "centroid_lon": -2.2426,
        "dlat": 0.055,
        "dlon": 0.075,
        "population_year": 2023,
        "population": 568996,
        "postcodes": ["M11AE", "M145TP", "M139PL", "M1", "M2", "M13", "M14", "M20"],
        "hmo_postcodes": ["M1 1AE", "M14 5TP", "M14 6LA", "M13 9PL", "M20 4BX", "M19 2AA"],
        "imd": (40.0, 1),
        "gp_base": 2410.0,
        "homelessness_base": (22.8, 3680),
        "support_base": (820, 2150, 160, 145),
        "crime_scale": 1.48,
        "religion": (36.2, 32.4, 22.3, 1.5, 0.5, 0.6, 0.7, 0.5, 5.3),
        "uk_born": 71.1,
    },
    {
        "lad_code": "E08000025",
        "lad_name": "Birmingham",
        "region": "West Midlands",
        "nation": "England",
        "centroid_lat": 52.4862,
        "centroid_lon": -1.8904,
        "dlat": 0.075,
        "dlon": 0.105,
        "population_year": 2023,
        "population": 1166049,
        "postcodes": ["B11BB", "B296BD", "B168LP", "B1", "B2", "B16", "B29", "B12"],
        "hmo_postcodes": ["B1 1BB", "B29 6BD", "B29 7DR", "B16 8LP", "B12 9QE", "B20 2AA"],
        "imd": (38.1, 1),
        "gp_base": 2380.0,
        "homelessness_base": (18.9, 4620),
        "support_base": (1180, 2940, 220, 210),
        "crime_scale": 1.32,
        "religion": (34.0, 24.1, 29.9, 1.9, 2.9, 0.1, 0.4, 0.6, 6.1),
        "uk_born": 74.1,
    },
    {
        "lad_code": "S12000049",
        "lad_name": "Glasgow City",
        "region": "Scotland",
        "nation": "Scotland",
        "centroid_lat": 55.8642,
        "centroid_lon": -4.2518,
        "dlat": 0.055,
        "dlon": 0.095,
        "population_year": 2023,
        "population": 631970,
        "postcodes": ["G11XQ", "G128QQ", "G412AB", "G1", "G2", "G12", "G41", "G3"],
        "hmo_postcodes": ["G1 1XQ", "G12 8QQ", "G3 6AA", "G20 7AA", "G41 2AB", "G4 0AA"],
        "imd": None,  # Scotland uses SIMD, NEVER English IMD
        "gp_base": None,  # NHS Scotland reports separately
        "homelessness_base": (16.5, 2910),
        "support_base": (410, 3850, 190, 240),
        "crime_scale": 1.18,
        "religion": (41.2, 43.8, 7.9, 0.9, 0.6, 0.2, 0.5, 0.4, 4.5),
        "uk_born": 84.3,
    },
    {
        "lad_code": "W06000015",
        "lad_name": "Cardiff",
        "region": "Wales",
        "nation": "Wales",
        "centroid_lat": 51.4816,
        "centroid_lon": -3.1791,
        "dlat": 0.048,
        "dlon": 0.08,
        "population_year": 2023,
        "population": 381759,
        "postcodes": ["CF101EP", "CF244AA", "CF119LJ", "CF10", "CF11", "CF24", "CF14"],
        "hmo_postcodes": ["CF10 1EP", "CF24 4AA", "CF24 3JW", "CF11 9LJ", "CF14 3AA"],
        "imd": None,  # Wales uses WIMD, NEVER English IMD
        "gp_base": None,  # NHS Wales reports separately
        "homelessness_base": (14.8, 1290),
        "support_base": (290, 1480, 95, 105),
        "crime_scale": 1.09,
        "religion": (38.7, 42.9, 9.3, 1.5, 0.3, 0.2, 0.5, 0.5, 6.1),
        "uk_born": 83.2,
    },
    {
        "lad_code": "E08000012",
        "lad_name": "Liverpool",
        "region": "North West",
        "nation": "England",
        "centroid_lat": 53.4084,
        "centroid_lon": -2.9916,
        "dlat": 0.052,
        "dlon": 0.072,
        "population_year": 2023,
        "population": 503740,
        "postcodes": ["L18JQ", "L150EE", "L78TX", "L1", "L2", "L7", "L15", "L17"],
        "hmo_postcodes": ["L1 8JQ", "L15 0EE", "L7 8TX", "L17 7AA", "L6 5AA", "L8 0AA"],
        "imd": (42.4, 1),
        "gp_base": 2190.0,
        "homelessness_base": (16.1, 1140),
        "support_base": (360, 1960, 145, 130),
        "crime_scale": 1.38,
        "religion": (57.3, 30.8, 4.9, 0.6, 0.2, 0.3, 0.5, 0.4, 5.0),
        "uk_born": 85.8,
    },
    {
        "lad_code": "E08000035",
        "lad_name": "Leeds",
        "region": "Yorkshire and The Humber",
        "nation": "England",
        "centroid_lat": 53.8008,
        "centroid_lon": -1.5491,
        "dlat": 0.072,
        "dlon": 0.11,
        "population_year": 2023,
        "population": 829413,
        "postcodes": ["LS11UR", "LS63AA", "LS29JT", "LS1", "LS2", "LS6", "LS11", "LS9"],
        "hmo_postcodes": ["LS1 1UR", "LS6 3AA", "LS6 1AA", "LS2 9JT", "LS11 5AA", "LS9 7AA"],
        "imd": (27.3, 3),
        "gp_base": 2250.0,
        "homelessness_base": (13.4, 890),
        "support_base": (510, 1820, 125, 115),
        "crime_scale": 1.24,
        "religion": (42.3, 40.3, 7.8, 1.3, 1.4, 0.8, 0.4, 0.4, 5.3),
        "uk_born": 84.1,
    },
    {
        "lad_code": "E06000023",
        "lad_name": "Bristol, City of",
        "region": "South West",
        "nation": "England",
        "centroid_lat": 51.4545,
        "centroid_lon": -2.5879,
        "dlat": 0.048,
        "dlon": 0.075,
        "population_year": 2023,
        "population": 482815,
        "postcodes": ["BS14TR", "BS81TH", "BS65AA", "BS1", "BS2", "BS6", "BS8", "BS5"],
        "hmo_postcodes": ["BS1 4TR", "BS8 1TH", "BS6 5AA", "BS5 0AA", "BS2 8AA", "BS3 1AA"],
        "imd": (26.4, 3),
        "gp_base": 2140.0,
        "homelessness_base": (14.6, 1520),
        "support_base": (390, 920, 65, 70),
        "crime_scale": 1.15,
        "religion": (32.2, 51.4, 6.7, 0.8, 0.5, 0.2, 0.6, 0.7, 6.9),
        "uk_born": 81.3,
    },
    {
        "lad_code": "E08000021",
        "lad_name": "Newcastle upon Tyne",
        "region": "North East",
        "nation": "England",
        "centroid_lat": 54.9783,
        "centroid_lon": -1.6178,
        "dlat": 0.046,
        "dlon": 0.072,
        "population_year": 2023,
        "population": 310681,
        "postcodes": ["NE17RU", "NE21AA", "NE65AA", "NE1", "NE2", "NE4", "NE6", "NE3"],
        "hmo_postcodes": ["NE1 7RU", "NE2 1AA", "NE2 4AA", "NE6 5AA", "NE4 6AA"],
        "imd": (32.1, 2),
        "gp_base": 2090.0,
        "homelessness_base": (15.7, 540),
        "support_base": (260, 1410, 90, 85),
        "crime_scale": 1.29,
        "religion": (43.5, 39.8, 9.0, 1.3, 0.6, 0.3, 0.5, 0.4, 4.6),
        "uk_born": 83.6,
    },
    {
        "lad_code": "N09000003",
        "lad_name": "Belfast",
        "region": "Northern Ireland",
        "nation": "Northern Ireland",
        "centroid_lat": 54.5973,
        "centroid_lon": -5.9301,
        "dlat": 0.045,
        "dlon": 0.075,
        "population_year": 2023,
        "population": 348005,
        "postcodes": ["BT15GS", "BT71NN", "BT96AX", "BT1", "BT2", "BT7", "BT9", "BT12"],
        "hmo_postcodes": ["BT1 5GS", "BT7 1NN", "BT9 6AX", "BT7 2AA", "BT12 6AA"],
        "imd": None,  # Northern Ireland uses NIMDM, NEVER English IMD
        "gp_base": None,  # HSCNI reports separately
        "homelessness_base": (17.2, 1680),
        "support_base": (310, 1520, 75, 95),
        "crime_scale": 1.12,
        "religion": (71.6, 21.8, 1.9, 0.5, 0.1, 0.1, 0.3, 0.4, 3.3),
        "uk_born": 88.2,
    },
]

NATIONAL_FISCAL_SERIES: list[dict[str, Any]] = [
    # Home Office asylum spend (£m nominal)
    {"year": 2019, "metric_key": "home_office_asylum_spend_gbp_m", "metric_value": 1030.0, "unit": "gbp_millions"},
    {"year": 2020, "metric_key": "home_office_asylum_spend_gbp_m", "metric_value": 1350.0, "unit": "gbp_millions"},
    {"year": 2021, "metric_key": "home_office_asylum_spend_gbp_m", "metric_value": 2120.0, "unit": "gbp_millions"},
    {"year": 2022, "metric_key": "home_office_asylum_spend_gbp_m", "metric_value": 3970.0, "unit": "gbp_millions"},
    {"year": 2023, "metric_key": "home_office_asylum_spend_gbp_m", "metric_value": 5380.0, "unit": "gbp_millions"},
    {"year": 2024, "metric_key": "home_office_asylum_spend_gbp_m", "metric_value": 4720.0, "unit": "gbp_millions"},
    {"year": 2025, "metric_key": "home_office_asylum_spend_gbp_m", "metric_value": 4310.0, "unit": "gbp_millions"},
]

FCDO_ODA_SERIES: list[dict[str, Any]] = [
    {"year": 2019, "metric_key": "fcdo_oda_in_donor_refugee_gbp_m", "metric_value": 467.0, "unit": "gbp_millions"},
    {"year": 2020, "metric_key": "fcdo_oda_in_donor_refugee_gbp_m", "metric_value": 628.0, "unit": "gbp_millions"},
    {"year": 2021, "metric_key": "fcdo_oda_in_donor_refugee_gbp_m", "metric_value": 1054.0, "unit": "gbp_millions"},
    {"year": 2022, "metric_key": "fcdo_oda_in_donor_refugee_gbp_m", "metric_value": 3686.0, "unit": "gbp_millions"},
    {"year": 2023, "metric_key": "fcdo_oda_in_donor_refugee_gbp_m", "metric_value": 4291.0, "unit": "gbp_millions"},
    {"year": 2024, "metric_key": "fcdo_oda_in_donor_refugee_gbp_m", "metric_value": 3420.0, "unit": "gbp_millions"},
    {"year": 2025, "metric_key": "fcdo_oda_in_donor_refugee_gbp_m", "metric_value": 2950.0, "unit": "gbp_millions"},
]

ONS_NATIONAL_SERIES: list[dict[str, Any]] = [
    {"year": 2019, "metric_key": "net_migration_total", "metric_value": 184000.0, "unit": "persons"},
    {"year": 2020, "metric_key": "net_migration_total", "metric_value": 93000.0, "unit": "persons"},
    {"year": 2021, "metric_key": "net_migration_total", "metric_value": 488000.0, "unit": "persons"},
    {"year": 2022, "metric_key": "net_migration_total", "metric_value": 764000.0, "unit": "persons"},
    {"year": 2023, "metric_key": "net_migration_total", "metric_value": 685000.0, "unit": "persons"},
    {"year": 2024, "metric_key": "net_migration_total", "metric_value": 512000.0, "unit": "persons"},
    {"year": 2025, "metric_key": "net_migration_total", "metric_value": 435000.0, "unit": "persons"},
    {"year": 2019, "metric_key": "total_uk_population", "metric_value": 66796800.0, "unit": "persons"},
    {"year": 2020, "metric_key": "total_uk_population", "metric_value": 67081200.0, "unit": "persons"},
    {"year": 2021, "metric_key": "total_uk_population", "metric_value": 67026300.0, "unit": "persons"},
    {"year": 2022, "metric_key": "total_uk_population", "metric_value": 67596300.0, "unit": "persons"},
    {"year": 2023, "metric_key": "total_uk_population", "metric_value": 68265200.0, "unit": "persons"},
    {"year": 2024, "metric_key": "total_uk_population", "metric_value": 68780000.0, "unit": "persons"},
    {"year": 2025, "metric_key": "total_uk_population", "metric_value": 69210000.0, "unit": "persons"},
]


def _build_small_boat_daily() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    start = date(2024, 1, 1)
    end = date(2025, 6, 30)
    cur = start
    day_idx = 0
    while cur <= end:
        # Seasonal wave: higher in summer/autumn, lower in winter, with zero-crossing weather days
        season = 1.0 + 0.65 * math.sin(2.0 * math.pi * (cur.timetuple().tm_yday - 105) / 365.0)
        weather_gate = (day_idx * 7 + cur.month * 13 + cur.day * 5) % 11
        if weather_gate in (0, 3, 6, 9):
            arrivals = 0
            boats = 0
            prevented = int(round(18 * season)) if weather_gate == 3 else 0
        else:
            raw_boats = max(1, int(round((1.5 + (weather_gate % 5) * 1.35) * season)))
            per_boat = 46 + ((day_idx * 3 + cur.day) % 14)
            arrivals = raw_boats * per_boat
            boats = raw_boats
            prevented = int(round(arrivals * (0.32 + 0.04 * (day_idx % 4))))
        rows.append(
            {
                "date": cur.isoformat(),
                "daily_arrivals": arrivals,
                "daily_boats": boats,
                "prevented_crossings": prevented,
            }
        )
        cur += timedelta(days=1)
        day_idx += 1
    return rows


def _build_irregular_demographics() -> list[dict[str, Any]]:
    nationalities = [
        ("Afghanistan", 1.00),
        ("Iran", 0.82),
        ("Eritrea", 0.68),
        ("Sudan", 0.62),
        ("Syria", 0.58),
        ("Vietnam", 0.52),
        ("Iraq", 0.44),
        ("Albania", 0.34),
    ]
    age_weights = [("Under 18", 0.16), ("18-29", 0.52), ("30-49", 0.27), ("50+", 0.05)]
    sex_weights = [("Male", 0.79), ("Female", 0.21)]
    route_weights = [
        ("Small boat", 0.84),
        ("Inadequately documented air", 0.10),
        ("Lorry/clandestine", 0.06),
    ]
    rows: list[dict[str, Any]] = []
    for year in range(2022, 2026):
        max_q = 2 if year == 2025 else 4
        year_factor = {2022: 1.15, 2023: 0.92, 2024: 1.02, 2025: 1.08}[year]
        for quarter in range(1, max_q + 1):
            q_factor = {1: 0.68, 2: 1.05, 3: 1.38, 4: 0.89}[quarter]
            for nat, nat_w in nationalities:
                # Albania peaked in 2022 then dropped sharply
                adj_w = nat_w * (2.4 if (nat == "Albania" and year == 2022) else (0.35 if nat == "Albania" else 1.0))
                base = 1150.0 * adj_w * year_factor * q_factor
                for age_b, aw in age_weights:
                    for sex, sw in sex_weights:
                        for route, rw in route_weights:
                            cnt = max(1, int(round(base * aw * sw * rw)))
                            rows.append(
                                {
                                    "year": year,
                                    "quarter": quarter,
                                    "nationality": nat,
                                    "age_bracket": age_b,
                                    "sex": sex,
                                    "entry_route": route,
                                    "count": cnt,
                                }
                            )
    return rows


def _build_asylum_pipeline() -> list[dict[str, Any]]:
    nationalities = [
        ("Afghanistan", 1.05, 0.94),
        ("Iran", 0.88, 0.81),
        ("Pakistan", 0.82, 0.34),
        ("Eritrea", 0.66, 0.96),
        ("Sudan", 0.64, 0.93),
        ("Syria", 0.60, 0.95),
        ("Bangladesh", 0.56, 0.28),
        ("Albania", 0.42, 0.18),
    ]
    rows: list[dict[str, Any]] = []
    for year in range(2021, 2026):
        max_q = 2 if year == 2025 else 4
        vol_mult = {2021: 0.72, 2022: 1.06, 2023: 1.00, 2024: 1.08, 2025: 1.04}[year]
        backlog_mult = {2021: 0.78, 2022: 1.15, 2023: 1.32, 2024: 0.96, 2025: 0.85}[year]
        for quarter in range(1, max_q + 1):
            q_mult = {1: 0.88, 2: 0.98, 3: 1.14, 4: 1.00}[quarter]
            for nat, weight, grant_rate in nationalities:
                apps = int(round(2150 * weight * vol_mult * q_mult))
                decisions = int(round(apps * (0.62 if year <= 2022 else 1.12)))
                grants = int(round(decisions * grant_rate))
                refusals = max(0, decisions - grants)
                backlog = int(round(9800 * weight * backlog_mult * (1.0 - 0.03 * (quarter - 1))))
                enforced = int(round(refusals * (0.14 if year <= 2022 else 0.24)))
                voluntary = int(round(refusals * (0.19 if year <= 2022 else 0.31)))
                rows.append(
                    {
                        "year": year,
                        "quarter": quarter,
                        "nationality": nat,
                        "applications": apps,
                        "initial_grants": grants,
                        "initial_refusals": refusals,
                        "backlog_awaiting_decision": backlog,
                        "enforced_returns": enforced,
                        "voluntary_returns": voluntary,
                    }
                )
    return rows


def _build_asylum_support_lad() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for year in range(2021, 2026):
        max_q = 2 if year == 2025 else 4
        # Contingency hotels peaked in 2023 then declined while dispersed rose
        hotel_mult = {2021: 0.52, 2022: 0.92, 2023: 1.18, 2024: 0.84, 2025: 0.76}[year]
        disp_mult = {2021: 0.80, 2022: 0.91, 2023: 1.00, 2024: 1.12, 2025: 1.18}[year]
        for quarter in range(1, max_q + 1):
            q_step = 1.0 + 0.02 * (quarter - 2)
            for c in COUNCILS:
                h_base, d_base, ia_base, sub_base = c["support_base"]
                lad = c["lad_code"]
                rows.extend(
                    [
                        {
                            "year": year,
                            "quarter": quarter,
                            "lad_code": lad,
                            "accommodation_type": "contingency_hotel",
                            "supported_count": max(0, int(round(h_base * hotel_mult * q_step))),
                        },
                        {
                            "year": year,
                            "quarter": quarter,
                            "lad_code": lad,
                            "accommodation_type": "dispersed",
                            "supported_count": max(0, int(round(d_base * disp_mult * q_step))),
                        },
                        {
                            "year": year,
                            "quarter": quarter,
                            "lad_code": lad,
                            "accommodation_type": "initial_accommodation",
                            "supported_count": max(0, int(round(ia_base * disp_mult))),
                        },
                        {
                            "year": year,
                            "quarter": quarter,
                            "lad_code": lad,
                            "accommodation_type": "subsistence_only",
                            "supported_count": max(0, int(round(sub_base * disp_mult))),
                        },
                    ]
                )
    return rows


def _build_hmo_raw_records() -> list[dict[str, Any]]:
    """Construct raw council HMO rows (with synthetic PII fields) to verify GDPR redaction."""
    rows: list[dict[str, Any]] = []
    for idx, c in enumerate(COUNCILS):
        lad = c["lad_code"]
        for i, pc in enumerate(c["hmo_postcodes"]):
            for j in range(2):
                seq = i * 2 + j + 1
                issue_year = 2021 + ((seq + idx) % 4)
                rows.append(
                    {
                        "lad_code": lad,
                        "Property Postcode": pc,
                        "Licence Reference": f"HMO-{lad[-4:]}-{issue_year}-{seq:04d}",
                        "Max Occupants": 5 + ((seq + idx) % 5),
                        "Max Households": 3 + ((seq + idx) % 3),
                        "Bedrooms": 4 + ((seq + idx) % 4),
                        "Issue Date": f"{issue_year}-{(seq % 12) + 1:02d}-15",
                        "Expiry Date": f"{issue_year + 5}-{(seq % 12) + 1:02d}-14",
                        # Deliberate synthetic PII fields that MUST be stripped by pipeline.gdpr.redact_hmo_record
                        "Landlord Name": f"Synthetic Landlord {seq}",
                        "Licence Holder Home Address": f"{10 + seq} Private Lane, Anytown",
                        "Email": f"landlord{seq}@example.invalid",
                        "Telephone": "07700 900123",
                    }
                )
    return rows


def _build_local_crime_monthly() -> list[dict[str, Any]]:
    cat_base_per_1000 = {
        "violent-crime": 2.65,
        "anti-social-behaviour": 1.95,
        "burglary": 0.52,
        "shoplifting": 0.78,
        "public-order": 0.72,
        "vehicle-crime": 0.64,
    }
    rows: list[dict[str, Any]] = []
    for year in range(2021, 2026):
        max_m = 6 if year == 2025 else 12
        for month in range(1, max_m + 1):
            ym = f"{year}-{month:02d}"
            season = 1.0 + 0.12 * math.sin(2.0 * math.pi * (month - 4) / 12.0)
            for c in COUNCILS:
                pop = c["population"]
                scale = c["crime_scale"]
                for cat in CORE_CRIME_CATEGORIES:
                    # Realistic trend: slight shoplifting rise 2023-2025, modest burglary decline
                    trend = 1.0
                    if cat == "shoplifting":
                        trend = 1.0 + 0.08 * (year - 2021)
                    elif cat == "burglary":
                        trend = max(0.75, 1.0 - 0.04 * (year - 2021))
                    rate = cat_base_per_1000[cat] * scale * season * trend
                    incidents = max(1, int(round((rate * pop) / 1000.0)))
                    rows.append(
                        {
                            "year_month": ym,
                            "lad_code": c["lad_code"],
                            "crime_category": cat,
                            "incident_count": incidents,
                            "rate_per_1000": compute_rate_per_1000(incidents, pop),
                        }
                    )
    return rows


def seed_database(
    conn: DatabaseConnection | None = None,
    sqlite_path: Path | str | None = None,
) -> dict[str, int]:
    """Idempotently seed all 10 tables and return final row counts per table."""
    owns_conn = conn is None
    if conn is None:
        conn = get_connection(sqlite_path=sqlite_path, run_migrations=True)

    try:
        # 1. ONS Geography (local_authorities + postcode_lad_lookup)
        lad_records = [
            {
                "lad_code": c["lad_code"],
                "lad_name": c["lad_name"],
                "region": c["region"],
                "nation": c["nation"],
                "centroid_lat": c["centroid_lat"],
                "centroid_lon": c["centroid_lon"],
                "boundary_geojson": _make_polygon(
                    c["centroid_lat"], c["centroid_lon"], c["dlat"], c["dlon"]
                ),
                "population_year": c["population_year"],
                "population": c["population"],
            }
            for c in COUNCILS
        ]
        postcode_pairs: list[tuple[str, str]] = [
            (pc, c["lad_code"]) for c in COUNCILS for pc in c["postcodes"]
        ]
        ons_geo_src = log_data_source(
            conn,
            source_key="ons_geography",
            download_url=OFFICIAL_SOURCES["ons_geography"].source_url,
            file_sha256=compute_sha256(json.dumps(lad_records, sort_keys=True)),
            publication_date="2025-05-01",
            row_count=len(lad_records) + len(postcode_pairs),
        )
        upsert_local_authorities(conn, lad_records, ons_geo_src)
        upsert_postcode_lookups(conn, postcode_pairs, ons_geo_src)

        # 2. Small Boat Daily
        sb_rows = _build_small_boat_daily()
        sb_src = log_data_source(
            conn,
            source_key="home_office_small_boats",
            download_url=OFFICIAL_SOURCES["home_office_small_boats"].source_url,
            file_sha256=compute_sha256(json.dumps(sb_rows, sort_keys=True)),
            publication_date="2025-07-01",
            row_count=len(sb_rows),
        )
        upsert_small_boat_daily(conn, sb_rows, sb_src)

        # 3. Home Office Quarterly Immigration Stats (Irr_D01, Asy_D01/D03/Ret_D01, Asy_D11)
        irr_rows = _build_irregular_demographics()
        pipe_rows = _build_asylum_pipeline()
        supp_rows = _build_asylum_support_lad()
        imm_src = log_data_source(
            conn,
            source_key="home_office_immigration_stats",
            download_url=OFFICIAL_SOURCES["home_office_immigration_stats"].source_url,
            file_sha256=compute_sha256(
                json.dumps({"irr": len(irr_rows), "pipe": len(pipe_rows), "supp": len(supp_rows)})
            ),
            publication_date="2025-08-21",
            row_count=len(irr_rows) + len(pipe_rows) + len(supp_rows),
        )
        upsert_irregular_demographics(conn, irr_rows, imm_src)
        upsert_asylum_pipeline(conn, pipe_rows, imm_src)
        upsert_asylum_support_lad(conn, supp_rows, imm_src)

        # 4. UK Police Crime (monthly)
        crime_rows = _build_local_crime_monthly()
        police_src = log_data_source(
            conn,
            source_key="police_uk_crime",
            download_url=OFFICIAL_SOURCES["police_uk_crime"].source_url,
            file_sha256=compute_sha256(json.dumps(crime_rows[:20], sort_keys=True) + f"|{len(crime_rows)}"),
            publication_date="2025-07-15",
            row_count=len(crime_rows),
        )
        upsert_local_crime_monthly(conn, crime_rows, police_src)

        # 5. HMO Registers (GDPR-redacted)
        hmo_raw = _build_hmo_raw_records()
        hmo_src = log_data_source(
            conn,
            source_key="data_gov_uk_hmo_registers",
            download_url=OFFICIAL_SOURCES["data_gov_uk_hmo_registers"].source_url,
            file_sha256=compute_sha256(json.dumps(hmo_raw, sort_keys=True)),
            publication_date="2025-06-01",
            row_count=len(hmo_raw),
        )
        upsert_hmo_registers(conn, hmo_raw, hmo_src)

        # 6. MHCLG Statutory Homelessness
        homeless_rows: list[dict[str, Any]] = []
        for year in range(2021, 2026):
            mult = 1.0 + 0.06 * (year - 2021)
            for c in COUNCILS:
                duty_base, ta_base = c["homelessness_base"]
                homeless_rows.append(
                    {
                        "year": year,
                        "lad_code": c["lad_code"],
                        "homelessness_owed_duty_per_1000": round(duty_base * mult, 2),
                        "temporary_accommodation_households": int(round(ta_base * mult)),
                    }
                )
        homeless_src = log_data_source(
            conn,
            source_key="mhclg_homelessness",
            download_url=OFFICIAL_SOURCES["mhclg_homelessness"].source_url,
            file_sha256=compute_sha256(json.dumps(homeless_rows, sort_keys=True)),
            publication_date="2025-06-26",
            row_count=len(homeless_rows) * 2,
        )
        upsert_homelessness_metrics(conn, homeless_rows, homeless_src)

        # 7. ONS Nomis (National Net Migration/Pop + Census 2021 Religion & Country of Birth)
        nomis_rows: list[dict[str, Any]] = []
        for item in ONS_NATIONAL_SERIES:
            nomis_rows.append({"lad_code": None, **item})

        religion_suffixes = (
            "christian",
            "no_religion",
            "muslim",
            "hindu",
            "sikh",
            "jewish",
            "buddhist",
            "other",
            "not_answered",
        )
        for c in COUNCILS:
            for suffix, pct in zip(religion_suffixes, c["religion"]):
                nomis_rows.append(
                    {
                        "year": 2021,
                        "lad_code": c["lad_code"],
                        "metric_key": f"census2021_religion_{suffix}_pct",
                        "metric_value": float(pct),
                        "unit": "percent",
                    }
                )
            uk_born = float(c["uk_born"])
            nomis_rows.append(
                {
                    "year": 2021,
                    "lad_code": c["lad_code"],
                    "metric_key": "census2021_uk_born_pct",
                    "metric_value": uk_born,
                    "unit": "percent",
                }
            )
            nomis_rows.append(
                {
                    "year": 2021,
                    "lad_code": c["lad_code"],
                    "metric_key": "census2021_non_uk_born_pct",
                    "metric_value": round(100.0 - uk_born, 1),
                    "unit": "percent",
                }
            )
        nomis_src = log_data_source(
            conn,
            source_key="ons_nomis_census",
            download_url=OFFICIAL_SOURCES["ons_nomis_census"].source_url,
            file_sha256=compute_sha256(json.dumps(nomis_rows, sort_keys=True)),
            publication_date="2025-05-22",
            row_count=len(nomis_rows),
        )
        upsert_nomis_metrics(conn, nomis_rows, nomis_src)

        # 8. MHCLG English IMD (England councils ONLY — NEVER Glasgow, Cardiff, or Belfast)
        imd_rows = [
            {
                "year": 2019,
                "lad_code": c["lad_code"],
                "imd_score": c["imd"][0],
                "imd_decile": c["imd"][1],
            }
            for c in COUNCILS
            if c["imd"] is not None and c["lad_code"].startswith("E")
        ]
        imd_src = log_data_source(
            conn,
            source_key="mhclg_english_imd",
            download_url=OFFICIAL_SOURCES["mhclg_english_imd"].source_url,
            file_sha256=compute_sha256(json.dumps(imd_rows, sort_keys=True)),
            publication_date="2019-09-26",
            row_count=len(imd_rows) * 2,
        )
        upsert_english_imd_metrics(conn, imd_rows, imd_src)

        # 9. Home Office Annual Report & Accounts (national asylum spend)
        ho_fiscal_src = log_data_source(
            conn,
            source_key="home_office_annual_accounts",
            download_url=OFFICIAL_SOURCES["home_office_annual_accounts"].source_url,
            file_sha256=compute_sha256(json.dumps(NATIONAL_FISCAL_SERIES, sort_keys=True)),
            publication_date="2025-07-17",
            row_count=len(NATIONAL_FISCAL_SERIES),
        )
        upsert_national_fiscal_metrics(conn, NATIONAL_FISCAL_SERIES, ho_fiscal_src)

        # 10. FCDO Statistics on International Development (national ODA in-donor refugee costs)
        fcdo_src = log_data_source(
            conn,
            source_key="fcdo_international_development",
            download_url=OFFICIAL_SOURCES["fcdo_international_development"].source_url,
            file_sha256=compute_sha256(json.dumps(FCDO_ODA_SERIES, sort_keys=True)),
            publication_date="2025-04-10",
            row_count=len(FCDO_ODA_SERIES),
        )
        upsert_national_fiscal_metrics(conn, FCDO_ODA_SERIES, fcdo_src)

        # 11. NHS Digital GP Workforce (England councils only)
        nhs_rows: list[dict[str, Any]] = []
        for year in range(2021, 2026):
            drift = 1.0 + 0.015 * (year - 2021)
            for c in COUNCILS:
                if c["gp_base"] is None or not c["lad_code"].startswith("E"):
                    continue
                nhs_rows.append(
                    {
                        "year": year,
                        "lad_code": c["lad_code"],
                        "gp_patients_per_fte_doctor": round(c["gp_base"] * drift, 1),
                    }
                )
        nhs_src = log_data_source(
            conn,
            source_key="nhs_digital_gp_workforce",
            download_url=OFFICIAL_SOURCES["nhs_digital_gp_workforce"].source_url,
            file_sha256=compute_sha256(json.dumps(nhs_rows, sort_keys=True)),
            publication_date="2025-06-19",
            row_count=len(nhs_rows),
        )
        upsert_nhs_gp_metrics(conn, nhs_rows, nhs_src)

        conn.commit()

        tables = (
            "data_sources",
            "local_authorities",
            "postcode_lad_lookup",
            "small_boat_daily",
            "irregular_demographics_quarterly",
            "asylum_pipeline_quarterly",
            "asylum_support_lad_quarterly",
            "hmo_registers",
            "local_crime_monthly",
            "fiscal_and_context_metrics",
        )
        counts: dict[str, int] = {}
        for tbl in tables:
            row = conn.fetchone(f"SELECT COUNT(*) FROM {tbl}")
            counts[tbl] = int(row[0]) if row else 0
        return counts
    finally:
        if owns_conn:
            conn.close()


def main() -> None:
    counts = seed_database()
    print("Seeded UK Migration, Housing & Local Impact Atlas database:")
    for table, count in counts.items():
        print(f"  {table}: {count}")


if __name__ == "__main__":
    main()
