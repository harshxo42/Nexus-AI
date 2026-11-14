# Nexus AI — Local Setup Guide (Windows)

> [!IMPORTANT]
> These instructions target **Windows 10/11**. All commands are for **PowerShell** unless noted otherwise.

## Table of Contents
1. [Prerequisites](#prerequisites)
2. [Clone the Repository](#clone-the-repository)
3. [Backend Setup](#backend-setup)
4. [Extension Setup](#extension-setup)
5. [Running Without Docker](#running-without-docker-manual)
6. [Running With Docker](#running-with-docker)
7. [Loading the Extension in Chrome](#loading-the-extension-in-chrome)
8. [Running Tests](#running-tests)
9. [Environment Variables Reference](#environment-variables-reference)

---

## Prerequisites

Install the following before proceeding:

| Tool | Minimum Version | Download |
|---|---|---|
| **Node.js** | 20 LTS | https://nodejs.org |
| **Python** | 3.12 | https://python.org/downloads |
| **Git** | any recent | https://git-scm.com |
| **Docker Desktop** *(optional)* | 4.x | https://www.docker.com/products/docker-desktop |

Verify your versions:

```powershell
node  --version   # v20.x.x
python --version  # Python 3.12.x
git   --version
```

---

## Clone the Repository

```powershell
git clone https://github.com/<your-username>/nexus-ai.git
cd "nexus-ai"
```

> [!NOTE]
> Replace `<your-username>` with your GitHub username, or use the HTTPS/SSH URL you were given.

---

## Backend Setup

```powershell
# 1. Enter the backend directory
cd backend

# 2. Create a virtual environment
python -m venv .venv

# 3. Activate the virtual environment
.venv\Scripts\Activate.ps1

# 4. Install dependencies
pip install -r requirements.txt

# 5. Create your local .env file
Copy-Item .env.example .env
```

Open `.env` in any text editor and fill in the values (see [Environment Variables Reference](#environment-variables-reference)).

---

## Extension Setup

```powershell
# From the repo root
cd extension

# Install Node dependencies
npm install

# Build the extension (outputs to extension/dist/)
npm run build
```

For **live-reloading during development**:

```powershell
npm run dev
```

> [!TIP]
> `npm run dev` watches for file changes and rebuilds automatically, but you must manually click **⟳ Update** on the Chrome extensions page after each rebuild.

---

## Running Without Docker (Manual)

You will need **PostgreSQL 16 with pgvector** and **Redis** installed locally.

### PostgreSQL 16 + pgvector

1. Download the PostgreSQL 16 Windows installer from https://www.postgresql.org/download/windows/
2. Run the installer; note the password you set for the `postgres` superuser.
3. Open **pgAdmin** or the **psql** shell and run:

```sql
CREATE DATABASE nexusai;
\c nexusai
CREATE EXTENSION IF NOT EXISTS vector;
```

4. Update `DATABASE_URL` in your `.env`:

```
DATABASE_URL=postgresql+asyncpg://postgres:<password>@localhost:5432/nexusai
```

### Redis

1. Download the Windows Redis release from https://github.com/microsoftarchive/redis/releases (or use **Memurai** as a native Windows alternative).
2. Start the Redis server:

```powershell
redis-server
```

3. Update `REDIS_URL` in your `.env`:

```
REDIS_URL=redis://localhost:6379/0
```

### Start the Backend

```powershell
# From backend/ with .venv activated
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

The API is now reachable at `http://localhost:8000`.  
Interactive docs: `http://localhost:8000/docs`

---

## Running With Docker

Ensure **Docker Desktop** is running, then from the **repo root**:

```powershell
docker compose up --build
```

This starts three services:

| Service | Port |
|---|---|
| FastAPI backend | `localhost:8000` |
| PostgreSQL 16 + pgvector | `localhost:5432` |
| Redis | `localhost:6379` |

To stop:

```powershell
docker compose down
```

To destroy all data volumes:

```powershell
docker compose down -v
```

> [!NOTE]
> On first startup Docker runs database migrations automatically via an init script. Wait for the log line `Application startup complete.` before making requests.

---

## Loading the Extension in Chrome

1. Open Chrome and navigate to `chrome://extensions`
2. Enable **Developer mode** (toggle in the top-right corner)
3. Click **Load unpacked**
4. Browse to `<repo-root>/extension/dist` and click **Select Folder**
5. The **Nexus AI** extension icon appears in the toolbar

> [!TIP]
> Pin the extension by clicking the puzzle-piece icon in the toolbar → Pin next to Nexus AI.

After rebuilding (`npm run build`), click the **⟳** refresh icon on the extension card at `chrome://extensions`.

---

## Running Tests

### Backend Tests

```powershell
# From backend/ with .venv activated
pytest tests -v
```

Run only a specific module:

```powershell
pytest tests/test_agent.py -v
```

Run with coverage:

```powershell
pytest tests -v --cov=. --cov-report=term-missing
```

> [!NOTE]
> Tests use `MockProvider` by default and do **not** require a live database or API keys. Set `LLM_PROVIDER=mock` in your `.env` or the test environment.

### Extension Tests

```powershell
cd extension
npm test
```

---

## Environment Variables Reference

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | Yes | — | Async SQLAlchemy URL for PostgreSQL (`postgresql+asyncpg://...`) |
| `REDIS_URL` | Yes | — | Redis connection URL (`redis://localhost:6379/0`) |
| `LLM_PROVIDER` | No | `mock` | Active LLM backend: `mock`, `gemini`, `openai`, `jev` |
| `GEMINI_API_KEY` | Cond. | — | Required when `LLM_PROVIDER=gemini` |
| `OPENAI_API_KEY` | Cond. | — | Required when `LLM_PROVIDER=openai` |
| `JEV_API_KEY` | Cond. | — | Required when `LLM_PROVIDER=jev` |
| `CORS_ORIGINS` | No | `*` | Comma-separated allowed origins (restrict in production) |
| `LOG_LEVEL` | No | `info` | Python logging level (`debug`, `info`, `warning`, `error`) |
| `SECRET_KEY` | No | random | Used for session signing; set a stable value in production |

> [!CAUTION]
> Never commit your `.env` file. It is listed in `.gitignore` by default.
