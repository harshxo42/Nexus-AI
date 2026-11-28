# Nexus AI — Google OAuth 2.0 Configuration Guide

This guide provides exact instructions for configuring **Google OAuth 2.0 & OpenID Connect** for the **Nexus AI Chrome Manifest V3 Extension** and **FastAPI Backend**, matching the actual implemented flow in `backend/app/api/v1/auth.py` and `extension/src/sidepanel/components/LoginModal.tsx`.

---

## 1. Actual Implemented OAuth Flow

1. **Extension Sidepanel (`LoginModal.tsx`)**:
   - Generates a cryptographic CSRF `state` and calls `GET /api/v1/auth/google/url?redirect_uri=<chrome.identity.getRedirectURL()>&state=<state>`.
   - Launches Chrome's isolated auth popup via `chrome.identity.launchWebAuthFlow({ url, interactive: true })` (requires `"identity"` permission in `manifest.json`).
   - Validates that the returned `state` matches the generated `state`.
   - Extracts the Google OpenID Connect `id_token` from the redirect hash and posts it to `POST /api/v1/auth/google/verify`.
2. **Backend Verification (`backend/app/api/v1/auth.py`)**:
   - Cryptographically verifies the `id_token` signature (`RS256`) against Google's public JWKS (`https://www.googleapis.com/oauth2/v3/certs`). Unverified JWT decoding is **never** performed.
   - Strictly enforces `aud == GOOGLE_OAUTH_CLIENT_ID` (raw Chrome Extension IDs are **never** accepted as an alternative audience).
   - Validates `iss` (`accounts.google.com` or `https://accounts.google.com`), non-expired `exp`, `iat`, `sub`, and `email_verified: true`.
   - Provisions/fetches the user using Google's stable `sub` identifier (`usr_google_{sub}`).
   - Issues a Nexus HS256 JWT access token + SHA-256 hashed rotating refresh token (with replay-attack detection).

---

## 2. Google Cloud Console Setup

### Step 1: Create Google Cloud Project
1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Click the project selector > **New Project** > Name: `Nexus AI` > **Create**.

### Step 2: Configure OAuth Consent Screen
1. Go to **APIs & Services** > **OAuth consent screen**.
2. Choose **External** (for public/Chrome Web Store users) and click **Create**.
3. Fill in:
   - **App name**: `Nexus AI — Agentic Browser Copilot`
   - **User support email**: Your email address.
   - **Developer contact information**: Your email address.
4. Click **Save and Continue**.
5. Under **Scopes**, click **Add or Remove Scopes** and select:
   - `openid`
   - `.../auth/userinfo.email`
   - `.../auth/userinfo.profile`
6. Under **Test users**, add your personal Google account(s) while the app is in **Testing** publishing status.

### Step 3: Create the Correct OAuth Client Type
> [!IMPORTANT]
> Because `LoginModal.tsx` uses `chrome.identity.launchWebAuthFlow` with `https://<extension-id>.chromiumapp.org/`, you **must** create a **Web application** OAuth Client ID (not a "Chrome Extension" client type, which is restricted to `chrome.identity.getAuthToken` and does not support `chromiumapp.org` redirect URIs).

1. Go to **APIs & Services** > **Credentials** > **Create Credentials** > **OAuth client ID**.
2. Select **Application type**: **Web application**.
3. Name: `Nexus AI Chrome Extension (Web Auth Flow)`.
4. **Authorized redirect URIs**:
   Add your extension's Chromium redirect URI:
   ```
   https://<YOUR_32_CHAR_EXTENSION_ID>.chromiumapp.org/
   ```
   *(To find your extension ID, load `extension/dist` in `chrome://extensions` with Developer Mode enabled, or check `chrome.identity.getRedirectURL()` in the extension console.)*
5. Click **Create** and copy the **Client ID** (`*.apps.googleusercontent.com`) and **Client Secret**.

### Step 4: Keep Extension Identity Stable Across Local & Release Builds
- Locally, unpacked extensions change ID if moved to a different folder path.
- **Before Chrome Web Store publish**: To pin a consistent local Extension ID, generate an RSA keypair or export your Chrome Web Store public key and add `"key": "<BASE64_PUBLIC_KEY>"` to `extension/public/manifest.json` during local testing (remember to remove `"key"` before uploading to the Chrome Web Store, as CWS assigns/manages the key on upload).
- **After Chrome Web Store upload**: Copy the permanent 32-character Item ID from the CWS Developer Dashboard and ensure `https://<CWS_ITEM_ID>.chromiumapp.org/` is listed in Google Cloud Console Authorized Redirect URIs.

---

## 3. Required Backend Environment Variables

Set these in your `.env` (or cloud platform secret manager):

```env
GOOGLE_OAUTH_ENABLED=True
GOOGLE_OAUTH_CLIENT_ID=<YOUR_CLIENT_ID>.apps.googleusercontent.com
GOOGLE_OAUTH_CLIENT_SECRET=<YOUR_CLIENT_SECRET>
OAUTH_DEV_MODE=False
```

---

## 4. Verification Checklist (Interactive Login, State/Nonce, Replay & Logout)

1. **Provider Status**: `GET /api/v1/auth/providers` returns `"google_oauth": { "enabled": true, "status": "active" }`.
2. **Interactive Login**: Open the extension Sidepanel > **Sign In** > **Sign in with Google**. Complete Google consent in the popup. Verify `POST /api/v1/auth/google/verify` returns HTTP 200 with a Nexus `access_token` and `user.id` starting with `usr_google_`.
3. **State & Nonce**: Verify `GET /api/v1/auth/google/url` generates unique cryptographic `state` and `nonce` parameters, and that `LoginModal.tsx` rejects mismatched `state` on callback.
4. **Replay Protection**: Call `POST /api/v1/auth/refresh` twice with the same `refresh_token`. The second call must return HTTP 401 and revoke all active sessions for that user.
5. **Logout Verification**: Click **Logout** in the extension header (or call `POST /api/v1/auth/logout` / `POST /api/v1/auth/google/revoke`) and verify subsequent `/api/v1/auth/refresh` calls fail with HTTP 401.
