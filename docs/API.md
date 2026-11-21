# Nexus AI — API Reference

> [!NOTE]
> When the backend is running, interactive documentation is available at:
> - **Swagger UI:** `http://localhost:8000/docs`
> - **ReDoc:** `http://localhost:8000/redoc`
>
> The OpenAPI spec can be downloaded from `http://localhost:8000/openapi.json`.

All endpoints are prefixed with `/api/v1/` except the health check. All request and response bodies are **JSON**. Protected endpoints require a Bearer token (`Authorization: Bearer <token>`). An isolated local test provider (`nexus-local-auth`) is enabled in development/test mode.

---

## Table of Contents
- [Health](#health)
- [Authentication & OAuth 2.0 PKCE](#authentication--oauth-20-pkce)
  - [GET /api/v1/auth/providers](#get-apiv1authproviders)
  - [POST /api/v1/auth/authorize](#post-apiv1authauthorize)
  - [POST /api/v1/auth/token](#post-apiv1authtoken)
  - [POST /api/v1/auth/refresh](#post-apiv1authrefresh)
  - [GET /api/v1/auth/me](#get-apiv1authme)
  - [POST /api/v1/auth/logout](#post-apiv1authlogout)
- [Context / AI](#context--ai)
  - [POST /api/v1/context/summary](#post-apiv1contextsummary)
  - [POST /api/v1/context/explain](#post-apiv1contextexplain)
  - [POST /api/v1/context/chat](#post-apiv1contextchat)
- [Agent](#agent)
  - [POST /api/v1/agent/session](#post-apiv1agentsession)
  - [POST /api/v1/agent/step](#post-apiv1agentstep)
  - [POST /api/v1/agent/verify](#post-apiv1agentverify)
  - [POST /api/v1/agent/approval](#post-apiv1agentapproval)
  - [POST /api/v1/agent/cancel](#post-apiv1agentcancel)
  - [GET /api/v1/agent/session/{session_id}](#get-apiv1agentsessionsession_id)
  - [GET /api/v1/agent/session/{session_id}/checkpoint](#get-apiv1agentsessionsession_idcheckpoint)
- [RAG Memory](#rag-memory)
  - [POST /api/v1/rag/index](#post-apiv1ragindex)
  - [POST /api/v1/rag/search](#post-apiv1ragsearch)
- [Jobs](#jobs)
  - [POST /api/v1/jobs/analyze](#post-apiv1jobsanalyze)
- [Tabs](#tabs)
  - [POST /api/v1/tabs/cluster](#post-apiv1tabscluster)

---

## Health

### GET /health

Simple liveness check. Returns `200 OK` when the backend is reachable.

**Request:** no body

**Response `200 OK`:**
```json
{
  "status": "ok",
  "version": "0.1.0",
  "provider": "mock"
}
```

| Field | Type | Description |
|---|---|---|
| `status` | string | Always `"ok"` |
| `version` | string | Backend version from `pyproject.toml` |
| `provider` | string | Active LLM provider (`mock`, `gemini`, `openai`, `jev`) |

---

## Context / AI

### POST /api/v1/context/summary

Summarise the content of a web page.

**Request body:**
```json
{
  "html": "<html>...</html>",
  "url": "https://example.com/article",
  "max_length": 300
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `html` | string | Yes | Raw HTML of the page |
| `url` | string | Yes | Canonical URL (used for attribution) |
| `max_length` | integer | No | Target summary length in words (default: 200) |

**Response `200 OK`:**
```json
{
  "summary": "This article discusses...",
  "word_count": 187,
  "url": "https://example.com/article"
}
```

> [!NOTE]
> **Mock behaviour:** Returns a static lorem-ipsum summary with `word_count: 42`. The `url` is echoed back unchanged.

---

### POST /api/v1/context/explain

Explain a selected passage or technical term in plain English.

**Request body:**
```json
{
  "text": "The mitochondria is the powerhouse of the cell.",
  "context_html": "<html>...</html>",
  "reading_level": "high-school"
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `text` | string | Yes | The selected text to explain |
| `context_html` | string | No | Surrounding page HTML for additional context |
| `reading_level` | string | No | Target audience: `"child"`, `"high-school"`, `"expert"` (default: `"high-school"`) |

**Response `200 OK`:**
```json
{
  "explanation": "In simple terms...",
  "related_terms": ["mitochondria", "ATP", "cellular respiration"]
}
```

> [!NOTE]
> **Mock behaviour:** Returns a fixed explanation string and an empty `related_terms` list.

---

### POST /api/v1/context/chat

Multi-turn conversational Q&A grounded in the current page.

**Request body:**
```json
{
  "message": "What does the author conclude?",
  "html": "<html>...</html>",
  "url": "https://example.com/article",
  "history": [
    { "role": "user", "content": "Who wrote this?" },
    { "role": "assistant", "content": "The article was written by Jane Doe." }
  ]
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `message` | string | Yes | The user's new message |
| `html` | string | Yes | Current page HTML |
| `url` | string | Yes | Canonical URL |
| `history` | array | No | Prior conversation turns (max 20) |

**Response `200 OK`:**
```json
{
  "reply": "The author concludes that...",
  "citations": ["paragraph 4", "paragraph 7"]
}
```

> [!NOTE]
> **Mock behaviour:** Returns a fixed reply string and an empty `citations` list.

---

## Agent

### POST /api/v1/agent/session

Initializes a new stateful browser agent session.

**Request body:**
```json
{
  "goal": "Search for noise cancelling headphones and add to cart",
  "url": "https://store.example.com",
  "title": "Example Store"
}
```

**Response `200 OK`:**
```json
{
  "sessionId": "sess-a1b2c3d4e5f6",
  "goal": "Search for noise cancelling headphones and add to cart",
  "url": "https://store.example.com",
  "title": "Example Store",
  "status": "INITIALIZED",
  "createdAt": 1700000000.0
}
```

---

### POST /api/v1/agent/step

Executes one cycle of the Observe → Plan → Decide → Validate → Approve lifecycle.

**Request body:**
```json
{
  "sessionId": "sess-a1b2c3d4e5f6",
  "goal": "Search for headphones",
  "url": "https://store.example.com",
  "title": "Example Store",
  "cleanedText": "Search our catalog...",
  "elements": [
    {
      "nexusId": "nexus-el-0",
      "tagName": "input",
      "selector": "#search-bar",
      "type": "text",
      "isInteractive": true,
      "isVisible": true,
      "isDisabled": false,
      "accessibleName": "Search products"
    }
  ]
}
```

**Response `200 OK` (when approval required for consequential action):**
```json
{
  "success": true,
  "status": "APPROVAL_REQUIRED",
  "sessionId": "sess-a1b2c3d4e5f6",
  "action": {
    "actionId": "gemini-act-1700000001",
    "actionType": "CLICK",
    "targetNexusId": "nexus-el-2",
    "targetSelector": "#submit-order",
    "reasoning": "Submit order transaction",
    "requiresApproval": true,
    "confidenceScore": 0.94,
    "impactLevel": "high"
  },
  "trace": [ ... ]
}
```

**Response `200 OK` (when low-impact action is auto-authorized):**
```json
{
  "success": true,
  "status": "DISPATCH_AUTHORIZED",
  "sessionId": "sess-a1b2c3d4e5f6",
  "action": {
    "actionId": "gemini-act-1700000002",
    "actionType": "TYPE",
    "targetNexusId": "nexus-el-0",
    "targetSelector": "#search-bar",
    "inputValue": "Headphones",
    "reasoning": "Input query into search bar",
    "requiresApproval": false,
    "confidenceScore": 0.98,
    "impactLevel": "low"
  },
  "trace": [ ... ]
}
```

---

### POST /api/v1/agent/approval

Records user explicit approval or rejection for a gated action.

**Request body:**
```json
{
  "sessionId": "sess-a1b2c3d4e5f6",
  "actionId": "gemini-act-1700000001",
  "approved": true
}
```

**Response `200 OK`:**
```json
{
  "sessionId": "sess-a1b2c3d4e5f6",
  "actionId": "gemini-act-1700000001",
  "approved": true,
  "status": "APPROVED"
}
```

---

### POST /api/v1/agent/verify

Evaluates post-action browser state and updates session trace.

**Request body:**
```json
{
  "sessionId": "sess-a1b2c3d4e5f6",
  "actionId": "gemini-act-1700000001",
  "actionType": "CLICK",
  "success": true,
  "executionTimeMs": 45,
  "domChanged": true,
  "verifiedStateChange": "DOM_MUTATED"
}
```

**Response `200 OK`:**
```json
{
  "status": "VERIFIED",
  "actionId": "gemini-act-1700000001",
  "actionType": "CLICK",
  "success": true,
  "postActionState": "DOM_MUTATED",
  "verified": true
}
```

---

### POST /api/v1/agent/cancel

Safely terminates an active agent session and halts subsequent steps.

**Request body:**
```json
{
  "sessionId": "sess-a1b2c3d4e5f6"
}
```

**Response `200 OK`:**
```json
{
  "sessionId": "sess-a1b2c3d4e5f6",
  "success": true,
  "status": "CANCELLED"
}
```

---

### GET /api/v1/agent/session/{session_id}

Retrieves full status and step history of a specific agent session.

**Response `200 OK`:**
```json
{
  "sessionId": "sess-a1b2c3d4e5f6",
  "goal": "Search for noise cancelling headphones",
  "url": "https://store.example.com",
  "title": "Example Store",
  "status": "RUNNING",
  "currentStep": 3,
  "stepHistory": [ ... ]
}
```

---

### GET /api/v1/agent/session/{session_id}/checkpoint

Retrieves the durable LangGraph checkpoint state snapshot for a given agent session thread. Returns raw state values, pending execution tasks, and the next node to execute.

**Response `200 OK`:**
```json
{
  "values": {
    "sessionId": "sess-a1b2c3d4e5f6",
    "goal": "Submit order transaction",
    "status": "APPROVAL_REQUIRED",
    "isApproved": false,
    "currentStep": 2,
    "trace": [ ... ]
  },
  "next": ["approve"],
  "tasks": 1
}
```

---

## RAG Memory

### POST /api/v1/rag/index

Sanitizes, chunks, embeds (768-dim), and stores a web page in PostgreSQL with pgvector. Features automatic URL deduplication.

**Request body:**
```json
{
  "title": "Quantum Computing Architecture",
  "url": "https://example.com/quantum",
  "domain": "example.com",
  "cleanedText": "Quantum computers use qubits to perform computations exponentially faster...",
  "chunk_size": 400,
  "chunk_overlap": 50
}
```

**Response `200 OK`:**
```json
{
  "success": true,
  "document_id": 1,
  "title": "Quantum Computing Architecture",
  "url": "https://example.com/quantum",
  "chunks_indexed": 3,
  "embedding_provider": "gemini",
  "model": "gemini-embedding-001",
  "is_mock": false,
  "notice": null
}
```

---

### GET /api/v1/rag/documents

List all saved knowledge documents in memory with their chunk counts.

**Query Parameters:**
- `limit` (int, default: 50)

**Response `200 OK`:**
```json
{
  "documents": [
    {
      "id": 1,
      "title": "Quantum Computing Architecture",
      "url": "https://example.com/quantum",
      "domain": "example.com",
      "created_at": "2026-11-19T00:45:00Z",
      "chunks_count": 3
    }
  ],
  "count": 1
}
```

---

### DELETE /api/v1/rag/documents/{document_id}

Delete a saved document and all of its associated vector chunks from PostgreSQL memory.

**Response `200 OK`:**
```json
{
  "success": true,
  "document_id": 1,
  "message": "Document deleted successfully."
}
```

---

### POST /api/v1/rag/search

Semantic vector search across indexed chunks using PostgreSQL pgvector cosine distance index (`<=>`).

**Request body:**
```json
{
  "query": "quantum speedup shor algorithm",
  "limit": 5,
  "min_similarity": 0.40
}
```

**Response `200 OK`:**
```json
{
  "query": "quantum speedup shor algorithm",
  "results": [
    {
      "chunk_id": 1,
      "document_id": 1,
      "title": "Quantum Computing Architecture",
      "url": "https://example.com/quantum",
      "domain": "example.com",
      "content": "Shor algorithm provides exponential speedup over classical general number field sieve...",
      "similarity": 0.7868,
      "metadata": {"title": "Quantum Computing Architecture"}
    }
  ],
  "count": 1,
  "embedding_provider": "gemini",
  "model": "gemini-embedding-001",
  "is_mock": false,
  "notice": null
}
```

---

### POST /api/v1/rag/ask

Source-grounded question answering over saved knowledge memory. Retrieves relevant chunks, injects them into a bounded prompt context with source attribution, and generates an answer with `[Source 1]` citations.

**Request body:**
```json
{
  "question": "What is the time complexity of Shor's algorithm?",
  "top_k": 4,
  "min_similarity": 0.35
}
```

**Response `200 OK`:**
```json
{
  "question": "What is the time complexity of Shor's algorithm?",
  "answer": "Based on the provided sources, the Shor algorithm was invented by Peter Shor in 1994, and its polynomial time complexity is O((log N)^3) [Source 1].",
  "sources": [
    {
      "source_index": 1,
      "chunk_id": 1,
      "document_id": 1,
      "title": "Quantum Computing Architecture",
      "url": "https://example.com/quantum",
      "domain": "example.com",
      "similarity": 0.7868,
      "snippet": "Shor algorithm is a quantum computer algorithm for finding prime factors of an integer in polynomial time O((log N)^3)..."
    }
  ],
  "chunks_used": 1,
  "provider": "gemini/gemini-3.5-flash-lite",
  "is_mock": false,
  "sufficient_evidence": true,
  "notice": null
}
```

**Request body:**
```json
{
  "query": "What did the author say about climate change?",
  "k": 5,
  "tags": ["research"],
  "threshold": 0.75
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `query` | string | Yes | Natural-language search query |
| `k` | integer | No | Number of chunks to retrieve (default: 5, max: 20) |
| `tags` | array of strings | No | Filter to documents with these tags |
| `threshold` | float | No | Minimum cosine similarity score (default: 0.75) |

**Response `200 OK`:**
```json
{
  "answer": "The author argued that...",
  "sources": [
    {
      "url": "https://example.com/article",
      "title": "My Article",
      "excerpt": "...climate change represents...",
      "score": 0.91
    }
  ]
}
```

> [!NOTE]
> **Mock behaviour:** Returns a fixed answer string and a single mock source with `score: 1.0`.

---

## Jobs

### POST /api/v1/jobs/analyze

Analyse a job posting and optionally score/tailor a resume against it.

**Request body:**
```json
{
  "html": "<html>...</html>",
  "url": "https://jobs.example.com/software-engineer",
  "resume_text": "Jane Doe\nSoftware Engineer\n5 years experience..."
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `html` | string | Yes | HTML of the job posting page |
| `url` | string | Yes | URL of the job posting |
| `resume_text` | string | No | Plain-text resume content for fit scoring |

**Response `200 OK`:**
```json
{
  "job_title": "Software Engineer",
  "company": "Acme Corp",
  "requirements": ["Python", "FastAPI", "PostgreSQL"],
  "nice_to_haves": ["Kubernetes", "Rust"],
  "fit_score": 0.78,
  "tailored_bullets": [
    "Built FastAPI microservices handling 10k RPS",
    "Optimised PostgreSQL queries reducing p99 latency by 40%"
  ],
  "cover_letter_draft": "Dear Hiring Manager,\n\nI am excited to apply..."
}
```

| Field | Type | Description |
|---|---|---|
| `job_title` | string | Extracted job title |
| `company` | string | Extracted company name |
| `requirements` | array | Must-have skills extracted from posting |
| `nice_to_haves` | array | Optional skills extracted from posting |
| `fit_score` | float | Resume-to-job fit score 0.0–1.0 (omitted if no resume provided) |
| `tailored_bullets` | array | Resume bullet points tailored to the job (omitted if no resume) |
| `cover_letter_draft` | string | Draft cover letter (omitted if no resume) |

> [!NOTE]
> **Mock behaviour:** Returns static extracted fields and a fixed `fit_score: 0.80` with two placeholder bullets.

---

## Tabs

### POST /api/v1/tabs/cluster

Group a set of open browser tabs into semantic clusters by topic.

**Request body:**
```json
{
  "tabs": [
    { "id": 1, "url": "https://docs.python.org", "title": "Python Docs", "excerpt": "..." },
    { "id": 2, "url": "https://fastapi.tiangolo.com", "title": "FastAPI", "excerpt": "..." },
    { "id": 3, "url": "https://news.ycombinator.com", "title": "Hacker News", "excerpt": "..." }
  ]
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `tabs` | array | Yes | List of tab descriptors |
| `tabs[].id` | integer | Yes | Chrome tab ID |
| `tabs[].url` | string | Yes | Tab URL |
| `tabs[].title` | string | Yes | Tab title |
| `tabs[].excerpt` | string | No | Short text excerpt from the page |

**Response `200 OK`:**
```json
{
  "clusters": [
    {
      "label": "Python / Backend Development",
      "tab_ids": [1, 2]
    },
    {
      "label": "Tech News",
      "tab_ids": [3]
    }
  ]
}
```

> [!NOTE]
> **Mock behaviour:** Returns all tabs in a single cluster labelled `"General"`.
