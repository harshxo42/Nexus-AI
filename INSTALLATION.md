# Installing Nexus AI Chrome Extension (Zero Local Dependencies)

Nexus AI connects directly to the cloud-hosted HTTPS backend (`https://nexus-ai-backend-aaja.onrender.com`). **End users do not need Docker, Python, Node.js, PostgreSQL, Redis, local servers, or personal Gemini API keys.**

---

## Package Verification

- **Artifact:** `extension/dist/nexus-ai-extension.zip` (1,169,241 bytes)
- **SHA-256 Checksum:** `D42989F2F26654EC87195CBC9BAB58521EBC4C34D896A1AA09F5D15FA6F03AD6`

Verify integrity on Windows PowerShell before extracting:
```powershell
Get-FileHash .\nexus-ai-extension.zip -Algorithm SHA256
```

---

## Step-by-Step Installation (Unpacked Mode)

1. **Download the ZIP** (`nexus-ai-extension.zip`) from the GitHub Release page (or `extension/dist/nexus-ai-extension.zip`).
2. **Extract the ZIP** into a permanent folder on your computer (for example, `Documents\NexusAI-Extension`). Verify that `manifest.json` is directly inside the extracted folder.
3. **Open `chrome://extensions/`** in Google Chrome (or Edge / Brave).
4. **Enable Developer mode** using the toggle in the top-right corner of the page.
5. **Select Load unpacked** in the top-left toolbar.
6. **Select the folder containing `manifest.json`** (do not select the ZIP file itself).
7. **Open Nexus AI** by clicking the Nexus AI icon in your Chrome toolbar (or pinning it via the puzzle-piece Extensions menu) to launch the Side Panel.
8. **Authenticate and use the application:** Click **Sign In** inside the Side Panel to authenticate via Google OAuth 2.0 + PKCE S256 (note: in unpacked mode on a new machine, Chrome generates a machine-specific extension ID, so Google OAuth redirect URIs and backend `CORS_ORIGINS` must match the installed extension ID; Chrome Web Store distribution provides a fixed, universal extension ID).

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
