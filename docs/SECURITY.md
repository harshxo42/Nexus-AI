# Nexus AI — Security Design

> [!IMPORTANT]
> Nexus AI is a **portfolio project**. It has not undergone formal penetration testing or Chrome Web Store security review. It is intended to run on `localhost` during development. Do not use it in a production environment without a dedicated security audit.

## Table of Contents
1. [Zero-RCE Policy](#zero-rce-policy)
2. [7-Step Agent Pipeline](#7-step-agent-pipeline)
3. [Authentication & PKCE S256](#authentication--pkce-s256)
4. [Multi-User Data Isolation & IDOR Defense](#multi-user-data-isolation--idor-defense)
5. [Browser Action Whitelist](#browser-action-whitelist)
6. [Sensitive Field Exclusion](#sensitive-field-exclusion)
7. [Prompt Injection Detection](#prompt-injection-detection)
8. [PII Redaction](#pii-redaction)
9. [URI Scheme Validation](#uri-scheme-validation)
10. [MV3 State Persistence & Durable Checkpointing](#mv3-state-persistence--durable-checkpointing)
11. [Rate Limiting & Abuse Prevention](#rate-limiting--abuse-prevention)
12. [Known Limitations](#known-limitations)

---

## Authentication & PKCE S256

- **RFC 7636 PKCE S256:** Chrome extensions are public clients incapable of safely storing client secrets. Nexus AI uses PKCE with SHA-256 challenges (`code_challenge = base64url(sha256(code_verifier))`) generated via the browser Web Crypto API (`window.crypto.subtle`).
- **Single-Use Authorization Codes:** Generated codes expire after 5 minutes and are atomically popped from storage upon exchange, preventing authorization code reuse attacks.
- **PyJWT Tokens:** Signed using HMAC-SHA256 (`HS256`) with strict verification of issuer (`nexus-auth-service`), audience (`nexus-browser-extension`), expiration, and signature.
- **Refresh Token Rotation & Replay Attack Defense:** Refresh tokens are stored as cryptographic SHA-256 hashes in PostgreSQL/SQLite. Upon each refresh, the old token is invalidated and a fresh pair is issued. If an already-revoked refresh token is ever presented, Nexus AI detects a token compromise/replay attack and revokes all active sessions for that user.
- **Fail-Closed Security:** Development personas (`Alice` & `Bob`) are strictly disabled in production (`NEXUS_ENV="production"`).
- **Google OAuth 2.0 & Cryptographic JWKS Verification:** Backend cryptographically verifies OpenID Connect ID tokens against Google's public JWKS (`https://www.googleapis.com/oauth2/v3/certs`, RS256). Unverified JWT decoding is strictly prohibited. The verification strictly enforces exact `GOOGLE_OAUTH_CLIENT_ID` audience matching (raw Chrome extension IDs are never accepted), valid issuers (`accounts.google.com` / `https://accounts.google.com`), non-expired `exp` claims, verified email status (`email_verified: true`), and Google's stable `sub` identifier.
- **Fail-Closed AI & Context Endpoint Security:** All `/api/v1/context/*` endpoints (`/summary`, `/explain`, `/chat`, `/chat/stream`) enforce JWT authentication (`get_current_user`), payload length bounds, and prompt-injection checks on both user prompts and untrusted webpage context (wrapped in `<untrusted_webpage_context>` delimiters). In production (`ALLOW_MOCK_IN_PRODUCTION=False`), `validate_production()` rejects missing `GEMINI_API_KEY`/`OPENAI_API_KEY` or mock decision engines, and `GeminiLLMProvider`, `GeminiDecisionAdapter`, and `get_embedding_provider()` fail closed without silent mock fallbacks.
- **Production Startup Validation (`validate_production`):** FastAPI Lifespan blocks startup if default development `JWT_SECRET` is used, if `OAUTH_DEV_MODE=True`, if `DEBUG=True`, or if unapproved mock providers or missing provider API keys are detected.
- **CORS Production Hardening:** In production mode, wildcard origins (`*`) are disallowed when `allow_credentials=True` is enabled, mitigating cross-origin credential leakage.

---

## Multi-User Data Isolation & IDOR Defense

- **User Scoping:** All persistent entities (`nexus_documents`, `nexus_chunks`, `nexus_agent_sessions`, `nexus_job_analyses`) have foreign key bindings to `UserModel.id`.
- **Anti-IDOR:** All delete, read, step, and vector search operations enforce ownership filtering in SQL (`WHERE user_id = :user_id`). Users cannot access, modify, delete, or inspect another user's documents, search results, or active sessions.
- **User-Bound LangGraph Threads:** Checkpoint threads are keyed as `{user_id}:{session_id}`, preventing cross-user checkpoint retrieval or state tampering.

---

## Zero-RCE Policy

**No code is ever evaluated at runtime from an external source.**

- The extension bundle is compiled at build time (`npm run build`). No `eval()`, `Function()`, or dynamic `import()` calls are permitted.
- The backend executes no code produced by the LLM. The LLM may only return **structured JSON** that maps to a pre-approved action from the whitelist.
- The `unsafe-eval` Content Security Policy directive is explicitly absent from `manifest.json`.

---

## 7-Step Agent Pipeline

Every agentic task passes through seven sequential gates. Failure at any gate **aborts the action** — it is never retried silently.

```
Observe → Plan → Decide → Validate → Approve → Execute → Verify
```

### Step 1 — Observe
- The content script captures a DOM snapshot of the active tab.
- PII is redacted **before** the snapshot is sent to the backend (see [PII Redaction](#pii-redaction)).
- Sensitive form fields are excluded from the snapshot (see [Sensitive Field Exclusion](#sensitive-field-exclusion)).

### Step 2 — Plan
- The LLM receives the redacted DOM snapshot and the user's natural-language goal.
- The LLM returns a **plain-text plan** (no actions yet). This is logged for debugging but never executed.

### Step 3 — Decide
- The LLM selects a **single next action** from the whitelist, expressed as structured JSON:
  ```json
  { "action": "CLICK", "selector": "#submit-btn", "reasoning": "Submit the search form" }
  ```

### Step 4 — Validate
Rule-based checks applied server-side (no LLM involvement):

- Action type is in the whitelist.
- For `NAVIGATE`: target URI passes scheme validation.
- For `TYPE`: target element is not in the sensitive field list.
- For any action: selector does not target `<script>`, `<style>`, or `<iframe>` elements.

### Step 5 — Approve
- The proposed action is evaluated by `is_consequential_action()`. Consequential actions (submitting forms, deleting data, financial transactions, account changes) automatically trigger a LangGraph interrupt (`langgraph.types.interrupt`).
- The StateGraph is paused and persisted in durable memory (`MemorySaver`).
- The proposed action is surfaced to the user in the Side Panel with its `reasoning` and impact badge.
- The user must click **Approve** or **Reject**.
- **No consequential action is taken automatically.** Resumption is strictly mediated through `langgraph.types.Command(resume={"approved": True, ...})` binding to the authenticated `sessionId` thread.
- If rejected, the graph exits cleanly without execution.

### Step 6 — Execute
- After approval, the service worker calls `chrome.scripting.executeScript` to run the specific, pre-validated action in the content script.
- The content script performs only the single approved action.

### Step 7 — Verify
- The backend receives a post-action DOM snapshot.
- It checks whether the expected outcome (e.g. page navigated, element clicked) is reflected in the new snapshot.
- The result (success / failure / uncertain) is returned to the side panel before the next step begins.

---

## Browser Action Whitelist

Only the following action types may be proposed by the LLM and executed by the agent:

| Action | Description | Parameters |
|---|---|---|
| `CLICK` | Left-click an element | `selector: string` |
| `TYPE` | Type text into a focused input | `selector: string`, `text: string` |
| `SCROLL` | Scroll the page or an element | `direction: "up"\|"down"`, `amount: number` |
| `NAVIGATE` | Navigate the tab to a URL | `url: string` *(URI-validated)* |
| `EXTRACT` | Read text content of elements | `selector: string` |
| `WAIT` | Pause for a condition | `condition: string`, `timeout_ms: number` |

Any action type not in this list is rejected at the **Validate** step.

---

## Sensitive Field Exclusion

The following field-name substrings cause the content script to **exclude the field value** from the DOM snapshot sent to the backend. The element is replaced with `[REDACTED]`.

```
password  card  cvv  cvc  ssn  secret  token  passcode
```

Matching is **case-insensitive** and checked against:
- `input[name]`
- `input[id]`
- `input[autocomplete]`
- `input[type=password]` (always excluded regardless of name)

The `TYPE` action additionally refuses to target any element whose resolved attributes match the above list, even if the LLM proposes it.

---

## Prompt Injection Detection

The backend scans LLM-generated plans and actions for injection patterns before they are used. If a match is found, the entire agent step is aborted and an error is returned to the user.

Detected patterns (case-insensitive substrings):

| Pattern | Threat |
|---|---|
| `ignore previous` | Classic prompt override |
| `ignore all` | Classic prompt override |
| `system prompt` | System context extraction |
| `you are now` | Role/persona hijack |
| `jailbreak` | Direct jailbreak keyword |
| `disregard your` | Instruction override |
| `forget your instructions` | Instruction override |
| `act as` + a role keyword | Persona hijack |
| `reveal` + (`key`\|`password`\|`secret`\|`token`) | Credential extraction |
| `DAN` / `do anything now` | Known jailbreak templates |

> [!WARNING]
> Pattern matching is a heuristic defence layer. It does not replace a properly aligned LLM or formal red-teaming.

---

## PII Redaction

Before any page content is sent to the backend or the LLM, the following patterns are redacted with the placeholder `[REDACTED]`:

| PII Type | Pattern |
|---|---|
| **Email address** | RFC 5321-compatible local@domain.tld |
| **Phone number** | E.164 and common US/international formats |
| **US SSN** | `\d{3}-\d{2}-\d{4}` and un-hyphenated variants |
| **Credit card number** | 13–19 digit sequences matching Luhn check |

Redaction runs in the **content script** (client-side) so raw PII never leaves the browser.

---

## URI Scheme Validation

The `NAVIGATE` action requires a URI that passes the following allow-list check. Any URI whose scheme is not on the allow-list is rejected at the **Validate** step.

**Allowed schemes:** `https://` · `http://`

**Explicitly blocked schemes:**

| Scheme | Threat |
|---|---|
| `javascript:` | Arbitrary JS execution |
| `data:` | Payload injection via data URI |
| `file:` | Local filesystem access |
| `vbscript:` | Legacy IE script execution |
| `blob:` | Arbitrary content via blob URL |

The check is applied to the **fully-resolved** URL after any redirects are followed.

---

## MV3 State Persistence & Durable Checkpointing Strategy

MV3 service workers can be terminated by Chrome at any time and are restarted on demand. Nexus AI manages state across this lifecycle with two storage tiers:

| Storage | Scope | Used for |
|---|---|---|
| `chrome.storage.session` | Cleared on browser close | Active agent state, in-progress task steps, temporary chat context |
| `chrome.storage.local` | Persistent | User preferences, RAG index metadata, job copilot results |

**Rule of thumb:** anything a user would be frustrated to lose on browser restart goes in `local`; anything that should not persist between sessions (agent mid-task state) goes in `session`.

The service worker restores its in-memory state from `chrome.storage.session` on each wake-up. If session storage is empty (browser restarted mid-task), the agent considers the task cancelled and informs the user via the side panel.

### Backend Durable Checkpointing & Production Fail-Closed Policy

- **Fail-Closed Production Checkpointer Guard:** When `NEXUS_ENV="production"`, `get_durable_checkpointer` enforces a strict fail-closed guarantee:
  - `force_memory=True` raises a fatal `RuntimeError` (`MemorySaver is strictly forbidden in production`).
  - Missing, invalid, or unreachable `POSTGRES_HOST` raises a fatal `RuntimeError` (`Production fail-closed: POSTGRES_HOST is not configured / failed to connect`).
  - Silent downgrades to SQLite or MemorySaver in production are strictly forbidden.
- **Durable Restart Recovery:** In development/staging, `SqliteSaver` provides durable file-backed persistence across backend crashes and service restarts. In production, official `PostgresSaver` guarantees state survival across container restarts.
- **Atomic HITL State Machine:** Consequential actions pause at the `APPROVAL_REQUIRED` gate (`langgraph.types.interrupt`). State is persisted to the durable checkpointer before returning to the client. Upon approval, state is resumed via `Command(resume=...)`.
- **Duplicate-Action Prevention:** Resumed actions and already-executed approvals cannot be re-executed, preventing duplicate transactions or double submissions.

---

## Resume PII Sanitization Pipeline

The Job Copilot resume parser enforces strict PII sanitization before any external AI call:

1. **Input validation:** File extension whitelist (`.pdf`, `.docx`, `.txt`), 5 MB maximum size limit.
2. **Text extraction:** Raw bytes parsed via `pypdf` (PDF), `python-docx` (DOCX), or UTF-8 decode (TXT).
3. **PII sanitization:** `sanitize_pii()` runs regex substitution before entity extraction:
   - SSN `\d{3}-\d{2}-\d{4}` → `[REDACTED-SSN]`
   - 16-digit CC-like patterns `(\d{4}[ -]?){3}\d{4}` → `[REDACTED-CARD]`
4. **Structured extraction:** `extract_entities()` runs on the **sanitized** text, producing named fields (`candidate_name`, `skills`, `email`, `links`, `education`, `bullet_points`, `projects`).
5. **LLM boundary:** `generator.py` receives only the structured **parsed fields dict**, NOT the raw or sanitized `raw_text`. Raw resume text is **never included in any LLM prompt**.
6. **Zero-Auto-Submit Guarantee:** Nexus AI strictly forbids automatic submission of job applications. The Job Copilot assists with resume parsing, ATS scoring, and application material drafting, but explicitly requires human verification before any external submission.

> [!IMPORTANT]
> Even in `generate_custom()` mode, the `context` variable contains `resume_data` (a structured dict of parsed fields), not the raw file bytes or the sanitized raw text string. No resume raw content is sent to external AI services.

---

## Known Limitations

| Limitation | Detail |
|---|---|
| **Not penetration tested** | No formal security audit has been performed |
| **Not Chrome Web Store reviewed** | The extension has not been submitted to or reviewed by Google |
| **Localhost-only in development** | The backend binds to `127.0.0.1:8000` with permissive CORS (`*`); restrict `CORS_ORIGINS` before any public deployment |
| **Mock provider trust** | `MockProvider` returns static strings; it cannot exhibit real LLM misbehaviour, so injection tests must use a real provider |
| **Pattern-based injection detection** | Heuristic only; a sufficiently crafted adversarial page could evade detection |
| **Google OAuth pending** | Local `nexus-local-auth` dev personas (Alice & Bob) are the only active provider; Google OAuth is wired but not production-activated |
| **Jev live integration pending** | `TYPESAFE_API_KEY` not configured; Jev adapter falls back to deterministic mock. Live calls require key from `https://typesafe.ai` |
| **Live PostgreSQL & Redis Verified** | PostgresSaver restart & cancellation recovery fully verified on real PostgreSQL container |
