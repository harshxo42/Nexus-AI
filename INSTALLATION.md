# Installing Nexus AI Chrome Extension (Zero Local Dependencies)

Nexus AI connects directly to the cloud-hosted HTTPS backend (`https://nexus-ai-backend-us.onrender.com`). **End users do not need Docker, Python, Node.js, PostgreSQL, Redis, local servers, or personal Gemini API keys.**

---

## Package Verification

- **Artifact:** `nexus-ai-extension-v0.1.1.zip` (generated outside `extension/dist` with `manifest.json`, `LICENSE`, and `THIRD_PARTY_NOTICES.md` at the ZIP root; see [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md) for packaging commands)
- **Checksums:** Verify the SHA-256 digest published on the GitHub Release page against your downloaded archive before extracting.

Verify integrity on Windows PowerShell before extracting:
```powershell
Get-FileHash .\nexus-ai-extension-v0.1.1.zip -Algorithm SHA256
```

---

## Step-by-Step Installation (Unpacked Mode)

1. **Download the ZIP** (`nexus-ai-extension-v0.1.1.zip`) from the GitHub Release page (or build it locally via `extension/package.json`).
2. **Extract the ZIP** into a permanent folder on your computer (for example, `Documents\NexusAI-Extension`). Verify that `manifest.json` is directly inside the extracted folder.
3. **Open `chrome://extensions/`** in Google Chrome (or Edge / Brave).
4. **Enable Developer mode** using the toggle in the top-right corner of the page.
5. **Select Load unpacked** in the top-left toolbar.
6. **Select the folder containing `manifest.json`** (do not select the ZIP file itself).
7. **Open Nexus AI** by clicking the Nexus AI icon in your Chrome toolbar (or pinning it via the puzzle-piece Extensions menu) to launch the Side Panel.
8. **Authenticate and use the application:** Click **Sign In** inside the Side Panel to authenticate via Google OAuth 2.0 (`chrome.identity.launchWebAuthFlow`). Note: Chrome Web Store publication is pending; in unpacked mode on a different machine or folder path, Chrome generates a new extension ID, so Google OAuth redirect URIs (`https://<EXT_ID>.chromiumapp.org/`) and backend `CORS_ORIGINS` (`chrome-extension://<EXT_ID>`) must include that extension ID unless a fixed public `"key"` is used or the extension is installed via the Chrome Web Store.

---

## Known Limitations (v0.1.1)

- Independent laptop smoke testing passed for installation, Google OAuth, summarization and Job Copilot (user-reported). Broader cross-platform compatibility remains unverified.
- Chrome Web Store publication is pending.
- ATS alignment scores are internal heuristics for candidate preparation, not official employer ATS scores, and generated application materials require user review.
- Restricted Chrome internal pages (`chrome://`, `edge://`, `about:`) cannot be automated, and LinkedIn job extraction depends on changing third-party DOM structures.

---

## Free-Tier Cloud Backend Cold-Start Note

- The hosted Render backend may spin down after 15 minutes of inactivity on the free tier.
- On your first request after idle time, the initial connection or `/health` check can take **20–45 seconds** while the cloud container wakes up.
- If a request times out during wake-up, wait 15 seconds and click **Retry** (or reopen the Side Panel) — subsequent requests will respond normally.

---

## Troubleshooting

| Symptom | Cause & Resolution |
|---|---|
| Side panel shows "Backend Offline" | Wait 20–45s for Render free-tier cold start, then click Refresh / Retry. |
| "Missing manifest.json" when loading unpacked | You selected the parent folder or ZIP file. Extract the ZIP and select the folder that directly contains `manifest.json`. |
| Google Sign-In redirect mismatch (`redirect_uri_mismatch`) | Unpacked installations on different paths/machines get a new `chrome-extension://<ID>`. For multi-user distribution without updating Google OAuth redirect URIs per machine, install via the Chrome Web Store or register the unpacked `https://<EXT_ID>.chromiumapp.org/` redirect URI in Google Cloud Console and `CORS_ORIGINS`. |
| Gemini AI returns region/location error | Cloud egress region is unsupported by Google Gemini API; backend admin must inspect `GEMINI_DIAGNOSTICS_ENABLED` logs and deploy in a supported region. |
