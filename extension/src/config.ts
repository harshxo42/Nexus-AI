/**
 * Nexus AI Chrome Extension — Production Configuration
 * Centralizes backend API endpoints and allows VITE_API_URL environment overrides.
 */
export const BACKEND_URL: string =
  (typeof import.meta !== 'undefined' && (import.meta as any).env?.VITE_API_URL) ||
  'http://localhost:8000';

export const API_BASE = `${BACKEND_URL}/api/v1`;
