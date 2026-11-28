/**
 * Nexus AI Chrome Extension — Production Configuration
 * Centralizes backend API endpoints.
 * In production release builds (VITE_BUILD_ENV === 'production'), an HTTPS VITE_API_URL
 * is strictly required and silent localhost fallback is disabled.
 */
const buildEnv =
  (typeof import.meta !== 'undefined' && (import.meta as any).env?.VITE_BUILD_ENV) ||
  'development';

const envApiUrl =
  typeof import.meta !== 'undefined' ? (import.meta as any).env?.VITE_API_URL : undefined;

if (buildEnv === 'production') {
  if (!envApiUrl || typeof envApiUrl !== 'string' || !envApiUrl.startsWith('https://')) {
    throw new Error(
      '[Nexus AI Security] Production extension build requires an HTTPS VITE_API_URL. ' +
        'Silent fallback to http://localhost is prohibited in production.'
    );
  }
}

export const BACKEND_URL: string = envApiUrl || 'http://localhost:8000';
export const API_BASE = `${BACKEND_URL}/api/v1`;
