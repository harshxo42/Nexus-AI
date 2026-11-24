# Nexus AI — Google OAuth 2.0 Setup Guide

This guide details the step-by-step setup for authenticating users via **Google OAuth 2.0 & OpenID Connect** in Nexus AI across both the **Chrome Manifest V3 Extension** and the **FastAPI Backend**.

---

## 1. Architecture Overview

Nexus AI uses a zero-secret, token-verified architecture:
1. The **Chrome Extension** initiates OAuth 2.0 using `chrome.identity.launchWebAuthFlow` or Google Identity Services.
2. Google returns an OpenID Connect `id_token` and `access_token` to the authorized extension redirect URI.
3. The extension transmits the `id_token` to the Nexus AI backend endpoint `POST /api/v1/auth/google/verify`.
4. The Nexus backend cryptographically inspects and validates the token against Google's tokeninfo API:
   - **Audience (`aud`)**: Matches `GOOGLE_OAUTH_CLIENT_ID` or `CHROME_EXTENSION_ID`.
   - **Issuer (`iss`)**: Matches `accounts.google.com` or `https://accounts.google.com`.
   - **Expiration (`exp`)**: Verified in the future.
   - **Email Verification (`email_verified`)**: Must be `true`.
5. The backend provisions or retrieves the user profile in PostgreSQL, generates a cryptographically signed Nexus JWT access token (HS256) and rotated refresh token, and returns them to the extension.

---

## 2. Google Cloud Console Configuration

### Step 1: Create or Select a Google Cloud Project
1. Navigate to the [Google Cloud Console](https://console.cloud.google.com/).
2. Click the project dropdown at the top and select **New Project**.
3. Name the project `Nexus AI Production` and click **Create**.

### Step 2: Configure OAuth Consent Screen
1. In the sidebar, navigate to **APIs & Services** > **OAuth consent screen**.
2. Select User Type:
   - **External** (standard for public users / Chrome Web Store).
   - **Internal** (if deploying strictly within a Google Workspace organization).
3. Fill in the required application information:
   - **App name**: `Nexus AI — Agentic Browser Copilot`
   - **User support email**: Your support or administrator email.
   - **App logo**: Optional (120x120px PNG from `extension/public/icons/icon-128.png`).
   - **Developer contact information**: Your contact email.
4. Click **Save and Continue**.
5. On the **Scopes** screen, click **Add or Remove Scopes** and select:
   - `.../auth/userinfo.email` (`email`)
   - `.../auth/userinfo.profile` (`profile`)
   - `openid`
6. Click **Save and Continue**.
7. If testing, add your test Google account under **Test users**.

### Step 3: Create OAuth 2.0 Client Credentials
1. Navigate to **APIs & Services** > **Credentials**.
2. Click **Create Credentials** > **OAuth client ID**.
3. For Web UI / Backend redirects:
   - **Application type**: `Web application`
   - **Name**: `Nexus AI Backend Web Client`
   - **Authorized JavaScript origins**: `http://localhost:5173`, `http://localhost:8000`, `https://your-production-domain.com`
   - **Authorized redirect URIs**: `http://localhost:8000/api/v1/auth/google/callback`, `https://your-production-domain.com/api/v1/auth/google/callback`
4. For Chrome Extension:
   - **Application type**: `Chrome Extension` (or Web Application if using `launchWebAuthFlow`)
   - **Item ID**: Your 32-character Chrome extension ID (found at `chrome://extensions`).
   - If using Web Application flow, add Authorized redirect URI:
     `https://<YOUR_CHROME_EXTENSION_ID>.chromiumapp.org/`
5. Click **Create**.
6. Copy your **Client ID** (e.g., `xxxxxxxxxxxx-xxxxxxxxxxxxxxxx.apps.googleusercontent.com`) and **Client Secret**.

---

## 3. Nexus AI Backend Environment Configuration

Add the following variables to your production `.env` file (or cloud environment settings):

```env
# Enable Google OAuth
GOOGLE_OAUTH_ENABLED=True

# Google Cloud OAuth Client ID
GOOGLE_OAUTH_CLIENT_ID=xxxxxxxxxxxx-xxxxxxxxxxxxxxxx.apps.googleusercontent.com

# Google Cloud OAuth Client Secret (Stored securely on backend only)
GOOGLE_OAUTH_CLIENT_SECRET=GOCSPX-xxxxxxxxxxxxxxxxxxxxxxxx

# Chrome Extension ID (Optional audience matching for extension tokens)
CHROME_EXTENSION_ID=your_extension_id_here
```

---

## 4. Verification and Live Testing

1. Start the backend: `uvicorn backend.app.main:app --reload`
2. Test provider status:
   ```bash
   curl http://localhost:8000/api/v1/auth/providers
   ```
   Verify that `"google_oauth": { "enabled": true, "status": "active" }` is returned.
3. Test auth URL generation:
   ```bash
   curl http://localhost:8000/api/v1/auth/google/url
   ```
4. In the Chrome Extension, open the Side Panel, click **Sign In**, and select **Sign in with Google**.
5. Complete consent in the Google popup and confirm seamless login.

> [!NOTE]
> In automated CI environments and local offline mode where live Google Cloud credentials are not configured, the system marks Google OAuth as `pending_configuration` and safely falls back to local PKCE personas (`alice`, `bob`) without breaking any tests.
