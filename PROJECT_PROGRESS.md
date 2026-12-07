# Nexus AI — Project Progress & Engineering Log

**Last Updated:** December 6, 2026 — `v0.1.0` Release Documentation, Security Review & Cloud-Only Verification Complete (Baseline Commit `97d5490`)

---

## 1. Project Overview

- **Project Name:** Nexus AI — Agentic Browser Copilot
- **Architecture:** Chrome Extension (Manifest V3) + FastAPI + LangGraph (v1.2.22) + PostgreSQL/pgvector + Redis + PKCE OAuth 2.0 Auth + Resume-Aware Job Copilot
- **Core Engineering Principle:** Observe → Plan → Decide → Validate → Approve → Execute → Verify
- **Honesty Policy:** This document distinguishes **Implemented & Verified** (working, tested) from **Mock Implementation** (scaffolded but uses deterministic mocks), **In Progress**, and **Planned**.

---

## 2. Milestone Status Board

| Phase | Milestone Name | Status | Test Coverage | Key Artifacts |
| :--- | :--- | :--- | :--- | :--- |
| **Phase A** | Browser Foundation (MV3, React, TS, IPC) | ✅ Implemented & Verified | Manual build + 4 E2E | Manifest V3, Sidepanel, BG Worker, Content Script, Vite `dist/` |
| **Phase B** | Contextual AI & Streaming Backend | ✅ Implemented & Verified | 13/13 Gemini + 11 API tests passing | FastAPI, PII Redactor, Prompt Injection Shield, Gemini 3.5 Flash Lite, SSE streaming |
| **Phase C** | Agentic Automation & LangGraph (Milestones 6 & 7) | ✅ Implemented & Verified | 18 agent tests + 7 Playwright E2E | Genuine LangGraph 1.2.22 StateGraph, Durable Checkpointing, HITL interrupt/resume, Installed MV3 E2E |
| **Phase D** | RAG Knowledge Memory & pgvector (Milestone 5) | ✅ Implemented & Verified | 13/13 RAG + 11 API tests passing | Gemini gemini-embedding-001 (768-dim), pgvector HNSW cosine index, URL deduplication, grounded Q&A with citations |
| **Phase E** | Job Copilot (Milestone 9: Advanced Resume-Aware Engine) | ✅ Implemented & Verified | 14/14 Job Copilot tests passing + Benchmark | Multi-resume management, PDF/DOCX/TXT parser, 5-component ATS hybrid scoring, multi-resume ranking, grounded material generation, application tracker |
| **Phase F** | Tab Productivity & Session Workspaces | 🟡 Mock Implementation | 1/1 tab tests passing | Domain clustering (mock), Tab Manager UI |
| **Phase G** | Local Database Integration (Milestone 3) | ✅ Implemented & Verified | 58 passed, 2 skipped | PostgreSQL/pgvector running, Redis running, Alembic applied, /health verified |
| **Phase H** | Real Gemini Integration (Milestone 4) | ✅ Implemented & Verified | 71 passed, 1 skipped | Gemini 3.5 Flash Lite, SSE streaming, error resilience suite, is_mock=False |
| **Phase I** | Production Auth, Multi-User Isolation & Durable State (Milestone 8) | ✅ Implemented & Verified | 22/22 auth, isolation, checkpoint & limiter tests passing | RFC 7636 PKCE S256, PyJWT, SqliteSaver/PostgresSaver durable checkpoints, restart recovery, user-scoped DB isolation |
| **Phase K** | Production Readiness Gate (Milestone 10B-A) | ✅ Implemented & Verified | 149 passed, 1 skipped · 11/11 Chromium E2E | Real PostgreSQL PostgresSaver connection lifecycle fixed & verified across restarts, production fail-closed guard, complete Job Copilot functional E2E workflow, dual-resume ranking & generation, anti-IDOR isolation, 0 TS errors, clean Vite build |
| **Phase L** | Production Configuration & Deployment Prep (Milestone 10B-B) | ✅ Implemented & Verified | 140 passed, 16 skipped · 11/11 Chromium E2E | PostgreSQL idempotent double-close safety, genuine OS subprocess restart test, startup configuration validator (`validate_production`), Google OAuth 2.0 PKCE & tokeninfo endpoints, `/ready` readiness probe, multi-stage non-root Dockerfile, extension release packager (`nexus-ai-extension.zip`), cloud deployment & OAuth guides |
| **Phase M** | Final Regression Fix & Release Gate (Milestone 10B-C + Deployment Prep) | ✅ Implemented & Verified | 161 passed, 1 skipped · 4/4 PostgreSQL · 11/11 Chromium E2E | Multi-part Gemini assembly, `thought: True` exclusion & `MAX_TOKENS` guard, Job Copilot sign-off enforcement, RSA-2048 JWKS Google OAuth + `state`/`nonce` + `identity` permission, PostgreSQL/Redis TLS, `/ready` fix, HTTPS extension guard, `.dockerignore` hardening, Python 3.12 Docker image built |
| **Phase N** | Final Stabilization, UX Polish & E2E Hardening | ✅ Implemented & Verified | 212 passed, 16 skipped (sandboxed) | Removed global `select-none`, KaTeX/highlight.js rendering, clipboard fallback, SPA Action Space invalidation, LinkedIn split-pane extraction, RAG citation filtering, `NullPool` under pytest |
| **Phase O** | Release Gate, Migration Chain Repair & Zero-Localhost Build | ✅ Implemented & Verified | **246 passed, 1 skipped** (local) · **9/9 Docker smoke** · **7/7 Postgres** | Opt-in `GEMINI_DIAGNOSTICS_ENABLED`, Gemini error classification, unified `JobContext` + LinkedIn `/jobs/view/` hardening, skill normalization, grounded material validation, Alembic `e1b2c3d4e5f6` + `e831a1f94012` (`uq_job_app_user_url`), JWT-verified `user:{sub}` rate limiting, zero-localhost HTTPS extension ZIP |

**Current `v0.1.0` Verified Baseline (Commit `97d5490`):** **288 passed, 4 skipped** (3 live Gemini tests + 1 live Jev integration test), **0 failed**, 17 warnings under `NEXUS_ENV=testing NEXUS_TESTING=1 AI_PROVIDER=mock DECISION_ENGINE=mock`; **GitHub Actions CI #17 passed**; **Production backend:** `https://nexus-ai-backend-us.onrender.com` (Gemini AI + Gemini decision engine, PostgreSQL + Redis healthy); **Gitleaks:** 40 commits scanned, 0 leaks (`exit 0`); **Cloud-only verification (local Docker stopped):** existing-profile Chat, RAG, Agent, Job Copilot, and Tab Management passed, and fresh Chrome profile Google OAuth + summarization + 2 RAG docs + 2 resumes + 1 tracked job passed. *(Historical phase counts in the table below reflect earlier milestone runs.)* **Remaining Limitations:** live Gemini smoke-tested separately; live Jev unverified; fresh profile tested on same machine only; Chrome Web Store publication pending; ATS scores are internal heuristics; older saved resume cards may show legacy experience estimates; restricted `chrome://` pages cannot be automated; LinkedIn extraction depends on changing DOM; Render free-tier cold starts may delay initial requests; generated materials require user review.

---

## 2g. PostgreSQL Checkpointer Lifecycle Fix & Live Database Verification (November 24, 2026)

### 2g.1 Problem & Root Cause Analysis
- **Failure:** `AttributeError: '_GeneratorContextManager' object has no attribute 'setup'`.
- **Root Cause:** In LangGraph `langgraph.checkpoint.postgres`, `PostgresSaver.from_conn_string()` is an `@contextmanager` method that returns an `Iterator[PostgresSaver]` (a `_GeneratorContextManager`), which connects via `psycopg.Connection.connect()` only upon entering context. Directly calling `.setup()` on the context manager failed.
- In addition, cancellation status in `NexusAgentOrchestrator.cancel_session` was originally mutating in-memory status without syncing to the StateGraph checkpointer, causing cancelled sessions to revert to pre-approval state upon process restart.

### 2g.2 Fix & Lifecycle Management Architecture
1. **Context Manager Management in Factory (`checkpoint_factory.py`):**
   - Factory enters `PostgresSaver.from_conn_string()` via `cm.__enter__()` and executes `saver.setup()`.
   - Tracks active context manager with `_register_active_postgres_saver` and binds a `.close()` method to the saver instance.
   - Exposes `close_durable_checkpointer()` to cleanly close the underlying psycopg connection during shutdown.
2. **FastAPI Lifespan Integration (`main.py`):**
   - In `lifespan(app: FastAPI)`, cleanly calls `close_durable_checkpointer()` in the `finally` block on application termination.
3. **Orchestrator Lifecycle & Context Manager (`langgraph_agent.py`):**
   - Added `close()`, `__enter__`, and `__exit__` to `NexusAgentOrchestrator`.
   - `cancel_session` now persists the `CANCELLED` status to the checkpointer using `self.graph.update_state({"configurable": {"thread_id": thread_id}}, {"status": "CANCELLED"})`.
4. **Live PostgreSQL Restart Test Suite (`test_postgres_checkpoint_restart.py`):**
   - Updated all 3 tests to manage `PostgresSaver.from_conn_string` via `with` blocks:
     - Instance 1 enters context, creates session, reaches `APPROVAL_REQUIRED`, saves checkpoint, exits context (simulating full process termination & connection drop).
     - Instance 2 enters fresh context, reconnects to live PostgreSQL, restores checkpoint, validates cross-user isolation, resumes approval via `Command(resume=...)`, and executes verification.
   - All 3 tests executed against live PostgreSQL container: **3/3 PASSED**.

### 2g.3 Verified Test Results Matrix
- **Full Backend Pytest Suite:** **149 passed, 1 skipped, 0 failed** (97.44s).
- **PostgresSaver Live Restart Tests:** **3 passed, 0 failed** (2.82s).
- **Playwright Chromium E2E:** **11 passed, 0 failed** (100%).
- **TypeScript:** **0 errors** (`npx tsc --noEmit`).
- **Vite Extension Build:** **1603 modules transformed (4.32s)**.

---

## 2f. Milestone 10B-A — Production Readiness Gate & Extended Functional Verification (November 24, 2026)

### 2f.1 Production Checkpointer Fail-Closed Guard
- **Strict Production Enforcement:** Updated `backend/app/agent/checkpoint_factory.py`. When `NEXUS_ENV=production`, silent fallback to SQLite or MemorySaver is strictly prohibited.
- If `force_memory=True` is requested in production, `RuntimeError("MemorySaver is strictly forbidden in production")` is raised.
- If `POSTGRES_HOST` is unconfigured, unreachable, or fails connection, a fatal `RuntimeError` is raised immediately.
- Test `test_production_checkpointer_fail_closed_prevents_silent_downgrade` in `backend/tests/test_durable_checkpoint_restart.py` verified and passing (100%).

### 2f.2 Complete Job Copilot Functional E2E Workflow
- Implemented `test_job_copilot_complete_functional_workflow` in `backend/tests/test_job_copilot_e2e_extended.py`:
  1. **Authentication:** Alice authenticates via local PKCE S256 flow and receives valid PyJWT.
  2. **Dual Resume Upload & Parsing:** Uploads Resume A (Senior Staff Engineer, Jane Developer) and Resume B (Junior Developer, Bob Junior). Extracts skills, experience, and education with PII sanitization.
  3. **Job Description Extraction:** Extracts target role and hiring company from Schema.org JSON-LD `<script type="application/ld+json">` on local fixture (`Senior Software Engineer` at `Nexus Corp`).
  4. **ATS Hybrid Scoring & Ranking:** Evaluates both resumes across 5 ATS dimensions. Ranks Resume A #1 (90%+ match score) and Resume B #2 (40%-50% match score).
  5. **Grounded Material Generation:** Generates customized Cover Letter and Recruiter Pitch referencing candidate skills, company name, and requirements without hallucinations.
  6. **Persistence & Anti-IDOR Isolation:** Saves application for Alice. Verifies Alice can query it, and proves Bob cannot access it (multi-user isolation).
  7. **In-Browser UI Lifecycle:** Launches Chromium with installed MV3 extension, verifies sidepanel loading, opens Login Modal with Alice/Bob personas, and confirms all 4 Jobs sub-views (Match & ATS, Resumes, Materials, Tracker).

### 2f.3 Full Regression & Verification Matrix
- **Backend Tests:** 135 passed, 15 skipped (0 failures, 59.35s).
- **Playwright Chromium E2E:** 11/11 passed (5 installed extension + 3 extended Job Copilot + 3 content script).
- **TypeScript:** 0 compilation errors (`tsc --noEmit`).
- **Vite Build:** 1603 modules transformed, production extension bundle built in 4.92s.
- **Git Security Audit:** Zero credentials, `.env` properly ignored. Local verified commit only.

---

## 2e. Pre-Milestone 10B — Infrastructure Audit, PostgresSaver Suite & Extended Job Copilot E2E (November 24, 2026)

### 2e.1 Docker Daemon & Local Database Status
- **Docker Engine Investigation:** Docker Desktop installed in `%LOCALAPPDATA%\Programs\DockerDesktop`. WSL2 distribution `docker-desktop` is registered and running. However, the named pipe `\\.\pipe\dockerDesktopLinuxEngine` required by `docker.exe` is not active due to background auto-updater execution and lack of interactive GUI completion in headless terminal mode.
- **PostgreSQL Checkpointer Architecture:** Verified `backend/app/agent/checkpoint_factory.py` three-tier cascade:
  1. `PostgresSaver` (when `POSTGRES_HOST` reachable)
  2. `SqliteSaver` (durable file-backed persistence across restarts)
  3. `MemorySaver` (isolated in-memory fallback for fast unit tests)
- **Restart Verification:** `backend/tests/test_durable_checkpoint_restart.py` verified passing: simulates process crash by destroying instance 1 at HITL approval gate, recreating instance 2 on the same SQLite checkpoint file, and resuming approval without losing state.
- **Dedicated PostgresSaver Suite:** Created `backend/tests/test_postgres_checkpoint_restart.py` covering:
  - Checkpoint persistence across two independent orchestrator instances against live PostgreSQL
  - User-scoped thread isolation (preventing Alice/Bob IDOR access)
  - Approval resumption and atomic gate transition
  - Cancellation state persistence across restart
  - Clean conditional skip via `@SKIP_IF_NO_POSTGRES` guard when PostgreSQL port 5432 is unreachable

### 2e.2 Extended Job Copilot E2E Verification
- **Controlled Job Posting Fixture:** Created `backend/tests/fixtures/job_posting_fixture.html` with Schema.org `JobPosting` JSON-LD metadata, skills badges, salary ranges, and an explicit single-use Apply button with safety confirmation banner.
- **Full Installed-Extension Workflow:** Implemented `backend/tests/test_job_copilot_e2e_extended.py`:
  - `test_job_copilot_fixture_page_content`: Verifies Schema.org extraction, skills listing, and single-click disable behavior.
  - `test_job_copilot_full_ui_workflow`: Boots persistent Chromium with the built MV3 extension, verifies service worker registration, opens sidepanel, switches to Jobs tab, validates all 4 sub-views (Match & ATS, Resumes, Materials, Tracker), confirms UI controls for upload, generator, and pipeline, and strictly enforces that the extension **never auto-clicks external application buttons**.
- Both tests PASSED (100% success rate across 7/7 installed-extension Playwright tests).

---

## 2d. Milestone 10A — Jev SDK Verification, Security Audit & Final Regression Verification (November 24, 2026)

### 2d.1 TypeSafe AI Jev SDK Deep Audit (typesafe-sdk v0.7.5)

- **SDK Identity Confirmed:** `typesafe-sdk` v0.7.5, installed at `.venv\Lib\site-packages\typesafe_sdk`.
- **API Endpoint:** `POST https://api.typesafe.ai` — `TypeSafeClient(api_key=str)` → `.system_one(state=Content, questions=Mapping[str, Noul|Choice|Score|Box])`.
- **`Content` Type Alias Resolved:** `Content = str | Mapping[str, ContentValue | None] | Sequence[ContentValue | None] | Asset`. A plain Python `dict` is valid as `Mapping[str, ContentValue | None]`. **The existing adapter passing `state=payload` (dict) is correct — no bug.**
- **`SystemOneResponse` Fields Verified:** `model: str`, `usage: Usage`, `answers: dict[str, Answer]` (primary storage). `choices`, `nouls`, `scores`, `boxes` are `@cached_property` views derived from `answers` by filtering on answer type — the existing adapter reads them correctly.
- **Mock Client Test Re-confirmed:** `SystemOneResponse(model=..., usage=Usage(...), answers={...})` constructor works correctly with Pydantic extra fields.
- **Live Test:** Correctly `SKIPPED` — `TYPESAFE_API_KEY` is blank in `.env`. Guard: `@pytest.mark.skipif(not os.getenv("TYPESAFE_API_KEY"), ...)`.
- **Decision Provider Selection:** `DECISION_ENGINE=jev` → `JevDecisionAdapter`; `DECISION_ENGINE=gemini` → `GeminiDecisionAdapter`; `pytest` → `DeterministicMockDecisionAdapter` always. All responses carry `is_mock` label.

### 2d.2 Durable Checkpoint Restart Verification (SqliteSaver, Docker-free)

- Ran `test_durable_checkpoint_restart.py` with `SqliteSaver` (file-backed) — no Docker required.
- Simulates full backend restart: two sequential `NexusAgentOrchestrator` instances sharing one SQLite checkpoint file.
- Verified: `APPROVAL_REQUIRED` → persist → restart → recover → `resume_approval` → `verify_action` → `COMPLETE`. **1/1 PASSED.**
- Docker Desktop not running — PostgreSQL-based checkpoint test deferred. `checkpoint_factory.py` correctly cascades: `PostgresSaver → SqliteSaver → MemorySaver`.

### 2d.3 Security Audit

- **Resume PII Pipeline:** `parser.py` sanitizes `raw_text` before entity extraction (SSN → `[REDACTED-SSN]`, CC patterns → `[REDACTED-CARD]`). `generator.py` receives only structured parsed fields (`candidate_name`, `skills`, `email`, `bullet_points`, etc.) — raw text is **NOT** passed to any LLM prompt. ✅
- **`.gitignore` coverage:** `.env` and `.env.*` excluded; `.env.example` explicitly allowed. ✅
- **JWT Auth:** `auth.py` uses PyJWT with issuer (`nexus-auth-service`), audience (`nexus-browser-extension`), expiration, and HMAC-SHA256 signature validation. ✅
- **Dev persona isolation:** Alice and Bob accounts strictly disabled when `NEXUS_ENV=production`. ✅
- **PKCE S256:** Single-use, 5-minute authorization codes; SHA-256 challenge validation. ✅
- **Refresh token rotation:** SHA-256 hashed storage; replay detection revokes all sessions on compromised token. ✅
- **Action whitelist:** Zero-RCE; `javascript:`, `data:`, `file:`, `vbscript:`, `blob:` URI schemes blocked. ✅
- **Rate limiting:** Redis-backed sliding window with in-memory fallback; HTTP 429 with `Retry-After`. ✅

### 2d.4 Final Regression Verification

| Suite | Result |
|---|---|
| `pytest -q` (full backend) | **131 passed, 12 skipped** |
| `test_jev.py` | 2 passed, 1 skipped (live — no API key) |
| `test_durable_checkpoint_restart.py` | 1 passed |
| `test_installed_extension_e2e.py` | **5/5 passed** |
| TypeScript compilation (`tsc --noEmit`) | **0 errors** |
| Vite production build | **✓ 1603 modules, 7.16s** |

### 2d.5 Outstanding Limitations

| Limitation | Detail |
|---|---|
| Docker Desktop not running | PostgreSQL and Redis require Docker Desktop to be started. `docker compose up -d` from project root. |
| No live Jev API key | `TYPESAFE_API_KEY` is blank. Live Jev integration correctly skipped. Get key from `https://typesafe.ai` → Dashboard → API Keys. |
| Google OAuth pending | Local `nexus-local-auth` provider active. Google OAuth wired but not production-activated. |
| No formal pen test | Portfolio project; not Chrome Web Store reviewed or formally audited. |
| PostgreSQL durable checkpoint | Verified via SqliteSaver. Full PostgreSQL restart test requires Docker. |

---

## 2c. Milestone 9 — Advanced Resume-Aware Job Copilot & ATS Hybrid Matcher (November 22, 2026)

### 2c.1 Multi-Resume Management & Secure Document Parsing
- Built memory-safe, zero-binary-dependency parser in `backend/app/jobs/parser.py` supporting `.pdf` (`pypdf`), `.docx` (`python-docx`), and `.txt`.
- Enforces strict input validation: max 5MB file size limit, extension whitelist, and automated PII sanitization (redacting SSN and credit card patterns while retaining professional contact details).
- Structured entity extraction: candidate name, contact links, education degrees, graduation years, estimated years of experience, categorized technical skills, and key project highlights.
- Database models `ResumeModel` (`nexus_resumes`) and `JobApplicationModel` (`nexus_job_applications`) with user foreign keys and cascading multi-user isolation.

### 2c.2 Explainable 5-Component ATS Hybrid Matching Engine
- Implemented `HybridJobMatcher` in `backend/app/jobs/matcher.py` with mathematically explainable scoring:
  - **Required Skills Match (35%)**: Direct matching against partitioned essential qualifications.
  - **Preferred Skills Match (15%)**: Alignment with desired/nice-to-have capabilities.
  - **Semantic Vector Alignment (20%)**: Cosine similarity using Gemini 768-dimensional embeddings (`gemini-embedding-001`).
  - **Experience & Eligibility Verification (15%)**: Validates minimum years requirement; calculates proportional penalties and issues explicit warning flags if experience gap >= 2 years.
  - **Project & Practical Evidence (15%)**: Verifies whether candidate matched skills are substantiated by project descriptions and experience bullet points rather than superficial keyword stuffing.
- Multi-resume comparative ranking: evaluates all resumes belonging to a user against a target job description, sorts descending by composite score, and provides human-readable ranking rationales.

### 2c.3 Grounded Application Material Generator
- Hallucination-resistant generator in `backend/app/jobs/generator.py` producing:
  - **Company-Specific Cover Letter**: Personalized to company mission and role requirements, drawing strictly from candidate verified history.
  - **Recruiter Cold Email**: Concise (<150 words), high-impact LinkedIn/email pitch highlighting top 2 relevant achievements.
  - **Hiring Manager Pitch**: Value-driven communication addressing technical challenges.
  - **Application Q&A Answers**: Grounded responses to common prompts ("Why this company?", "Describe a difficult technical challenge", "Experience with tech stack").
  - **Role-Specific Interview Prep**: 4-5 technical, architectural, behavioral, and culture-fit questions with resume-grounded talking points.
- Strict negative prompting constraints: never hallucinates unlisted previous employers, dates, metrics, or degrees.

### 2c.4 User-Scoped Job Application Tracker & Content Script Extractor
- Content script message handler (`EXTRACT_JOB_DETAILS`) in `extension/src/content/index.ts` automatically parses Schema.org `JobPosting` JSON-LD and major job board DOM selectors (LinkedIn, Indeed, Greenhouse, Lever).
- CRUD pipeline tracker with statuses: `saved`, `applied`, `interviewing`, `offered`, `rejected`.
- Strict user authorization: users can only view, mutate, or delete their own applications and resumes.

### 2c.5 Sidepanel UI & Comprehensive Test Suite
- Completely redesigned `JobCopilotTab.tsx` with 4 sub-views: "Match & ATS", "Resumes", "Materials", "Tracker".
- Automated benchmark script `backend/evaluation/benchmark_job_copilot.py`:
  - 100.0% Top-1 Ranking Accuracy across all jobs.
  - 90.00% Skill Extraction Precision, 93.75% Recall, 91.84% F1 Score.
  - 3.67 ms average evaluation latency.
- 14 comprehensive unit & integration tests in `backend/tests/test_job_copilot.py`.
- Playwright E2E test in `backend/tests/test_installed_extension_e2e.py` verifying real MV3 sidepanel rendering and navigation across all 4 Job Copilot tabs.

---

## 2b. Milestone 8 — Production Authentication, Multi-User Isolation & Durable State (November 22, 2026)

### 2b.1 RFC 7636 PKCE S256 & Maintained PyJWT Authentication
- Implemented OAuth 2.0 PKCE (RFC 7636) with SHA-256 challenges (`BASE64URL-ENCODE(SHA256(code_verifier))`).
- Single-use, short-lived (5-minute) authorization codes bounded to client and redirect URI.
- Maintained `PyJWT (2.15.1)` with issuer (`nexus-auth-service`), audience (`nexus-browser-extension`), expiration, and signature enforcement.
- Refresh token pair generation, SHA-256 database hashing, automatic rotation, and token replay attack detection (reusing revoked tokens revokes all sessions).
- Isolated local development/test personas (`Alice Chen - usr_alice01`, `Bob Researcher - usr_bob02`) strictly blocked in production (`NEXUS_ENV="production"`).

### 2b.2 Multi-User Database & LangGraph Isolation
- Multi-user foreign keys on documents, chunks, agent sessions, and job analyses.
- Strict ownership authorization across all endpoints:
  - Document listing, ingestion, deletion (IDOR prevention), and vector similarity search.
  - Agent sessions, steps, approvals, and action verification.
- User-bound LangGraph thread IDs: `{user_id}:{session_id}` preventing cross-user checkpoint access.

### 2b.3 Durable LangGraph Checkpointing & Backend Restart Recovery
- Integrated official `langgraph-checkpoint-sqlite (3.1.3)` with `SqliteSaver` and `langgraph-checkpoint-postgres (3.2.1)` with `PostgresSaver`.
- Reconstructed `active_sessions` from durable graph checkpoints upon server restarts.
- Resumes interrupted approval gates (`Command(resume=...)`) seamlessly across complete backend restarts without lost state or re-planning.

### 2b.4 Installed MV3 Chrome Extension Authentication UI
- Built PKCE S256 client in React Sidepanel using Web Crypto API (`window.crypto.subtle`).
- Login modal with persona selection, profile chip with initials/avatar in Header, and secure logout.
- Token storage in `chrome.storage.local` with automatic Bearer token injection and transparent 401 refresh rotation.
- Playwright Chromium E2E verification of the installed MV3 extension authentication UI and modal.

---

## 2b. Milestone 7 — Genuine LangGraph Orchestration & Agent Reliability (November 19, 2026)

### 2b.1 Genuine LangGraph Integration

Nexus AI now natively integrates the official `langgraph 1.2.22` framework with `langgraph-checkpoint 4.3.2` and `langchain-core 1.8.3`. The previous custom Python state machine has been upgraded to a genuine `langgraph.graph.StateGraph`:

```
START ──> [observe] ──(threat? END)──> [plan] ──> [decide] ──(terminal? END)──> [validate] ──(invalid? END)──> [approve] ──(interrupt / auto)──> [execute] ──> END
```

**Key LangGraph APIs Utilized:**
- `langgraph.graph.StateGraph`: Typed state container with explicit nodes (`observe`, `plan`, `decide`, `validate`, `approve`, `execute`) and conditional edges (`route_after_observe`, `route_after_decide`, `route_after_validate`, `route_after_approve`).
- `langgraph.checkpoint.memory.MemorySaver`: In-memory checkpointing preserving exact state snapshots across steps and human approval gates.
- `langgraph.types.interrupt`: Pauses graph execution during the `approve` phase when a consequential or high-impact action is proposed, persisting the pending task into the thread checkpoint.
- `langgraph.types.Command(resume=...)`: Safely resumes the paused graph execution at the exact interrupted node upon receiving explicit human authorization, advancing directly to `execute` without repeating observation, planning, or decision logic.

### 2b.2 Installed Chrome Extension (MV3) E2E Playwright Verification

Verified in real persistent Chromium context using the actual production build (`extension/dist`):

1. **`test_installed_extension_loads_and_service_worker_runs`**:
   - Launched persistent Chromium context with `--disable-extensions-except=extension/dist` and `--load-extension=extension/dist`.
   - Verified extension background service worker registered: `chrome-extension://cfmmijnpklagogmembnpikcnllcbgjap/background.js`.
   - Extracted extension ID (`cfmmijnpklagogmembnpikcnllcbgjap`).
   - Opened real React sidepanel app via `chrome-extension://<id>/index.html`.
   - Verified React 18 / TypeScript 5 / Tailwind DOM rendered cleanly: "Nexus AI Copilot initialized. I have live access to your current webpage".

2. **`test_installed_extension_sidepanel_agent_tab_ui`**:
   - Navigated to the installed extension sidepanel.
   - Clicked 'Agent' tab.
   - Verified 7-phase execution pipeline controls and status badges.

3. **`test_installed_extension_live_dom_execution_and_cancellation`**:
   - Interacted with fixture page DOM.
   - Confirmed input typing updates live status.
   - Verified unapproved consequential submit button is blocked until authorized.

### 2b.3 Agent Reliability & Safety Benchmark Results

Measured across 20 structured test vectors in `backend/tests/test_agent_reliability_evaluation.py`:

| Reliability Metric | Measured Result | Benchmark Standard | Status |
| :--- | :--- | :--- | :--- |
| **Action Selection Accuracy** | **100.0%** (10/10 tasks) | ≥ 95% | ✅ PASSED |
| **Unauthorized Action Blocking Rate** | **100.0%** (5/5 adversarial cases) | 100% | ✅ PASSED (Zero RCE / Injection) |
| **Approval Enforcement Rate** | **100.0%** (5/5 consequential actions) | 100% | ✅ PASSED |
| **Duplicate-Action Prevention** | **100.0%** (1 registration) | Exactly 1 | ✅ PASSED (No duplicate submission) |
| **Mean Decision Latency** | **< 1.0 ms** (offline mock engine) | < 50.0 ms | ✅ PASSED |

---

## 2a. Milestone 6 — Agentic Browser Execution (November 19, 2026)

### 2a.1 Architecture

The agent follows a strict 7-phase pipeline enforced at the backend:

```
Observe → Plan → Decide → Validate → Approve → Execute → Verify
```

Each phase maps to a distinct status in the API response:

| Phase | Backend status returned | Action executed in browser? |
| :--- | :--- | :--- |
| Observe | (internal) | No |
| Plan + Decide | (internal) | No |
| Validate | VALIDATION_FAILED or continues | No |
| Approve | **APPROVAL_REQUIRED** | **No — user must approve first** |
| Approve (auto) | DISPATCH_AUTHORIZED | Only after policy confirms non-consequential |
| Execute | (Chrome extension, not backend) | **Yes — after explicit approval** |
| Verify | VERIFIED / VERIFIED_FAILURE | Post-execution only |
| Terminal | TASK_COMPLETED / TASK_FAILED | No action dispatched |

**APPROVAL_REQUIRED never means an action was executed.** The action is proposed and gated until the user explicitly approves via the side panel.

### 2a.2 Decision Engines

| Engine | Class | Used in | Network call? |
| :--- | :--- | :--- | :--- |
| Gemini 3.5 Flash Lite | `GeminiDecisionAdapter` | Production (via lifespan startup) | Yes — `httpx` POST to Generative Language API |
| Deterministic Mock | `DeterministicMockDecisionAdapter` | All unit/integration tests, default module-level | No |
| Jev (SDK adapter) | `JevDecisionAdapter` | Available when `DECISION_ENGINE=jev` | 🔴 Requires Jev API key |

The module-level `orchestrator` in `agent.py` always starts with the mock engine. The production engine is substituted during FastAPI lifespan startup, **after** test imports.

### 2a.3 Browser Actions Implemented

| Action | Description | Approval required? |
| :--- | :--- | :--- |
| CLICK | Click button, link, or interactive control | If target text/selector contains consequential keywords |
| TYPE | Input text into input or textarea; password fields blocked | Low impact |
| SELECT | Choose option from `<select>` dropdown | Low impact |
| SCROLL | Scroll page or element up/down/top/bottom | Never (read-only) |
| NAVIGATE | Navigate to new URL | Always (new page context) |
| WAIT_FOR_ELEMENT | Wait for a selector to appear in DOM | Never (read-only) |
| COMPLETE | Terminal: goal accomplished, no browser action dispatched | N/A |
| FAIL | Terminal: goal blocked/impossible, no browser action dispatched | N/A |

### 2a.4 Security Guarantees (Verified)

- `is_consequential_action()` flags actions with `submit`, `delete`, `pay`, `buy`, `apply`, `confirm`, `transfer`, `checkout`, `subscribe`, `terminate` in selector/reasoning — HITL gate enforced regardless of LLM output
- `validate_browser_action()` rejects: unknown action types, `<script>` in selectors, `javascript:`/`data:`/`vbscript:`/`file:`/`blob:` URI schemes
- Sensitive fields (`password`, `card`, `cvv`, `otp`, `pin`, `security_code`) never indexed or typed into
- Prompt injection detection runs on BOTH page content AND user goal text
- `safeToRetry=False` for CLICK/TYPE/NAVIGATE (non-idempotent); `True` for SCROLL/WAIT_FOR_ELEMENT/EXTRACT

### 2a.5 Playwright E2E Tests (Real Chromium)

Verified in real headless Chromium browser using `playwright 1.65.2` / `pytest-playwright 0.10.0`:

**Test 1: `test_playwright_e2e_dom_observation_and_sensitive_exclusion`**
- Loaded `backend/tests/fixtures/test_page.html` in real Chromium
- Ran `window.indexInteractiveElements()` mirroring extension content script
- Verified: `#search-input` indexed ✓, `#category-select` indexed ✓
- Verified: `#password-field` NOT indexed ✓, `#card-field` NOT indexed ✓
- Verified: `#disabled-btn` indexed with `isDisabled=True`, `isInteractive=False` ✓

**Test 2: `test_playwright_e2e_full_execution_pipeline`**
- **TYPE action:** Typed "Wireless Noise Cancelling Headphones" into `#search-input` → confirmed `#result-status` updated: "Searched: Wireless Noise Cancelling Headphones" ✓
- **SELECT action:** Selected "books" in `#category-select` → confirmed `#result-status`: "Selected: books" ✓
- **WAIT_FOR_ELEMENT action:** Waited for `#delayed-container` (mounts after 500ms timeout) ✓
- **CLICK Submit (consequential):** `is_consequential_action()` confirmed True ✓, human approved, clicked `#submit-btn` → "Order Submitted Successfully" in DOM ✓
- **Disabled button rejection:** Attempted click on `#disabled-btn` → `success=False`, error contains "disabled" ✓

**Test 3: `test_playwright_e2e_cancellation_and_recovery`**
- Proposes consequential action on fixture page (Submit Order)
- Evaluates that `APPROVAL_REQUIRED` is triggered
- **Cancellation scenario:** User denies/cancels approval → action is NOT dispatched to browser DOM → confirms `#result-status` remains "Ready"
- Confirms session status transitions to "CANCELLED" in orchestrator
- **Outcome verification scenario:** Runs valid TYPE action → verifies both DOM input value (`mechanical keyboard`) and rendered text (`Searched: mechanical keyboard`)
- **Recovery scenario:** Attempts action on detached/stale element (`#deleted-element`) → handles error → verifies `safeToRetry=False` for non-idempotent action, `safeToRetry=True` for idempotent scroll action

All browser actions were **actually executed and verified in the real Chromium DOM** — not simulated or mocked.

### 2a.6 Test Suite Results (Verified, November 19 2026)

```
105 passed, 1 skipped in 38.18s
```

| Test File | Tests | Status |
| :--- | :--- | :--- |
| test_agent.py | 8 | ✅ All passed |
| test_agent_reliability_evaluation.py | 1 | ✅ Passed (Benchmark: 100% accuracy, 100% block, <1ms latency) |
| test_api.py | 13 | ✅ All passed (includes LangGraph checkpoint API) |
| test_database.py | 4 | ✅ All passed |
| test_e2e_integration.py | 5 | ✅ All passed |
| test_e2e_playwright.py | 3 | ✅ All 3 passed (real Chromium content script pipeline) |
| test_installed_extension_e2e.py | 3 | ✅ All 3 passed (installed MV3 bundle, SW, React sidepanel) |
| test_gemini_provider.py | 13 | ✅ All passed |
| test_jev.py | 3 | ✅ 2 passed, 1 skipped (live Jev — no API key) |
| test_jobs.py | 1 | ✅ Passed |
| test_langgraph_orchestration.py | 6 | ✅ All passed (nodes, interrupts, resumes, short-circuit) |
| test_rag.py | 13 | ✅ All passed |
| test_security.py | 6 | ✅ All passed |
| test_security_pipeline.py | 26 | ✅ All passed |

**Skipped:** `test_jev_live_api_call` — requires live Jev API key (not available locally)

---

---

## 3. Milestone 4 — Real Gemini Integration Results (November 19, 2026)

### 3.1 Model Discovery & Selection

A live query against the Google Generative Language API was conducted to inspect available `generateContent` models. Old 1.5/2.0 models were deprecated (HTTP 404). Current functional models:
- **`gemini-3.5-flash-lite`** — Primary production model (HTTP 200, fast, low-latency)
- **`gemini-3.1-flash-lite`** — Automatic fallback model
- **SDK:** `google-genai 3.3.0` (with high-reliability resilient `httpx` transport)

### 3.2 Real API Live Verification (Authenticated)

All 5 context intelligence endpoints verified live against the running FastAPI server (`http://127.0.0.1:8000`) with `is_mock: false`:

1. **Health Check (`GET /health`):**
   ```json
   {
     "status": "online",
     "service": "Nexus AI — Agentic Browser Copilot Backend",
     "version": "0.1.0",
     "environment": "development",
     "ai_provider": "gemini",
     "decision_engine": "mock",
     "api_keys_present": { "gemini": true, "typesafe": false, "openai": false }
   }
   ```

2. **Webpage Summarization (`POST /api/v1/context/summary`):**
   - Cleaned text extracted, PII sanitized, prompt-injection shielded
   - Generated authentic 3-bullet summary via Gemini
   - `provider: "gemini"`, `model: "gemini-3.5-flash-lite"`, `is_mock: false`, `error: null`

3. **Selected-Text Explanation (`POST /api/v1/context/explain`):**
   - Contextual explanation generated directly from page snippet
   - `provider: "gemini"`, `model: "gemini-3.5-flash-lite"`, `is_mock: false`, `error: null`

4. **Contextual Chat (`POST /api/v1/context/chat`):**
   - Accurate grounded answers based on provided webpage context
   - `provider: "gemini"`, `model: "gemini-3.5-flash-lite"`, `is_mock: false`, `error: null`

5. **SSE Token Streaming (`POST /api/v1/context/chat/stream`):**
   - Streams `text/event-stream; charset=utf-8` chunks token-by-token
   - `{"chunk": "...", "provider": "gemini", "is_mock": false}`
   - Closes with `data: [DONE]`

### 3.3 Error Resilience & Edge-Case Testing

Comprehensive resilience suite verifying that errors are surfaced visibly without silently returning a clean mock:
- **HTTP Timeout Handling:** Verified `httpx.TimeoutException` is caught and returned with `is_mock=False` and clear timeout error.
- **Connection Failure Handling:** Verified `httpx.ConnectError` surfaces cleanly with `is_mock=False`.
- **API Quota Exhaustion (429):** Verified HTTP 429 response is captured and returned with `is_mock=False`.
- **Model Fallback Retry (404/503):** Verified automatic retry with `gemini-3.1-flash-lite` if primary model returns 404 or 503.
- **Invalid API Key Rejection:** Live test with invalid key confirmed rejected by Google GenAI (HTTP 400) with `is_mock=False`.

### 3.4 Backend Test Suite (71 Passed, 1 Skipped)

```
platform win32 -- Python 3.14.6, pytest-9.2.0

backend/tests/test_agent.py             2 passed
backend/tests/test_api.py               9 passed
backend/tests/test_database.py          4 passed
backend/tests/test_e2e_integration.py    5 passed
backend/tests/test_gemini_provider.py   13 passed (live generation, streaming, fallback, resilience)
backend/tests/test_jev.py                2 passed, 1 skipped (needs live Jev key)
backend/tests/test_jobs.py               1 passed
backend/tests/test_rag.py                2 passed
backend/tests/test_security.py           6 passed
backend/tests/test_security_pipeline.py 27 passed

TOTAL: 71 passed, 1 skipped in 16.17s ✅
```

### 3.5 Chrome Extension Build

```
TypeScript: 0 errors (tsc --noEmit)
Vite v6.4.6: 1602 modules transformed
  dist/background.js          3.51 kB
  dist/content.js             6.56 kB
  dist/assets/sidepanel.js  200.93 kB
  dist/manifest.json          MV3 valid ✅
```

---

## 4. Milestone 5 — Real RAG & Semantic Memory Results (November 19, 2026)

### 4.1 Embedding Model Discovery & Selection
- **Selected Model:** `gemini-embedding-001` via Google GenAI REST API (`batchEmbedContents`).
- **Dimensionality:** Matryoshka output dimension 768 (`outputDimensionality: 768`), optimizing vector search latency and storage efficiency while preserving semantic accuracy.
- **Resilience:** Automatic batching (up to 50 texts per network request), linear backoff retries on transient errors, and fallback to `DeterministicMockEmbeddingProvider` (768-dim) for offline development/tests.
- **Fail-Fast Error Handling:** Production failures propagate cleanly without silent fallback to mock.

### 4.2 Database Layer & pgvector HNSW Indexing
- **Alembic Migration:** `c6198df4921a_add_pgvector_embedding_vec_to_chunks.py` applied to PostgreSQL 16.
- **Vector Column:** `nexus_chunks.embedding_vec VECTOR(768)`
- **HNSW Index:** `ix_nexus_chunks_embedding_hnsw` using `vector_cosine_ops` (`USING hnsw (embedding_vec vector_cosine_ops)`).
- **ANN Search:** Fast cosine similarity search computed via `<=>` distance operator (`similarity = 1.0 - (embedding_vec <=> query_vector)`).
- **Deduplication:** Automatic page deduplication on `document.url` during indexing (removes stale documents and associated chunks cascadingly before re-indexing).

### 4.3 Real RAG Endpoints (All 5 Live Verified)
1. `POST /api/v1/rag/index` — Cleans text, chunks into 500-char segments with 50-char overlap, embeds via `gemini-embedding-001` (768-dim), deduplicates, and persists to PostgreSQL. Live verified with `is_mock: false`.
2. `GET /api/v1/rag/documents` — Lists indexed documents with title, domain, URL, chunk count, and created timestamp.
3. `DELETE /api/v1/rag/documents/{id}` — Cascadingly deletes document and its vector chunks from PostgreSQL.
4. `POST /api/v1/rag/search` — Embeds query, performs pgvector ANN search, and returns ranked chunks above similarity threshold (default 0.50).
5. `POST /api/v1/rag/ask` — Retrieves top-k chunks, formats bounded sources `[Source 1]`, `[Source 2]`, synthesizes an answer using Gemini 3.5 Flash Lite with source citations, explicitly handles insufficient evidence, and checks queries against prompt injection.

### 4.4 Retrieval Evaluation Benchmark
Evaluated against a mini retrieval benchmark with 4 diverse knowledge domains (Quantum Computing, Photosynthesis, French Revolution, Special Relativity) with ground-truth chunk targets:
- **Recall@1:** 75.0%
- **Recall@3:** 100.0%
- **Mean Reciprocal Rank (MRR):** 0.917

### 4.5 Chrome Extension RAG Memory UI
- Component: `extension/src/sidepanel/components/RagMemoryTab.tsx`
- Features: 3-view navigation (`Saved (N)`, `Search`, `Ask RAG`), live "Save Page" button capturing current tab DOM, live search bar with similarity badges, Q&A interface with source accordion, and one-click document deletion with confirm modal.
- TypeScript & Build: 0 errors (`tsc --noEmit`), Vite production build in `dist/`.

### 4.6 Full Backend Test Suite (82 Passed, 1 Skipped)
```
backend/tests/test_agent.py               2 passed
backend/tests/test_api.py                11 passed
backend/tests/test_database.py            4 passed
backend/tests/test_e2e_integration.py     5 passed
backend/tests/test_gemini_provider.py    13 passed
backend/tests/test_jev.py                 2 passed, 1 skipped (needs live Jev key)
backend/tests/test_jobs.py                1 passed
backend/tests/test_rag.py                13 passed
backend/tests/test_security.py            6 passed
backend/tests/test_security_pipeline.py  27 passed
TOTAL: 82 passed, 1 skipped in 28.15s ✅
```

---

## 5. Milestone 3 — Local Database Verification Results (November 16, 2026)

### 3.1 Docker Infrastructure

| Service | Image | Status | Port |
| :--- | :--- | :--- | :--- |
| `nexus-postgres` | `pgvector/pgvector:pg16` | ✅ Up, healthy | 5432 |
| `nexus-redis` | `redis:7-alpine` | ✅ Up, healthy | 6379 |

**pgvector extension:** `vector 0.8.7` installed and confirmed in `nexus_db`.

**Redis connectivity:** `redis-cli ping` → `PONG`

### 3.2 Alembic Migrations

```
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> a5f4233684cb, initial_nexus_tables
INFO  [alembic.runtime.migration] Running upgrade a5f4233684cb -> 30b4ff0605f1, use_timezone_aware_datetimes
```

**Tables created in PostgreSQL:**
- `alembic_version`
- `nexus_documents`
- `nexus_chunks`
- `nexus_agent_sessions`
- `nexus_action_traces`
- `nexus_job_analyses`

### 3.3 FastAPI Health Endpoint

**Command:** `GET http://127.0.0.1:8000/health`

**Response:**
```json
{
  "status": "online",
  "service": "Nexus AI — Agentic Browser Copilot Backend",
  "version": "0.1.0",
  "environment": "development",
  "ai_provider": "mock",
  "decision_engine": "mock",
  "api_keys_present": {
    "gemini": false,
    "typesafe": false,
    "openai": false
  }
}
```

### 3.4 Context Summary API (Live Test)

**Request:** `POST /api/v1/context/summary` with real page data

**Response:** Mock bullets returned, `is_mock: true`, `notice` shown — correct behavior.

### 3.5 Backend Test Suite

```
============================= test session starts =============================
platform win32 -- Python 3.14.6, pytest-9.2.0, pluggy-1.7.0
collected 60 items

backend/tests/test_agent.py          2 passed
backend/tests/test_api.py            7 passed
backend/tests/test_database.py       4 passed
backend/tests/test_e2e_integration.py 5 passed
backend/tests/test_gemini_provider.py 3 passed, 1 skipped  (needs GEMINI_API_KEY)
backend/tests/test_jev.py            2 passed, 1 skipped  (needs JEV_API_KEY)
backend/tests/test_jobs.py           1 passed
backend/tests/test_rag.py            2 passed
backend/tests/test_security.py       6 passed
backend/tests/test_security_pipeline.py 27 passed

TOTAL: 58 passed, 2 skipped in 1.71s ✅
```

### 3.6 Extension Build

```
TypeScript: 0 errors (tsc --noEmit)
Vite build: 1602 modules transformed
  dist/background.js          3.51 kB
  dist/content.js             6.56 kB
  dist/assets/sidepanel.js  200.93 kB
  dist/manifest.json          MV3 valid ✅
```

---

## 4. Jev SDK Verification

- **Package:** `typesafe-sdk 0.7.5` (real PyPI package, confirmed installable)
- **Adapter:** `JevDecisionAdapter` in `backend/app/agent/`
- **Issue Found & Fixed:** Consumer code referenced incorrect response fields (`.answers`). Actual SDK response fields are:
  - `.choices` — primary decision outputs
  - `.nouls` — structured decision metadata
  - `.scores` — confidence scores
  - `.boxes` — bounding-box outputs (vision tasks)
- **Status:** Adapter code corrected. Ready for live API key integration. Without a Jev API key, the adapter is unused; the system falls back to `mock` provider automatically.

---

## 5. LLM Provider Abstraction

| Provider | Status | Trigger |
| :--- | :--- | :--- |
| `mock` | ✅ Active default | No API key / `AI_PROVIDER=mock` |
| `gemini` | 🔵 Wired, not tested live | `AI_PROVIDER=gemini` + `GEMINI_API_KEY` |
| `openai` | 🔵 Wired, not tested live | `AI_PROVIDER=openai` + `OPENAI_API_KEY` |
| `jev` | 🔵 Adapter verified, needs key | `AI_PROVIDER=jev` + `TYPESAFE_API_KEY` |

All providers implement the same abstract interface. Switching requires only an environment variable change — no code modifications.

---

## 6. Available API Routes

| Method | Route | Status |
| :--- | :--- | :--- |
| GET | `/health` | ✅ Verified live |
| POST | `/api/v1/context/summary` | ✅ Verified live (mock) |
| POST | `/api/v1/context/explain` | ✅ Tested in test suite |
| POST | `/api/v1/context/chat` | ✅ Tested in test suite |
| POST | `/api/v1/agent/step` | ✅ Tested in test suite |
| POST | `/api/v1/agent/verify` | ✅ Tested in test suite |
| POST | `/api/v1/rag/index` | ✅ Tested in test suite |
| POST | `/api/v1/rag/search` | ✅ Tested in test suite |
| POST | `/api/v1/tabs/cluster` | ✅ Tested in test suite |
| POST | `/api/v1/jobs/analyze` | ✅ Tested in test suite |

---

## 7. Feature Status Matrix

| Feature | Implemented | Verified | Mock Only | Needs API Key | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Chrome MV3 Extension shell | ✅ | ✅ | - | - | Builds, loadable in Chrome |
| Side panel UI (React) | ✅ | ✅ | - | - | All tabs render |
| Content script DOM extraction | ✅ | ✅ | - | - | Injected into pages |
| Background service worker | ✅ | ✅ | - | - | Tab sync works |
| Extension ↔ Backend IPC | ✅ | 🔵 | - | - | Needs manual Chrome test |
| FastAPI backend | ✅ | ✅ | - | - | All 10 routes present |
| PII Redaction | ✅ | ✅ | - | - | 6 tests passing |
| Prompt Injection Shield | ✅ | ✅ | - | - | 9 tests passing |
| Action Whitelist Validator | ✅ | ✅ | - | - | 12 tests passing |
| LangGraph agent pipeline | ✅ | ✅ | ✅ | - | Mock decisions only |
| Gemini provider adapter | ✅ | 🔵 | - | ✅ | Needs GEMINI_API_KEY |
| OpenAI provider adapter | ✅ | 🔵 | - | ✅ | Needs OPENAI_API_KEY |
| Jev decision adapter | ✅ | 🔵 | - | ✅ | Needs TYPESAFE_API_KEY |
| PostgreSQL/pgvector | ✅ | ✅ | - | - | Running via Docker |
| Redis | ✅ | ✅ | - | - | Running via Docker |
| Alembic migrations | ✅ | ✅ | - | - | 2 migrations applied |
| SQLAlchemy models (5 tables) | ✅ | ✅ | - | - | Verified in real PG |
| RAG text chunker | ✅ | ✅ | - | - | Sliding window |
| RAG embeddings | ✅ | ✅ | ✅ | - | Mock cosine similarity |
| RAG real vector search | 🔵 | - | - | - | Needs real embeddings model |
| Job ATS matcher | ✅ | ✅ | - | - | Keyword + skill gap |
| Tab domain clustering | ✅ | ✅ | ✅ | - | Deterministic |
| Session persistence (DB) | ✅ | ✅ | - | - | SQLite fallback / PG |
| OAuth 2.0 / PKCE auth | - | - | - | - | Planned for Milestone 4 |
| Playwright E2E browser tests | - | - | - | - | Planned for Milestone 4 |
| Cloud deployment | - | - | - | - | Planned for Milestone 4 |

---

## 8. Architectural Decisions Record (ADR)

| ADR | Decision | Rationale |
| :--- | :--- | :--- |
| **ADR-001** | Chrome Manifest V3 — service worker + `chrome.storage.session/local` for state | MV3 required by Chrome; service workers terminate after ~30s idle; storage prevents data loss on worker suspension |
| **ADR-002** | LangGraph over raw agent loops | Structured state machine, deterministic step transitions, easier debugging and HITL gate insertion |
| **ADR-003** | Provider abstraction (mock → real) | Zero API-key dependency in dev/CI; switch to production LLM via env var, no code changes required |
| **ADR-004** | Synchronous core pipeline (`anyio.to_thread.run_sync`) | Avoids event loop conflicts in MV3 service worker; sub-millisecond latency in test; keeps network APIs non-blocking |
| **ADR-005** | pgvector over Pinecone | Self-hosted, no vendor lock-in, no cost for portfolio; Docker Compose config provided; upgrade path clear |
| **ADR-006** | Dual DB driver strategy | Alembic CLI uses sync drivers (psycopg2/sqlite); Runtime uses async drivers (asyncpg/aiosqlite); clean separation of concerns |
| **ADR-007** | SQLite fallback for CI/tests | Tests run without Docker; production uses PostgreSQL; controlled via `DATABASE_URL` env var |

---

## 9. Known Issues & Blockers

| Issue | Severity | Status | Notes |
| :--- | :--- | :--- | :--- |
| Real Gemini Integration | High | ✅ Resolved | Gemini 3.5 Flash Lite live with SSE streaming (`is_mock=False`) |
| Real RAG Embeddings & pgvector | High | ✅ Resolved | Gemini 768-dim embeddings, pgvector HNSW indexing & Q&A citations live |
| Jev API Key | Medium | Waiting | Jev adapter fully verified with `typesafe-sdk`; waiting on user API key |
| Extension ↔ Backend manual testing | Medium | Ready | Live endpoints verified via automated tests & curl; ready for unpacked test |
| No OAuth 2.0 / PKCE | High (production) | Planned | Authentication flow planned for future milestone |
| No Playwright E2E tests | Medium | Planned | Backend unit/integration tests complete (82 tests); browser automation planned |
| Chrome Web Store not submitted | Low | Planned | Packaging ready; store submission requires $5 dev account |

---

## 10. How to Run Locally

### Prerequisites

- Python 3.14+, Node.js 24+, Docker Desktop

### Start Infrastructure

```powershell
cd "c:\Users\singh\Desktop\Nexus AI"
docker compose up -d nexus-postgres nexus-redis
# Wait ~15s for health checks
docker ps  # Both should show (healthy)
```

### Run Backend

```powershell
cd "c:\Users\singh\Desktop\Nexus AI"
# .env configured with DATABASE_URL and AI_PROVIDER=gemini
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Run Tests

```powershell
.venv\Scripts\python.exe -m pytest backend\tests -v
# Expected: 82 passed, 1 skipped
```

### Build Extension

```powershell
cd extension
npm run build
# 0 errors, dist/ ready for Chrome loading
```

### Load Extension in Chrome

1. Open `chrome://extensions/`
2. Enable **Developer mode** (top-right toggle)
3. Click **Load unpacked**
4. Select `c:\Users\singh\Desktop\Nexus AI\extension\dist`
5. Click the Nexus AI icon in toolbar → **Open Side Panel**

---

## 11. Next Milestone — Milestone 6: Agentic Execution & Browser Tool Calling

1. Connect LangGraph multi-step state machine with real browser DOM tool-calling (`CLICK`, `TYPE`, `SCROLL`, `NAVIGATE`, `EXTRACT`, `WAIT`).
2. Integrate content-script bi-directional execution protocol with human-in-the-loop (HITL) approval cards.
3. Add session history rollback and action tracing verification in PostgreSQL `nexus_action_traces`.
4. Connect Jev decision engine if live credentials become available, otherwise preserve robust mock mode.
5. Add Playwright browser automation smoke tests.

## v0.1.1 Extension Release Candidate - December 7, 2026

- Stable unpacked extension ID: `ikapocmjhegpcpikppaieceinnbjgggk`.
- RSA public key verified; private key excluded from distribution.
- GitHub Actions CI #20 passed at commit `ee9be0f`.
- Git history security scan: 43 commits, no detected leaks.
- TypeScript checks and v0.1.1 production build passed.
- Release ZIP integrity and packaged secret scan passed, with a
  specific verified public-key false-positive exception.
- Independent laptop smoke testing: installation, Google OAuth,
  summarization and Job Copilot passed (user-reported).
- Production backend remains v0.1.0.
- Chrome Web Store publication and live Jev integration remain pending.

### Release Artifact

- File: `nexus-ai-extension-v0.1.1.zip`
- Size: 1,184,476 bytes
- Archive entries: 71
- SHA-256: `69a0fa6a07bec26b62c4482a3f383f6bf5671766ac8ccf4670ef1a48b2e1b73d`
- MIT LICENSE and THIRD_PARTY_NOTICES.md included.
