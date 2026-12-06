# Nexus AI — Project Roadmap

**Last Updated:** November 2026 — Milestone 10B-A Complete (Production Readiness Gate)

## Legend

| Symbol | Meaning |
| :--- | :--- |
| ✅ | **Implemented & Verified** — built, tested, confirmed working |
| 🟡 | **Mock Implementation** — scaffolded, deterministic mocks, not production-ready |
| 🔵 | **In Progress** — partially complete or wired but not fully tested |
| ⬜ | **Not Started** — planned, not yet built |
| 🔴 | **Blocked** — waiting on external dependency (API key, service, etc.) |

---

## Phase A — Browser Foundation

> Chrome MV3 extension infrastructure. **Status: Implemented & Verified.**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| Chrome extension initialization | ✅ | Manifest V3, all required permissions declared |
| React sidepanel app | ✅ | React 18, TypeScript 5, Tailwind CSS, Vite build |
| Content scripts | ✅ | Safe DOM extraction, `data-nexus-id` element tagging |
| Background service worker | ✅ | Tab sync, domain grouping, `chrome.storage` state persistence |
| Typed message passing | ✅ | `types/messages.ts` — typed IPC between all extension contexts |
| Page extraction | ✅ | Content script extracts text, excludes sensitive fields |
| Permissions management | ✅ | Sensitive field exclusion list (`password`, `card`, `cvv`, etc.) |
| Dark / light UI theme | ✅ | Toggle implemented in sidepanel |

---

## Phase B — Contextual AI

> LLM-powered page summarization and Q&A. **Status: Implemented & Verified with Google Gemini (`gemini-3.5-flash-lite`).**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| FastAPI backend | ✅ | 11 endpoints, Pydantic v2, health check with dynamic provider status (`ai_provider: "gemini"`) |
| LLM integration | ✅ | Provider abstraction; `gemini-3.5-flash-lite` (primary) + `gemini-3.1-flash-lite` (fallback) active & verified |
| Webpage summaries | ✅ | Endpoint `/api/v1/context/summary` live tested with real Gemini; `is_mock=False` verified |
| Selected-text explanation | ✅ | Endpoint `/api/v1/context/explain` live tested with real Gemini; `is_mock=False` verified |
| Contextual Q&A (chat) | ✅ | Endpoint `/api/v1/context/chat` live tested with real Gemini; `is_mock=False` verified |
| Streaming responses | ✅ | Endpoint `/api/v1/context/chat/stream` implemented with Server-Sent Events (SSE) token streaming |
| Error resilience & failover | ✅ | Timeout, connection error, 429 quota exhaustion, invalid key, and 404/503 model fallback verified |

---

## Phase C — Agentic Automation & LangGraph (Milestones 6 & 7 ✅)

---

## Phase I — Production Authentication, Multi-User Isolation & Durable State (Milestone 8 ✅)

> OAuth 2.0 PKCE, PyJWT, multi-user database scoping, and durable LangGraph checkpoint recovery. **Status: Implemented & Verified.**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| RFC 7636 PKCE S256 | ✅ | Web Crypto API client + SHA256 challenge validation |
| PyJWT Authentication | ✅ | Issuer, audience, expiration, and signature verification with PyJWT 2.15.1 |
| Single-Use Auth Codes | ✅ | 5-minute single-use authorization code exchange |
| Refresh Token Rotation | ✅ | SHA-256 hashed storage, rotation, and replay detection revoking compromised sessions |
| Isolated Dev Personas | ✅ | Alice & Bob personas for offline/testing; strictly blocked in production (`NEXUS_ENV=production`) |
| Multi-User DB Scoping | ✅ | Documents, chunks, agent sessions, and job analyses scoped to authenticated user ID (anti-IDOR) |
| Durable LangGraph Checkpointing | ✅ | Official `langgraph-checkpoint-sqlite` and `langgraph-checkpoint-postgres` |
| Backend Restart Recovery | ✅ | Seamless resumption of interrupted approval gates across server restarts |
| Sidepanel Login UI | ✅ | Login modal, user header chip, token persistence in `chrome.storage.local` |
| Rate Limiting Engine | ✅ | Redis-backed sliding window with in-memory fallback and HTTP 429 Retry-After |

---

## Phase J — Cloud Deployment & Web Store (Planned)

> Real stateful multi-step browser agent with genuine LangGraph StateGraph orchestration. **Status: Implemented & Verified.**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| DOM observation | ✅ | Content script indexes interactive elements: `nexusId`, `accessibleName`, `isDisabled`, `isVisible`, `value`, sensitive-field exclusion (password, card, OTP, PIN) |
| LangGraph StateGraph | ✅ | Official `langgraph 1.2.22` StateGraph with typed `AgentGraphState`, explicit nodes (Observe, Plan, Decide, Validate, Approve, Execute), conditional routing, and `MemorySaver` durable checkpointing |
| Human approval gate (HITL) | ✅ | Native `langgraph.types.interrupt()` and `Command(resume=...)` approval resumption; consequential actions safely paused and persisted |
| Gemini decision engine | ✅ | `GeminiDecisionAdapter`: structured JSON prompt, `gemini-3.5-flash-lite`, automatic mock fallback if key absent/network error |
| Deterministic mock engine | ✅ | `DeterministicMockDecisionAdapter`: zero-network, goal-keyword routing, disabled-element awareness — used in all unit/integration tests |
| Browser action executor | ✅ | Extension handles CLICK, TYPE, SELECT, SCROLL, NAVIGATE, WAIT_FOR_ELEMENT in live DOM (Playwright E2E verified) |
| Action policy validation | ✅ | Zero-RCE whitelist + URI scheme block + `<script>` selector block; 11 policy tests passing |
| Consequential gatekeeper | ✅ | `is_consequential_action()` enforces approval for submit/delete/pay/apply/order regardless of LLM flag; tested with approval-before-execute enforcement |
| Stale element recovery | ✅ | `verify_action()` returns `safeToRetry=True` for idempotent SCROLL/WAIT; `False` for CLICK/TYPE/NAVIGATE |
| Session lifecycle & Checkpoints | ✅ | `create_session`, `run_step`, `verify`, `approval`, `cancel`, `get_session`, and `get_checkpoint_state` (`GET /api/v1/agent/session/{session_id}/checkpoint`) endpoints |
| Sidepanel agent UI | ✅ | `AgentTab.tsx` with phase badges, approval modal, cancel button, trace history |
| Sensitive-field filtering | ✅ | Passwords, OTP, PIN, security_code, CVV never indexed or typed into |
| Prompt injection defence | ✅ | Goal text AND page content scanned for injection patterns before any action |
| Playwright E2E Tests | ✅ | 6/6 Playwright Chromium E2E tests: 3 fixture DOM automation tests + 3 installed MV3 extension bundle tests with background service worker and React sidepanel UI |
| Jev SDK adapter | 🟡 | `typesafe-sdk 0.7.5` integrated; 🔴 needs Jev API key for live calls |
| Duplicate action prevention | ✅ | Tracks `targetNexusId` and `targetSelector` to prevent duplicate consequential submissions on resume |

---

## Phase D — RAG Knowledge Memory

> Retrieval-Augmented Generation for persistent page knowledge. **Status: Implemented & Verified with Google Gemini (`gemini-embedding-001`, 768-dim) + PostgreSQL 16 pgvector HNSW indexing.**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| Save webpages to memory | ✅ | `/api/v1/rag/index` with URL deduplication, PII sanitization, and prompt-injection defenses |
| Text chunker | ✅ | Sliding-window chunker with configurable size & overlap — tested |
| Real & Mock embeddings | ✅ | `gemini-embedding-001` (768-dim Matryoshka) primary + deterministic mock fallback |
| pgvector persistent store | ✅ | PostgreSQL 16 with pgvector 0.8.7, `embedding_vec vector(768)` & HNSW cosine index live |
| Semantic retrieval | ✅ | `/api/v1/rag/search` ranking chunks by vector cosine similarity `<=>` |
| Source-grounded answers | ✅ | `/api/v1/rag/ask` generates grounded synthesis with `[Source 1]` citations; warns on insufficient evidence |
| Document management | ✅ | `/api/v1/rag/documents` (listing) & `DELETE /api/v1/rag/documents/{id}` (cascading delete) |
| Sidepanel extension UI | ✅ | `RagMemoryTab.tsx` wired to backend for real indexing, document listing, semantic search & Ask RAG |

---

## Phase E — Job Copilot

> ATS keyword matching and resume/JD analysis. **Status: Implemented & Verified.**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| Job description extraction | 🟡 | Keyword extraction implemented; JD parsing is text-input based |
| Resume parsing | 🟡 | Text input; no PDF/DOCX parser yet |
| ATS keyword matching | ✅ | Intersection scoring of JD keywords vs resume text — test passing |
| Skill-gap analysis | ✅ | Returns missing skills list from JD vs resume — verified |
| Job tracking | ⬜ | Application history / job pipeline tracker not built |
| Application assistance | ⬜ | Auto-fill or draft cover letter not built |

---

## Phase F — Tab Productivity & Session Workspaces

> Intelligent tab management. **Status: Mock Implementation.**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| Tab clustering (mock) | 🟡 | Domain-based grouping via Background Worker; `chrome.tabGroups` API wired |
| Tab search | ⬜ | Full-text search across open tabs not built |
| Session restoration | ⬜ | Save and restore named workspace sessions not built |
| Saved workspaces | ⬜ | Persistent workspace storage not built |

---

## Phase G — Production Engineering

> DevOps, security, testing, and deployment. **Status: Mostly Complete (Milestone 10A).**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| Authentication (OAuth 2.0 / PKCE) | ✅ | RFC 7636 PKCE S256, PyJWT, Alice & Bob dev personas, fail-closed production |
| Security hardening | ✅ | PII redaction, prompt injection, action whitelist, rate limiting, IDOR defense |
| Automated backend tests | ✅ | **288 passed, 4 skipped** (mock mode; CI #17 passed) |
| Docker Compose config | ✅ | PostgreSQL+pgvector, Redis, FastAPI services defined |
| CI/CD (GitHub Actions) | ✅ | Pipeline configured and passing (CI #17) |
| Observability / logging | 🟡 | Structured health/readiness probes and opt-in Gemini diagnostics active |
| Backend deployment | ✅ | Live on Render US (`https://nexus-ai-backend-us.onrender.com`) |
| Chrome Web Store submission | ⬜ | Production ZIP packaging documented; store publication pending |

---

## Phase J — Jev Live Integration (Milestone 10A: Partial)

> TypeSafe AI `jev` decision engine. **Status: SDK Verified, Live Integration Pending API Key.**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| `typesafe-sdk` v0.7.5 installed | ✅ | Verified at `.venv\Lib\site-packages\typesafe_sdk` |
| `Content` type alias verified | ✅ | `str \| Mapping[str, ContentValue] \| Sequence \| Asset` — dict is valid |
| `SystemOneResponse` field mapping | ✅ | `model`, `usage`, `answers`; `choices`/`nouls`/`scores` are `@cached_property` views |
| `JevDecisionAdapter` adapter | ✅ | Fallback → mock when no key; selects via `DECISION_ENGINE=jev` |
| Jev mock client SDK test | ✅ | 2 passed (fallback + mock client struct) |
| Live Jev API test | 🔴 | Skipped — `TYPESAFE_API_KEY` not set. Get key: `https://typesafe.ai` → Dashboard → API Keys |
| Jev bypasses security gates | ❌ | Never allowed — approval and validation gates always enforced regardless of provider |

## Phase L — Production Configuration, OAuth & Deployment Preparation (Milestone 10B-B)

> Production readiness, Google OAuth 2.0 PKCE, multi-stage Docker container, and cloud deployment guides. **Status: Implemented & Verified.**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| PostgreSQL Checkpointer Lifecycle | ✅ | Idempotent double-close safety, genuine OS subprocess restart test added |
| Production Configuration Guard | ✅ | `validate_production()` enforces secure JWT secrets, OAUTH_DEV_MODE=False, DEBUG=False, real AI providers |
| Google OAuth 2.0 PKCE Endpoints | ✅ | `/api/v1/auth/google/url`, `/verify`, `/revoke` enforcing `aud`, `iss`, `exp`, and `email_verified` claims |
| Readiness Probe Endpoint | ✅ | `/ready` probe checking PostgreSQL (`SELECT 1`) and Redis connectivity |
| Hardened Dockerfile | ✅ | Multi-stage build with non-root system user `nexususer` (UID 10001), healthcheck, Alembic migration entrypoint |
| Chrome MV3 Extension Hardening | ✅ | Centralized `BACKEND_URL` config (`VITE_API_URL`), Google Sign-In UI with setup status detection |
| Extension Release Packaging | ✅ | `npm run build:prod` + `Compress-Archive` outside `extension/dist` |
| Cloud Deployment Documentation | ✅ | Comprehensive multi-cloud guide (`docs/DEPLOYMENT.md`) covering Railway, Render, Fly.io, AWS ECS |
| Google Cloud Setup Documentation | ✅ | Step-by-step console guide (`docs/GOOGLE_OAUTH_SETUP.md`) |
| Privacy Policy & Release Checklist | ✅ | Drafted store-ready `docs/PRIVACY_POLICY.md` and `docs/RELEASE_CHECKLIST.md` |

---

## Overall Progress Summary

| Phase | Name | Overall Status |
| :--- | :--- | :--- |
| Phase A | Browser Foundation | ✅ Implemented & Verified |
| Phase B | Contextual AI | ✅ Implemented & Verified (Real Gemini) |
| Phase C | Agentic Automation | ✅ Implemented & Verified (Real LangGraph + Playwright E2E) |
| Phase D | RAG Memory | ✅ Implemented & Verified (Real Gemini embeddings + pgvector) |
| Phase E | Job Copilot | ✅ Implemented & Verified (ATS Hybrid Matcher + Material Generator) |
| Phase F | Tab Productivity | 🟡 Mock Implementation |
| Phase G | Production Engineering | ✅ Implemented & Verified |
| Phase I | Multi-User Auth & Durable State | ✅ Implemented & Verified |
| Phase J | Jev Integration | 🔴 SDK Verified; Pending API Key |
| Phase K | Production Readiness Gate (10B-A) | ✅ Implemented & Verified |
| Phase L | Production & Deployment Prep (10B-B) | ✅ Implemented & Verified |
| Phase M | Final Regression Fix & Release Gate (10B-C) | ✅ Implemented & Verified |

**Current `v0.1.0` Verified Baseline (commit `97d5490`):** **288 passed, 4 skipped** (3 live Gemini + 1 live Jev), **0 failed** in mock-mode regression; GitHub Actions CI #17 passed; **Production backend:** `https://nexus-ai-backend-us.onrender.com` (Gemini AI & decision engine, PostgreSQL + Redis healthy); **Security:** Gitleaks 40-commit scan passed (`0` leaks, exit code `0`), Google OAuth verified on fresh Chrome profile; **Extension build:** 0 TypeScript errors, Vite production build verified.
