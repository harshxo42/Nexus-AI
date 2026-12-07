---
title: Nexus AI - Privacy Policy
---

# Nexus AI — Privacy Policy

*Last updated: December 2026*

Nexus AI ("Nexus AI", "we", "our") is committed to protecting your privacy and ensuring you have complete transparency and control over your data. This Privacy Policy details our data practices for the **Nexus AI Chrome Extension** and **Nexus AI Backend Service**.

---

## 1. Guiding Privacy Principles

1. **Local-First & User-Scoped**: Your data (resumes, job applications, web research context) belongs to you. Application data is scoped to individual user accounts. Information necessary to provide requested features may be processed by hosting, authentication and AI service providers.
2. **Zero Unauthorized Actions (Human-in-the-Loop)**: Consequential browser actions (clicks, form submissions, navigation) require explicit human approval before execution. The extension never acts autonomously without your permission.
3. **Transparent Execution**: Every decision made by Nexus AI is logged in real-time execution step traces visible directly in your side panel.
4. **No Unsanctioned Data Selling or Telemetry**: We do not sell your personal data, track your browsing across the web, or embed third-party advertising trackers.

---

## 2. Information We Process

### A. Information Stored Locally in Your Browser
- **Extension Settings**: Theme preference, active tab ID, UI state stored via `chrome.storage.local`.
- **Session Tokens**: JWT access tokens and cryptographically hashed refresh tokens stored in memory and local secure storage.

### B. Information Processed by the Backend Service
- **User Profile**: Basic account details (name, email, profile picture) provided via OAuth 2.0 (Google or local identity provider).
- **Resumes & Application Data**: Resume documents uploaded by you for Job Copilot ATS scoring and keyword extraction. SSNs and 16-digit payment-card patterns are masked prior to storage, while contact details (name, email, phone) are preserved so you can generate tailored application materials. Text is parsed into vector embeddings stored in your private PostgreSQL pgvector database.
- **Webpage Context (Automatic vs. User-Triggered Behavior)**: The content script (`content.js`) loads at `document_idle` on `<all_urls>` to support page context inspection and user-approved actions. When the Nexus AI Side Panel is open, tab activation and page-load listeners automatically refresh the local Side Panel context summary (`GET_PAGE_CONTEXT`: title, URL, domain, headings, and visible text excerpt) on non-restricted tabs (explicitly excluding `chrome://`, `chrome-extension://`, `edge://`, `about:`, `accounts.google.com`, `.chromiumapp.org`, `/auth/callback`, and `/oauth2/`). **Transmission of webpage text, job descriptions, or RAG documents to the backend cloud API occurs only when you explicitly trigger an action** (such as Chat/Summarize, Save to Memory, Scan Active Tab, ATS Match, Material Generation, or Agent execution). Regex-based PII redaction (email, phone, SSN, card, API key patterns) runs before transmitting webpage text to external LLM providers.

---

## 3. How We Use Artificial Intelligence

- **Contextual Synthesis**: Synthesizes the contents of the current webpage or document to answer your questions.
- **Job Copilot**: Compares job postings with your uploaded resumes to compute ATS keyword match scores and draft tailored application materials.
- **Agent Orchestration**: Deconstructs high-level goals into planned browser actions, presenting them to you for review and approval.

AI processing is powered by **Google Gemini** or configured private local models. Nexus AI does not independently train foundation models on user documents. External AI provider processing and retention are subject to the applicable provider terms and configuration.

---

## 4. Permissions Used by the Chrome Extension

The extension requests the following permissions in `extension/public/manifest.json`:
- `sidePanel`: Displays the Nexus AI workspace interface adjacent to your browsing tabs.
- `activeTab`: Grants temporary access to the active tab when you invoke extension actions.
- `tabs`: Reads the URL and title of normal-window tabs to refresh the Side Panel context and support domain-based tab grouping.
- `storage`: Preserves your local preferences (`settings`, `workspaces`) and session state in `chrome.storage.local`.
- `scripting`: Injects content scripts into non-restricted active tabs when needed if not yet attached.
- `tabGroups`: Organizes related research tabs into Chrome tab groups upon user request.
- `identity`: Launches isolated OAuth 2.0 authentication popups (`chrome.identity.launchWebAuthFlow`) when signing in with Google.
- `<all_urls>` host permissions & content-script matching: Enables Nexus AI to function as a general-purpose browser copilot across arbitrary user-visited websites, ATS portals, and documentation pages. Restricted browser internal pages (`chrome://`, `edge://`, `about:`) and OAuth authentication URLs are excluded in the background router. All extension JavaScript and CSS are bundled locally (zero remote-hosted executable code).

---

## 5. Data Retention and Deletion

- You can delete any saved resume, job application, or memory document at any time directly through the Side Panel interface.
- Logging out invalidates your refresh tokens and terminates the active session.
- You can request complete database account deletion by contacting your administrator or invoking account deletion via the API.

---

## 6. Contact Us

If you have questions, feedback, or data privacy requests regarding Nexus AI, please contact the maintainers via the official repository issue tracker or your organization's Nexus AI administrator.
