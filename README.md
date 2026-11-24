# Nexus AI — Agentic Browser Copilot

![Tests](https://img.shields.io/badge/tests-140%20passed%20%7C%2016%20skipped-brightgreen)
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
python -m pytest backend/tests -v
# 133 passed, 15 skipped — Pre-10B verification verified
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

## Development Status

> This is a portfolio project — Milestone 10A / Pre-10B. **133 backend tests passed, 15 skipped. 10/10 Playwright Chromium E2E tests passed (7 installed-extension + 3 content-script). 0 TypeScript errors. Vite production build verified.** Real Gemini generation, embeddings, and LangGraph StateGraph orchestration active. TypeSafe AI Jev SDK (`typesafe-sdk` v0.7.5) source-audited and adapter verified. Live Jev integration activates when `TYPESAFE_API_KEY` is set in `.env`. AI features use mock providers by default; real Gemini/Jev providers activate when API keys are configured. The extension requires a local backend; it is not deployed to any public server.

## License

MIT
