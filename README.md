# Nexus AI — Agentic Browser Copilot

![Tests](https://img.shields.io/badge/tests-288%20passed%20%7C%204%20skipped-brightgreen)
![PostgreSQL](https://img.shields.io/badge/PostgresSaver-Subprocess%20Restart%20Verified-blue)
![OAuth](https://img.shields.io/badge/OAuth%202.0-Google%20%2B%20PKCE%20S256-blueviolet)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![TypeScript](https://img.shields.io/badge/TypeScript-0%20errors-brightgreen)
![Playwright](https://img.shields.io/badge/Playwright-Installed%20MV3%20Chromium%20E2E-orange)
![Docker](https://img.shields.io/badge/Docker-Multi--stage%20Non--Root-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![CI](https://github.com/YOUR_USERNAME/nexus-ai/actions/workflows/ci.yml/badge.svg)

## Overview

Nexus AI is a portfolio Chrome Extension + FastAPI backend that turns your browser into an AI-powered copilot. It provides contextual page understanding, agentic automation with human approval gates, semantic memory, and job application assistance — all built by a CS student as a production-oriented showcase project.

## Features

- **Contextual AI** — Summarize, explain, and Q&A on any webpage; mock provider included, real Gemini/OpenAI providers activate via API key
- **Authentication & Multi-User Isolation** — RFC 7636 PKCE S256 OAuth 2.0 authorization code flow, PyJWT tokens, refresh token rotation, replay attack prevention, and strict user-scoped database isolation
- **Agentic Browser Automation** — Genuine LangGraph (v1.2.22) StateGraph orchestration with durable SQLite/Postgres checkpointers, process restart recovery, and mandatory human approval gates (`langgraph.types.interrupt` & `Command(resume=...)`) before any consequential action
- **RAG Knowledge Memory** — Index and semantically search saved webpages via PostgreSQL pgvector & Gemini 768-dim embeddings with source citations, isolated per user account
- **Job Copilot & ATS Matcher** — Multi-resume management (PDF, DOCX, TXT), PII sanitization, explainable 5-component ATS scoring (35% Required, 15% Preferred, 20% Semantic 768-dim embeddings, 15% Eligibility, 15% Project Evidence), multi-resume ranking, grounded material generation (Cover Letter, Recruiter Email, Pitch, Q&A, Interview Prep), and application pipeline tracker
- **Smart Tab Management** — Domain-based tab grouping using `chrome.tabGroups` API
- **Security** — Prompt injection defense, PII redaction, action whitelist, Zero-RCE policy

## Architecture

Nexus AI follows a 7-step safety pipeline for every agentic action:

**Observe → Plan → Decide → Validate → Approve → Execute → Verify**

A Chrome MV3 extension (content script + background service worker + React side panel) communicates with a FastAPI backend that orchestrates LLM decisions through a genuine LangGraph StateGraph, enforcing security at every layer.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full architecture document with Mermaid diagrams and ADRs.

## Tech Stack

| Frontend (Chrome Extension) | Backend |
|---|---|
| Chrome Manifest V3 | FastAPI (Python 3.12+) |
| React 18 + TypeScript 5 | LangGraph (v1.2.22) StateGraph |
| Vite + Tailwind CSS | PostgreSQL 16 + pgvector (0.8.7) |
| Zustand state management | Redis 7 |
| Chrome APIs (tabGroups, storage, runtime) | Docker Compose |

## Quick Start

### Prerequisites

- Node.js 20+
- Python 3.12+
- Git
- Docker Desktop (optional, for PostgreSQL + Redis)

### Backend Setup

```bash
cd "Nexus AI"
python -m venv .venv
.venv\Scripts\activate  # Windows
pip install -r backend/requirements.txt
cp .env.example .env
# Edit .env to set AI_PROVIDER=mock (default) or add API keys
python -m uvicorn backend.app.main:app --reload
```

API docs available at: http://localhost:8000/docs

### Extension Setup

```bash
cd extension
npm install
npm run build
```

### Load in Chrome

1. Open `chrome://extensions`
2. Enable **Developer mode**
3. Click **Load unpacked**
4. Select the `extension/dist/` folder

### Run Tests

```bash
NEXUS_ENV=testing NEXUS_TESTING=1 AI_PROVIDER=mock DECISION_ENGINE=mock python -m pytest backend/tests -v
# 288 passed, 4 skipped (3 live Gemini tests + 1 optional live Jev TYPESAFE_API_KEY test), 0 failed
```

## Project Structure

```
Nexus AI/
├── backend/
│   ├── app/
│   │   ├── agent/          # LangGraph orchestrator, Jev adapter, mock adapter
│   │   ├── api/v1/         # FastAPI route handlers (context, agent, rag, jobs)
│   │   ├── core/           # Config, security (PII, injection, whitelist), LLM provider
│   │   ├── db/             # SQLAlchemy async/sync models, repository, session
│   │   ├── jobs/           # Job copilot (ATS matcher)
│   │   ├── rag/            # Chunker, embeddings (Gemini 768-dim), pgvector search
│   │   └── main.py         # FastAPI app entry point
│   ├── migrations/         # Alembic database migrations (pgvector HNSW index)
│   ├── tests/              # 83 pytest tests across 10 test modules
│   ├── requirements.txt
│   └── Dockerfile
├── extension/
│   ├── src/
│   │   ├── background/     # MV3 service worker (message router, tab manager)
│   │   ├── content/        # Content script (DOM tagger, action dispatcher)
│   │   ├── sidepanel/      # React UI (chat, approval gate, job/tab dashboards)
│   │   └── types/          # Shared TypeScript message types
│   ├── public/manifest.json
│   └── package.json
├── docs/
│   ├── ARCHITECTURE.md
│   ├── LOCAL_SETUP.md
│   ├── SECURITY.md
│   └── RESUME_ACHIEVEMENTS.md
├── .github/workflows/ci.yml
├── docker-compose.yml
├── .env.example
└── README.md
```

## Security

Nexus AI enforces a **Zero-RCE policy**: the backend never sends raw JavaScript for `eval()`. All agent actions are structured JSON intents validated against an allowlist before execution. PII is scrubbed from webpage content before it reaches any LLM. Prompt injection attempts are detected and blocked.

See [docs/SECURITY.md](docs/SECURITY.md) for the full security design.

## Documentation

| Document | Description |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System architecture, Mermaid diagrams, ADRs |
| [docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md) | Step-by-step Windows setup guide |
| [docs/SECURITY.md](docs/SECURITY.md) | Security design, pipeline, known limitations |
| [docs/RESUME_ACHIEVEMENTS.md](docs/RESUME_ACHIEVEMENTS.md) | Portfolio achievements and resume bullets |

## Development Status & Decision Engines

- **Default Live Provider:** Google Gemini (`AI_PROVIDER=gemini`, `GEMINI_API_KEY` configured) powers live browser decisions, chat synthesis, and embeddings.
- **User & Session-Scoped Provider Isolation:** Engine selection (`GET /api/v1/agent/engine-status`, `POST /api/v1/agent/engine`) is isolated per authenticated user and pinned to each active LangGraph workflow checkpoint (`decisionEngine`). Switching providers never mutates another user's engine or alters an already approved or pending browser action.
- **Configured vs. Verified Status:** Live providers distinguish configured credentials (`Configured (Unverified)`, `connectivity_verified: false`) from verified API connectivity (`Live (Verified)`).
- **TypeSafe AI Jev (`typesafe-sdk` v0.7.5):** Integrated via `JevDecisionAdapter` with a Decision Engine selector in the extension's **Agent** tab.
  - **Jev Mock (Demo / Simulated):** Functional in development/demo environments without API credentials; all simulated actions are explicitly labeled `[JEV-SIMULATED]` and blocked in production (`NEXUS_ENV=production`).
  - **Jev Live:** Displays as **Not Configured** until `TYPESAFE_API_KEY` is provided.
  - **Future Live Activation:** Set `DECISION_ENGINE=jev` and `TYPESAFE_API_KEY=<your-typesafe-key>` in backend `.env`, then restart the backend. No extension rebuild or API key exposure in the frontend is required.

> Verified (`v0.1.0` baseline at commit `97d5490`): **Full backend regression (mock mode): 288 passed, 4 skipped (3 live Gemini + 1 live Jev), 0 failed; GitHub Actions CI #17 passed; Gitleaks 40-commit scan passed (0 leaks, exit code 0); 0 TypeScript errors; Vite production build verified targeting `https://nexus-ai-backend-us.onrender.com`; live cloud-only Chat, RAG, Agent, Job Copilot, Tab Management, and fresh-profile Google OAuth smoke tests passed.**
>
> **Known Limitations:** Live Gemini tests were smoke-tested separately rather than in the mock-mode regression; live Jev integration remains unverified; fresh-profile installation was tested on the same machine (independent machine install unverified); Chrome Web Store publication is pending; ATS alignment scores are internal heuristics (not official employer ATS scores); Render free-tier cold starts may delay initial requests.

## License

Licensed under the **MIT License** — Copyright (c) 2026 Harsh Vardhan Singh. See [LICENSE](LICENSE) for full license text and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for third-party software notices.
