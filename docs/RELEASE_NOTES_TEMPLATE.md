# Nexus AI — Release Notes, Store Listing & Acceptance Checklist

---

## 1. GitHub Release Notes Draft (`v0.1.0-rc1`)

### Highlights
- **Zero-Local-Dependency Production Extension:** Built with `VITE_BUILD_ENV=production` targeting the HTTPS Render backend (`https://nexus-ai-backend-aaja.onrender.com`), with zero `localhost` references in production assets.
- **Unified `JobContext` & Hardened LinkedIn Extraction:** Dedicated `JobContext` single source of truth across Match & ATS, Grounded Material Generation, and Application Tracker; strips LinkedIn Apply/Save buttons, Premium promos, applicant counts, hiring insights, and follower counts.
- **Skill Normalization & Grounded Materials:** Canonicalizes AI/ML, GenAI, LLM, RAG, PostgreSQL/pgvector, LangChain/LangGraph, REST API, and CI/CD aliases without double-counting; enforces strictly grounded cover letters, recruiter outreach, hiring manager pitches, Q&A, and interview prep with zero fabricated uptime/SLA claims.
- **Security & Cost Controls:** PKCE S256 OAuth 2.0 + rotating JWT refresh tokens, strict per-user database isolation, Redis/in-memory rate limiting across `/auth`, `/context`, `/jobs`, `/agent`, and `/rag`, and non-blocking opt-in `GEMINI_DIAGNOSTICS_ENABLED`.

### Asset Verification
- File: `nexus-ai-extension.zip` (`1,169,241` bytes)
- SHA-256: `D42989F2F26654EC87195CBC9BAB58521EBC4C34D896A1AA09F5D15FA6F03AD6`

### Verification Scope (`v0.1.0-rc1`)
- **Locally Verified (Python 3.14.6):** 246 passed, 1 skipped (live Jev `TYPESAFE_API_KEY`), 0 failed; real Gemini generation/SSE streaming/embedding tests passed locally; 7/7 live PostgreSQL migration & `PostgresSaver` restart tests passed; 9/9 isolated Docker smoke-test stages passed (offline mock AI mode).
- **Pending Live Cloud / External Verification:** Live Render Gemini synthesis/streaming, live Jev integration, separate authenticated agent API E2E, independent machine unpacked install + Google OAuth, and Chrome Web Store publication.

---

## 2. Chrome Web Store Listing Draft

- **Title:** Nexus AI — Verifiable Agentic Browser Copilot
- **Summary (≤132 chars):** AI browser copilot with grounded job matching, RAG memory with citations, and approval-gated LangGraph page automation.
- **Category:** Productivity
- **Privacy Policy:** Included in `docs/PRIVACY_POLICY.md` (auth/sensitive pages excluded from extraction; no data sold; user-scoped deletion for resumes and RAG documents).
- **Permissions Justification:**
  - `sidePanel`: Renders the Nexus AI copilot UI alongside active tabs.
  - `activeTab` / `tabs`: Reads user-requested webpage context and manages domain tab grouping.
  - `scripting`: Injects content extraction/verification only on active non-restricted pages.
  - `storage`: Stores theme, UI preferences, and session tokens locally.
  - `tabGroups`: Groups open browser tabs by domain on user request.
  - `identity`: Supports Chrome `chrome.identity.launchWebAuthFlow` for Google OAuth 2.0 + PKCE.

---

## 3. Recruiter Demonstration Script (5 Minutes)

1. **Contextual Chat & Markdown/LaTeX/Code Copy:** Open any technical article or LeetCode problem -> open Nexus AI Side Panel -> click **Summarize** or ask a contextual question -> demonstrate formatted Markdown, KaTeX math, and one-click code block copy.
2. **Job Copilot & ATS Match:** Open a LinkedIn job posting (`/jobs/view/...`) -> switch to **Jobs** -> click **Scan Active Tab** -> show clean extracted title/company/location/workplace type -> select uploaded resume (or Auto-Rank All) -> run **ATS Match** -> inspect 5-component score breakdown and missing skills.
3. **Grounded Materials & Application Tracker:** Switch to **Materials** -> verify the active `JobContext` badge -> generate a strictly grounded Cover Letter -> save the job to **Tracker** (deduplicated by canonical URL).
4. **RAG Knowledge Memory:** Switch to **Memory** -> index the active page -> query it -> show source citations and insufficient-evidence refusal for unrelated queries.
5. **Approval-Gated Agent:** Switch to **Agent** -> enter a goal -> show the **Observe → Plan → Decide → Validate → Approve → Execute → Verify** trace and mandatory human approval gate before any consequential browser action.

---

## 4. Manual Acceptance Testing Checklist

- [ ] Load `extension/dist/` via `chrome://extensions/` on a fresh Chrome profile (no local backend/Docker/Python running).
- [ ] Confirm Side Panel opens and `/health` reports backend online (allow 20–45s on Render free-tier cold start).
- [ ] Authenticate via Google OAuth 2.0 + PKCE (and verify logout revokes session cleanly).
- [ ] Upload PDF/DOCX/TXT resume (< 5 MB), run ATS Match on a LinkedIn job, and verify `company` & `role` are accurate across Match, Materials, and Tracker.
- [ ] Generate Cover Letter / Recruiter Email and confirm zero `"Target Company"`, `[Company]`, or fabricated uptime/SLA metrics appear.
- [ ] Save application to Tracker twice and verify no duplicate entry is created for the same URL.
- [ ] Index a page in RAG Memory, query matching topic (citations shown) and unrelated topic (safe refusal), then delete the document.
- [ ] Run Agent task and confirm human approval prompt blocks execution until explicitly approved.
