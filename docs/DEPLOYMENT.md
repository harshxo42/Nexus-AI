# Nexus AI — Deployment Guide

> [!IMPORTANT]
> Nexus AI is currently a **local-only** portfolio project. The backend is not deployed to any public server. The extension is not published to the Chrome Web Store. This guide covers what you would need to do to deploy it.

## Table of Contents
1. [Local Development (No Docker)](#local-development-no-docker)
2. [Local with Docker Compose](#local-with-docker-compose)
3. [Backend Deployment Options](#backend-deployment-options)
4. [Production Environment Variables](#production-environment-variables)
5. [Chrome Web Store Submission Checklist](#chrome-web-store-submission-checklist)

---

## Local Development (No Docker)

For the full step-by-step local setup, see [`docs/LOCAL_SETUP.md`](LOCAL_SETUP.md).

**Quick reference:**

```powershell
# Backend (PowerShell, from backend/ with .venv active)
uvicorn main:app --reload --host 127.0.0.1 --port 8000

# Extension (separate terminal, from extension/)
npm run dev
```

Then load `extension/dist` as an unpacked extension in Chrome (`chrome://extensions` → Developer mode → Load unpacked).

---

## Local with Docker Compose

```powershell
# From repo root — builds images and starts all services
docker compose up --build

# Tear down (preserves data volumes)
docker compose down

# Tear down and remove all data
docker compose down -v
```

**Services started:**

| Service | Local port | Description |
|---|---|---|
| `backend` | `8000` | FastAPI application |
| `db` | `5432` | PostgreSQL 16 + pgvector |
| `redis` | `6379` | Redis 7 |

The backend binds to `0.0.0.0` inside the container but is mapped to `localhost:8000` on your machine. The Chrome extension reaches it at `http://localhost:8000`.

---

## Backend Deployment Options

The backend is a standard Python ASGI application. It can be deployed to any platform that supports Docker containers or Python buildpacks. The following free-tier options work well for a portfolio project.

> [!NOTE]
> You will need a managed PostgreSQL database with the `pgvector` extension enabled, and a managed Redis instance, or you can provision them alongside the backend on the same platform.

### Railway

[railway.app](https://railway.app) — free tier (500 hours/month)

1. Push the repo to GitHub.
2. Create a new Railway project → **Deploy from GitHub repo**.
3. Railway auto-detects the `Dockerfile` or `Procfile`; set the **root directory** to `backend/`.
4. Add a **PostgreSQL** plugin (pgvector is available via `CREATE EXTENSION vector;` in the Railway console).
5. Add a **Redis** plugin.
6. Set all [production environment variables](#production-environment-variables) in the Railway dashboard.
7. Railway provides a public HTTPS URL (e.g. `https://nexus-ai-backend.up.railway.app`).
8. Update the extension's `API_BASE_URL` constant to point to that URL.

### Render

[render.com](https://render.com) — free tier (spins down after 15 min inactivity)

1. Create a **Web Service** → connect your GitHub repo → set **Root Directory** to `backend/`.
2. Build command: `pip install -r requirements.txt`
3. Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Add a **PostgreSQL** database (enable pgvector via the shell: `CREATE EXTENSION vector;`).
5. Add a **Redis** instance.
6. Set environment variables in the Render dashboard.

> [!TIP]
> On Render's free tier the service spins down after 15 minutes of inactivity. The first request after a cold start takes ~30 seconds. Use a cron job or uptime monitoring to keep it warm if needed.

### Fly.io

[fly.io](https://fly.io) — free tier (3 shared-CPU VMs)

```powershell
# Install the Fly CLI
# https://fly.io/docs/hands-on/install-flyctl/

cd backend
fly launch           # generates fly.toml
fly deploy

# Provision Postgres
fly postgres create --name nexus-ai-db
fly postgres attach nexus-ai-db

# Provision Redis (via Upstash integration)
fly ext upstash-redis create
```

Enable pgvector in the Fly Postgres instance:

```powershell
fly postgres connect -a nexus-ai-db
# Inside psql:
CREATE EXTENSION IF NOT EXISTS vector;
```

---

## Production Environment Variables

Set these in your hosting platform's dashboard or secrets manager. **Never commit them to version control.**

| Variable | Required | Example | Notes |
|---|---|---|---|
| `DATABASE_URL` | Yes | `postgresql+asyncpg://user:pass@host:5432/nexusai` | Managed Postgres connection string |
| `REDIS_URL` | Yes | `redis://default:pass@host:6379/0` | Managed Redis connection string |
| `LLM_PROVIDER` | Yes | `gemini` | Set to your real provider; do not use `mock` in production |
| `GEMINI_API_KEY` | Cond. | `AIza...` | Required when `LLM_PROVIDER=gemini` |
| `OPENAI_API_KEY` | Cond. | `sk-...` | Required when `LLM_PROVIDER=openai` |
| `JEV_API_KEY` | Cond. | `...` | Required when `LLM_PROVIDER=jev` |
| `CORS_ORIGINS` | Yes | `chrome-extension://abcdef123456` | Your extension's origin ID; do **not** use `*` in production |
| `SECRET_KEY` | Yes | *(random 64-char hex)* | Used for session signing; generate with `openssl rand -hex 32` |
| `LOG_LEVEL` | No | `warning` | Reduce log verbosity in production |

### Finding Your Extension's Origin

After installing the extension, navigate to `chrome://extensions` and copy the **ID** shown below the extension name. The CORS origin is:

```
chrome-extension://<your-extension-id>
```

---

## Chrome Web Store Submission Checklist

> [!NOTE]
> This checklist describes what is required to publish. Nexus AI is not currently submitted to the Chrome Web Store.

### Account & Payment
- [ ] Create a [Chrome Web Store Developer account](https://chrome.google.com/webstore/devconsole)
- [ ] Pay the **one-time $5 registration fee**

### Extension Package
- [ ] Run `npm run build` to produce a production build in `extension/dist/`
- [ ] Zip the contents of `extension/dist/` (not the folder itself):
  ```powershell
  cd extension/dist
  Compress-Archive -Path * -DestinationPath ../../nexus-ai-extension.zip
  ```
- [ ] Verify `manifest.json` is accurate:
  - Correct `name`, `description`, and `version`
  - Minimal required `permissions` (remove any unused ones)
  - Accurate `host_permissions`

### Permissions Justification

The extension requests **`<all_urls>`** as a host permission for content script injection. The Web Store listing **must include** a plain-English justification:

> *Nexus AI injects a lightweight content script into every page to read page content (for AI summarisation and Q&A) and to execute user-approved browser automation actions. It does not collect, transmit, or store browsing data without explicit user action.*

### Privacy Policy
- [ ] Host a publicly accessible **Privacy Policy** page (a simple GitHub Pages site is acceptable)
- [ ] The policy must cover: what data is collected, how it is used, whether it is shared with third parties

### Store Listing Assets
- [ ] **Icon:** 128×128 PNG (already in `manifest.json`)
- [ ] **Screenshots:** at least 1, must be **1280×800** or **640×400** PNG/JPEG
  - Capture the side panel open on a sample page
  - Capture the agent approval dialog
- [ ] **Promotional tile** *(optional but recommended):* 440×280 PNG
- [ ] **Short description:** ≤132 characters
- [ ] **Detailed description:** explain all features; reference the permissions justification

### Review Process
- [ ] Submit the package via the [Web Store Developer Console](https://chrome.google.com/webstore/devconsole)
- [ ] Expected review time: **1–3 business days** for a new extension
- [ ] Extensions with broad permissions (`<all_urls>`) may require additional review

> [!WARNING]
> Do not use `eval()`, load remote code, or include any minified third-party code without its source. These are common reasons for rejection.
