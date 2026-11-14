# Nexus AI — Agentic Browser Copilot

[![Chrome Manifest V3](https://img.shields.io/badge/Chrome_Extension-Manifest_V3-4285F4?logo=google-chrome&logoColor=white)](https://developer.chrome.com/docs/extensions/mv3/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18.3+-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.7+-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16_+_pgvector-336791?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-3.4+-38B2AC?logo=tailwind-css&logoColor=white)](https://tailwindcss.com/)

Nexus AI is an enterprise-grade, permission-controlled **Agentic Browser Copilot** designed to bridge the gap between unstructured web browsing, intelligent synthesis, persistent research memory, and deterministic automation.

---

## The Core Engineering Principle

$$\mathbf{Observe} \longrightarrow \mathbf{Plan} \longrightarrow \mathbf{Decide} \longrightarrow \mathbf{Validate} \longrightarrow \mathbf{Approve} \longrightarrow \mathbf{Execute} \longrightarrow \mathbf{Verify}$$

Nexus AI enforces an uncompromising security boundary:
- **Zero Remote Code Execution (RCE):** The backend never transmits raw JavaScript strings or scripts to be evaluated via `eval()` or `chrome.tabs.executeScript`. Actions are transmitted as structured, typed JSON intents (`{"actionType": "CLICK", "targetNexusId": "nexus-el-42"}`).
- **Human-in-the-Loop (HITL) Gate:** Consequential actions (submitting forms, navigating away, destructive clicks) require explicit user approval via the Side Panel Approval Modal.
- **Untrusted Input Isolation:** Webpage DOM is treated as untrusted input. PII is scrubbed, and prompt injection attempts are detected and halted before reaching model backends.

---

## System Architecture

```mermaid
flowchart TB
    subgraph Browser ["Chrome Browser (Manifest V3)"]
        subgraph Webpage ["Target Webpage (Active Tab)"]
            DOM["DOM Tree & Accessibility Nodes"]
            CS["Nexus Content Script\n(Readability + Element Tagger + Action Dispatcher)"]
            DOM <--> CS
        end

        subgraph ExtensionCore ["Nexus Extension Runtime"]
            SW["Background Service Worker\n(Message Router + Tab Manager + MV3 Keep-Alive)"]
            SP["Side Panel UI (React + TS + Tailwind + Zustand)\n- Chat & Synthesis\n- Human Approval Gate\n- Execution Trace Inspector\n- Job & Tab Dashboards"]
            CS <-->|Chrome Runtime Port| SW
            SW <-->|Typed Message Bus| SP
        end
    end

    subgraph BackendGateway ["Nexus Backend (FastAPI)"]
        API["FastAPI Gateway & Security Layer\n- Prompt Injection Shield\n- PII Redactor"]
        
        subgraph Orchestration ["Agentic Orchestration"]
            LG["LangGraph StateGraph\n(Observe -> Plan -> Decide -> Validate -> Verify)"]
            APV["Action Policy Validator\n(Whitelist & Blast Radius Check)"]
            DE["Decision Engine Adapter\n(Jev / LangGraph LLM / Mock)"]
            LG --> APV
            LG --> DE
        end

        subgraph KnowledgeMemory ["RAG & Memory Engine"]
            RAG["RAG Pipeline\n(Chunking + Hybrid Search)"]
            EMB["Embeddings (Deterministic / Gemini)"]
            RAG --> EMB
        end

        subgraph JobEngine ["Job Copilot Service"]
            JP["JD Extractor & Matcher"]
            RP["ATS Keyword Scorer"]
        end
    end

    subgraph StorageInfra ["Infrastructure & Storage"]
        PG[("PostgreSQL 16 + pgvector\n(Traces, Embeddings, Sessions)")]
        RD[("Redis 7\n(State Caching, Rate Limiting, Task Locks)")]
    end

    SP <-->|REST API & SSE| API
    SW <-->|Background Sync| API
    API --> LG
    API --> RAG
    API --> JobEngine
    RAG --> PG
    LG --> RD
```

---

## Key Features

1. **Active Webpage Understanding:**
   - Real-time DOM context extraction with readability sanitization.
   - One-click page summaries, selected text explanations, and in-context Q&A.
2. **Autonomous Browser Automation:**
   - Interactive DOM indexing tagging actionable elements with unique `data-nexus-id` attributes.
   - Decision Engine supporting **TypeSafe AI Jev** (sub-500ms System One decisions), **LangGraph**, or deterministic offline mocks.
   - Visual highlighting of targets and native DOM event simulation (`MouseEvent`, `InputEvent`).
3. **Persistent RAG Knowledge Memory:**
   - Chunking with sliding-window overlap and metadata retention.
   - Vector indexing via PostgreSQL and `pgvector` for semantic document retrieval.
4. **Job Copilot & ATS Matcher:**
   - Instant extraction of technical requirements from job descriptions.
   - Automated skill gap analysis and ATS match percentage score against user resume.
   - Tailored resume bullet generation.
5. **Tab Productivity & Workspaces:**
   - Smart domain-based tab grouping using `chrome.tabGroups` API.
   - Real-time tab search, switching, and clutter elimination.

---

## Quickstart Guide

### 1. Load the Chrome Extension
1. Open Google Chrome and navigate to `chrome://extensions/`.
2. Enable **Developer mode** (toggle in the top-right corner).
3. Click **Load unpacked**.
4. Select the `extension/dist` directory from this repository:
   ```
   c:\Users\singh\Desktop\Nexus AI\extension\dist
   ```
5. Click the **Nexus AI** icon in your browser toolbar to open the Side Panel!

### 2. Run the FastAPI Backend
```bash
# Activate virtual environment
.venv\Scripts\activate   # Windows
# source .venv/bin/activate # macOS/Linux

# Run FastAPI server
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```
Interactive Swagger API documentation will be available at: [http://localhost:8000/docs](http://localhost:8000/docs).

### 3. Run with Docker Compose
```bash
docker compose up -d
```
Starts PostgreSQL 16 with `pgvector`, Redis 7, and the Nexus FastAPI backend container.

---

## Automated Testing

Run the comprehensive test suite verifying security guardrails, agent orchestration, RAG embeddings, and job matching:

```bash
# Run backend tests
.venv\Scripts\pytest -v backend/tests

# Build and verify extension
npm run build --prefix extension
```

---

## Technology Stack Justification

| Technology | Role | Justification |
| :--- | :--- | :--- |
| **Chrome Manifest V3** | Browser Architecture | Current Web Store standard; replaces background pages with event-driven service workers for reduced memory footprint. |
| **React 18 + Vite** | Extension Side Panel | Instant HMR development, sub-second production bundling, component modularity. |
| **Tailwind CSS + Zustand** | UI & State Management | Ultra-lightweight state store (~1KB) avoiding Redux boilerplate, dark/light theme switching. |
| **FastAPI** | Backend API Gateway | Asynchronous ASGI framework, automatic Pydantic validation, native OpenAPI docs. |
| **LangGraph / Jev** | Agent Decision Engine | Jev provides schema-constrained sub-500ms classifications; LangGraph provides cyclic state management. |
| **pgvector (Postgres 16)** | Knowledge Memory Store | Unified ACID relational and vector storage, eliminating separate vector database operational overhead. |
