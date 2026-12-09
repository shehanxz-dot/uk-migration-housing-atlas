"""Adversarial parity & config audit for the Cloudflare Workers + D1 TypeScript API engine."""

from __future__ import annotations

import json
import subprocess
import tomllib
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
LIVE_DB_PATH = REPO_ROOT / "data" / "uk_atlas.db"
WORKER_TS_PATH = REPO_ROOT / "cloudflare" / "api-worker.ts"

NODE_HARNESS_SCRIPT = r"""
import { DatabaseSync } from "node:sqlite";
import { pathToFileURL } from "node:url";

const [workerPath, dbPath] = process.argv.slice(2);
const mod = await import(pathToFileURL(workerPath).href);
const handleApiRequest = mod.handleApiRequest;
if (typeof handleApiRequest !== "function") {
  throw new Error("cloudflare/api-worker.ts did not export handleApiRequest");
}

const rawDb = new DatabaseSync(dbPath, { readOnly: true });

function makeD1Adapter(sqliteDb) {
  function makeStmt(query, bound = []) {
    return {
      bind(...values) {
        return makeStmt(query, values);
      },
      async first(colName) {
        const stmt = sqliteDb.prepare(query);
        const row = stmt.get(...bound);
        if (!row) return null;
        if (colName !== undefined) return row[colName] ?? null;
        return { ...row };
      },
      async all() {
        const stmt = sqliteDb.prepare(query);
        const rows = stmt.all(...bound).map((r) => ({ ...r }));
        return { results: rows, success: true };
      },
      async run() {
        const stmt = sqliteDb.prepare(query);
        stmt.run(...bound);
        return { results: [], success: true };
      },
    };
  }
  return {
    prepare(query) {
      return makeStmt(query, []);
    },
  };
}

const d1 = makeD1Adapter(rawDb);

async function call(path, { method = "GET", headers = {}, env = {} } = {}) {
  const req = new Request(`https://atlas.example.workers.dev${path}`, { method, headers });
  const resp = await handleApiRequest(req, d1, env);
  const text = await resp.text();
  const hdrs = {};
  resp.headers.forEach((v, k) => {
    hdrs[k.toLowerCase()] = v;
  });
  let jsonBody = null;
  try {
    jsonBody = JSON.parse(text);
  } catch {
    // non-JSON (e.g. CSV)
  }
  return { status: resp.status, headers: hdrs, text, json: jsonBody };
}

const results = {
  health: await call("/api/v1/health"),
  sources: await call("/api/v1/sources"),
  overview: await call("/api/v1/overview"),
  councils_scotland: await call("/api/v1/councils?limit=25&nation=Scotland"),
  search_edinburgh: await call("/api/v1/councils/search?q=EH1%201YZ"),
  search_dover: await call("/api/v1/councils/search?q=CT16%201AA"),
  search_cardiff: await call("/api/v1/councils/search?q=CF10%201EP"),
  search_belfast: await call("/api/v1/councils/search?q=BT1%205GS"),
  dossier_westminster: await call("/api/v1/councils/E09000033"),
  dossier_glasgow: await call("/api/v1/councils/S12000049"),
  dossier_invalid: await call("/api/v1/councils/INVALID"),
  before_after: await call("/api/v1/councils/E08000003/before-after?anchor_quarter=2023-Q3&window_months=12"),
  before_after_bad: await call("/api/v1/councils/E08000003/before-after?anchor_quarter=2023-Q9&window_months=12"),
  compare: await call("/api/v1/compare?lads=E09000007,E08000003"),
  compare_too_many: await call("/api/v1/compare?lads=E09000007,E08000003,E09000033,S12000049,W06000015"),
  choropleth: await call("/api/v1/map/choropleth?metric=asylum_per_1000"),
  export_csv: await call("/api/v1/export/asylum_support?format=csv"),
  export_json: await call("/api/v1/export/asylum_support?format=json"),
  export_404: await call("/api/v1/export/nonexistent?format=csv"),
  cache_clear_open: await call("/api/v1/admin/cache/clear", { method: "POST" }),
  cache_clear_401: await call("/api/v1/admin/cache/clear", {
    method: "POST",
    headers: { "X-Admin-Token": "wrong" },
    env: { ATLAS_ADMIN_TOKEN: "secret123" },
  }),
  cache_clear_auth: await call("/api/v1/admin/cache/clear", {
    method: "POST",
    headers: { "X-Admin-Token": "secret123" },
    env: { ATLAS_ADMIN_TOKEN: "secret123" },
  }),
};

rawDb.close();
process.stdout.write(JSON.stringify(results));
"""


def _assert_valid_citation(c: dict) -> None:
    assert isinstance(c, dict)
    for k in ("source_title", "source_url", "publication_date", "methodology_note"):
        assert isinstance(c.get(k), str) and c[k].strip(), f"Invalid citation field '{k}': {c}"
    assert c["source_url"].startswith("https://")


def _assert_unpublished(obj: dict) -> None:
    assert isinstance(obj, dict)
    assert obj.get("status") == "not_published"
    assert obj.get("badge") == "Not Published in Official Records"
    assert isinstance(obj.get("reason"), str) and len(obj["reason"].strip()) >= 10


def test_cloudflare_worker_api_parity(tmp_path: Path) -> None:
    """Execute cloudflare/api-worker.ts in Node against data/uk_atlas.db via node:sqlite and audit every endpoint."""
    assert LIVE_DB_PATH.exists(), f"Seeded SQLite DB missing at {LIVE_DB_PATH}"
    assert WORKER_TS_PATH.exists(), f"Cloudflare API worker missing at {WORKER_TS_PATH}"

    runner = tmp_path / "run_cf_worker_audit.mjs"
    runner.write_text(NODE_HARNESS_SCRIPT, encoding="utf-8")

    proc = subprocess.run(
        ["node", str(runner), str(WORKER_TS_PATH), str(LIVE_DB_PATH)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"Node D1 worker audit failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    res = json.loads(proc.stdout)

    # 1. Health
    h = res["health"]
    assert h["status"] == 200
    assert h["json"]["status"] == "ok"
    assert h["json"]["database_mode"] == "cloudflare-d1"
    assert h["json"]["councils_loaded"] > 340
    assert h["json"]["sources_loaded"] >= 11

    # 2. Sources
    s = res["sources"]
    assert s["status"] == 200
    assert len(s["json"]["sources"]) >= 11
    assert len(s["json"]["unpublished_metrics"]) >= 4
    for u in s["json"]["unpublished_metrics"]:
        _assert_unpublished(u)
    assert len(s["json"]["statistical_caveats"]) >= 3

    # 3. Overview
    ov = res["overview"]
    assert ov["status"] == 200
    ov_j = ov["json"]
    _assert_valid_citation(ov_j["small_boats"]["citation"])
    _assert_valid_citation(ov_j["demographics"]["citation"])
    _assert_valid_citation(ov_j["asylum_pipeline"]["citation"])
    assert len(ov_j["fiscal"]["citations"]) >= 1
    assert len(ov_j["map_summary"]) > 340
    assert all(item.get("boundary_geojson") is None for item in ov_j["map_summary"][:10])

    # 4. Paginated /api/v1/councils?limit=25&nation=Scotland
    cs = res["councils_scotland"]
    assert cs["status"] == 200
    assert cs["json"]["total"] == 32
    assert len(cs["json"]["items"]) == 25
    assert all(item["nation"] == "Scotland" for item in cs["json"]["items"])
    assert len(cs["json"]["citations"]) >= 1

    # 5. 4-Nation Postcode Search
    for key, expected_lad in (
        ("search_edinburgh", "S12000036"),
        ("search_dover", "E07000108"),
        ("search_cardiff", "W06000015"),
        ("search_belfast", "N09000003"),
    ):
        sr = res[key]
        assert sr["status"] == 200
        _assert_valid_citation(sr["json"]["citation"])
        assert any(r["lad_code"] == expected_lad for r in sr["json"]["results"]), (
            f"Worker search {key} failed to resolve {expected_lad}: {sr['json']}"
        )

    # 6. Westminster & Glasgow Dossiers + 404
    dw = res["dossier_westminster"]
    assert dw["status"] == 200
    assert dw["json"]["council"]["lad_code"] == "E09000033"
    assert isinstance(dw["json"]["baseline"]["imd_decile"], (int, float))
    assert isinstance(dw["json"]["baseline"]["imd_score"], (int, float))
    _assert_valid_citation(dw["json"]["asylum_support"]["citation"])

    dg = res["dossier_glasgow"]
    assert dg["status"] == 200
    assert dg["json"]["council"]["lad_code"] == "S12000049"
    _assert_unpublished(dg["json"]["baseline"]["imd_decile"])
    _assert_unpublished(dg["json"]["baseline"]["imd_score"])
    _assert_unpublished(dg["json"]["baseline"]["gp_patients_per_fte_doctor"])

    assert res["dossier_invalid"]["status"] == 404

    # 7. Before & After + 422
    ba = res["before_after"]
    assert ba["status"] == 200
    assert len(ba["json"]["monthly_series"]) > 0
    assert len(ba["json"]["by_category"]) > 0
    assert ba["json"]["statistical_caveat"]
    assert len(ba["json"]["citations"]) >= 1
    assert res["before_after_bad"]["status"] == 422

    # 8. Compare + 422
    cmp_r = res["compare"]
    assert cmp_r["status"] == 200
    assert {c["lad_code"] for c in cmp_r["json"]["councils"]} == {"E09000007", "E08000003"}
    assert len(cmp_r["json"]["citations"]) >= 1
    assert res["compare_too_many"]["status"] == 422

    # 9. Choropleth GeoJSON (361 features)
    ch = res["choropleth"]
    assert ch["status"] == 200
    ch_j = ch["json"]
    assert ch_j["type"] == "FeatureCollection"
    assert ch_j["total_councils"] > 340
    assert len(ch_j["features"]) == ch_j["total_councils"]
    assert len(ch_j["citations"]) >= 1
    for feat in ch_j["features"][:10]:
        assert feat["type"] == "Feature"
        assert feat["geometry"]["type"] in {"Polygon", "MultiPolygon"}

    # 10. CSV & JSON Exports + 404
    ecsv = res["export_csv"]
    assert ecsv["status"] == 200
    assert "text/csv" in ecsv["headers"].get("content-type", "")
    assert ecsv["headers"].get("x-source-url", "").startswith("https://")
    assert ecsv["headers"].get("x-source-title")
    assert "# source_title:" in ecsv["text"]
    assert "# source_url:" in ecsv["text"]

    ejson = res["export_json"]
    assert ejson["status"] == 200
    assert ejson["json"]["dataset"] == "asylum_support"
    assert ejson["json"]["row_count"] == len(ejson["json"]["data"]) > 0
    assert len(ejson["json"]["citations"]) >= 1

    assert res["export_404"]["status"] == 404

    # 11. Admin cache clear
    assert res["cache_clear_open"]["status"] == 200
    assert res["cache_clear_open"]["json"]["status"] == "cleared"
    assert res["cache_clear_401"]["status"] == 401
    assert res["cache_clear_auth"]["status"] == 200
    assert res["cache_clear_auth"]["json"]["status"] == "cleared"


def test_wrangler_toml_and_weekly_github_action_configs() -> None:
    """Validate root wrangler.toml, frontend/wrangler.toml, and .github/workflows/weekly-etl.yml."""
    for rel in ("wrangler.toml", "frontend/wrangler.toml"):
        path = REPO_ROOT / rel
        assert path.exists(), f"Missing {rel}"
        parsed = tomllib.loads(path.read_text(encoding="utf-8"))
        assert parsed.get("name") == "uk-migration-housing-atlas"
        d1_list = parsed.get("d1_databases", [])
        assert len(d1_list) >= 1 and d1_list[0].get("binding") == "DB"
        assert d1_list[0].get("database_name") == "uk-atlas-db"

    wf_path = REPO_ROOT / ".github" / "workflows" / "weekly-etl.yml"
    assert wf_path.exists(), "Missing .github/workflows/weekly-etl.yml"
    wf_text = wf_path.read_text(encoding="utf-8")
    wf_parsed = yaml.safe_load(wf_text)
    assert isinstance(wf_parsed, dict) and "jobs" in wf_parsed

    for required_token in (
        "0 10 * * 5",
        "workflow_dispatch",
        "pipeline.run_etl --all",
        "pytest pipeline/tests -v",
        "pipeline.export_d1_sql",
        "CLOUDFLARE_API_TOKEN",
        "CLOUDFLARE_ACCOUNT_ID",
    ):
        assert required_token in wf_text, f"Missing required workflow token: {required_token}"
