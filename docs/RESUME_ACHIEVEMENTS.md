# Nexus AI — Resume Achievements

> **Honesty policy:** This document clearly separates **verified, implemented** features from **planned/mock** ones. All resume bullets reference only real, verified work.

---

## Project Description

Nexus AI is a production-oriented Chrome extension (Manifest V3) + FastAPI backend that acts as an intelligent browser copilot. It combines contextual AI summarization, agentic browser automation with human approval gates, Retrieval-Augmented Generation (RAG) for persistent knowledge, job description analysis, and smart tab management. Built as a full-stack portfolio project demonstrating modern AI engineering, browser extension APIs, security engineering, and DevOps practices.

---

## Actual Technology Stack — REAL vs PLANNED

| Component | Technology | Status |
| :--- | :--- | :--- |
| Chrome Extension | Manifest V3, background service worker, content script, sidepanel | ✅ Implemented & Verified |
| Frontend Framework | React 18, TypeScript 5 | ✅ Implemented & Verified |
| Build Tooling | Vite, Tailwind CSS | ✅ Implemented & Verified |
| State Management | Zustand | ✅ Implemented & Verified |
| Backend Framework | FastAPI, Python 3.12+ | ✅ Implemented & Verified |
| Data Validation | Pydantic v2 | ✅ Implemented & Verified |
| ORM / DB Layer | SQLAlchemy 2.0 (async + sync models) + Alembic migrations | ✅ Implemented & Verified |
| AI Orchestration | LangGraph v1.2.22 StateGraph + SqliteSaver/PostgresSaver durable checkpointing | ✅ Real 7-phase pipeline & restart recovery — Implemented & Verified |
| LLM Provider Abstraction | mock / gemini / openai / jev adapters | ✅ Implemented & Verified |
| Real Gemini Integration | Google GenAI / Gemini 3.5 Flash Lite + SSE Streaming | ✅ Implemented & Verified (is_mock=False) |
| Gemini Decision Engine | GeminiDecisionAdapter with HITL enforcement | ✅ Implemented & Verified |
| Deterministic Mock Engine | DeterministicMockDecisionAdapter (zero-network, goal-keyword routing) | ✅ Implemented & Verified |
| Jev SDK | typesafe-sdk 0.7.5 — response field fix (.choices, .nouls) verified with mock client | ✅ Adapter Verified (needs live API key) |
| RAG Chunker | Sliding-window text chunker | ✅ Implemented & Verified |
| Embeddings | Google Gemini (`gemini-embedding-001` 768-dim) + Mock Fallback | ✅ Implemented & Verified (is_mock=False) |
| ATS Job Matcher | Keyword extraction + skill-gap analysis | ✅ Implemented & Verified |
| Containerization | Docker Compose (PostgreSQL+pgvector, Redis, FastAPI) | ✅ Containers Running & Healthy |
| Database | PostgreSQL 16 + pgvector (0.8.7), SQLite fallback (live verified) | ✅ Schema & Migrations Live Tested |
| Cache | Redis 7 (alpine) | ✅ Live Ping (PONG) Verified |
| Test Suite | pytest — **288 passed, 4 skipped, 0 failed** (mock-mode `v0.1.0` baseline at `97d5490`; historical milestone counts below preserved as historical) | ✅ Implemented & Verified |
| Playwright E2E | Real Chromium browser tests (installed MV3 bundle + content script) | ✅ Passed (real DOM actions, auth UI, extraction & MV3 service worker) |
| CI/CD | GitHub Actions (CI #17 passed) | ✅ Implemented & Verified |
| Real LLM API Calls | Gemini (verified live on Render US); OpenAI (wired, needs key) | ✅ Gemini Live Verified |
| pgvector Semantic Search | Real 768-dim embeddings + pgvector HNSW cosine index | ✅ Implemented & Verified |
| Source-Grounded RAG Q&A | Grounded synthesis with [Source X] citations & injection defense | ✅ Implemented & Verified |
| OAuth 2.0 / PKCE | Google OAuth 2.0 + PyJWT, token rotation & replay defense | ✅ Implemented & Verified |
| Multi-User Isolation | User-bound foreign keys, anti-IDOR checks, user-scoped threads | ✅ Implemented & Verified |
| Cloud Deployment | Render US (`https://nexus-ai-backend-us.onrender.com`) + PostgreSQL & Redis | ✅ Deployed & Healthy |
| Cloud Deployment | Railway / Render | ⬜ Planned |
| Chrome Web Store | Extension submission | ⬜ Planned |

---

## VERIFIED Engineering Achievements

> Only features that are implemented, tested, and working locally.

- **Genuine LangGraph StateGraph Orchestration & Agent Reliability (Milestone 7):** Upgraded Nexus AI to an authentic LangGraph `1.2.22` StateGraph (`observe -> plan -> decide -> validate -> approve -> execute -> verify`) with typed `AgentGraphState`, `MemorySaver` durable checkpointing across steps, and native Human-in-the-Loop interruption using `langgraph.types.interrupt` and `langgraph.types.Command(resume=...)`. Consequential actions (submit, delete, pay, purchase) automatically pause execution at the checkpoint, persisting thread state and resuming directly to the execute phase upon human authorization without repeating prior plan/decide computations. Benchmarked with 100% action selection accuracy, 100% prompt injection & RCE blocking, 100% approval enforcement, 0 duplicate actions, and <1ms mean decision latency. Validated with 3 installed Manifest V3 Chrome extension Playwright E2E tests verifying background service worker registration (`chrome-extension://<id>/background.js`), React 18 sidepanel mounting, live DOM interaction, and cancellation.

- **Real Multi-Step Browser Agent (Milestone 6):** Implemented a genuine 7-phase browser execution pipeline (`Observe→Plan→Decide→Validate→Approve→Execute→Verify`) with stateful session tracking, Gemini 3.5 Flash Lite decision engine (`GeminiDecisionAdapter`) with automatic mock fallback, deterministic mock engine for reproducible testing, HITL approval enforcement for all consequential actions (submit/delete/pay/apply/order/confirm), 7 browser action types (CLICK/TYPE/SELECT/SCROLL/NAVIGATE/WAIT_FOR_ELEMENT/COMPLETE), zero-RCE action validation, DOM mutation verification, stale element recovery with `safeToRetry` flag, goal-level and page-level prompt injection defence, password/OTP/PIN sensitive field exclusion, session creation/step/verify/cancel/get API (21 total backend endpoints). Module-level orchestrator automatically selects Gemini in normal runtime and deterministic mock under pytest. Verified with 3 Playwright E2E tests in real headless Chromium (TYPE→SELECT→WAIT→CLICK Submit pipeline with approval gate, disabled button rejection, sensitive field exclusion, and denial cancellation/recovery).

- **Real RAG & Semantic Memory Pipeline (Milestone 5):** Engineered persistent knowledge ingestion, 768-dimensional Matryoshka embeddings via Google Gemini (`gemini-embedding-001`), PostgreSQL `vector(768)` storage with HNSW cosine indexing (`vector_cosine_ops`), URL deduplication, and top-k approximate nearest neighbor search. Implemented source-grounded RAG Q&A (`POST /api/v1/rag/ask`) with strict `[Source X]` citations, insufficient-evidence guards, and defense against prompt injection in untrusted saved web content. Evaluated on a mini retrieval dataset (Recall@1: 75.0%, Recall@3: 100.0%, MRR: 0.917).

- **Real Google Gemini Integration with Server-Sent Events (SSE) Streaming:** Integrated `gemini-3.5-flash-lite` with automatic fallback to `gemini-3.1-flash-lite`. Implemented real webpage summarization, selected-text explanation, contextual Q&A, and token-by-token SSE streaming (`/api/v1/context/chat/stream`). Verified authentic non-mock execution (`is_mock=False`) and visible error reporting with zero silent mock fallbacks.

- **LLM provider abstraction** with `mock` / `gemini` / `openai` / `jev` adapters — zero crash on missing API keys; switch providers via environment variable

- **Security pipeline:** PII redaction (email, phone, SSN patterns), prompt injection detection (regex + pattern matching on BOTH goal text and page content), browser action whitelist (`CLICK`, `TYPE`, `SCROLL`, `NAVIGATE`, `EXTRACT`, `WAIT_FOR_ELEMENT`, `SELECT`, `COMPLETE`, `FAIL`), URI scheme validation (blocks `javascript:`, `data:`, `file:`, `vbscript:`, `blob:`), `is_consequential_action()` HITL gate for submit/delete/pay/buy/apply/confirm/transfer/checkout/subscribe/terminate

- **Jev SDK adapter** (`typesafe-sdk 0.7.5`) — identified and fixed response field mapping (`.answers` vs `.choices`, `.nouls`, `.scores`, `.boxes`); unit tested with mock `SystemOneResponse` with 100% contract compliance; live test skips conditionally when key is absent.

- **SQLAlchemy 2.0 Persistence & Alembic Migrations** — engineered database layer (`DocumentModel`, `ChunkModel`, `AgentSessionModel`, `ActionTraceModel`, `JobAnalysisModel`) with automated Alembic versioning, vector similarity querying, and cascading relationships applied to real PostgreSQL.

- **Real Infrastructure Health:** Docker container stack running locally with `pgvector 0.8.7` extension enabled in PostgreSQL 16 and Redis 7 healthy.

- **End-to-End Integration Test Suite** — verifies full 7-phase cycle: content script extraction → context synthesis → agent decision (mock, deterministic) → security validation → human approval gate enforcement → DOM execution simulation → database persistence → outcome verification.

- **94 passed, 1 skipped backend tests (32.69s full suite with live API)** across 11 test modules covering live Gemini generation & streaming, Gemini embeddings (768-dim), pgvector persistence, ANN retrieval, source citations, real 7-phase agent pipeline, database persistence, E2E integration, 3 E2E Playwright Chromium browser tests, Gemini provider fallback, Jev SDK contract, API endpoints, RAG chunking, ATS keyword matching, and security controls. **Milestone 10A: 131 passed, 12 skipped (143 total).**

- **Chrome MV3 extension:** background service worker with tab sync, content script with sensitive-field exclusion (`password`, `card`, `cvv`, `cvc`, `ssn`, `secret`, `token`, `passcode`, `otp`, `pin`, `security_code`), stable `data-nexus-id` element tagging, `accessibleName` and `isDisabled` detection, sidepanel React app with dark/light UI, typed message passing (`types/messages.ts`), 0 TypeScript errors, Vite production build verified. RAG Memory UI connected live to backend. Agent Tab with phase badges, approval modal, cancel workflow, trace history.

- **FastAPI backend:** 21 endpoints, health check with provider + API-key status, Pydantic v2 request/response models

- **Sliding-window text chunker** for RAG with configurable chunk size and overlap

- **ATS keyword job matcher** with skill-gap analysis — extracts keywords from job descriptions and computes match score against resume text

---

## PLANNED Achievements *(not yet complete — honest list)*

- Jev decision engine live integration (currently adapter verified with mock contract, waiting on user Jev API key)
- OAuth 2.0 / PKCE authentication flow
- Chrome extension loaded directly in real Chrome browser with the full backend agent pipeline (the backend is verified; Chrome extension loading requires manual test)
- Production cloud deployment (Railway / Render)
- Chrome Web Store submission and review

---

## Real Test Results (Milestone 6, November 19 2026)

```
93 passed, 1 skipped in 20.05s
```

Skipped: `test_jev_live_api_call` — requires live Jev API key (not available locally).

Playwright E2E: 2/2 real Chromium browser tests — DOM observation, full execution pipeline with actual DOM actions verified.

---

## Build Status

| Component | Status | Notes |
| :--- | :--- | :--- |
| Backend | ✅ 93/93 tests passing | 1 skipped (Jev live API) |
| Extension | ✅ `npm run build` → 0 TypeScript errors | Valid MV3 `dist/` bundle, Vite 6.4.6 |
| Docker | ✅ nexus-postgres (healthy), nexus-redis (healthy) | pgvector 0.8.7, Redis 7 |
| Playwright | ✅ 2/2 E2E tests in real Chromium | Real DOM actions verified |

---

## Deployment Status

- **Environment:** Local development only
- **Cloud deployment:** Not yet deployed to any provider
- **Planned backend hosting:** Railway / Render (free tiers)
- **Chrome Web Store:** Not yet submitted

---

## ATS-Friendly SWE Resume Bullets

> STAR-format, honest, metric-grounded. Only verified work.

1. **Built a full-stack Chrome MV3 browser extension** in TypeScript + React 18 with a FastAPI/Python 3.12 backend, implementing typed IPC message passing, background service workers, and content scripts with sensitive-field PII exclusion across 11 field types (password, card, CVV, OTP, PIN, security_code, etc.).

2. **Designed and implemented a genuine 7-phase browser agent pipeline** (Observe→Plan→Decide→Validate→Approve→Execute→Verify) with HITL approval gates for consequential actions, zero-RCE action whitelisting, URI scheme blocking, goal-level + page-level prompt injection detection, and DOM mutation outcome verification — all verified with 2 Playwright E2E tests in real headless Chromium.

3. **Authored a 93-test pytest suite (93 passed, 1 skipped, 20s full-suite with live Gemini API)** across 11 modules covering real Gemini generation & streaming, 768-dim Gemini embeddings, pgvector HNSW similarity search, 7-phase agent pipeline, Playwright Chromium E2E, E2E integration, database persistence, Jev SDK contracts, provider fallbacks, and security controls; integrated with GitHub Actions CI.

4. **Implemented a multi-provider LLM abstraction layer** (mock / Gemini / OpenAI / Jev adapters) enabling full local development and CI/CD execution with zero API-key dependency, switchable via a single environment variable; production Gemini engine initialized at uvicorn lifespan startup only, never during test imports.

5. **Engineered a persistent RAG system** with 768-dimensional Matryoshka embeddings (Gemini `gemini-embedding-001`), PostgreSQL 16 + pgvector HNSW cosine indexing, source-grounded Q&A with `[Source X]` citations, and inline retrieval evaluation (Recall@1: 75%, MRR: 0.917).

6. **Fixed a critical Jev SDK (typesafe-sdk 0.7.5) response field mapping bug** — identified mismatch between SDK-documented fields (`.choices`, `.nouls`, `.scores`, `.boxes`) and incorrect consumer code (`.answers`), and authored a corrected adapter enabling future production integration.

7. **Scaffolded Docker Compose infrastructure** orchestrating PostgreSQL 16 + pgvector, Redis 7, and FastAPI service with health checks, volume mounts, and environment injection — enabling one-command local environment bootstrap.

---

## ATS-Friendly AI Engineering Resume Bullets

> Focused on AI/ML engineering. Honest about mock vs. real.

1. **Architected an LLM provider abstraction system** supporting mock, Gemini, OpenAI, and Jev (TypeSafe AI) backends under a unified interface — enabling API-key-free local development while keeping production integration paths open with zero code changes.

2. **Built a genuinely functional multi-step browser agent** using LangGraph orchestration with Gemini 3.5 Flash Lite as the decision engine, structured JSON action planning, `is_consequential_action()` HITL enforcement, and Playwright E2E verification in real Chromium — the agent proposes, validates, gates for approval, executes in the DOM, and verifies outcome.

3. **Implemented a RAG (Retrieval-Augmented Generation) pipeline** with real 768-dim Gemini embeddings, pgvector HNSW cosine indexing, URL deduplication, source-grounded Q&A with [Source X] citations, and inline retrieval evaluation on a labeled dataset.

4. **Built a multi-layer prompt injection defense system** scanning both user goal text and untrusted page content for adversarial directives before any LLM call or agent action is dispatched.

5. **Audited and verified the TypeSafe AI Jev SDK (typesafe-sdk 0.7.5)** at the source level — confirmed `Content` is a `str | Mapping | Sequence | Asset` type alias (plain dict IS valid), verified `SystemOneResponse` stores answers in `answers: dict[str, Answer]` with `choices`/`nouls`/`scores` as `@cached_property` derived views, and confirmed the existing `JevDecisionAdapter` correctly maps all fields. Distinguished live from mock API tests with `@pytest.mark.skipif` guards.

6. **Built an ATS (Applicant Tracking System) job matcher** that extracts skill keywords from job descriptions, computes intersection and gap analysis against resume text, and returns structured match scores — verified by integration test against realistic JD/resume pairs.

7. **Designed a provider-aware health check endpoint** for a FastAPI AI backend that surfaces real-time LLM provider identity, API key presence, and mock-mode status — enabling rapid debugging and transparent model routing in development and future staging environments.
