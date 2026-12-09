"""Adversarial FastAPI audit suite for the UK Migration & Housing Atlas backend."""

from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
LIVE_DB_PATH = REPO_ROOT / "data" / "uk_atlas.db"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Ensure backend uses the seeded SQLite database during audit tests
os.environ.pop("DATABASE_URL", None)
os.environ["SQLITE_DB_PATH"] = str(LIVE_DB_PATH)
os.environ["DB_AUTO_FALLBACK"] = "true"

EMAIL_REGEX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
UK_PHONE_REGEX = re.compile(r"(?:\+44\s?|0)(?:7\d{3}|1\d{3}|2\d{3})[\s-]?\d{3}[\s-]?\d{3}")
SHA256_REGEX = re.compile(r"^[0-9a-f]{64}$")

FORBIDDEN_PII_KEYS = {
    "landlord_name",
    "licence_holder_name",
    "license_holder",
    "owner_name",
    "home_address",
    "landlord_address",
    "email",
    "phone",
    "telephone",
    "mobile",
}

ALL_EXPORT_DATASETS = [
    "small_boats",
    "irregular_demographics",
    "asylum_pipeline",
    "asylum_support",
    "hmo_registers",
    "local_crime",
    "fiscal_and_context",
    "local_authorities",
]


@pytest.fixture(scope="module")
def client() -> TestClient:
    assert LIVE_DB_PATH.exists(), f"Seeded SQLite database missing at {LIVE_DB_PATH}"
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def _assert_valid_citation(citation: Any, context: str = "") -> None:
    assert isinstance(citation, dict), f"Citation must be a dict ({context}), got {type(citation)}"
    for field in ("source_title", "source_url", "publication_date", "methodology_note"):
        val = citation.get(field)
        assert isinstance(val, str) and val.strip(), (
            f"Citation missing/empty '{field}' ({context}): {citation}"
        )
    assert citation["source_url"].startswith("https://"), (
        f"Citation source_url must be HTTPS ({context}): {citation['source_url']}"
    )


def _assert_valid_citations_list(citations: Any, context: str = "") -> None:
    assert isinstance(citations, list) and len(citations) > 0, (
        f"Expected non-empty citations list ({context}), got {citations!r}"
    )
    for idx, c in enumerate(citations):
        _assert_valid_citation(c, f"{context}[{idx}]")


def _assert_unpublished_badge(metric: Any, context: str = "") -> None:
    assert isinstance(metric, dict), f"UnpublishedMetric must be a dict ({context}), got {metric!r}"
    assert metric.get("status") == "not_published", (
        f"Expected status='not_published' ({context}), got {metric!r}"
    )
    assert metric.get("badge") == "Not Published in Official Records", (
        f"Expected badge='Not Published in Official Records' ({context}), got {metric!r}"
    )
    assert isinstance(metric.get("reason"), str) and len(metric["reason"].strip()) >= 10, (
        f"Expected clear explanation reason ({context}), got {metric!r}"
    )


def _contains_unpublished_badge(obj: Any) -> bool:
    """Recursively verify at least one valid 'Not Published in Official Records' badge exists."""
    if isinstance(obj, dict):
        if (
            obj.get("status") == "not_published"
            and obj.get("badge") == "Not Published in Official Records"
            and isinstance(obj.get("reason"), str)
            and obj["reason"].strip()
        ):
            return True
        return any(_contains_unpublished_badge(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_contains_unpublished_badge(item) for item in obj)
    return False


# ---------------------------------------------------------------------------
# 1. Health & Sources
# ---------------------------------------------------------------------------


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data.get("status") in {"ok", "healthy"}
    assert data.get("database_mode") in {"sqlite", "postgresql", "postgres"}
    assert data.get("councils_loaded", 0) > 340
    assert data.get("sources_loaded", 0) >= 11


def test_openapi_docs_and_cors_headers(client: TestClient) -> None:
    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200

    schema_resp = client.get("/openapi.json")
    assert schema_resp.status_code == 200
    paths = schema_resp.json().get("paths", {})
    for required_path in (
        "/api/v1/health",
        "/api/v1/sources",
        "/api/v1/overview",
        "/api/v1/councils",
        "/api/v1/councils/search",
        "/api/v1/councils/{lad_code}",
        "/api/v1/councils/{lad_code}/before-after",
        "/api/v1/map/choropleth",
        "/api/v1/compare",
        "/api/v1/export/{dataset}",
        "/api/v1/admin/cache/clear",
    ):
        assert required_path in paths, f"Missing OpenAPI route: {required_path}"

    for origin in ("http://localhost:3000", "http://127.0.0.1:3000", "http://[::1]:3000"):
        cors_resp = client.options(
            "/api/v1/health",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        assert cors_resp.status_code == 200
        assert cors_resp.headers.get("access-control-allow-origin") == origin


def test_sources_endpoint_citations_and_unpublished_catalog(client: TestClient) -> None:
    resp = client.get("/api/v1/sources")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    sources = data.get("sources") or data.get("data_sources")
    assert isinstance(sources, list) and len(sources) >= 11, (
        f"Expected >= 11 official sources in /api/v1/sources, got keys={list(data.keys())}"
    )
    for src in sources:
        _assert_valid_citation(src, f"source:{src.get('source_key')}")
        sha = src.get("file_sha256")
        if sha is not None:
            assert SHA256_REGEX.match(sha), f"Invalid SHA-256 on source {src.get('source_key')}: {sha}"

    unpublished = data.get("unpublished_metrics")
    assert isinstance(unpublished, list) and len(unpublished) >= 3, (
        "Expected explicit unpublished_metrics catalog in /api/v1/sources"
    )
    for item in unpublished:
        _assert_unpublished_badge(item, "sources.unpublished_metrics")

    caveats = data.get("statistical_caveats") or data.get("caveats")
    assert caveats, "Expected statistical caveats in /api/v1/sources"


# ---------------------------------------------------------------------------
# 2. National Overview
# ---------------------------------------------------------------------------


def test_overview_endpoint_structure_citations_and_math(client: TestClient) -> None:
    resp = client.get("/api/v1/overview")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    # Small boats
    sb = data["small_boats"]
    _assert_valid_citation(sb["citation"], "overview.small_boats")
    assert sb["cumulative_arrivals"] > 0
    assert isinstance(sb["daily_series"], list) and len(sb["daily_series"]) > 0

    # Demographics + unpublished religion badge
    demo = data["demographics"]
    _assert_valid_citation(demo["citation"], "overview.demographics")
    assert len(demo["top_nationalities"]) > 0
    assert len(demo["age_brackets"]) > 0
    assert len(demo["sex_breakdown"]) > 0
    assert _contains_unpublished_badge(demo.get("unpublished_fields")), (
        "overview.demographics must include 'Not Published in Official Records' badge (e.g. religion of small boat arrivals)"
    )

    # Asylum pipeline
    pipe = data["asylum_pipeline"]
    _assert_valid_citation(pipe["citation"], "overview.asylum_pipeline")
    assert pipe["total_backlog"] >= 0
    assert isinstance(pipe["quarterly_series"], list) and len(pipe["quarterly_series"]) > 0

    # Fiscal + unpublished per-hotel invoices badge
    fiscal = data["fiscal"]
    _assert_valid_citations_list(fiscal["citations"], "overview.fiscal")
    assert fiscal["home_office_asylum_spend_gbp_m"] > 0
    assert fiscal["fcdo_oda_in_donor_refugee_gbp_m"] > 0
    assert isinstance(fiscal["annual_series"], list) and len(fiscal["annual_series"]) > 0
    assert _contains_unpublished_badge(fiscal.get("unpublished_fields")), (
        "overview.fiscal must include 'Not Published in Official Records' badge (e.g. per-hotel commercial contract invoices)"
    )

    # Map summary & per-1,000 math check across all 340+ councils (polygons served by /api/v1/map/choropleth)
    map_summary = data["map_summary"]
    assert isinstance(map_summary, list) and len(map_summary) > 340
    nations_seen = set()
    for row in map_summary:
        pop = row["population"]
        assert pop > 0, f"Invalid population for {row['lad_code']}"
        nations_seen.add(row["nation"])

        expected_asylum_per_1000 = (row["asylum_support_total"] / pop) * 1000.0
        assert abs(row["asylum_support_per_1000"] - expected_asylum_per_1000) <= 0.05, (
            f"overview.map_summary asylum_support_per_1000 math error for {row['lad_code']}: "
            f"got {row['asylum_support_per_1000']}, expected {expected_asylum_per_1000:.4f}"
        )

        expected_hmo_per_1000 = (row["hmo_count"] / pop) * 1000.0
        assert abs(row["hmo_per_1000"] - expected_hmo_per_1000) <= 0.05, (
            f"overview.map_summary hmo_per_1000 math error for {row['lad_code']}: "
            f"got {row['hmo_per_1000']}, expected {expected_hmo_per_1000:.4f}"
        )

    assert {"England", "Scotland", "Wales", "Northern Ireland"}.issubset(nations_seen)

    # Top-level citations
    _assert_valid_citations_list(data["citations"], "overview.citations")


# ---------------------------------------------------------------------------
# 3. Council Search (Name, Full Postcode, Outcode, Invalid, Empty)
# ---------------------------------------------------------------------------


def test_councils_search_variants(client: TestClient) -> None:
    # Name search
    r_name = client.get("/api/v1/councils/search", params={"q": "Westminster"})
    assert r_name.status_code == 200, r_name.text
    d_name = r_name.json()
    _assert_valid_citation(d_name["citation"], "search.name")
    assert any(item["lad_code"] == "E09000033" for item in d_name["results"])

    # Exact postcode search
    r_pc = client.get("/api/v1/councils/search", params={"q": "SW1A1AA"})
    assert r_pc.status_code == 200, r_pc.text
    d_pc = r_pc.json()
    _assert_valid_citation(d_pc["citation"], "search.postcode")
    assert any(item["lad_code"] == "E09000033" for item in d_pc["results"])

    # Outcode search (M1 -> Manchester E08000003)
    r_out = client.get("/api/v1/councils/search", params={"q": "M1"})
    assert r_out.status_code == 200, r_out.text
    d_out = r_out.json()
    _assert_valid_citation(d_out["citation"], "search.outcode")
    assert any(item["lad_code"] == "E08000003" for item in d_out["results"])

    # Unknown query -> 200 with empty results, never 500
    r_inv = client.get("/api/v1/councils/search", params={"q": "INVALID999"})
    assert r_inv.status_code == 200, r_inv.text
    d_inv = r_inv.json()
    _assert_valid_citation(d_inv["citation"], "search.invalid")
    assert d_inv["results"] == []

    # Empty query -> all councils sorted by name
    r_all = client.get("/api/v1/councils/search", params={"q": ""})
    assert r_all.status_code == 200, r_all.text
    d_all = r_all.json()
    _assert_valid_citation(d_all["citation"], "search.empty")
    assert len(d_all["results"]) > 340
    names = [item["lad_name"] for item in d_all["results"]]
    assert names == sorted(names), f"Empty search results should be sorted by lad_name"


@pytest.mark.parametrize(
    "postcode,expected_lad,expected_nation",
    [
        ("CT16 1AA", "E07000108", "England"),
        ("SW1A 1AA", "E09000033", "England"),
        ("EH1 1YZ", "S12000036", "Scotland"),
        ("G1 1XQ", "S12000049", "Scotland"),
        ("CF10 1EP", "W06000015", "Wales"),
        ("BT1 5GS", "N09000003", "Northern Ireland"),
    ],
)
def test_councils_search_four_nations_postcodes(
    client: TestClient, postcode: str, expected_lad: str, expected_nation: str
) -> None:
    resp = client.get("/api/v1/councils/search", params={"q": postcode})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    _assert_valid_citation(data["citation"], f"search.{postcode}")
    assert any(
        item["lad_code"] == expected_lad and item["nation"] == expected_nation
        for item in data["results"]
    ), f"Postcode {postcode} did not resolve to {expected_lad} ({expected_nation}): {data['results']}"


def test_councils_paginated_directory_endpoint(client: TestClient) -> None:
    # Page 1
    r1 = client.get(
        "/api/v1/councils",
        params={"limit": 50, "offset": 0, "sort_by": "asylum_support_per_1000", "sort_dir": "desc"},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["total"] > 340
    assert d1["limit"] == 50
    assert d1["offset"] == 0
    assert len(d1["items"]) == 50
    assert {"England", "Scotland", "Wales", "Northern Ireland"}.issubset(set(d1["nations"]))
    assert len(d1["regions"]) >= 8
    _assert_valid_citations_list(d1["citations"], "councils.page1")

    # Verify descending sort order
    rates = [item["asylum_support_per_1000"] for item in d1["items"]]
    assert rates == sorted(rates, reverse=True)

    # Page 2 does not overlap Page 1
    r2 = client.get(
        "/api/v1/councils",
        params={"limit": 50, "offset": 50, "sort_by": "asylum_support_per_1000", "sort_dir": "desc"},
    )
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert len(d2["items"]) == 50
    p1_lads = {item["lad_code"] for item in d1["items"]}
    p2_lads = {item["lad_code"] for item in d2["items"]}
    assert not (p1_lads & p2_lads), "Paginated /api/v1/councils pages overlapped!"

    # Nation filter
    r_scot = client.get("/api/v1/councils", params={"nation": "Scotland", "limit": 100})
    assert r_scot.status_code == 200, r_scot.text
    d_scot = r_scot.json()
    assert d_scot["total"] == 32
    assert all(item["nation"] == "Scotland" for item in d_scot["items"])

    # Region filter
    r_lon = client.get("/api/v1/councils", params={"region": "London", "limit": 100})
    assert r_lon.status_code == 200, r_lon.text
    d_lon = r_lon.json()
    assert d_lon["total"] >= 30
    assert all(item["region"] == "London" for item in d_lon["items"])

    # Postcode q= filter
    r_pc = client.get("/api/v1/councils", params={"q": "EH1 1YZ"})
    assert r_pc.status_code == 200, r_pc.text
    d_pc = r_pc.json()
    assert d_pc["total"] >= 1
    assert any(item["lad_code"] == "S12000036" for item in d_pc["items"])


@pytest.mark.parametrize("metric", ["asylum_per_1000", "hmo_per_1000", "crime_per_1000"])
def test_map_choropleth_endpoint_geojson_and_warm_latency(
    client: TestClient, metric: str
) -> None:
    import time

    # Cold call populates TTL cache
    r_cold = client.get("/api/v1/map/choropleth", params={"metric": metric})
    assert r_cold.status_code == 200, r_cold.text

    # Warm call must respond in < 100ms
    t0 = time.perf_counter()
    resp = client.get("/api/v1/map/choropleth", params={"metric": metric})
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert resp.status_code == 200, resp.text
    assert elapsed_ms < 100.0, (
        f"Warm /api/v1/map/choropleth?metric={metric} took {elapsed_ms:.1f}ms (budget < 100ms)"
    )

    data = resp.json()
    assert data["type"] == "FeatureCollection"
    assert data["metric"] == metric
    assert data["total_councils"] > 340
    assert len(data["features"]) == data["total_councils"]
    _assert_valid_citations_list(data["citations"], f"map.choropleth.{metric}")

    # Validate GeoJSON feature structure
    for feat in data["features"][:25]:
        assert feat["type"] == "Feature"
        geom = feat["geometry"]
        assert isinstance(geom, dict) and geom.get("type") in {"Polygon", "MultiPolygon"}
        props = feat["properties"]
        assert props["lad_code"]
        assert props["population"] > 0
        assert "value" in props


def test_admin_cache_clear_endpoint(client: TestClient) -> None:
    resp = client.post("/api/v1/admin/cache/clear")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data.get("status") == "cleared"
    assert isinstance(data.get("timestamp"), str) and data["timestamp"].strip()


# ---------------------------------------------------------------------------
# 4. Council Dossier (England, Non-England Devolved Nations, Invalid 404)
# ---------------------------------------------------------------------------


def test_council_dossier_england_westminster(client: TestClient) -> None:
    resp = client.get("/api/v1/councils/E09000033")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    council = data["council"]
    assert council["lad_code"] == "E09000033"
    pop = council["population"]
    assert pop > 0

    # Asylum support + math
    asylum = data["asylum_support"]
    _assert_valid_citation(asylum["citation"], "dossier.asylum_support")
    assert len(asylum["quarterly_history"]) > 0
    expected_asylum_rate = (asylum["latest_total"] / pop) * 1000.0
    assert abs(asylum["latest_per_1000"] - expected_asylum_rate) <= 0.05, (
        f"Westminster latest_per_1000={asylum['latest_per_1000']} != {expected_asylum_rate:.4f}"
    )

    # Housing & HMO + GDPR check + math
    housing = data["housing_hmo"]
    _assert_valid_citations_list(housing["citations"], "dossier.housing_hmo")
    expected_hmo_rate = (housing["licensed_hmo_count"] / pop) * 1000.0
    assert abs(housing["hmo_per_1000"] - expected_hmo_rate) <= 0.05, (
        f"Westminster hmo_per_1000={housing['hmo_per_1000']} != {expected_hmo_rate:.4f}"
    )
    assert isinstance(housing.get("gdpr_notice"), str) and housing["gdpr_notice"].strip()

    for lic in housing.get("sample_licences", []):
        assert not (FORBIDDEN_PII_KEYS & set(lic.keys())), f"PII key leaked in sample_licences: {lic}"
        lic_str = json.dumps(lic)
        assert not EMAIL_REGEX.search(lic_str), f"Email leaked in sample_licences: {lic}"
        assert not UK_PHONE_REGEX.search(lic_str), f"Phone leaked in sample_licences: {lic}"

    # Baseline (England should have numeric IMD decile & score)
    baseline = data["baseline"]
    _assert_valid_citations_list(baseline["citations"], "dossier.baseline")
    assert isinstance(baseline["imd_decile"], (int, float)), (
        f"Expected numeric imd_decile for England council, got {baseline['imd_decile']!r}"
    )
    assert isinstance(baseline["imd_score"], (int, float)), (
        f"Expected numeric imd_score for England council, got {baseline['imd_score']!r}"
    )
    assert baseline["census_2021_religion"]
    assert baseline["census_2021_country_of_birth"]
    assert _contains_unpublished_badge(baseline.get("unpublished_metrics")), (
        "Council baseline must include 'Not Published in Official Records' unpublished_metrics"
    )

    # Crime summary
    crime = data["crime_summary"]
    _assert_valid_citation(crime["citation"], "dossier.crime_summary")
    assert crime["latest_12m_rate_per_1000"] >= 0
    assert crime["national_12m_rate_per_1000"] >= 0
    assert isinstance(crime["available_quarters"], list) and len(crime["available_quarters"]) > 0


@pytest.mark.parametrize("lad_code", ["S12000049", "W06000015", "N09000003"])
def test_council_dossier_devolved_nations_no_fabricated_english_imd(
    client: TestClient, lad_code: str
) -> None:
    """Glasgow, Cardiff, and Belfast MUST return UnpublishedMetric badges for English IMD (never fabricated numbers)."""
    resp = client.get(f"/api/v1/councils/{lad_code}")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["council"]["lad_code"] == lad_code
    baseline = data["baseline"]
    _assert_unpublished_badge(baseline["imd_decile"], f"{lad_code}.baseline.imd_decile")
    _assert_unpublished_badge(baseline["imd_score"], f"{lad_code}.baseline.imd_score")
    _assert_unpublished_badge(
        baseline["gp_patients_per_fte_doctor"], f"{lad_code}.baseline.gp_patients_per_fte_doctor"
    )

    # Verify per-1,000 math for devolved council too
    pop = data["council"]["population"]
    asylum = data["asylum_support"]
    assert abs(asylum["latest_per_1000"] - (asylum["latest_total"] / pop) * 1000.0) <= 0.05
    housing = data["housing_hmo"]
    assert abs(housing["hmo_per_1000"] - (housing["licensed_hmo_count"] / pop) * 1000.0) <= 0.05


def test_council_dossier_invalid_returns_404(client: TestClient) -> None:
    resp = client.get("/api/v1/councils/INVALID")
    assert resp.status_code == 404, f"Expected 404 for unknown council, got {resp.status_code}: {resp.text}"


# ---------------------------------------------------------------------------
# 5. Before & After Crime Analysis
# ---------------------------------------------------------------------------


def test_before_after_analysis_valid_and_invalid(client: TestClient) -> None:
    resp = client.get(
        "/api/v1/councils/E08000003/before-after",
        params={"anchor_quarter": "2023-Q3", "window_months": 12},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()

    _assert_valid_citations_list(data["citations"], "before_after.citations")
    assert isinstance(data.get("statistical_caveat"), str) and len(data["statistical_caveat"].strip()) >= 20
    assert isinstance(data.get("monthly_series"), list) and len(data["monthly_series"]) > 0

    periods_seen = set()
    for pt in data["monthly_series"]:
        assert "year_month" in pt
        assert isinstance(pt["local_rate_per_1000"], (int, float))
        assert isinstance(pt["regional_rate_per_1000"], (int, float))
        assert isinstance(pt["national_rate_per_1000"], (int, float))
        periods_seen.add(pt["period"])
    assert len(periods_seen) >= 2, f"Expected both before and after periods, saw {periods_seen}"
    assert "asylum_context" in data and data["asylum_context"] is not None

    # Validation errors -> 422
    bad_q = client.get(
        "/api/v1/councils/E08000003/before-after",
        params={"anchor_quarter": "2023-Q9", "window_months": 12},
    )
    assert bad_q.status_code == 422, f"Expected 422 for bad anchor_quarter, got {bad_q.status_code}"

    bad_w = client.get(
        "/api/v1/councils/E08000003/before-after",
        params={"anchor_quarter": "2023-Q3", "window_months": 60},
    )
    assert bad_w.status_code == 422, f"Expected 422 for out-of-range window_months, got {bad_w.status_code}"

    # Unknown council -> 404
    bad_lad = client.get(
        "/api/v1/councils/INVALID/before-after",
        params={"anchor_quarter": "2023-Q3", "window_months": 12},
    )
    assert bad_lad.status_code == 404, f"Expected 404 for unknown council, got {bad_lad.status_code}"


# ---------------------------------------------------------------------------
# 6. Multi-Council Compare
# ---------------------------------------------------------------------------


def test_compare_endpoint_valid_and_partial_missing(client: TestClient) -> None:
    resp = client.get("/api/v1/compare", params={"lads": "E09000007,E08000003"})
    assert resp.status_code == 200, resp.text
    data = resp.json()

    _assert_valid_citations_list(data["citations"], "compare.citations")
    assert data.get("missing_lads", []) == []

    councils = data.get("councils") or data.get("items") or data.get("comparisons")
    assert isinstance(councils, list) and len(councils) == 2, (
        f"Expected 2 compared councils, got keys={list(data.keys())}"
    )
    returned_lads = {c.get("lad_code") or c.get("council", {}).get("lad_code") for c in councils}
    assert returned_lads == {"E09000007", "E08000003"}

    # Verify per-1,000 math consistency on every compared council
    for c in councils:
        pop = c["population"]
        assert abs(c["asylum_support_per_1000"] - (c["asylum_support_total"] / pop) * 1000.0) <= 0.05
        assert abs(c["hmo_per_1000"] - (c["hmo_count"] / pop) * 1000.0) <= 0.05

    # Compare including a devolved nation (Glasgow) must still show UnpublishedMetric for English IMD
    resp_dev = client.get("/api/v1/compare", params={"lads": "E09000033,S12000049"})
    assert resp_dev.status_code == 200, resp_dev.text
    glasgow_cmp = next(c for c in resp_dev.json()["councils"] if c["lad_code"] == "S12000049")
    _assert_unpublished_badge(glasgow_cmp["imd_decile"], "compare.S12000049.imd_decile")
    _assert_unpublished_badge(glasgow_cmp["imd_score"], "compare.S12000049.imd_score")

    # Check graceful missing_lads handling (must NOT 500)
    resp_partial = client.get("/api/v1/compare", params={"lads": "E09000007,INVALID99"})
    assert resp_partial.status_code == 200, resp_partial.text
    d_partial = resp_partial.json()
    assert "INVALID99" in d_partial.get("missing_lads", [])

    # More than 4 councils -> 422
    resp_too_many = client.get(
        "/api/v1/compare",
        params={"lads": "E09000007,E08000003,E09000033,S12000049,W06000015"},
    )
    assert resp_too_many.status_code == 422


# ---------------------------------------------------------------------------
# 7. Data Export (CSV with Citation Headers, JSON, Unknown 404, All Datasets)
# ---------------------------------------------------------------------------


def test_export_asylum_support_csv_citations_and_headers(client: TestClient) -> None:
    resp = client.get("/api/v1/export/asylum_support", params={"format": "csv"})
    assert resp.status_code == 200, resp.text
    assert "text/csv" in resp.headers.get("content-type", "").lower()

    # Required HTTP citation headers
    assert resp.headers.get("X-Source-Title"), "Missing X-Source-Title header on CSV export"
    assert resp.headers.get("X-Source-Url", "").startswith("https://"), (
        f"Missing/invalid X-Source-Url header: {resp.headers.get('X-Source-Url')}"
    )
    assert resp.headers.get("X-Publication-Date"), "Missing X-Publication-Date header on CSV export"

    # Embedded citation comment lines in CSV body
    body = resp.text
    comment_lines = [line for line in body.splitlines() if line.startswith("#")]
    comment_block = "\n".join(comment_lines)
    assert "# source_title:" in comment_block, f"Missing '# source_title:' in CSV header:\n{comment_block}"
    assert "# source_url:" in comment_block, f"Missing '# source_url:' in CSV header:\n{comment_block}"
    assert "# publication_date:" in comment_block, f"Missing '# publication_date:' in CSV header:\n{comment_block}"
    assert "# methodology_note:" in comment_block, f"Missing '# methodology_note:' in CSV header:\n{comment_block}"

    # Verify non-comment CSV rows parse cleanly
    data_lines = [line for line in body.splitlines() if line.strip() and not line.startswith("#")]
    reader = csv.DictReader(io.StringIO("\n".join(data_lines)))
    rows = list(reader)
    assert len(rows) > 0, "CSV export returned 0 data rows"
    assert "lad_code" in (reader.fieldnames or [])


def test_export_asylum_support_json(client: TestClient) -> None:
    resp = client.get("/api/v1/export/asylum_support", params={"format": "json"})
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["dataset"] == "asylum_support"
    _assert_valid_citations_list(data["citations"], "export.json.citations")
    assert isinstance(data["data"], list) and len(data["data"]) > 0
    assert data["row_count"] == len(data["data"])


def test_export_nonexistent_returns_404(client: TestClient) -> None:
    resp = client.get("/api/v1/export/nonexistent", params={"format": "csv"})
    assert resp.status_code == 404, f"Expected 404 for unknown dataset, got {resp.status_code}"


@pytest.mark.parametrize("dataset", ALL_EXPORT_DATASETS)
def test_export_all_8_datasets_and_hmo_gdpr(client: TestClient, dataset: str) -> None:
    resp = client.get(f"/api/v1/export/{dataset}", params={"format": "json"})
    assert resp.status_code == 200, f"Export failed for dataset '{dataset}': {resp.text}"
    payload = resp.json()
    assert payload["dataset"] == dataset
    _assert_valid_citations_list(payload["citations"], f"export.{dataset}")
    assert payload["row_count"] == len(payload["data"])
    assert payload["row_count"] > 0

    if dataset == "hmo_registers":
        serialized = json.dumps(payload["data"])
        assert not EMAIL_REGEX.search(serialized), "Email PII leaked in hmo_registers JSON export"
        assert not UK_PHONE_REGEX.search(serialized), "Phone PII leaked in hmo_registers JSON export"
        for row in payload["data"]:
            assert not (FORBIDDEN_PII_KEYS & set(row.keys())), f"PII column leaked in export: {row}"

        csv_resp = client.get("/api/v1/export/hmo_registers", params={"format": "csv"})
        assert csv_resp.status_code == 200
        assert "# source_title:" in csv_resp.text
        assert "# source_url:" in csv_resp.text
        assert not EMAIL_REGEX.search(csv_resp.text), "Email PII leaked in hmo_registers CSV export"
        assert not UK_PHONE_REGEX.search(csv_resp.text), "Phone PII leaked in hmo_registers CSV export"
