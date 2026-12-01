import React, { useState, useEffect } from 'react';
import { X, ShieldCheck, Lock, AlertCircle, Info } from 'lucide-react';
import { useNexusStore, UserProfile } from '../store/useNexusStore';
import { BACKEND_URL } from '../../config';

function generateRandomString(length: number): string {
  const charset = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~';
  let result = '';
  const values = new Uint8Array(length);
  window.crypto.getRandomValues(values);
  for (let i = 0; i < length; i++) {
    result += charset[values[i] % charset.length];
  }
  return result;
}

async function generateCodeChallenge(verifier: string): Promise<string> {
  const encoder = new TextEncoder();
  const data = encoder.encode(verifier);
  const digest = await window.crypto.subtle.digest('SHA-256', data);
  const bytes = new Uint8Array(digest);
  let binary = '';
  for (let i = 0; i < bytes.byteLength; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export const LoginModal: React.FC = () => {
  const { isLoginModalOpen, setIsLoginModalOpen, setAuth } = useNexusStore();
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [infoMessage, setInfoMessage] = useState<string | null>(null);
  const [providers, setProviders] = useState<{
    local_dev?: { enabled: boolean };
    google_oauth?: { enabled: boolean; status: string; client_id_configured: boolean };
  } | null>(null);

  useEffect(() => {
    if (isLoginModalOpen) {
      fetch(`${BACKEND_URL}/api/v1/auth/providers`)
        .then((res) => (res.ok ? res.json() : null))
        .then((data) => {
          if (data) setProviders(data);
        })
        .catch(() => {
          // If backend offline, retain defaults
        });
    }
  }, [isLoginModalOpen]);

  if (!isLoginModalOpen) return null;

  const handleGoogleLogin = async () => {
    setIsLoading(true);
    setError(null);
    setInfoMessage(null);
    try {
      const state = generateRandomString(24);
      const isExtension = typeof chrome !== 'undefined' && chrome.identity && typeof chrome.identity.getRedirectURL === 'function';
      const redirectUri = isExtension ? chrome.identity.getRedirectURL() : `${window.location.origin}/auth/callback`;
      const urlRes = await fetch(
        `${BACKEND_URL}/api/v1/auth/google/url?redirect_uri=${encodeURIComponent(redirectUri)}&state=${encodeURIComponent(state)}`
      );
      const urlData = await urlRes.json();
      if (!urlData.configured || !urlData.auth_url) {
        setInfoMessage(
          'Google OAuth is supported but pending configuration: GOOGLE_OAUTH_CLIENT_ID must be set in backend .env. Refer to docs/GOOGLE_OAUTH_SETUP.md.'
        );
        return;
      }
      // If running inside Chrome Extension, use chrome.identity.launchWebAuthFlow
      if (isExtension && chrome.identity.launchWebAuthFlow) {
        chrome.identity.launchWebAuthFlow(
          {
            url: urlData.auth_url,
            interactive: true,
          },
          async (redirectUrl) => {
            if (chrome.runtime.lastError || !redirectUrl) {
              setError(chrome.runtime.lastError?.message || 'Google Sign-In was cancelled.');
              window.dispatchEvent(new CustomEvent('nexus:restore-context'));
              return;
            }
            // Parse token and validate CSRF state from redirect URL hash
            const urlObj = new URL(redirectUrl);
            const hashParams = new URLSearchParams(urlObj.hash.substring(1));
            const returnedState = hashParams.get('state');
            if (returnedState !== state) {
              setError('OAuth state mismatch detected. Please try signing in again.');
              window.dispatchEvent(new CustomEvent('nexus:restore-context'));
              return;
            }
            const idToken = hashParams.get('id_token') || hashParams.get('access_token');
            if (idToken) {
              const verifyRes = await fetch(`${BACKEND_URL}/api/v1/auth/google/verify`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ id_token: idToken }),
              });
              if (verifyRes.ok) {
                const tokenData = await verifyRes.json();
                setAuth(tokenData.user, tokenData.access_token, tokenData.refresh_token);
                setIsLoginModalOpen(false);
                window.dispatchEvent(new CustomEvent('nexus:restore-context'));
              } else {
                const errJson = await verifyRes.json().catch(() => ({}));
                setError(errJson.detail || 'Google token verification failed.');
                window.dispatchEvent(new CustomEvent('nexus:restore-context'));
              }
            }
          }
        );
      } else {
        // Fallback for browser previews
        window.open(urlData.auth_url, '_blank', 'width=500,height=600');
        setInfoMessage('Google sign-in popup opened. Complete sign-in in the popup.');
      }
    } catch (err: any) {
      setError(err.message || 'Failed to initiate Google OAuth.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleLogin = async (persona: 'alice' | 'bob') => {
    setIsLoading(true);
    setError(null);
    setInfoMessage(null);
    try {
      const codeVerifier = generateRandomString(64);
      const codeChallenge = await generateCodeChallenge(codeVerifier);
      const state = generateRandomString(16);

      // 1. Authorize: Request authorization code with PKCE S256 challenge
      const authRes = await fetch(`${BACKEND_URL}/api/v1/auth/authorize`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          client_id: 'nexus-extension',
          redirect_uri: `${BACKEND_URL}/auth/callback`,
          code_challenge: codeChallenge,
          code_challenge_method: 'S256',
          state,
          user_id: persona === 'alice' ? 'usr_alice01' : 'usr_bob02',
        }),
      });

      if (!authRes.ok) {
        const errData = await authRes.json().catch(() => ({}));
        throw new Error(errData.detail || `Authorization failed with status ${authRes.status}`);
      }

      const { code } = await authRes.json();

      // 2. Token Exchange: Exchange authorization code and code_verifier for JWT tokens
      const tokenRes = await fetch(`${BACKEND_URL}/api/v1/auth/token`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          grant_type: 'authorization_code',
          client_id: 'nexus-extension',
          code,
          redirect_uri: `${BACKEND_URL}/auth/callback`,
          code_verifier: codeVerifier,
        }),
      });

      if (!tokenRes.ok) {
        const errData = await tokenRes.json().catch(() => ({}));
        throw new Error(errData.detail || `Token exchange failed with status ${tokenRes.status}`);
      }

      const tokenData = await tokenRes.json();
      const userProfile: UserProfile = {
        id: tokenData.user.id,
        email: tokenData.user.email,
        name: tokenData.user.name,
        picture: tokenData.user.picture,
        provider: tokenData.user.provider || 'nexus-local-auth',
      };

      setAuth(userProfile, tokenData.access_token, tokenData.refresh_token);
    } catch (err: any) {
      console.error('[Nexus AI] Login failed:', err);
      setError(err.message || 'Authentication failed. Please ensure the backend is running.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 animate-in fade-in duration-150">
      <div className="bg-white dark:bg-nexus-darkCard border border-gray-200 dark:border-nexus-darkBorder rounded-2xl w-full max-w-sm shadow-2xl overflow-hidden">
        {/* Modal Header */}
        <div className="px-5 py-4 border-b border-gray-100 dark:border-nexus-darkBorder flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <div className="w-7 h-7 rounded-lg bg-blue-600/10 dark:bg-blue-500/20 text-blue-600 dark:text-blue-400 flex items-center justify-center">
              <Lock size={15} />
            </div>
            <div>
              <h2 className="font-bold text-sm text-gray-900 dark:text-white">Nexus Authentication</h2>
              <p className="text-[11px] text-gray-500 dark:text-gray-400">OAuth 2.0 PKCE S256</p>
            </div>
          </div>
          <button
            onClick={() => setIsLoginModalOpen(false)}
            className="p-1 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 rounded-md transition-colors"
          >
            <X size={16} />
          </button>
        </div>

        {/* Modal Body */}
        <div className="p-5 space-y-4">
          <div className="text-xs text-gray-600 dark:text-gray-300">
            Sign in with an isolated persona to access user-scoped RAG memory, persistent LangGraph state, and audit traces.
          </div>

          {error && (
            <div className="p-2.5 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900/50 flex items-start space-x-2 text-rose-700 dark:text-rose-300 text-xs">
              <AlertCircle size={14} className="mt-0.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {infoMessage && (
            <div className="p-2.5 rounded-lg bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-900/50 flex items-start space-x-2 text-blue-700 dark:text-blue-300 text-xs">
              <Info size={14} className="mt-0.5 shrink-0" />
              <span>{infoMessage}</span>
            </div>
          )}

          {/* Primary Production Provider: Google OAuth 2.0 */}
          <div className="space-y-1.5">
            <label className="text-[11px] font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">
              Identity Provider
            </label>
            <button
              onClick={handleGoogleLogin}
              disabled={isLoading}
              className="w-full flex items-center justify-between p-3 rounded-xl border border-gray-200 dark:border-nexus-darkBorder hover:border-blue-500 dark:hover:border-blue-500 bg-white dark:bg-gray-800/80 hover:bg-blue-50/30 dark:hover:bg-blue-950/20 transition-all text-left shadow-xs group"
            >
              <div className="flex items-center space-x-3">
                <div className="w-9 h-9 rounded-full bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 flex items-center justify-center shadow-xs shrink-0">
                  <svg className="w-5 h-5" viewBox="0 0 24 24">
                    <path
                      fill="#4285F4"
                      d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                    />
                    <path
                      fill="#34A853"
                      d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                    />
                    <path
                      fill="#FBBC05"
                      d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
                    />
                    <path
                      fill="#EA4335"
                      d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
                    />
                  </svg>
                </div>
                <div>
                  <div className="text-xs font-semibold text-gray-900 dark:text-white group-hover:text-blue-600 dark:group-hover:text-blue-400">
                    Sign in with Google
                  </div>
                  <div className="text-[11px] text-gray-500 dark:text-gray-400">
                    {providers?.google_oauth?.client_id_configured
                      ? 'Secure OAuth 2.0 PKCE'
                      : 'Requires client ID in backend .env'}
                  </div>
                </div>
              </div>
              <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-blue-50 dark:bg-blue-900/40 text-blue-600 dark:text-blue-300">
                {providers?.google_oauth?.client_id_configured ? 'Active' : 'Setup'}
              </span>
            </button>
          </div>

          {/* Test Personas Section */}
          <div className="space-y-2 pt-2 border-t border-gray-100 dark:border-nexus-darkBorder">
            <div className="flex items-center justify-between">
              <label className="text-[11px] font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">
                Local Test Personas
              </label>
              {providers?.local_dev?.enabled === false && (
                <span className="text-[10px] text-amber-600 dark:text-amber-400 font-medium">Disabled in Prod</span>
              )}
            </div>

            {/* Alice Button */}
            <button
              onClick={() => handleLogin('alice')}
              disabled={isLoading || providers?.local_dev?.enabled === false}
              className={`w-full flex items-center justify-between p-3 rounded-xl border border-gray-200 dark:border-nexus-darkBorder transition-all text-left group ${
                providers?.local_dev?.enabled === false
                  ? 'opacity-40 cursor-not-allowed bg-gray-100 dark:bg-gray-800'
                  : 'hover:border-blue-500 dark:hover:border-blue-500 bg-gray-50/50 dark:bg-gray-800/40 hover:bg-blue-50/40 dark:hover:bg-blue-950/20'
              }`}
            >
              <div className="flex items-center space-x-3">
                <div className="w-9 h-9 rounded-full bg-blue-600 text-white flex items-center justify-center font-bold text-xs shadow-xs">
                  AC
                </div>
                <div>
                  <div className="text-xs font-semibold text-gray-900 dark:text-white group-hover:text-blue-600 dark:group-hover:text-blue-400">
                    Alice Chen
                  </div>
                  <div className="text-[11px] text-gray-500 dark:text-gray-400">
                    alice@nexus.local • Lead Engineer
                  </div>
                </div>
              </div>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-gray-200/70 dark:bg-gray-700 text-gray-700 dark:text-gray-300">
                usr_alice01
              </span>
            </button>

            {/* Bob Button */}
            <button
              onClick={() => handleLogin('bob')}
              disabled={isLoading || providers?.local_dev?.enabled === false}
              className={`w-full flex items-center justify-between p-3 rounded-xl border border-gray-200 dark:border-nexus-darkBorder transition-all text-left group ${
                providers?.local_dev?.enabled === false
                  ? 'opacity-40 cursor-not-allowed bg-gray-100 dark:bg-gray-800'
                  : 'hover:border-indigo-500 dark:hover:border-indigo-500 bg-gray-50/50 dark:bg-gray-800/40 hover:bg-indigo-50/40 dark:hover:bg-indigo-950/20'
              }`}
            >
              <div className="flex items-center space-x-3">
                <div className="w-9 h-9 rounded-full bg-indigo-600 text-white flex items-center justify-center font-bold text-xs shadow-xs">
                  BR
                </div>
                <div>
                  <div className="text-xs font-semibold text-gray-900 dark:text-white group-hover:text-indigo-600 dark:group-hover:text-indigo-400">
                    Bob Researcher
                  </div>
                  <div className="text-[11px] text-gray-500 dark:text-gray-400">
                    bob@nexus.local • Security Researcher
                  </div>
                </div>
              </div>
              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-gray-200/70 dark:bg-gray-700 text-gray-700 dark:text-gray-300">
                usr_bob02
              </span>
            </button>
          </div>
        </div>

        {/* Modal Footer */}
        <div className="px-5 py-3 bg-gray-50 dark:bg-nexus-darkBg border-t border-gray-100 dark:border-nexus-darkBorder flex items-center justify-between text-[11px] text-gray-500 dark:text-gray-400">
          <span className="flex items-center space-x-1">
            <ShieldCheck size={13} className="text-emerald-500" />
            <span>Zero-secret client PKCE</span>
          </span>
          <button
            onClick={() => setIsLoginModalOpen(false)}
            className="text-gray-500 hover:text-gray-800 dark:hover:text-gray-200 transition-colors"
          >
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
};
