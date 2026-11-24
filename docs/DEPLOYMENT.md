# Nexus AI — Cloud Deployment Guide

This guide details deployment options, infrastructure requirements, and configuration best practices for running Nexus AI in production.

---

## 1. Production Architecture

```
                    ┌────────────────────────┐
                    │ Chrome MV3 Extension   │
                    │ (Zero-Secret Client)   │
                    └───────────┬────────────┘
                                │ HTTPS / WSS
                                ▼
                    ┌────────────────────────┐
                    │ Managed Reverse Proxy  │
                    │ (Caddy / Nginx / Cloud)│
                    └───────────┬────────────┘
                                │ HTTP (Port 8000)
                                ▼
             ┌──────────────────────────────────────┐
             │ Nexus AI Backend (FastAPI Microservice)│
             │ - Non-root container (nexususer)      │
             │ - LangGraph StateGraph Orchestration  │
             │ - PyJWT Token Verification & PKCE     │
             │ - Sliding Window Rate Limiter         │
             └──────────┬──────────────────┬────────┘
                        │                  │
         Asyncpg / TLS  ▼                  ▼ Redis Protocol / TLS
         ┌─────────────────────┐   ┌─────────────────────┐
         │ PostgreSQL 16       │   │ Redis 7             │
         │ + pgvector          │   │ - Sliding Window    │
         │ - Durable Checkpoint│   │ - Rate Limiting     │
         │ - User Isolation    │   │ - Fast Cache        │
         └─────────────────────┘   └─────────────────────┘
```

---

## 2. Infrastructure Requirements

| Component | Minimum Specification | Production Recommended |
|---|---|---|
| **Backend Container** | 1 vCPU, 1 GB RAM | 2 vCPU, 2-4 GB RAM |
| **PostgreSQL Database** | PostgreSQL 16 with `vector` (pgvector) | Managed PostgreSQL (Supabase, AWS RDS, Neon, Railway) |
| **Redis Cache** | Redis 7+ (128 MB RAM) | Managed Redis (Upstash, Redis Cloud, AWS ElastiCache) |
| **SSL/TLS** | TLS 1.3 enforced | TLS 1.3 with automated certificate renewal (Let's Encrypt / Cloudflare) |

---

## 3. Recommended Hosting Platforms

### Option A: Railway (Fastest Setup, Highly Recommended)
- Native PostgreSQL with pgvector extension support.
- Native Redis service.
- Dockerfile deployment with zero configuration.
- Automated healthcheck monitoring on `/health` and `/ready`.

### Option B: Render
- Web Service attached to Docker repository.
- Managed PostgreSQL (add `CREATE EXTENSION vector;` in migration).
- Managed Redis.

### Option C: AWS ECS / Fargate (Enterprise Grade)
- Amazon Aurora PostgreSQL or RDS PostgreSQL 16 with pgvector.
- Amazon ElastiCache for Redis.
- Task execution role using AWS Secrets Manager for `JWT_SECRET` and `GEMINI_API_KEY`.

---

## 4. Production Environment Checklist

Before starting the backend in production (`NEXUS_ENV=production`), ensure all required variables are set:

```env
# 1. Environment
NEXUS_ENV=production
DEBUG=False
PROJECT_NAME=Nexus AI Production

# 2. CORS Origins (Strictly restrict to your Chrome Extension ID and web frontend)
CORS_ORIGINS=["chrome-extension://<YOUR_CHROME_EXTENSION_ID>","https://app.yourdomain.com"]

# 3. AI Providers
AI_PROVIDER=gemini
GEMINI_API_KEY=<SECURE_GEMINI_API_KEY>
ALLOW_MOCK_IN_PRODUCTION=False

# 4. PostgreSQL with TLS
POSTGRES_USER=nexus_admin
POSTGRES_PASSWORD=<SECURE_DATABASE_PASSWORD>
POSTGRES_HOST=<MANAGED_DB_HOST>
POSTGRES_PORT=5432
POSTGRES_DB=nexus_db
POSTGRES_SSL_MODE=require

# 5. Redis with TLS
REDIS_HOST=<MANAGED_REDIS_HOST>
REDIS_PORT=6379
REDIS_PASSWORD=<SECURE_REDIS_PASSWORD>
RATE_LIMIT_ENABLED=True

# 6. Security & Tokens (Generate via: openssl rand -hex 32)
JWT_SECRET=<STRONG_256BIT_SECRET>
JWT_ISSUER=nexus-auth-service
JWT_AUDIENCE=nexus-browser-extension
ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=30
OAUTH_DEV_MODE=False

# 7. Google OAuth 2.0
GOOGLE_OAUTH_ENABLED=True
GOOGLE_OAUTH_CLIENT_ID=<CLIENT_ID>.apps.googleusercontent.com
GOOGLE_OAUTH_CLIENT_SECRET=<CLIENT_SECRET>
CHROME_EXTENSION_ID=<YOUR_CHROME_EXTENSION_ID>
```

---

## 5. Database Initialization & Migrations

The production Docker container automatically runs migrations at boot via `backend/entrypoint.sh`:
```bash
alembic upgrade head
```

To run migrations manually:
```bash
alembic upgrade head
```

Verify database health and schema:
```bash
curl http://localhost:8000/ready
```

---

## 6. Health & Readiness Probes

Nexus AI provides two standardized health endpoints:
- **`GET /health`**: Returns service name, version, environment, AI provider, and API key presence.
- **`GET /ready`**: Verifies live database (`SELECT 1`) and Redis connectivity. Returns HTTP 200 when ready, HTTP 503 during startup or infrastructure outages.
