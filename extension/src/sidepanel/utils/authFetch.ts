import { API_BASE } from '../../config';
import { useNexusStore } from '../store/useNexusStore';

/**
 * Shared authenticated fetch wrapper with Bearer token injection
 * and automatic RFC 7636 refresh-token rotation on 401.
 */
export async function authFetch(url: string, options: RequestInit = {}): Promise<Response> {
  const store = useNexusStore.getState();
  const headers = new Headers(options.headers || {});
  if (store.accessToken && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${store.accessToken}`);
  }

  let res = await fetch(url, { ...options, headers });

  if (res.status === 401 && useNexusStore.getState().refreshToken) {
    try {
      const refreshRes = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          grant_type: 'refresh_token',
          refresh_token: useNexusStore.getState().refreshToken,
          client_id: 'nexus-extension',
        }),
      });
      if (refreshRes.ok) {
        const data = await refreshRes.json();
        useNexusStore.getState().setTokens(data.access_token, data.refresh_token);
        headers.set('Authorization', `Bearer ${data.access_token}`);
        res = await fetch(url, { ...options, headers });
      } else {
        useNexusStore.getState().logout();
      }
    } catch {
      useNexusStore.getState().logout();
    }
  }

  return res;
}
