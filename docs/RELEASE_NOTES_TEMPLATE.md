# Nexus AI — Release Notes, Store Listing & Acceptance Checklist

---

## 1. GitHub Release Notes (`v0.1.0`)

### Highlights
- **Zero-Local-Dependency Production Extension:** Built with `VITE_BUILD_ENV=production` targeting the HTTPS US Render backend (`https://nexus-ai-backend-us.onrender.com`), with zero `localhost` references in production assets.
- **Unified `JobContext` & Hardened LinkedIn Extraction:** Dedicated `JobContext` single source of truth across Match & ATS, Grounded Material Generation, and Application Tracker; strips LinkedIn Apply/Save buttons, Premium promos, applicant counts, hiring insights, and follower counts; rejects UI controls/pills as job titles and surfaces header vs. description workplace conflicts.
- **Skill Normalization & Grounded Materials:** Canonicalizes AI/ML, GenAI, LLM, RAG, PostgreSQL/pgvector, LangChain/LangGraph, REST API, DSA, OOP, and CI/CD aliases without double-counting; supports alternative requirement groups (`OR`/`/`); enforces strictly grounded cover letters, recruiter outreach, hiring manager pitches, Q&A, and interview prep with zero fabricated uptime/SLA claims or invented signatures.
- **Security & Cost Controls:** Google OAuth 2.0 + rotating JWT refresh tokens, strict per-user database isolation, Redis/in-memory rate limiting across `/auth`, `/context`, `/jobs`, `/agent`, and `/rag`, and non-blocking opt-in `GEMINI_DIAGNOSTICS_ENABLED`.

### Asset Verification
- File: `nexus-ai-extension-v0.1.0.zip` (generated outside `extension/dist` with `manifest.json` at ZIP root)
- Size & SHA-256: Record actual output of `(Get-Item .\nexus-ai-extension-v0.1.0.zip).Length` and `Get-FileHash .\nexus-ai-extension-v0.1.0.zip -Algorithm SHA256` at release packaging time.

### Verification Scope (`v0.1.0` at commit `97d5490`)
- **Automated Regression (Mock Mode):** `288 passed, 4 skipped` (3 live Gemini tests + 1 live Jev integration test), `0 failed`, `17 warnings` under `NEXUS_ENV=testing`, `NEXUS_TESTING=1`, `AI_PROVIDER=mock`, `DECISION_ENGINE=mock`; GitHub Actions CI #17 passed; Gitleaks 40-commit scan passed (`0` leaks, exit code `0`).
- **Live Cloud-Only Verification (Local Docker Stopped):** Existing-profile Chat, RAG, Agent, Job Copilot, and Tab Management passed against `https://nexus-ai-backend-us.onrender.com` (Gemini AI + Gemini decision engine, PostgreSQL + Redis healthy); fresh Chrome profile installation and Google OAuth login passed (summarization, 2 RAG documents, 2 resume profiles, 1 tracked job). Live Gemini functionality was separately smoke-tested.
- **Dependency Security Risk Acceptance (`GHSA-238p-pmpm-9mq7`):** `npm audit` / `npm audit --omit=dev` report 4 low-severity findings for nested `katex@0.16.47` (resolved by `rehype-katex@7.0.1` and `remark-math@6.0.0` → `micromark-extension-math@3.1.0` via `^0.16.0`), while direct `katex@0.19.1` is patched. `MarkdownRenderer.tsx` uses default `rehypeKatex` (`trust` disabled), no `rehype-raw` or `dangerouslySetInnerHTML`, and strict `https?://` link filtering, with no identified prototype pollution vector (without claiming guaranteed non-exploitability). Remediation is deferred to a post-`v0.1.0` compatibility test cycle; offline sandbox audit could not query `registry.npmjs.org` live.
- **Known Limitations:** Live Jev integration remains unverified; fresh-profile installation was tested on the same computer (independent machine installation unverified); Chrome Web Store publication is pending; ATS alignment scores are internal heuristics (not official employer ATS scores); older saved resume cards may display legacy experience estimates; restricted Chrome internal pages cannot be automated; LinkedIn extraction depends on changing webpage structures; Render free-tier cold starts may cause delays; generated materials require user review.
- **License & Third-Party Notices:** MIT License (`LICENSE`) and `THIRD_PARTY_NOTICES.md` (both included at the root of the distributed extension ZIP).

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
