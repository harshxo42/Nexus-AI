# Nexus AI — Privacy Policy

*Last updated: November 2026*

Nexus AI ("Nexus AI", "we", "our") is committed to protecting your privacy and ensuring you have complete transparency and control over your data. This Privacy Policy details our data practices for the **Nexus AI Chrome Extension** and **Nexus AI Backend Service**.

---

## 1. Guiding Privacy Principles

1. **Local-First & User-Scoped**: Your data (resumes, job applications, web research context) belongs to you. It is isolated per user account and never shared with third parties or aggregated across accounts.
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
- **Webpage Context**: Page titles, visible text, and interactive element metadata extracted exclusively when you interact with the Nexus AI side panel on an active tab. Regex-based PII redaction (email, phone, SSN, card, API key patterns) runs before transmitting webpage text to external LLM providers.

---

## 3. How We Use Artificial Intelligence

- **Contextual Synthesis**: Synthesizes the contents of the current webpage or document to answer your questions.
- **Job Copilot**: Compares job postings with your uploaded resumes to compute ATS keyword match scores and draft tailored application materials.
- **Agent Orchestration**: Deconstructs high-level goals into planned browser actions, presenting them to you for review and approval.

AI processing is powered by **Google Gemini** or configured private local models. We do not use your confidential documents or resumes to train foundation models.

---

## 4. Permissions Used by the Chrome Extension

The extension requests only the minimum permissions required for operation:
- `sidePanel`: Displays the Nexus AI workspace interface adjacent to your browsing tabs.
- `activeTab` & `tabs`: Reads the URL and title of the active tab to provide contextual research assistance.
- `storage`: Preserves your preferences and session tokens locally.
- `scripting`: Gathers DOM elements from the active tab for grounded reasoning and action execution.
- `tabGroups`: Organizes related research tabs upon user request.
- `identity`: Launches secure OAuth 2.0 authentication flows (`chrome.identity.launchWebAuthFlow`) when signing in with Google.

---

## 5. Data Retention and Deletion

- You can delete any saved resume, job application, or memory document at any time directly through the Side Panel interface.
- Logging out invalidates your refresh tokens and terminates the active session.
- You can request complete database account deletion by contacting your administrator or invoking account deletion via the API.

---

## 6. Contact Us

If you have questions, feedback, or data privacy requests regarding Nexus AI, please contact the maintainers via the official repository issue tracker or your organization's Nexus AI administrator.
