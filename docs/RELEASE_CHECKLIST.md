# Nexus AI — Chrome Web Store Release Checklist

Follow this checklist prior to packaging and submitting Nexus AI to the Chrome Web Store.

---

## 1. Security & Code Quality Audit

- [x] **Manifest V3 Compliance**: Verified service worker (`background.js`), side panel (`side_panel`), and declarative content scripts.
- [x] **Permission Minimization**: Only essential permissions requested (`sidePanel`, `activeTab`, `storage`, `tabs`, `scripting`, `tabGroups`). No unneeded sensitive permissions.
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

3. Package the extension for release with the production backend URL:
   ```powershell
   $env:VITE_BUILD_ENV = "production"
   $env:VITE_API_URL = "https://nexus-ai-backend-aaja.onrender.com"
   npm run package
   ```
   *Artifact generated:* `extension/dist/nexus-ai-extension.zip`

4. Verify ZIP contents:
   - `manifest.json` (at root of zip)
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
     - `activeTab` & `tabs`: Gathers webpage context from the active tab.
     - `storage`: Saves user preferences locally.
     - `scripting`: Executes user-approved DOM actions.
     - `tabGroups`: Organizes research tabs on request.
6. Submit for review.
