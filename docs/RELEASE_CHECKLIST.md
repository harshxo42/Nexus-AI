# Nexus AI — Chrome Web Store Release Checklist

Follow this checklist prior to packaging and submitting Nexus AI to the Chrome Web Store.

---

## 1. Security & Code Quality Audit

- [x] **Manifest V3 Compliance**: Verified service worker (`background.js`), side panel (`side_panel`), and declarative content scripts.
- [x] **Permission Minimization**: Permissions declared in `manifest.json` (`sidePanel`, `activeTab`, `storage`, `tabs`, `scripting`, `tabGroups`, `identity`) and `<all_urls>` host permissions are documented and justified in `docs/PRIVACY_POLICY.md`.
- [x] **Zero Hardcoded Secrets**: Extension contains zero API keys, database credentials, or signing secrets.
- [x] **Secure Communication**: All API communication routed via `import.meta.env.VITE_API_URL` with HTTPS in production.
- [x] **Strict Content Security Policy**: Zero inline `eval()`, zero remote script execution, zero script injection vulnerabilities.
- [x] **Human-in-the-Loop Approval Gate**: All consequential actions prompt user confirmation before execution.

---

## 2. Build & Packaging Instructions

1. Ensure the latest dependencies are installed:
   ```bash
   cd extension
   npm install
   ```

2. Run TypeScript typecheck:
   ```bash
   npx tsc --noEmit
   ```
   *Expected: Zero errors.*

3. Build and package the extension for release with the verified US production backend URL (outputting the ZIP **outside** `extension/dist` so the archive is not nested inside `dist/`):
   ```powershell
   cd extension
   $env:VITE_BUILD_ENV = "production"
   $env:VITE_API_URL = "https://nexus-ai-backend-us.onrender.com"
   npm run build:prod
   Copy-Item ..\LICENSE dist\LICENSE -Force
   Copy-Item ..\THIRD_PARTY_NOTICES.md dist\THIRD_PARTY_NOTICES.md -Force
   Compress-Archive -Path dist\* -DestinationPath ..\nexus-ai-extension-v0.1.0.zip -Force
   Get-FileHash ..\nexus-ai-extension-v0.1.0.zip -Algorithm SHA256
   ```
   *Verify production URL in bundle:*
   ```powershell
   Select-String -Path dist\assets\config-*.js -Pattern "nexus-ai-backend-us\.onrender\.com"
   ```
   *Artifact generated:* `nexus-ai-extension-v0.1.0.zip` (at repo root, outside `extension/dist`).

4. Verify ZIP contents:
   - `manifest.json` (at root of zip)
   - `LICENSE` (MIT License at root of zip)
   - `THIRD_PARTY_NOTICES.md` (third-party notices and license texts at root of zip)
   - `index.html`
   - `background.js`
   - `content.js`
   - `assets/` (styles and bundled scripts)
   - `icons/` (16x16, 48x48, 128x128 icons)

---

## 3. Chrome Web Store Developer Dashboard Submission

1. Log into the [Chrome Web Store Developer Dashboard](https://chrome.google.com/webstore/devconsole).
2. Click **New Item** and upload `extension/dist/nexus-ai-extension.zip`.
3. Fill in store listing details:
   - **Name**: `Nexus AI — Agentic Browser Copilot`
   - **Summary**: `Permission-controlled browser agent with persistent research memory, contextual intelligence, and transparent execution traces.`
   - **Description**: Provide key features (Job Copilot ATS scoring, Contextual Synthesis, Tab Organization, Multi-User Isolated Memory).
   - **Category**: `Productivity / Workflow`
4. Upload promotional assets:
   - Extension Icon: 128x128 PNG (`extension/public/icons/icon-128.png`).
   - Store Screenshot 1: Side Panel Chat & Synthesis (1280x800 PNG).
   - Store Screenshot 2: Job Copilot ATS Matching & Material Generation (1280x800 PNG).
   - Store Screenshot 3: Human Approval Gate & Step Audit Trace (1280x800 PNG).
5. Privacy & Permissions Justification:
   - **Privacy Policy URL**: Link to hosted `docs/PRIVACY_POLICY.md`.
   - **Single Purpose**: Contextual webpage synthesis, Job Copilot analysis, and user-approved browser assistance.
   - **Permission Justifications**:
     - `sidePanel`: Displays the assistant UI.
     - `activeTab` & `tabs`: Gathers webpage context from the active tab and supports tab grouping.
     - `storage`: Saves user preferences and session state locally.
     - `scripting`: Injects content extraction/verification on non-restricted active tabs.
     - `tabGroups`: Organizes research tabs on request.
     - `identity`: Launches `chrome.identity.launchWebAuthFlow` for Google OAuth 2.0 sign-in.
     - `<all_urls>`: Enables contextual assistance, RAG indexing, and Job Copilot extraction across arbitrary user-visited websites (excluding `chrome://` and OAuth URLs).
6. Submit for review.
