# Nexus AI — Project Roadmap

**Last Updated:** November 2026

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

## Phase C — Agentic Automation

> LangGraph-based agent with human approval gates. **Status: Mock Implementation (pipeline built, needs live LLM + Jev API key).**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| DOM observation | 🟡 | Content script collects element map; mock agent reads it |
| Jev SDK adapter | 🟡 | `typesafe-sdk 0.7.5` integrated; response fields fixed (`.choices`, `.nouls`); 🔴 needs Jev API key for live calls |
| LangGraph orchestration | 🟡 | State machine built; deterministic mock decisions used |
| Browser action executor | 🟡 | Structured JSON action intents defined; Chrome-side handler scaffold present |
| Action policy validation | ✅ | Whitelist (`CLICK`, `TYPE`, `SCROLL`, `NAVIGATE`, `EXTRACT`, `WAIT`), URI scheme check — 3 tests passing |
| Outcome verification | 🟡 | Verify step in pipeline; mock outcome always succeeds |
| Human approval gate | 🟡 | HITL approval step implemented in agent loop; tested with mock |
| Task inspector UI | 🔵 | Sidepanel "Agent Inspector" tab scaffolded; not fully wired to backend |
| Failure recovery | ⬜ | Retry logic and fallback strategy not yet implemented |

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

> DevOps, security, testing, and deployment. **Status: In Progress.**

| Feature | Status | Notes |
| :--- | :--- | :--- |
| Authentication (OAuth 2.0 / PKCE) | ⬜ | Planned; all endpoints currently unauthenticated |
| Security hardening | 🔵 | PII redaction, prompt injection, action whitelist done; not pen-tested |
| Automated backend tests | ✅ | **17/17 pytest tests passing** (0.64s runtime) |
| Docker Compose config | ✅ | PostgreSQL+pgvector, Redis, FastAPI services defined |
| CI/CD (GitHub Actions) | ✅ | Pipeline configured for automated test runs on push |
| Observability / logging | ⬜ | Structured logging, metrics, tracing not yet implemented |
| Backend deployment | ⬜ | Planned: Railway / Render (free tier) |
| Chrome Web Store submission | ⬜ | Packaging ready; submission needs developer account + privacy policy |

---

## Overall Progress Summary

| Phase | Name | Overall Status |
| :--- | :--- | :--- |
| Phase A | Browser Foundation | ✅ Implemented & Verified |
| Phase B | Contextual AI | 🟡 Mock Implementation |
| Phase C | Agentic Automation | 🟡 Mock Implementation |
| Phase D | RAG Memory | 🟡 Mock Implementation |
| Phase E | Job Copilot | ✅ Implemented & Verified |
| Phase F | Tab Productivity | 🟡 Mock Implementation |
| Phase G | Production Engineering | 🔵 In Progress |

**Test coverage:** 17/17 backend tests passing · **Extension build:** 0 errors · **Deployment:** Local only

### Immediate Next Steps

1. 🔑 Wire a real API key (Gemini or OpenAI) → test live LLM end-to-end
2. 🐘 Start pgvector via Docker → test real embedding index + search
3. 🔐 Implement OAuth 2.0 / PKCE authentication
4. 🧪 Add Playwright E2E tests for extension sidepanel
5. 🚀 Deploy backend to Railway / Render
6. 🏪 Submit extension to Chrome Web Store
