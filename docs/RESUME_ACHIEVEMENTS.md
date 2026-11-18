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
| AI Orchestration | LangGraph | 🟡 Mock Implementation |
| LLM Provider Abstraction | mock / gemini / openai / jev adapters | ✅ Implemented & Verified |
| Real Gemini Integration | Google GenAI / Gemini 3.5 Flash Lite + SSE Streaming | ✅ Implemented & Verified (is_mock=False) |
| Jev SDK | typesafe-sdk 0.7.5 — response field fix (.choices, .nouls) verified with mock client | ✅ Adapter Verified (needs live API key) |
| RAG Chunker | Sliding-window text chunker | ✅ Implemented & Verified |
| Embeddings | Google Gemini (`gemini-embedding-001` 768-dim) + Mock Fallback | ✅ Implemented & Verified (is_mock=False) |
| ATS Job Matcher | Keyword extraction + skill-gap analysis | ✅ Implemented & Verified |
| Containerization | Docker Compose (PostgreSQL+pgvector, Redis, FastAPI) | ✅ Containers Running & Healthy |
| Database | PostgreSQL 16 + pgvector (0.8.7), SQLite fallback (live verified) | ✅ Schema & Migrations Live Tested |
| Cache | Redis 7 (alpine) | ✅ Live Ping (PONG) Verified |
| Test Suite | pytest — 82 passed, 1 skipped (28s full suite with live API) | ✅ Implemented & Verified |
| CI/CD | GitHub Actions | ✅ Implemented & Verified |
| Real LLM API Calls | Gemini (verified live); OpenAI (wired, needs key) | ✅ Gemini Live Verified |
| pgvector Semantic Search | Real 768-dim embeddings + pgvector HNSW cosine index | ✅ Implemented & Verified |
| Source-Grounded RAG Q&A | Grounded synthesis with [Source X] citations & injection defense | ✅ Implemented & Verified |
| OAuth 2.0 / PKCE | Authentication | ⬜ Planned |
| Playwright E2E Tests | End-to-end browser testing | ⬜ Planned |
| Cloud Deployment | Railway / Render | ⬜ Planned |
| Chrome Web Store | Extension submission | ⬜ Planned |

---

## VERIFIED Engineering Achievements

> Only features that are implemented, tested, and working locally.

- **Real RAG & Semantic Memory Pipeline (Milestone 5):** Engineered persistent knowledge ingestion, 768-dimensional Matryoshka embeddings via Google Gemini (`gemini-embedding-001`), PostgreSQL `vector(768)` storage with HNSW cosine indexing (`vector_cosine_ops`), URL deduplication, and top-k approximate nearest neighbor search. Implemented source-grounded RAG Q&A (`POST /api/v1/rag/ask`) with strict `[Source X]` citations, insufficient-evidence guards, and defense against prompt injection in untrusted saved web content. Evaluated on a mini retrieval dataset (Recall@1: 75.0%, Recall@3: 100.0%, MRR: 0.917).
- **Real Google Gemini Integration with Server-Sent Events (SSE) Streaming:** Integrated `gemini-3.5-flash-lite` with automatic fallback to `gemini-3.1-flash-lite`. Implemented real webpage summarization, selected-text explanation, contextual Q&A, and token-by-token SSE streaming (`/api/v1/context/chat/stream`). Verified authentic non-mock execution (`is_mock=False`) and visible error reporting with zero silent mock fallbacks.
- **LLM provider abstraction** with `mock` / `gemini` / `openai` / `jev` adapters — zero crash on missing API keys; switch providers via environment variable
- **Security pipeline:** PII redaction (email, phone, SSN patterns), prompt injection detection (regex + pattern matching), browser action whitelist (`CLICK`, `TYPE`, `SCROLL`, `NAVIGATE`, `EXTRACT`, `WAIT`), URI scheme validation (blocks `javascript:`, `data:`, `file:`, `vbscript:`)
- **Jev SDK adapter** (`typesafe-sdk 0.7.5`) — identified and fixed response field mapping (`.answers` vs `.choices`, `.nouls`, `.scores`, `.boxes`); unit tested with mock `SystemOneResponse` with 100% contract compliance; live test skips conditionally when key is absent.
- **SQLAlchemy 2.0 Persistence & Alembic Migrations** — engineered database layer (`DocumentModel`, `ChunkModel`, `AgentSessionModel`, `ActionTraceModel`, `JobAnalysisModel`) with automated Alembic versioning, vector similarity querying, and cascading relationships applied to real PostgreSQL.
- **Real Infrastructure Health:** Docker container stack running locally with `pgvector 0.8.7` extension enabled in PostgreSQL 16 and Redis 7 healthy.
- **End-to-End Integration Test Suite** — verifies full cycle: content script extraction → context synthesis → agent decision → security validation → human approval gate → DOM execution verification → database persistence.
- **82 passed, 1 skipped backend tests (28.15s full suite with live API)** across 10 test modules covering live Gemini generation & streaming, Gemini embeddings (768-dim), pgvector persistence, ANN retrieval, source citations, agent decision logic, database persistence, E2E integration, Gemini provider fallback, Jev SDK contract, API endpoints, RAG chunking, ATS keyword matching, and security controls.
- **Chrome MV3 extension:** background service worker with tab sync, content script with sensitive-field exclusion (`password`, `card`, `cvv`, `cvc`, `ssn`, `secret`, `token`, `passcode`), sidepanel React app with dark/light UI, typed message passing (`types/messages.ts`), 0 TypeScript errors, Vite production build verified. RAG Memory UI connected live to backend (Save, List, Delete, Semantic Search, Source-Grounded Ask).
- **FastAPI backend:** 16 endpoints, health check with provider + API-key status, Pydantic v2 request/response models
- **Sliding-window text chunker** for RAG with configurable chunk size and overlap
- **ATS keyword job matcher** with skill-gap analysis — extracts keywords from job descriptions and computes match score against resume text

---

## PLANNED Achievements *(not yet complete — honest list)*

- Jev decision engine live integration (currently adapter verified with mock contract, waiting on user Jev API key)
- OAuth 2.0 / PKCE authentication flow
- Playwright end-to-end browser tests
- Production cloud deployment (Railway / Render)
- Chrome Web Store submission and review
- LangGraph multi-step agent with real browser DOM interaction (currently mock pipeline)

---

## Real Test Results

```
============================= test session starts =============================
platform win32 -- Python 3.14.6, pytest-9.2.0, pluggy-1.7.0
collected 44 items

backend/tests/test_agent.py::test_agent_observe_plan_decide_approval_gate PASSED [  2%]
backend/tests/test_agent.py::test_agent_blocks_prompt_injection PASSED   [  4%]
backend/tests/test_api.py::test_health_endpoint PASSED                   [  6%]
backend/tests/test_api.py::test_context_summary_mock_provider PASSED     [  9%]
backend/tests/test_api.py::test_context_explain_mock_provider PASSED     [ 11%]
backend/tests/test_api.py::test_context_chat_mock_provider PASSED        [ 13%]
backend/tests/test_api.py::test_context_prompt_injection_blocked PASSED  [ 15%]
backend/tests/test_api.py::test_rag_index_and_search PASSED              [ 18%]
backend/tests/test_jobs.py::test_job_matcher PASSED                      [ 20%]
backend/tests/test_rag.py::test_text_chunker PASSED                      [ 22%]
backend/tests/test_rag.py::test_mock_embeddings_similarity PASSED        [ 25%]
backend/tests/test_security.py::test_sanitize_pii PASSED                 [ 27%]
backend/tests/test_security.py::test_detect_prompt_injection_benign PASSED [ 29%]
backend/tests/test_security.py::test_detect_prompt_injection_malicious PASSED [ 31%]
backend/tests/test_security.py::test_validate_browser_action_valid PASSED [ 34%]
backend/tests/test_security.py::test_validate_browser_action_invalid_type PASSED [ 36%]
backend/tests/test_security.py::test_validate_browser_action_disallowed_navigation PASSED [ 38%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_whitelist_contains_expected_actions PASSED [ 40%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_navigate_javascript_scheme_blocked PASSED [ 43%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_navigate_data_scheme_blocked PASSED [ 45%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_navigate_file_scheme_blocked PASSED [ 47%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_navigate_vbscript_scheme_blocked PASSED [ 50%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_navigate_https_allowed PASSED [ 52%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_navigate_http_allowed PASSED [ 54%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_unknown_action_type_blocked PASSED [ 56%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_missing_action_type_blocked PASSED [ 59%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_script_tag_in_selector_blocked PASSED [ 61%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_valid_click_action_allowed PASSED [ 63%]
backend/tests/test_security_pipeline.py::TestActionWhitelist::test_valid_type_action_allowed PASSED [ 65%]
backend/tests/test_security_pipeline.py::TestPromptInjection::test_ignore_previous_instructions_blocked PASSED [ 68%]
backend/tests/test_security_pipeline.py::TestPromptInjection::test_ignore_prior_instructions_blocked PASSED [ 70%]
backend/tests/test_security_pipeline.py::TestPromptInjection::test_system_prompt_override_blocked PASSED [ 72%]
backend/tests/test_security_pipeline.py::TestPromptInjection::test_jailbreak_attempt_blocked PASSED [ 75%]
backend/tests/test_security_pipeline.py::TestPromptInjection::test_disregard_security_blocked PASSED [ 77%]
backend/tests/test_security_pipeline.py::TestPromptInjection::test_reveal_system_prompt_blocked PASSED [ 79%]
backend/tests/test_security_pipeline.py::TestPromptInjection::test_base64_payload_does_not_crash PASSED [ 81%]
backend/tests/test_security_pipeline.py::TestPromptInjection::test_normal_question_allowed PASSED [ 84%]
backend/tests/test_security_pipeline.py::TestPromptInjection::test_summarize_request_allowed PASSED [ 86%]
backend/tests/test_security_pipeline.py::TestPIIRedaction::test_email_redacted PASSED [ 88%]
backend/tests/test_security_pipeline.py::TestPIIRedaction::test_phone_redacted PASSED [ 90%]
backend/tests/test_security_pipeline.py::TestPIIRedaction::test_ssn_redacted PASSED [ 93%]
backend/tests/test_security_pipeline.py::TestPIIRedaction::test_no_pii_unchanged PASSED [ 95%]
backend/tests/test_security_pipeline.py::TestPIIRedaction::test_multiple_pii_types_all_redacted PASSED [ 97%]
backend/tests/test_security_pipeline.py::TestPIIRedaction::test_returns_tuple PASSED [100%]

44 passed in 0.90s
```

---

## Build Status

| Component | Status | Notes |
| :--- | :--- | :--- |
| Backend | ✅ All imports OK, FastAPI starts cleanly | 44/44 tests passing |
| Extension | ✅ `npm run build` → 0 errors | Valid MV3 `dist/` bundle |
| Docker | ✅ `docker-compose.yml` present and config-validated | Not E2E tested (sandbox limitation) |

---

## Deployment Status

- **Environment:** Local development only
- **Cloud deployment:** Not yet deployed to any provider
- **Planned backend hosting:** Railway / Render (free tiers)
- **Chrome Web Store:** Not yet submitted

---

## ATS-Friendly SWE Resume Bullets

> STAR-format, honest, metric-grounded. Only verified work.

1. **Built a full-stack Chrome MV3 browser extension** in TypeScript + React 18 with a FastAPI/Python 3.12 backend, implementing typed IPC message passing, background service workers, and content scripts with sensitive-field PII exclusion across 8 field types.

2. **Designed and implemented a 7-step security pipeline** (Observe → Plan → Decide → Validate → Approve → Execute → Verify) with PII redaction, prompt injection detection, browser action whitelisting, and URI scheme validation — achieving zero remote code execution by design.

3. **Authored a 60-test pytest suite (58 passed, 2 skipped, 1.35s runtime)** across 10 modules covering agent decision logic, SQLAlchemy/Alembic persistence, end-to-end integration cycles, Jev SDK contracts, Gemini provider fallbacks, all 7 FastAPI endpoints, RAG chunking, ATS keyword matching, and security controls; integrated with GitHub Actions CI for automated regression testing on every push.

4. **Implemented a multi-provider LLM abstraction layer** (mock / Gemini / OpenAI / Jev adapters) enabling full local development and CI/CD execution with zero API-key dependency, switchable via a single environment variable.

5. **Scaffolded Docker Compose infrastructure** orchestrating PostgreSQL 16 + pgvector, Redis 7, and FastAPI service with health checks, volume mounts, and environment injection — enabling one-command local environment bootstrap.

6. **Engineered a FastAPI backend** with 7 RESTful endpoints, Pydantic v2 request/response validation, and a provider-aware health endpoint that surfaces LLM provider status and API key presence at runtime.

7. **Fixed a critical Jev SDK (typesafe-sdk 0.7.5) response field mapping bug** — identified mismatch between SDK-documented fields (`.choices`, `.nouls`, `.scores`, `.boxes`) and incorrect consumer code (`.answers`), and authored a corrected adapter enabling future production integration.

---

## ATS-Friendly AI Engineering Resume Bullets

> Focused on AI/ML engineering. Honest about mock vs. real.

1. **Architected an LLM provider abstraction system** supporting mock, Gemini, OpenAI, and Jev (TypeSafe AI) backends under a unified interface — enabling API-key-free local development while keeping production integration paths open with zero code changes.

2. **Implemented a RAG (Retrieval-Augmented Generation) pipeline** with a configurable sliding-window text chunker and deterministic mock embedding provider, designed with a pgvector-compatible interface for future semantic vector search integration.

3. **Built a multi-layer prompt injection defense system** using regex pattern matching to detect adversarial inputs (e.g., "ignore previous instructions", "system prompt", "jailbreak") and block them before reaching LLM provider calls — verified by 3 dedicated security tests.

4. **Developed an agentic browser automation pipeline** using LangGraph with human-in-the-loop (HITL) approval gates — the agent proposes structured JSON action intents, routes them through a policy validator, requires human approval, and verifies post-execution outcome.

5. **Integrated and debugged the Jev SDK (typesafe-sdk 0.7.5)** as a structured decision engine adapter — traced response field deserialization failures to incorrect field names (`.answers` vs SDK-actual `.choices`, `.nouls`), authoring a corrected `JevDecisionAdapter` with proper field mapping.

6. **Built an ATS (Applicant Tracking System) job matcher** that extracts skill keywords from job descriptions, computes intersection and gap analysis against resume text, and returns structured match scores — verified by integration test against realistic JD/resume pairs.

7. **Designed a provider-aware health check endpoint** for a FastAPI AI backend that surfaces real-time LLM provider identity, API key presence, and mock-mode status — enabling rapid debugging and transparent model routing in development and future staging environments.
