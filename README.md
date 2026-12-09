# UK Migration & Housing Atlas

An open, verifiable, citation-backed civic data platform exploring UK irregular migration, asylum accommodation, housing pressures, local crime, and public finance across UK Local Authority Districts (LADs).

---

## Mission

Public debate on migration, asylum accommodation, and local housing pressure often relies on fragmented spreadsheets or unverified claims. **UK Migration & Housing Atlas** brings together official UK government, statistical agency, police, and health datasets across **350+ UK Local Authority Districts** (England, Scotland, Wales, and Northern Ireland) into a unified, reproducible database, REST API, and interactive Next.js explorer—with every metric traced back to its exact official source, publication date, methodology note, and file SHA-256 hash.

The web UI defaults to **Dark Mode** (`#0b1120`) with a persistent **Dark / Light** theme toggle in the top navigation bar.

---

## Strict Data Integrity & UK GDPR Rules

1. **Zero Discrepancy Tolerance**: Automated ETL connectors reconcile parsed spreadsheet totals against published summary totals with **0% discrepancy tolerance** (`reconcile_spreadsheet_totals` raises `ValueError` on any mismatch).
2. **No Fabricated Metrics**: Cross-nation differences are respected strictly. For example, English Indices of Deprivation (IMD) apply only to England; councils in Scotland, Wales, and Northern Ireland return `"Not Published in Official Records"` rather than estimated or interpolated values.
3. **Full Citation & Provenance**: Every API response and CSV/JSON export includes `source_title`, `source_url`, `publication_date`, and `methodology_note`. Raw downloads are logged in `data_sources` with 64-character SHA-256 checksums.
4. **Strict UK GDPR Redaction**: Public HMO (House in Multiple Occupation) registers frequently list private landlords' personal names, home addresses, emails, and phone numbers. All HMO records pass through `pipeline/gdpr.py` (`redact_hmo_record`) before storage, stripping all personal identifiers and retaining only property-level licensing attributes (`lad_code`, normalized `postcode`, `licence_reference`, `max_occupants`, `max_households`, `bedrooms`, `issue_date`, `expiry_date`).

---

## Official UK Data Sources (11 Registered Sources)

| # | Dataset / Domain | Publisher | Official URL |
|---|---|---|---|
| 1 | Small Boat Arrivals & Prevented Crossings | Home Office / GOV.UK | https://www.gov.uk/government/publications/migrants-detected-crossing-the-english-channel-in-small-boats |
| 2 | Quarterly Immigration System Statistics (`Irr_D01`, `Asy_D01`, `Asy_D03`, `Asy_D11`, `Ret_D01`) | Home Office / GOV.UK | https://www.gov.uk/government/statistical-data-sets/immigration-system-statistics-data-tables |
| 3 | Street-Level & Local Crime Monthly | UK Police (`data.police.uk`) | https://data.police.uk/docs/ & https://data.police.uk/data/ |
| 4 | Local Authority HMO Registers (CKAN API) | data.gov.uk / Local Councils | https://www.data.gov.uk/api/3/action/package_search?q=HMO+register |
| 5 | Statutory Homelessness & Temporary Accommodation | MHCLG / GOV.UK | https://www.gov.uk/government/collections/homelessness-statistics |
| 6 | ONS Postcode Directory & LAD Boundaries | ONS Open Geography Portal | https://geoportal.statistics.gov.uk/ |
| 7 | Population, Demographics & Census 2021 | ONS Nomis API | https://www.nomisweb.co.uk/api/v01/help |
| 8 | English Indices of Deprivation (IMD) | MHCLG / GOV.UK | https://www.gov.uk/government/collections/english-indices-of-deprivation |
| 9 | Home Office Annual Report & Accounts | Home Office / GOV.UK | https://www.gov.uk/government/collections/home-office-annual-reports-and-accounts |
| 10 | Statistics on International Development (ODA In-Donor Refugee Costs) | FCDO / GOV.UK | https://www.gov.uk/government/collections/statistics-on-international-development |
| 11 | General & Personal Medical Services (GP Workforce) | NHS England / NHS Digital | https://digital.nhs.uk/data-and-information/publications/statistical/general-and-personal-medical-services |

---

## Quick Start (Windows 11 — Zero-Docker Local Mode)

Requires **Python 3.12+** and **Node.js 20+**.

```powershell
powershell -ExecutionPolicy Bypass -File .\start-local.ps1
```

What this does:
1. Creates `.venv` at the repository root (if missing) and installs `pipeline/requirements.txt` and `backend/requirements.txt`.
2. Seeds the local SQLite database at `data/uk_atlas.db` idempotently (`python -m pipeline.seed_sample_snapshot`).
3. Installs frontend dependencies in `frontend/` via `npm.cmd install` (if `frontend/node_modules` is missing) and builds the Next.js production bundle (`npm.cmd run build`) if `.next/BUILD_ID` is missing or source files have changed.
4. Starts the FastAPI backend (`http://0.0.0.0:8000`) and waits for `/api/v1/health`.
5. Starts the Next.js frontend in production mode (`next start` on `http://0.0.0.0:3000`) and waits for HTTP 200 readiness.
6. Cleanly terminates both processes when you press `Ctrl+C`.

Useful flags:
- `-SkipInstall`: Skip `pip install` for fast restarts after dependencies are already installed.
- `-Rebuild`: Force a fresh `npm.cmd run build` before starting Next.js in production mode.
- `-Dev`: Run Next.js in development mode (`next dev`) instead of production `next start`.

```powershell
powershell -ExecutionPolicy Bypass -File .\start-local.ps1 -SkipInstall
```

---

## Quick Start (Docker Compose — PostgreSQL 16 + PostGIS)

Copy `.env.example` to `.env` if you want to customize credentials or ports, then run:

```powershell
docker compose -f infra/docker-compose.yml up --build
```

Or via the Windows launcher (automatically falls back to local SQLite mode if the Docker daemon is not running):

```powershell
powershell -ExecutionPolicy Bypass -File .\start-local.ps1 -UseDocker
```

Services:
- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **Swagger / OpenAPI Docs**: http://localhost:8000/docs
- **PostgreSQL + PostGIS**: `localhost:5432` (`atlas` / `atlas` / `uk_atlas`)

---

## Live Official Data Ingestion (ETL Pipeline)

To fetch and ingest live data from GOV.UK, ONS, Police UK, and NHS Digital:

```powershell
# Activate root virtual environment
.\.venv\Scripts\Activate.ps1

# Run all live ETL connectors
python -m pipeline.run_etl --all

# Or run a specific connector
python -m pipeline.run_etl --connector small_boats
python -m pipeline.run_etl --connector immigration_stats
python -m pipeline.run_etl --connector police_crime

# Re-seed the verified sample snapshot
python -m pipeline.run_etl --seed
```

### Weekly Automated Refresh (Windows Task Scheduler)

Schedule a weekly Friday 10:00 AM ETL refresh + API cache invalidation (`POST /api/v1/admin/cache/clear`) using `scripts/register-weekly-refresh.ps1`:

```powershell
# Preview the scheduled task configuration without admin privileges
powershell -ExecutionPolicy Bypass -File .\scripts\register-weekly-refresh.ps1 -DryRun

# Register (or update with -Force) in Windows Task Scheduler
powershell -ExecutionPolicy Bypass -File .\scripts\register-weekly-refresh.ps1 -Force

# Run the weekly ETL + cache clear manually at any time (logs to logs/etl_refresh.log)
powershell -ExecutionPolicy Bypass -File .\scripts\run-weekly-etl.ps1
```

---

## Public Deployment

- **Cloudflare Workers + D1 + Weekly GitHub Action (Recommended Serverless)**: Deploy both the Next.js 15 frontend and `/api/v1/*` TypeScript D1 API (`cloudflare/api-worker.ts`) to Cloudflare Workers with automated Friday 10:00 UTC ETL sync via [`.github/workflows/weekly-etl.yml`](.github/workflows/weekly-etl.yml). See [infra/CLOUDFLARE_DEPLOY.md](infra/CLOUDFLARE_DEPLOY.md).
- **Railway, Render & Linux VPS (Docker + PostGIS)**: See [infra/DEPLOYMENT.md](infra/DEPLOYMENT.md) for step-by-step production deployment guides for **Railway**, **Render**, and **Linux VPS (Ubuntu + Docker Compose + Caddy/Nginx HTTPS + PostgreSQL 16 PostGIS + weekly cron)**.

---

## Running Tests & Verification

### Python (Pipeline & Backend API Audit)

```powershell
.\.venv\Scripts\Activate.ps1
pytest pipeline/tests backend/tests -v
```

### Frontend (TypeScript & Production Build)

On Windows PowerShell, use `npm.cmd` and `npx.cmd` to avoid `npm.ps1` execution policy blocks:

```powershell
Set-Location frontend
npx.cmd tsc --noEmit
npm.cmd run build
```
