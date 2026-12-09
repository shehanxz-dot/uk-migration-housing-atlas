# Public Deployment Guide — UK Migration & Housing Atlas

This guide covers deploying the full-stack platform (PostgreSQL 16 + PostGIS, FastAPI + ETL Pipeline, Next.js 15 Frontend) to **Railway**, **Render**, or a **Linux VPS (Ubuntu + Docker Compose + Caddy/Nginx HTTPS)**.

---

## 1. Railway Deployment

1. **Create a Railway Project** and connect your Git repository.
2. **Add PostgreSQL + PostGIS**:
   - Provision a PostgreSQL service (or `postgis/postgis:16-3.4` Docker image).
   - Run `db/migrations/001_init.sql` against the database once provisioned (or let `pipeline.seed_sample_snapshot` apply it on first boot).
3. **Deploy Backend Service**:
   - Root Directory: `/` (repository root)
   - Dockerfile Path: `infra/Dockerfile.backend`
   - Environment Variables:
     - `DATABASE_URL`: `${{Postgres.DATABASE_URL}}`
     - `DB_AUTO_FALLBACK`: `false`
     - `CORS_ORIGINS`: `https://<your-frontend-domain>.up.railway.app`
     - `ATLAS_ADMIN_TOKEN`: `<strong-random-secret>`
   - Healthcheck Path: `/api/v1/health`
4. **Deploy Frontend Service**:
   - Root Directory: `/` (repository root)
   - Dockerfile Path: `infra/Dockerfile.frontend`
   - Build & Runtime Variable:
     - `NEXT_PUBLIC_API_URL`: `https://<your-backend-domain>.up.railway.app`
5. **Weekly ETL Cron**:
   - Add a Railway Cron service (`0 10 * * 5` — Fridays at 10:00 UTC) using `infra/Dockerfile.backend` with command:
     ```sh
     python -m pipeline.run_etl --all && python -c "import os, urllib.request; req = urllib.request.Request('https://<your-backend-domain>.up.railway.app/api/v1/admin/cache/clear', method='POST', headers={'X-Admin-Token': os.environ['ATLAS_ADMIN_TOKEN']}); print(urllib.request.urlopen(req).read().decode())"
     ```

---

## 2. Render Deployment

1. **PostgreSQL Database**:
   - Create a **Render PostgreSQL** instance and enable PostGIS (`CREATE EXTENSION IF NOT EXISTS postgis;`) or apply `db/migrations/001_init.sql`.
2. **Backend Web Service (Docker)**:
   - Environment: **Docker**
   - Docker Context: `.`
   - Dockerfile Path: `infra/Dockerfile.backend`
   - Health Check Path: `/api/v1/health`
   - Environment Variables:
     - `DATABASE_URL`: Internal Database URL from Render Postgres
     - `DB_AUTO_FALLBACK`: `false`
     - `CORS_ORIGINS`: `https://<your-frontend-service>.onrender.com`
     - `ATLAS_ADMIN_TOKEN`: `<strong-random-secret>`
3. **Frontend Web Service (Docker)**:
   - Environment: **Docker**
   - Docker Context: `.`
   - Dockerfile Path: `infra/Dockerfile.frontend`
   - Environment Variables:
     - `NEXT_PUBLIC_API_URL`: `https://<your-backend-service>.onrender.com`
4. **Weekly ETL Cron Job**:
   - Create a **Render Cron Job** (`0 10 * * 5`, Fridays 10:00 UTC) using the same repo and `DATABASE_URL` + `ATLAS_ADMIN_TOKEN`:
     ```sh
     python -m pipeline.run_etl --all && curl -sf -X POST -H "X-Admin-Token: $ATLAS_ADMIN_TOKEN" https://<your-backend-service>.onrender.com/api/v1/admin/cache/clear
     ```

---

## 3. Linux VPS (Ubuntu + Docker Compose + Caddy/Nginx HTTPS)

### Prerequisites
- Ubuntu 22.04 / 24.04 LTS with Docker Engine and Docker Compose v2 installed.
- Domain name pointed to your VPS IP (e.g., `atlas.example.org` and `api.atlas.example.org`).

### Step 1: Clone & Configure Environment
```bash
git clone <your-repo-url> /opt/uk-migration-housing-atlas
cd /opt/uk-migration-housing-atlas
cp .env.example .env
```

Edit `.env` for production:
```env
POSTGRES_USER=atlas
POSTGRES_PASSWORD=<strong-db-password>
POSTGRES_DB=uk_atlas
DOCKER_DATABASE_URL=postgresql://atlas:<strong-db-password>@db:5432/uk_atlas
DB_AUTO_FALLBACK=false
CORS_ORIGINS=https://atlas.example.org
NEXT_PUBLIC_API_URL=https://api.atlas.example.org
ATLAS_ADMIN_TOKEN=<strong-random-secret>
```

### Step 2: Start Stack with Docker Compose
```bash
docker compose --env-file .env -f infra/docker-compose.yml up -d --build
```

Verify health:
```bash
docker compose -f infra/docker-compose.yml ps
curl -sf http://127.0.0.1:8000/api/v1/health
```

### Step 3: Reverse Proxy with Automatic HTTPS (Caddy)
Install Caddy (`apt install -y caddy`) and configure `/etc/caddy/Caddyfile`:
```caddy
atlas.example.org {
    reverse_proxy 127.0.0.1:3000
}

api.atlas.example.org {
    reverse_proxy 127.0.0.1:8000
}
```
Reload Caddy:
```bash
sudo systemctl reload caddy
```

*(If using Nginx + Certbot instead, proxy `atlas.example.org` to `127.0.0.1:3000` and `api.atlas.example.org` to `127.0.0.1:8000`, then run `certbot --nginx`.)*

### Step 4: Weekly Friday 10:00 UTC ETL Cron & Cache Invalidation
Add a root/deploy crontab entry (`crontab -e`):
```cron
0 10 * * 5 cd /opt/uk-migration-housing-atlas && /usr/bin/docker compose --env-file .env -f infra/docker-compose.yml exec -T backend python -m pipeline.run_etl --all >> /var/log/uk-atlas-etl.log 2>&1 && /usr/bin/curl -sf -X POST -H "X-Admin-Token: <strong-random-secret>" http://127.0.0.1:8000/api/v1/admin/cache/clear >> /var/log/uk-atlas-etl.log 2>&1
```
