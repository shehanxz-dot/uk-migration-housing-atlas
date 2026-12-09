# Cloudflare Workers + D1 Deployment Guide

Deploy the entire **UK Migration & Housing Atlas** (Next.js 15 frontend + `/api/v1/*` TypeScript API Worker + SQLite-compatible Cloudflare D1 database) globally on Cloudflare's edge network—while keeping local `start-local.ps1` (FastAPI + SQLite) working unchanged.

---

## Quick 4-Step Setup

### 1. Authenticate Wrangler
```powershell
npx.cmd wrangler login
```

### 2. Create the Cloudflare D1 Database
```powershell
npx.cmd wrangler d1 create uk-atlas-db
```
Copy the returned `database_id` into both [`wrangler.toml`](../wrangler.toml) and [`frontend/wrangler.toml`](../frontend/wrangler.toml), replacing `REPLACE_WITH_YOUR_D1_DATABASE_ID`.

### 3. Seed D1 Schema & Initial Data
Export the local SQLite database into D1-safe SQL chunks (no `PRAGMA`/`BEGIN`/`COMMIT`, `<90 KB` statements):
```powershell
.\.venv\Scripts\python.exe -m pipeline.export_d1_sql --db data/uk_atlas.db --out-dir cloudflare/d1_export
```
Execute each generated `.sql` file in order against your remote D1 database:
```powershell
Get-ChildItem cloudflare\d1_export\*.sql | Sort-Object Name | ForEach-Object {
    npx.cmd wrangler d1 execute uk-atlas-db --remote --yes --file="$($_.FullName)"
}
```

### 4. Deploy to Cloudflare Workers
```powershell
npm.cmd run deploy
```
*(Runs `opennextjs-cloudflare build && opennextjs-cloudflare deploy` from `frontend/`.)*

---

## Automated Weekly Refresh (GitHub Actions)

The workflow [`.github/workflows/weekly-etl.yml`](../.github/workflows/weekly-etl.yml) runs every **Friday at 10:00 AM UTC** (`0 10 * * 5`), executes `python -m pipeline.run_etl --all`, enforces `pytest pipeline/tests -v` (0% discrepancy & strict GDPR checks), exports D1 SQL chunks, and pushes them to `uk-atlas-db`.

Add these **2 repository secrets** in GitHub (**Settings → Secrets and variables → Actions**):
1. `CLOUDFLARE_API_TOKEN` — Cloudflare API token with **D1:Edit** permission.
2. `CLOUDFLARE_ACCOUNT_ID` — Your Cloudflare Account ID.

You can also trigger the workflow manually via **Actions → Weekly UK Atlas ETL & D1 Sync → Run workflow** (with an optional `dry_run` flag).

---

## Local Development Remains Unchanged

Cloudflare deployment uses `NEXT_PUBLIC_API_URL=""` (same-origin `/api/v1/*` handled by `frontend/src/app/api/v1/[...path]/route.ts` + `cloudflare/api-worker.ts`). Local Windows 11 development with `.\start-local.ps1` continues to run FastAPI on port `8000` and Next.js on port `3000` with zero changes required.
