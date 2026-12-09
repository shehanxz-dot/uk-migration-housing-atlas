"""ONS Open Geography Portal connector: nationwide UK LAD boundaries, populations & postcode lookup.

Ingests all ~361 UK Local Authority Districts (England, Scotland, Wales, Northern Ireland)
from the ONS Open Geography Portal ArcGIS FeatureServer (Ultra Generalised Clipped BUC,
WGS84), ONS LAD-to-Region lookup, ONS Nomis Mid-Year Population Estimates, and UK
outcode/postcode mappings.

Includes historical ONS Local Authority District (LAD) code canonicalisation so
pre-merger council codes in historical spreadsheets map cleanly to current
canonical LAD codes.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Iterable

from pipeline.config import HTTP_TIMEOUT_SECONDS, HTTP_USER_AGENT, ONS_GEOPORTAL_URL
from pipeline.connectors.base import (
    BaseConnector,
    compute_sha256,
    log_data_source,
)
from pipeline.db import DatabaseConnection
from pipeline.gdpr import normalize_postcode_key

logger = logging.getLogger(__name__)

ONS_ARCGIS_SERVICES_URL = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services"
)
ONS_DEFAULT_BUC_SERVICE = "Local_Authority_Districts_May_2024_Boundaries_UK_BUC"
ONS_LAD_REGION_LU_SERVICE = "WD24_LAD24_CTYUA_RGN_CTRY_UK_LU"
NOMIS_MYE_API_URL = "https://www.nomisweb.co.uk/api/v01/dataset/NM_2002_1.data.json"
POSTCODES_IO_BULK_URL = "https://api.postcodes.io/postcodes"

# Historical / abolished ONS LAD codes -> current canonical ONS LAD codes
HISTORICAL_LAD_CANONICAL_MAP: dict[str, str] = {
    # Renamed / re-coded districts
    "E07000112": "E07000112",  # Shepway -> Folkestone and Hythe (same code, name changed)
    "E06000048": "E06000057",  # Northumberland (2009 code -> current)
    "E06000052": "E06000052",  # Cornwall
    "E08000020": "E08000037",  # Gateshead (historical -> current)
    "S12000046": "S12000049",  # Glasgow City (pre-2019 boundary code -> current)
    "S12000044": "S12000050",  # North Lanarkshire (pre-2019 -> current)
    "S12000015": "S12000047",  # Fife (pre-2018 -> current)
    "S12000024": "S12000048",  # Perth and Kinross (pre-2018 -> current)
    # 2019 Dorset & Bournemouth, Christchurch and Poole (BCP) reorganisation
    "E06000028": "E06000058",  # Bournemouth -> BCP
    "E06000029": "E06000058",  # Poole -> BCP
    "E07000048": "E06000058",  # Christchurch -> BCP
    "E07000049": "E06000059",  # East Dorset -> Dorset
    "E07000050": "E06000059",  # North Dorset -> Dorset
    "E07000051": "E06000059",  # Purbeck -> Dorset
    "E07000052": "E06000059",  # West Dorset -> Dorset
    "E07000053": "E06000059",  # Weymouth and Portland -> Dorset
    # 2020 Buckinghamshire unitary
    "E07000004": "E06000060",  # Aylesbury Vale -> Buckinghamshire
    "E07000005": "E06000060",  # Chiltern -> Buckinghamshire
    "E07000006": "E06000060",  # South Bucks -> Buckinghamshire
    "E07000007": "E06000060",  # Wycombe -> Buckinghamshire
    # 2021 North & West Northamptonshire unitaries
    "E07000150": "E06000061",  # Corby -> North Northamptonshire
    "E07000152": "E06000061",  # East Northamptonshire -> North Northamptonshire
    "E07000153": "E06000061",  # Kettering -> North Northamptonshire
    "E07000156": "E06000061",  # Wellingborough -> North Northamptonshire
    "E07000151": "E06000062",  # Daventry -> West Northamptonshire
    "E07000154": "E06000062",  # Northampton -> West Northamptonshire
    "E07000155": "E06000062",  # South Northamptonshire -> West Northamptonshire
    # 2023 Cumbria unitaries
    "E07000026": "E06000063",  # Allerdale -> Cumberland
    "E07000028": "E06000063",  # Carlisle -> Cumberland
    "E07000029": "E06000063",  # Copeland -> Cumberland
    "E07000027": "E06000064",  # Barrow-in-Furness -> Westmorland and Furness
    "E07000030": "E06000064",  # Eden -> Westmorland and Furness
    "E07000031": "E06000064",  # South Lakeland -> Westmorland and Furness
    # 2023 North Yorkshire unitary
    "E07000163": "E06000065",  # Craven -> North Yorkshire
    "E07000164": "E06000065",  # Hambleton -> North Yorkshire
    "E07000165": "E06000065",  # Harrogate -> North Yorkshire
    "E07000166": "E06000065",  # Richmondshire -> North Yorkshire
    "E07000167": "E06000065",  # Ryedale -> North Yorkshire
    "E07000168": "E06000065",  # Scarborough -> North Yorkshire
    "E07000169": "E06000065",  # Selby -> North Yorkshire
    # 2023 Somerset unitary
    "E07000187": "E06000066",  # Mendip -> Somerset
    "E07000188": "E06000066",  # Sedgemoor -> Somerset
    "E07000189": "E06000066",  # South Somerset -> Somerset
    "E07000246": "E06000066",  # Somerset West and Taunton -> Somerset
}

# Guaranteed 4-nation representative postcodes & outcodes
CORE_UK_POSTCODE_MAP: list[tuple[str, str]] = [
    # England
    ("CT161AA", "E07000108"),
    ("CT16", "E07000108"),
    ("SW1A1AA", "E09000033"),
    ("SW1A", "E09000033"),
    ("NW12DB", "E09000007"),
    ("NW1", "E09000007"),
    ("M11AE", "E08000003"),
    ("M1", "E08000003"),
    ("B11BB", "E08000025"),
    ("B1", "E08000025"),
    ("L18JQ", "E08000012"),
    ("L1", "E08000012"),
    ("LS11UR", "E08000035"),
    ("LS1", "E08000035"),
    ("BS14TR", "E06000023"),
    ("BS1", "E06000023"),
    ("NE17RU", "E08000021"),
    ("NE1", "E08000021"),
    ("OX11AA", "E07000178"),
    ("OX1", "E07000178"),
    # Scotland
    ("EH11YZ", "S12000036"),
    ("EH1", "S12000036"),
    ("G11XQ", "S12000049"),
    ("G1", "S12000049"),
    ("AB101AB", "S12000033"),
    ("AB10", "S12000033"),
    # Wales
    ("CF101EP", "W06000015"),
    ("CF10", "W06000015"),
    ("LL571AA", "W06000002"),
    ("LL57", "W06000002"),
    # Northern Ireland
    ("BT15GS", "N09000003"),
    ("BT1", "N09000003"),
    ("BT486AA", "N09000005"),
    ("BT48", "N09000005"),
]


def canonicalize_lad_code(lad_code: str) -> str:
    """Map any historical ONS LAD code to its current canonical 9-char ONS code."""
    cleaned = lad_code.strip().upper()
    return HISTORICAL_LAD_CANONICAL_MAP.get(cleaned, cleaned)


def infer_nation(lad_code: str) -> str:
    prefix = lad_code[:1].upper()
    return {
        "E": "England",
        "S": "Scotland",
        "W": "Wales",
        "N": "Northern Ireland",
    }.get(prefix, "United Kingdom")


def _round_ring(ring: list[Any], decimals: int = 4) -> list[list[float]]:
    rounded = [[round(float(pt[0]), decimals), round(float(pt[1]), decimals)] for pt in ring if len(pt) >= 2]
    if rounded and rounded[0] != rounded[-1]:
        rounded.append(list(rounded[0]))
    return rounded


def _simplify_geometry(geom: dict[str, Any], decimals: int = 4) -> dict[str, Any]:
    """Round GeoJSON Polygon / MultiPolygon coordinates to 4dp and ensure closed rings."""
    gtype = geom.get("type")
    coords = geom.get("coordinates") or []
    if gtype == "Polygon":
        return {"type": "Polygon", "coordinates": [_round_ring(r, decimals) for r in coords]}
    if gtype == "MultiPolygon":
        return {
            "type": "MultiPolygon",
            "coordinates": [[_round_ring(r, decimals) for r in poly] for poly in coords],
        }
    return geom


def _bbox_centroid(geom: dict[str, Any]) -> tuple[float, float]:
    """Compute fallback (lat, lon) centroid from geometry bounding box."""
    lons: list[float] = []
    lats: list[float] = []

    def _walk(node: Any) -> None:
        if isinstance(node, list):
            if len(node) >= 2 and isinstance(node[0], (int, float)) and isinstance(node[1], (int, float)):
                lons.append(float(node[0]))
                lats.append(float(node[1]))
            else:
                for item in node:
                    _walk(item)

    _walk(geom.get("coordinates"))
    if not lons or not lats:
        return (54.0, -2.0)
    return (round((min(lats) + max(lats)) / 2.0, 5), round((min(lons) + max(lons)) / 2.0, 5))


def upsert_local_authorities(
    conn: DatabaseConnection,
    records: Iterable[dict[str, Any]],
    source_id: int,
) -> int:
    """Idempotently upsert Local Authority District rows."""
    count = 0
    for rec in records:
        lad_code = canonicalize_lad_code(str(rec["lad_code"]))
        geojson_str = (
            rec["boundary_geojson"]
            if isinstance(rec["boundary_geojson"], str)
            else json.dumps(rec["boundary_geojson"], separators=(",", ":"))
        )
        if conn.dialect == "postgres":
            conn.execute(
                """
                INSERT INTO local_authorities (
                    lad_code, lad_name, region, nation, centroid_lat, centroid_lon,
                    boundary_geojson, geom, population_year, population, source_id
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?,
                    ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(?), 4326)),
                    ?, ?, ?
                )
                ON CONFLICT(lad_code) DO UPDATE SET
                    lad_name = excluded.lad_name,
                    region = excluded.region,
                    nation = excluded.nation,
                    centroid_lat = excluded.centroid_lat,
                    centroid_lon = excluded.centroid_lon,
                    boundary_geojson = excluded.boundary_geojson,
                    geom = excluded.geom,
                    population_year = excluded.population_year,
                    population = excluded.population,
                    source_id = excluded.source_id
                """,
                (
                    lad_code,
                    rec["lad_name"],
                    rec["region"],
                    rec["nation"],
                    float(rec["centroid_lat"]),
                    float(rec["centroid_lon"]),
                    geojson_str,
                    geojson_str,
                    int(rec["population_year"]),
                    int(rec["population"]),
                    int(source_id),
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO local_authorities (
                    lad_code, lad_name, region, nation, centroid_lat, centroid_lon,
                    boundary_geojson, population_year, population, source_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(lad_code) DO UPDATE SET
                    lad_name = excluded.lad_name,
                    region = excluded.region,
                    nation = excluded.nation,
                    centroid_lat = excluded.centroid_lat,
                    centroid_lon = excluded.centroid_lon,
                    boundary_geojson = excluded.boundary_geojson,
                    population_year = excluded.population_year,
                    population = excluded.population,
                    source_id = excluded.source_id
                """,
                (
                    lad_code,
                    rec["lad_name"],
                    rec["region"],
                    rec["nation"],
                    float(rec["centroid_lat"]),
                    float(rec["centroid_lon"]),
                    geojson_str,
                    int(rec["population_year"]),
                    int(rec["population"]),
                    int(source_id),
                ),
            )
        count += 1
    return count


def upsert_postcode_lookups(
    conn: DatabaseConnection,
    mappings: Iterable[tuple[str, str]],
    source_id: int,
) -> int:
    """Idempotently upsert normalized postcode/outcode -> LAD code mappings."""
    count = 0
    for postcode_raw, lad_raw in mappings:
        pc_norm = normalize_postcode_key(postcode_raw)
        if not pc_norm:
            continue
        lad_code = canonicalize_lad_code(lad_raw)
        conn.execute(
            """
            INSERT INTO postcode_lad_lookup (postcode_norm, lad_code, source_id)
            VALUES (?, ?, ?)
            ON CONFLICT(postcode_norm) DO UPDATE SET
                lad_code = excluded.lad_code,
                source_id = excluded.source_id
            """,
            (pc_norm, lad_code, int(source_id)),
        )
        count += 1
    return count


def _discover_buc_service(client: Any) -> str:
    try:
        r = client.get(ONS_ARCGIS_SERVICES_URL, params={"f": "json"})
        r.raise_for_status()
        services = r.json().get("services", [])
        candidates = sorted(
            {
                s["name"]
                for s in services
                if "local_authority_districts" in s["name"].lower()
                and "buc" in s["name"].lower()
                and "uk" in s["name"].lower()
            }
        )
        if ONS_DEFAULT_BUC_SERVICE in candidates:
            return ONS_DEFAULT_BUC_SERVICE
        if candidates:
            return candidates[-1]
    except Exception as exc:
        logger.warning("ONS ArcGIS service discovery fallback (%s).", exc)
    return ONS_DEFAULT_BUC_SERVICE


def _fetch_lad_regions(client: Any) -> dict[str, str]:
    regions: dict[str, str] = {}
    url = f"{ONS_ARCGIS_SERVICES_URL}/{ONS_LAD_REGION_LU_SERVICE}/FeatureServer/0/query"
    try:
        r = client.get(
            url,
            params={
                "where": "1=1",
                "outFields": "LAD24CD,RGN24NM,CTRY24NM",
                "returnDistinctValues": "true",
                "returnGeometry": "false",
                "f": "json",
            },
        )
        r.raise_for_status()
        for feat in r.json().get("features", []):
            attrs = feat.get("attributes") or {}
            code = str(attrs.get("LAD24CD") or "").strip().upper()
            rgn = str(attrs.get("RGN24NM") or "").strip()
            ctry = str(attrs.get("CTRY24NM") or "").strip()
            if code:
                regions[canonicalize_lad_code(code)] = rgn or ctry or infer_nation(code)
    except Exception as exc:
        logger.warning("ONS LAD-to-Region lookup failed (%s); falling back to nation.", exc)
    return regions


def _fetch_nomis_populations(client: Any) -> tuple[dict[str, int], int]:
    pops: dict[str, int] = {}
    pop_year = 2024
    for geo_type in ("TYPE424", "TYPE432"):
        try:
            r = client.get(
                NOMIS_MYE_API_URL,
                params={
                    "geography": geo_type,
                    "date": "latest",
                    "gender": "0",
                    "c_age": "200",
                    "measures": "20100",
                },
            )
            r.raise_for_status()
            for obs in r.json().get("obs", []):
                code = str(obs.get("geography", {}).get("geogcode") or "").strip().upper()
                val = obs.get("obs_value", {}).get("value")
                yr = obs.get("time", {}).get("value")
                if code and val is not None and str(val).strip():
                    try:
                        pop_int = int(float(val))
                    except ValueError:
                        continue
                    if pop_int > 0:
                        canon = canonicalize_lad_code(code)
                        if canon not in pops:
                            pops[canon] = pop_int
                        if isinstance(yr, int) and yr > pop_year:
                            pop_year = yr
        except Exception as exc:
            logger.warning("Nomis MYE fetch failed for %s (%s).", geo_type, exc)
    return pops, pop_year


def _fetch_bulk_postcodes_for_lads(
    client: Any,
    lad_records: list[dict[str, Any]],
    valid_lads: set[str],
) -> list[tuple[str, str]]:
    """Resolve representative UK postcodes & outcodes across all 361 LAD centroids."""
    mappings: dict[str, str] = {}

    # 1. Seed guaranteed 4-nation postcodes & outcodes first
    for pc, lad in CORE_UK_POSTCODE_MAP:
        canon = canonicalize_lad_code(lad)
        if canon in valid_lads:
            mappings[normalize_postcode_key(pc)] = canon

    # 2. Bulk reverse-geocode all council centroids via postcodes.io (chunks of 100)
    chunk_size = 100
    for start in range(0, len(lad_records), chunk_size):
        chunk = lad_records[start : start + chunk_size]
        geolocations = [
            {
                "longitude": rec["centroid_lon"],
                "latitude": rec["centroid_lat"],
                "radius": 2000,
                "limit": 10,
            }
            for rec in chunk
        ]
        try:
            r = client.post(POSTCODES_IO_BULK_URL, json={"geolocations": geolocations}, timeout=30.0)
            if r.status_code != 200:
                continue
            for item in r.json().get("result", []):
                results = item.get("result") or []
                for hit in results:
                    raw_lad = (hit.get("codes") or {}).get("admin_district")
                    if not raw_lad:
                        continue
                    canon = canonicalize_lad_code(str(raw_lad))
                    if canon not in valid_lads:
                        continue
                    outcode = normalize_postcode_key(hit.get("outcode"))
                    postcode = normalize_postcode_key(hit.get("postcode"))
                    if outcode and outcode not in mappings:
                        mappings[outcode] = canon
                    if postcode and postcode not in mappings:
                        mappings[postcode] = canon
        except Exception as exc:
            logger.warning("postcodes.io bulk geolocation chunk %d failed (%s).", start, exc)

    return sorted(mappings.items())


def renormalize_crime_rates(conn: DatabaseConnection) -> None:
    """Keep local_crime_monthly.rate_per_1000 mathematically consistent with updated LAD populations."""
    if conn.dialect == "postgres":
        conn.execute(
            """
            UPDATE local_crime_monthly AS c
            SET rate_per_1000 = ROUND(
                (CAST(c.incident_count AS NUMERIC) / CAST(la.population AS NUMERIC)) * 1000.0,
                4
            )
            FROM local_authorities AS la
            WHERE la.lad_code = c.lad_code
              AND la.population > 0
            """
        )
    else:
        conn.execute(
            """
            UPDATE local_crime_monthly
            SET rate_per_1000 = ROUND(
                (CAST(incident_count AS REAL) / (
                    SELECT population FROM local_authorities
                    WHERE local_authorities.lad_code = local_crime_monthly.lad_code
                )) * 1000.0,
                4
            )
            WHERE EXISTS (
                SELECT 1 FROM local_authorities
                WHERE local_authorities.lad_code = local_crime_monthly.lad_code
                  AND local_authorities.population > 0
            )
            """
        )


class ONSGeographyConnector(BaseConnector):
    name = "ons_geography"
    source_key = "ons_geography"
    landing_url = ONS_GEOPORTAL_URL

    def run(self, conn: DatabaseConnection, **kwargs: Any) -> int:
        import httpx  # type: ignore[import-not-found]

        headers = {"User-Agent": HTTP_USER_AGENT}
        with httpx.Client(headers=headers, timeout=max(HTTP_TIMEOUT_SECONDS, 45.0), follow_redirects=True) as client:
            service_name = _discover_buc_service(client)
            buc_url = f"{ONS_ARCGIS_SERVICES_URL}/{service_name}/FeatureServer/0/query"
            try:
                resp = client.get(
                    buc_url,
                    params={"where": "1=1", "outFields": "*", "outSR": "4326", "f": "geojson"},
                )
                resp.raise_for_status()
                raw_bytes = bytes(resp.content)
                gj = json.loads(raw_bytes.decode("utf-8"))
                features = gj.get("features", [])
            except Exception as exc:
                logger.warning("ONS BUC GeoJSON fetch failed (%s); preserving existing LADs.", exc)
                log_data_source(
                    conn,
                    source_key=self.source_key,
                    download_url=buc_url,
                    file_sha256=compute_sha256(buc_url),
                    row_count=0,
                )
                conn.commit()
                return 0

            if len(features) < 300:
                logger.warning("Unexpectedly low ONS BUC feature count (%d); skipping overwrite.", len(features))
                return 0

            region_map = _fetch_lad_regions(client)
            pop_map, pop_year = _fetch_nomis_populations(client)

            # Fallback map from any already-seeded population values
            existing_pops = {
                str(r[0]): (int(r[1]), int(r[2]))
                for r in conn.fetchall("SELECT lad_code, population, population_year FROM local_authorities")
            }

            lad_records: list[dict[str, Any]] = []
            for feat in features:
                props = feat.get("properties") or {}
                geom = feat.get("geometry") or {}
                raw_code = next(
                    (
                        str(v).strip().upper()
                        for k, v in props.items()
                        if k.upper().endswith("CD") and isinstance(v, str) and len(v.strip()) == 9
                    ),
                    "",
                )
                raw_name = next(
                    (
                        str(v).strip()
                        for k, v in props.items()
                        if k.upper().endswith("NM") and not k.upper().endswith("NMW") and isinstance(v, str) and v.strip()
                    ),
                    raw_code,
                )
                if not raw_code:
                    continue

                lad_code = canonicalize_lad_code(raw_code)
                nation = infer_nation(lad_code)
                region = region_map.get(lad_code) or nation
                simplified = _simplify_geometry(geom, decimals=4)

                lat = props.get("LAT")
                lon = props.get("LONG")
                if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
                    centroid_lat, centroid_lon = round(float(lat), 5), round(float(lon), 5)
                else:
                    centroid_lat, centroid_lon = _bbox_centroid(simplified)

                population = pop_map.get(lad_code)
                yr = pop_year
                if not population or population <= 0:
                    if lad_code in existing_pops and existing_pops[lad_code][0] > 0:
                        population, yr = existing_pops[lad_code]
                    else:
                        population = 100000  # Defensive non-zero fallback

                lad_records.append(
                    {
                        "lad_code": lad_code,
                        "lad_name": raw_name,
                        "region": region,
                        "nation": nation,
                        "centroid_lat": centroid_lat,
                        "centroid_lon": centroid_lon,
                        "boundary_geojson": json.dumps(simplified, separators=(",", ":")),
                        "population_year": yr,
                        "population": population,
                    }
                )

            valid_lads = {rec["lad_code"] for rec in lad_records}
            postcode_pairs = _fetch_bulk_postcodes_for_lads(client, lad_records, valid_lads)

            digest = compute_sha256(raw_bytes)
            source_id = log_data_source(
                conn,
                source_key=self.source_key,
                download_url=buc_url,
                file_sha256=digest,
                publication_date=f"{pop_year}-06-30",
                row_count=len(lad_records) + len(postcode_pairs),
            )
            lad_count = upsert_local_authorities(conn, lad_records, source_id)
            pc_count = upsert_postcode_lookups(conn, postcode_pairs, source_id)
            renormalize_crime_rates(conn)
            conn.commit()
            logger.info(
                "ONSGeographyConnector upserted %d UK LADs (%s) and %d postcode/outcode mappings.",
                lad_count,
                service_name,
                pc_count,
            )
            return lad_count + pc_count
