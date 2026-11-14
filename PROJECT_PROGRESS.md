# Nexus AI — Project Progress & Engineering Log

## 1. Project Overview
- **Project Name:** Nexus AI — Agentic Browser Copilot
- **Architecture:** Chrome Extension (Manifest V3) + FastAPI + LangGraph + PostgreSQL/pgvector + Redis
- **Core Engineering Principle:** Observe → Plan → Decide → Validate → Approve → Execute → Verify

---

## 2. Milestone Status Board

| Phase | Milestone Name | Status | Completion % | Artifacts / Deliverables |
| :--- | :--- | :--- | :--- | :--- |
| **Phase A** | Extension Foundation (MV3, React, TS, IPC) | In Progress | 25% | Manifest V3, Side Panel, Background Worker, Content Script |
| **Phase B** | Contextual AI & Streaming Backend | Pending | 0% | FastAPI, SSE streaming, LLM providers (Gemini/Mock) |
| **Phase C** | Agentic Automation & Decision Engine | Pending | 0% | Element Tagger, Jev Adapter, LangGraph HITL approval |
| **Phase D** | RAG Knowledge Memory & pgvector | Pending | 0% | Chunking, Embeddings, PostgreSQL pgvector hybrid search |
| **Phase E** | Job Copilot (JD & Resume ATS Matcher) | Pending | 0% | Resume parser, JD extractor, ATS skill-gap matrix |
| **Phase F** | Tab Productivity & Session Workspaces | Pending | 0% | Tab grouping, Workspace save/restore |
| **Phase G** | Production, Eval Lab & Chrome Store | Pending | 0% | Docker, CI/CD, Replayable Eval Lab benchmarks |

---

## 3. Architectural Decisions Record (ADR)

### ADR-001: Chrome Manifest V3 Compliance & Service Worker Lifecycle
- **Decision:** All extension background logic resides in an event-driven Service Worker. Ephemeral state must be written to `chrome.storage.local` to prevent data loss upon worker suspension.
- **Rationale:** MV3 terminates idle service workers after ~30 seconds. In-memory variables are destroyed. Using `chrome.storage.local` with structured change listeners ensures seamless state resurrection.

### ADR-002: Strict Browser Action Isolation (No Remote Code Execution)
- **Decision:** The backend never sends raw JavaScript strings or scripts to be evaluated via `chrome.tabs.executeScript` or `eval()`.
- **Rationale:** Chrome Web Store policy strictly forbids remote code execution (RCE). Security-wise, untrusted backend outputs must never execute raw arbitrary code in the user's browser context. Instead, the backend sends structured JSON action intents (`{"type": "CLICK", "nexusId": "nexus-elem-42"}`), which are validated against a strict schema and executed exclusively by pre-compiled extension-side handlers.

### ADR-003: Jev Decision Engine & Fallback Strategy (Adapter Pattern)
- **Decision:** Isolate the decision engine behind an abstract protocol (`DecisionEngine`). Support three concrete implementations: `JevDecisionAdapter` (TypeSafe AI System One decision model), `LangGraphDecisionAdapter` (LLM-based structured tool calling), and `DeterministicMockDecisionAdapter` (offline testing).
- **Rationale:** Allows sub-second structured decisions via Jev when credentials exist, while keeping local development and CI/CD 100% functional and testable without external paid API keys.

---

## 4. Completed Work Log
- [x] Initialized project repository and workspace structure.
- [x] Verified developer environment: Node.js v24.17.0, npm 11.13.0, Python 3.14.6, Git 2.51.0, Docker 29.8.0.
- [x] Created Python virtual environment (`.venv`).
- [x] Conducted technical feasibility analysis of TypeSafe AI Jev SDK (`typesafe-sdk`).
- [x] Authored Master System Architecture & Security Blueprint artifact.
- [x] Established `PROJECT_PROGRESS.md` live tracking document.

---

## 5. Next Immediate Actions (Phase A Implementation)
1. Initialize Git repository with comprehensive `.gitignore`.
2. Scaffold `extension/` directory using Vite + React + TypeScript + Tailwind CSS.
3. Configure `manifest.json` for Chrome MV3 (Side Panel, Permissions: `activeTab`, `storage`, `scripting`, `tabs`, `tabGroups`).
4. Implement typed inter-process communication (IPC) schema (`types/messages.ts`).
5. Implement Background Service Worker with persistent connection handling.
6. Implement Content Script with safe reader-mode DOM text extraction.
7. Implement Side Panel UI with Dark/Light theme, live page status, and clean modular layout.
8. Build the extension with Vite and verify that `dist/` contains valid MV3 assets.
