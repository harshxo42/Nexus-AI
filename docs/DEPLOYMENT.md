# Nexus AI — Cloud Deployment Plan (Student Portfolio & Production)

This guide outlines an actionable, cost-effective cloud deployment plan for **Nexus AI**, prioritizing free/low-cost tiers suitable for a student portfolio project while maintaining full production security (TLS, non-root Docker, fail-closed auth, pgvector, and Redis).

---

## 1. Recommended Cloud Architecture

```
┌──────────────────────────────────┐
│  Chrome MV3 Extension            │
│  (VITE_BUILD_ENV=production)     │
│  VITE_API_URL=https://api...     │
└────────────────┬─────────────────┘
                 │ HTTPS (TLS 1.3)
                 ▼
┌──────────────────────────────────┐
│  FastAPI Backend Container       │
│  (Render / Railway / Fly.io)     │
│  - Python 3.12 non-root user     │
│  - Auto `alembic upgrade head`   │
│  - /health & /ready probes       │
└───────┬──────────────────┬───────┘
        │ asyncpg + TLS    │ Redis + TLS
        ▼                  ▼
┌──────────────────┐ ┌──────────────────┐
│ Managed Postgres │ │ Managed Redis    │
│ + pgvector 16    │ │ (Upstash TLS)    │
│ (Neon / Supabase)│ │                  │
└──────────────────┘ └──────────────────┘
```

---

## 2. Affordable Infrastructure Stack & Cost Estimates

| Component | Recommended Provider | Free Tier & Limitations | Paid Upgrade (Always-On) |
|---|---|---|---|
| **FastAPI Docker Backend** | **Render** (Web Service) or **Railway** / **Fly.io** | **Render Free:** \$0/mo (512 MB RAM; spins down after 15 min inactivity → ~30s cold start). **Fly.io:** Low-cost micro-VMs. | **\$5–\$7/mo** (Render Starter / Railway Hobby — zero cold starts, 512 MB–1 GB RAM) |
| **PostgreSQL + pgvector** | **Neon** or **Supabase** | **Neon Free:** \$0/mo (0.5 GB storage, native `pgvector`, scales to zero after 5 min). **Supabase Free:** \$0/mo (500 MB, pauses after 7 days inactivity). | **\$19/mo** (Neon Launch) or **\$25/mo** (Supabase Pro) |
| **Managed Redis** | **Upstash Redis** | **Upstash Free:** \$0/mo (10,000 commands/day, 256 MB, built-in TLS on port 6379, zero cold starts). | **Pay-as-you-go** (~\$0.20 per 100k commands) |
| **Chrome Web Store** | Google Chrome Web Store | One-time **\$5** developer registration fee (if publishing publicly). | N/A |

> [!TIP]
> **Total Portfolio Cost:** **\$0/month** using Render Free + Neon Free (pgvector) + Upstash Redis Free (with expected cold-start latency on idle), or **~\$5–\$7/month** for always-on backend responsiveness.

---

## 3. Step-by-Step Deployment Checklist

### Step 1: Provision Managed PostgreSQL + pgvector (Neon / Supabase)
1. Create a PostgreSQL 16 project in Neon or Supabase.
2. Enable the `vector` extension in SQL console (if not already enabled):
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   ```
3. Note connection details: `POSTGRES_HOST`, `POSTGRES_PORT` (`5432`), `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`.
4. Set `POSTGRES_SSL_MODE=require` so **SQLAlchemy (`asyncpg`, `?ssl=require`)**, **Alembic (`psycopg` v3, `?sslmode=require`)**, and **LangGraph `PostgresSaver` (`psycopg` v3, `?sslmode=require`)** all enforce TLS using driver-specific parameters (with URL-encoded credentials).

### Step 2: Provision Managed Redis (Upstash)
1. Create a Redis database in [Upstash](https://upstash.com/) with **TLS enabled**.
2. Note `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD`, and set `REDIS_SSL=True`.

### Step 3: Deploy FastAPI Docker Backend (Render / Railway / Fly.io)
1. Connect your GitHub repository and select `backend/Dockerfile` with repo root `.` as the Docker build context (`.dockerignore` automatically excludes `.git`, `.venv`, `.env`, `extension/`, and `backend/tests/`).
2. Configure **Health Check Path**: `/health` (and readiness check `/ready`).
3. Container startup automatically runs `backend/entrypoint.sh`:
   - `alembic upgrade head` (creates/migrates all tables + pgvector columns).
   - `uvicorn backend.app.main:app --host 0.0.0.0 --port 8000`.
4. Verify live probes after deploy:
   - `GET https://<your-backend>/health` → HTTP 200 (`status: "online"`).
   - `GET https://<your-backend>/ready` → HTTP 200 (`database: "healthy"`, `redis: "healthy"`).

### Step 4: Configure Production Environment Variables (Names Only)
Set these exact environment variable names in your cloud provider's secret manager (never commit values to Git):

| Category | Variable Names |
|---|---|
| **App & Env** | `NEXUS_ENV` (`production`), `DEBUG` (`False`), `CORS_ORIGINS` (`["chrome-extension://<EXT_ID>"]`) |
| **AI Providers** | `AI_PROVIDER` (`gemini`), `DECISION_ENGINE` (`gemini`), `GEMINI_API_KEY`, `ALLOW_MOCK_IN_PRODUCTION` (`False`), `TYPESAFE_API_KEY` *(optional)* |
| **PostgreSQL + TLS** | `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_SSL_MODE` (`require`) |
| **Redis + TLS** | `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD`, `REDIS_SSL` (`True`), `RATE_LIMIT_ENABLED` (`True`) |
| **JWT & OAuth** | `JWT_SECRET`, `JWT_ALGORITHM` (`HS256`), `JWT_ISSUER`, `JWT_AUDIENCE`, `OAUTH_DEV_MODE` (`False`), `GOOGLE_OAUTH_ENABLED` (`True`), `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `CHROME_EXTENSION_ID` |

### Step 5: Build Production Chrome Extension
Production extension builds **enforce HTTPS** via `extension/src/config.ts` (`VITE_BUILD_ENV=production`) and reject `http://localhost`:
```powershell
cd extension
$env:VITE_API_URL = "https://<your-deployed-backend-domain>"
npm run build:prod
```
Package `extension/dist` into `extension/dist/nexus-ai-extension.zip` for Chrome Web Store upload (see [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md)).

---

## 4. Local Docker Compose (Development vs. Production)

- **Local Development (`docker-compose.yml`):**
  - Binds PostgreSQL (`127.0.0.1:5432`), Redis (`127.0.0.1:6379`), and backend (`127.0.0.1:8000`) exclusively to localhost.
  - Externalizes `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` via environment variables (with local dev defaults) while preserving `postgres_data` and `redis_data` volumes.
  - Defaults to `NEXUS_ENV=development`, `AI_PROVIDER=gemini`, `DECISION_ENGINE=langgraph`.
- **Production Override (`docker-compose.prod.yml`):**
  ```powershell
  docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
  ```
  - Enforces `NEXUS_ENV=production`, `DEBUG=False`, `OAUTH_DEV_MODE=False`, `AI_PROVIDER=gemini`, `DECISION_ENGINE=langgraph`, `ALLOW_MOCK_IN_PRODUCTION=False`, and requires `GEMINI_API_KEY`, `JWT_SECRET`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB`.

---

## 5. Verified Production Runtime Gate Results

- **Docker Image Audit (`backend/Dockerfile`):**
  - Non-root runtime user verified (`UID=10001`, `nexususer`).
  - Python dependencies verified importable under `nexususer` (`PYTHONUSERBASE=/home/nexususer/.local`).
  - Alembic config (`/app/alembic.ini`) and 4 migration files (`/app/backend/migrations/versions/*.py`) verified using `postgresql+psycopg://` (`psycopg` v3).
  - `/app/entrypoint.sh` verified LF line endings, `set -eu` fail-closed Alembic migration (`alembic upgrade head`), and `exec uvicorn` for graceful SIGTERM shutdown.
  - `.dockerignore` excludes `.env*`, `**/.env*`, `*.db`, `*.sqlite*`, `*.pem`, `*.key`, `credentials*.json`, and `client_secret*.json` (verified zero sensitive files in image).
- **Isolated Production-Mode Smoke Test (disposable pgvector + Redis containers):**
  - Startup fails closed (`exit=1`) when Alembic migrations fail.
  - Startup fails closed (`exit=3`) when `AI_PROVIDER=mock` in `NEXUS_ENV=production` (`ALLOW_MOCK_IN_PRODUCTION=False`).
  - Valid production startup passes `/health` (`200`, `environment: "production"`, `ai_provider: "gemini"`, `decision_engine: "langgraph"`), `/ready` (`200`, `database: "healthy"`, `redis: "healthy"`), and graceful `SIGTERM` shutdown (`exit=0`).
- **Regression & Secret Scan:**
  - Sandboxed backend regression (excluding Playwright UI tests): **186 passed, 16 skipped, 0 failed** (plus 17/17 Playwright Chromium UI & extraction tests passing).
  - Note: `DECISION_ENGINE` must be set to `gemini` (or `jev` if `TYPESAFE_API_KEY` is configured); `NexusAgentOrchestrator` always runs the full LangGraph `StateGraph` orchestration regardless of which `DecisionEngine` adapter is selected.
  - Git history & working tree secret scan: **0 real secrets** (only dummy test strings in unit tests).
