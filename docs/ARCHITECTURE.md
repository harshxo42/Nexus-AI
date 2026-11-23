# Nexus AI — Architecture

## Table of Contents
1. [System Overview](#system-overview)
2. [Component Diagram](#component-diagram)
3. [Chrome Extension Architecture](#chrome-extension-architecture)
4. [Backend Architecture](#backend-architecture)
5. [Authentication & Multi-User Isolation (Milestone 8)](#authentication--multi-user-isolation)
6. [Data Flows](#data-flows)
7. [Security Architecture](#security-architecture)
8. [Technology Choices](#technology-choices)
9. [Architectural Decision Records (ADRs)](#architectural-decision-records)

---

## Authentication & Multi-User Isolation

Nexus AI implements strict multi-user tenancy and zero-secret client authentication:
- **Client Protocol:** RFC 7636 OAuth 2.0 PKCE S256 using the browser Web Crypto API.
- **Token Security:** PyJWT access tokens (60 min) + rotating SHA-256 hashed refresh tokens (30 days). Replay attacks immediately revoke all user sessions.
- **Durable Checkpoints:** Checkpoints persisted to `SqliteSaver` / `PostgresSaver` keyed by `{user_id}:{session_id}` for backend crash and restart survival.
- **Tenant Isolation:** Foreign key user bindings on all knowledge and session tables preventing cross-user data exposure or action hijacking.

---

## System Overview

Nexus AI is a browser-native AI assistant built as a **Chrome Extension (Manifest V3)** paired with a **FastAPI backend**. The system provides:

| Capability | Description |
|---|---|
| **Contextual AI** | Summarise, explain, and chat about the current page |
| **Agentic Automation** | Plan and execute multi-step browser tasks with human approval |
| **RAG Memory** | Index browsed pages; answer questions from your personal knowledge base |
| **Job Copilot** | Analyse job postings; tailor resume bullets and cover-letter drafts |

**Core infrastructure stack:**

```
Chrome Extension (MV3)  ←─HTTP─→  FastAPI (Python 3.12)
                                       │
                              ┌────────┴────────┐
                        PostgreSQL 16         Redis
                        + pgvector            (cache / session)
```

---

## Component Diagram

```mermaid
flowchart TD
    subgraph Browser["Browser (Chrome)"]
        SW["Background Service Worker\n(TypeScript)"]
        CS["Content Script\n(TypeScript)"]
        SP["Side Panel\n(React + Zustand)"]
        CS -- "DOM snapshot / events" --> SW
        SP -- "typed messages" --> SW
        SW -- "typed messages" --> SP
        SW -- "executeScript / tabs API" --> CS
    end

    subgraph Backend["Backend (FastAPI)"]
        API["FastAPI Router Layer"]
        LG["LangGraph Orchestrator"]
        PROV["LLM Provider Abstraction\nmock | gemini | openai | jev"]
        SEC["Security Layer\nObserve→Plan→Decide\n→Validate→Approve\n→Execute→Verify"]
        RAG["RAG Pipeline\nChunker → Embeddings → pgvector"]
        API --> LG
        LG --> PROV
        LG --> SEC
        LG --> RAG
    end

    subgraph Storage["Storage"]
        PG["PostgreSQL 16\n+ pgvector"]
        RD["Redis\n(cache / sessions)"]
        RAG --> PG
        API --> RD
    end

    SW -- "HTTPS / localhost:8000" --> API
```

---

## Chrome Extension Architecture

### Manifest V3

The extension uses **Manifest V3** (MV3), the current and required standard for Chrome extensions published to the Web Store.

Key MV3 constraints and how Nexus AI addresses them:

| Constraint | Solution |
|---|---|
| Service worker (no persistent background page) | All ephemeral state lives in `chrome.storage.session`; durable state in `chrome.storage.local` |
| No remote code execution | All logic is bundled at build time (Vite + esbuild) |
| Declarative Net Request instead of webRequest blocking | Used only for observational purposes |

### Background Service Worker (`background/index.ts`)

- Acts as the **message broker** between the side panel, content scripts, and backend.
- Sends `fetch()` requests to the FastAPI backend on behalf of the UI.
- Manages per-tab agent state via `chrome.storage.session`.
- Wakes on `chrome.runtime.onMessage`, `chrome.tabs.onUpdated`, and `chrome.sidePanel.onShown`.

### Content Script (`content/index.ts`)

- Injected into every page matching `<all_urls>`.
- **Reads** the DOM: title, text content, meta tags, structured data.
- **Writes** only on explicit user-approved agent actions (click, type, scroll).
- Communicates exclusively with the background service worker via `chrome.runtime.sendMessage`.

### Side Panel (`sidepanel/`)

Built with **React 18 + TypeScript + Zustand**.

```
sidepanel/
├── App.tsx                  # Root; tab-based navigation
├── store/
│   └── nexusStore.ts        # Zustand global state
├── components/
│   ├── ChatPanel.tsx
│   ├── AgentPanel.tsx
│   ├── MemoryPanel.tsx
│   └── JobCopilotPanel.tsx
└── hooks/
    └── useMessage.ts        # Typed chrome.runtime.sendMessage wrapper
```

### Typed Message Passing

All cross-component messages use a **discriminated union** type:

```typescript
type NexusMessage =
  | { type: 'CONTEXT_SUMMARY'; payload: { html: string } }
  | { type: 'AGENT_STEP';      payload: AgentStepRequest }
  | { type: 'RAG_SEARCH';      payload: { query: string } }
  | { type: 'JOB_ANALYZE';     payload: { html: string } }
  // …
```

TypeScript exhaustiveness checks prevent unhandled message types.

---

## Backend Architecture

### FastAPI Application (`backend/`)

```
backend/
├── main.py                  # App factory, CORS, lifespan
├── api/
│   └── v1/
│       ├── context.py       # /context/* endpoints
│       ├── agent.py         # /agent/* endpoints
│       ├── rag.py           # /rag/* endpoints
│       ├── jobs.py          # /jobs/* endpoints
│       └── tabs.py          # /tabs/* endpoints
├── core/
│   ├── config.py            # Pydantic Settings (env vars)
│   ├── security.py          # Validation pipeline
│   └── providers.py         # LLM provider abstraction
├── services/
│   ├── langgraph_agent.py   # LangGraph orchestrator
│   ├── rag_service.py       # Chunker + embeddings + pgvector
│   └── job_service.py       # Job posting analysis
└── db/
    ├── session.py           # SQLAlchemy async engine
    └── models.py            # ORM models (documents, embeddings)
```

### LangGraph Orchestrator

The agent runs as a **LangGraph StateGraph**. Each node is a pure function that transforms the agent state:

```
START → observe → plan → decide → validate → approve → execute → verify → END
                              ↑__________________________________|
                              (loop until task complete or cancelled)
```

State is a typed `TypedDict`, making intermediate reasoning inspectable and serialisable.

### LLM Provider Abstraction

```python
class LLMProvider(Protocol):
    async def complete(self, messages: list[Message]) -> str: ...
    async def embed(self, text: str) -> list[float]: ...
```

Implementations: `MockProvider` · `GeminiProvider` · `OpenAIProvider` · `JevProvider`

The active provider is selected via the `LLM_PROVIDER` environment variable. Switching providers requires **no code changes**.

### RAG Pipeline

```
Raw Webpage Text (sanitized & PII-stripped)
      │
   Chunker          (Sliding-window: 500 characters, 50-character overlap)
      │
   Embeddings       (Google Gemini gemini-embedding-001: 768-dim Matryoshka output)
      │
   pgvector         (nexus_chunks.embedding_vec VECTOR(768) + HNSW cosine index ix_nexus_chunks_embedding_hnsw)
      │
   Top-K Retrieval  (Configurable: default k=4, similarity threshold >= 0.50 via <=> operator)
      │
   Source-Grounded  (Bounded context assembly with [Source X] identifiers, LLM answer synthesis,
   RAG Q&A          strict source citation, and untrusted-content injection shield)
```

### Security Layer

See [Security Architecture](#security-architecture) below and [`docs/SECURITY.md`](SECURITY.md).

---

## Data Flows

### 1. Contextual AI (Summarise / Explain / Chat)

```
User clicks "Summarise"
  → Side Panel sends CONTEXT_SUMMARY message
  → Service Worker reads DOM via Content Script
  → Service Worker POST /api/v1/context/summary { html, url }
  → FastAPI: strip PII → provider.complete(prompt) → return summary
  → Service Worker forwards response to Side Panel
  → Side Panel renders Markdown
```

### 2. Agentic Automation

```
User types task description → Side Panel sends AGENT_STEP
  → Service Worker POST /api/v1/agent/step { task, context, history }
  → FastAPI / LangGraph: observe → plan → decide → validate
  → Returns proposed action (e.g. CLICK #submit-btn)
  → Side Panel shows action preview — user approves / rejects
  → If approved: POST /api/v1/agent/verify → execute in content script
  → Loop until task complete
```

### 3. RAG Memory (Index, Search & Q&A)

```
Index:
  User clicks "Save Page" in RAG Memory Tab
  → Side Panel sends POST /api/v1/rag/index { title, url, domain, cleanedText }
  → FastAPI: sanitize → chunk (500/50) → gemini-embedding-001 (768-dim) → upsert into PostgreSQL pgvector
  → Returns { success: true, document_id, chunks_indexed, is_mock: false }

Search:
  User types search query → POST /api/v1/rag/search { query, limit: 4 }
  → FastAPI: embed query → cosine search pgvector (<=> operator, HNSW index) → filter by threshold
  → Returns ranked chunks with similarity scores, document titles, and source URLs

Source-Grounded Q&A:
  User asks question in "Ask RAG" tab → POST /api/v1/rag/ask { question, top_k: 4 }
  → FastAPI: prompt-injection shield check on question
  → pgvector retrieval: top-k relevant chunks
  → Context assembly: bounded sources labeled [Source 1], [Source 2], etc.
  → Gemini 3.5 Flash Lite synthesis: answers question strictly using sources; cites [Source X]; states if insufficient
  → Returns { answer, sources: [{ id, title, url, similarity }], is_mock: false }
```

### 4. Job Copilot

```
User opens job posting → Content Script extracts text
  → Service Worker POST /api/v1/jobs/analyze { html, resume? }
  → FastAPI: extract job requirements → score resume fit
  → Generate tailored bullets + cover-letter draft
  → Return structured JobAnalysis JSON
  → Side Panel renders results in Job Copilot tab
```

---

## Security Architecture

The agent follows a strict **7-step pipeline**. No browser action is taken without passing every gate:

```
Observe → Plan → Decide → Validate → Approve → Execute → Verify
```

| Step | Description |
|---|---|
| **Observe** | Capture DOM snapshot; redact PII before sending to LLM |
| **Plan** | LLM generates a natural-language plan (read-only) |
| **Decide** | LLM selects a single action from the whitelist |
| **Validate** | Rule-based checks: action in whitelist, URI scheme safe, no sensitive fields |
| **Approve** | Human-in-the-loop: user sees and confirms the proposed action |
| **Execute** | Content script performs the action |
| **Verify** | Backend confirms post-execution DOM state matches expectation |

For full details see [`docs/SECURITY.md`](SECURITY.md).

---

## Technology Choices

| Layer | Technology | Why |
|---|---|---|
| Extension manifest | MV3 | Required by Chrome Web Store; future-proof |
| Extension UI | React 18 + TypeScript | Component model fits panel UI; strong typing |
| State management | Zustand | Minimal boilerplate; works with MV3 service worker |
| Bundler | Vite + esbuild | Fast HMR in dev; produces small MV3-compatible bundles |
| Backend language | Python 3.12 | Best LLM/ML ecosystem; async support |
| Web framework | FastAPI | Auto-generated OpenAPI docs; Pydantic validation; async |
| Agent framework | LangGraph | Structured state machine; built-in observability |
| Database | PostgreSQL 16 + pgvector | Self-hosted; free; first-class vector search |
| Cache / sessions | Redis | Fast ephemeral storage; pub/sub for future streaming |
| Containerisation | Docker Compose | One-command local stack; parity with cloud deployments |

---

## Architectural Decision Records

### ADR-001: Manifest V3

**Status:** Accepted  
**Context:** Chrome is deprecating Manifest V2; all new Web Store submissions require MV3.  
**Decision:** Build the extension on MV3 from day one.  
**Consequences:** Service worker replaces persistent background page; state must be externalised to `chrome.storage`; no remote code evaluation allowed.

---

### ADR-002: Genuine LangGraph StateGraph Orchestration

**Status:** Accepted & Implemented (Milestone 7)  
**Context:** Early iterations implemented a custom Python state machine. Milestone 7 replaces this with genuine `langgraph 1.2.22` compilation.  
**Decision:** Compile a `langgraph.graph.StateGraph(AgentGraphState)` with explicit nodes (`observe`, `plan`, `decide`, `validate`, `approve`, `execute`), conditional edge routers, and `MemorySaver` checkpointing.  
**Rationale:** Explicit node graph provides clear execution boundaries, transparent trace visualization, durable state serialization, and safe human-in-the-loop interruption via `langgraph.types.interrupt` and resumption via `langgraph.types.Command(resume=...)`.  
**Consequences:** Genuine LangGraph dependency managed in `backend/requirements.txt`; zero custom state machine boilerplate; durable checkpoints inspectable via `/session/{id}/checkpoint`.

---

### ADR-003: LLM Provider Abstraction

**Status:** Accepted  
**Context:** Development requires frequent LLM calls; using real API keys during development is expensive and requires internet.  
**Decision:** Define a `LLMProvider` Protocol; implement `MockProvider` that returns deterministic responses.  
**Rationale:** Developers can run the full stack locally with no API keys. Switching to Gemini or OpenAI requires only an env-var change (`LLM_PROVIDER=gemini`).  
**Consequences:** Mock responses may diverge from real LLM behaviour; integration tests must run against a real provider.

---

### ADR-004: Synchronous Agent Pipeline (within service worker context)

**Status:** Accepted  
**Context:** MV3 service workers have a 5-minute inactivity timeout and cannot hold open long-lived event-loop tasks.  
**Decision:** Each agent step is a single HTTP request/response cycle. The service worker calls `POST /agent/step`, awaits the JSON response, and then goes idle.  
**Rationale:** Avoids event-loop conflicts and service-worker termination mid-task. Each step is independently resumable.  
**Consequences:** Latency per step is bounded by a single LLM call; no streaming within a step (streaming can be added at the HTTP layer later).

---

### ADR-005: pgvector over Pinecone

**Status:** Accepted  
**Context:** A managed vector database (Pinecone, Weaviate) would simplify ops but adds vendor lock-in and cost.  
**Decision:** Use `pgvector` extension on a self-hosted PostgreSQL 16 instance.  
**Rationale:** Zero added cost for a portfolio project; no vendor account required; SQL familiarity; Docker Compose makes local setup trivial; can migrate to managed Postgres (Supabase, Neon) with no code changes.  
**Consequences:** Requires managing Postgres in production; cosine-search performance at large scale requires HNSW indexing (already configured).

---

### ADR-006: Decision Engine Adapter Strategy & Dual-Mode Runtime

**Status:** Accepted & Implemented (Milestones 6, 7, and 10A)
**Context:** The agentic execution pipeline requires high-quality reasoning in live browser operation while maintaining 100% deterministic, zero-network-dependency CI and local pytest execution.
**Decision:**
1. Define `DecisionEngine` Protocol implemented by `GeminiDecisionAdapter` (`gemini-3.5-flash-lite`), `DeterministicMockDecisionAdapter`, and `JevDecisionAdapter`.
2. Implement environment-aware engine resolution: in normal application runtime (uvicorn/production), the orchestrator automatically binds to `GeminiDecisionAdapter` when `GEMINI_API_KEY` is configured; under `pytest` (`PYTEST_CURRENT_TEST`), it automatically selects `DeterministicMockDecisionAdapter`. When `DECISION_ENGINE=jev` and `TYPESAFE_API_KEY` is set, `JevDecisionAdapter` is selected.
3. Genuine LangGraph Compilation: The orchestrator binds to the compiled `StateGraph` backed by `MemorySaver`. When consequential actions trigger `interrupt()`, the graph pauses and checkpoints. Human approval resumes via `Command(resume=...)` without duplicate action dispatch.
4. **Jev SDK Verification (Milestone 10A):** `typesafe-sdk` v0.7.5 source-audited. `Content = str | Mapping[str, ContentValue | None] | Sequence[ContentValue | None] | Asset` — plain dict is valid. `SystemOneResponse` stores all answers in `answers: dict[str, Answer]`; `choices`, `nouls`, `scores`, `boxes` are `@cached_property` derived views. Existing `JevDecisionAdapter` correctly passes dict as `state` and reads `.choices`/`.nouls` correctly. Live test guarded by `@pytest.mark.skipif(not os.getenv("TYPESAFE_API_KEY"), ...)`.
**Consequences:** Clean separation of concerns, zero flaky test runs in CI, and 100% genuine LangGraph StateGraph execution in production. Jev integration is live-ready pending API key provisioning.
