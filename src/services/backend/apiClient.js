/**
 * Minimal HTTP client for the Apex Quiz FastAPI backend.
 *
 * The backend session is derived from the current Firebase user: the client
 * sends a short-lived Firebase ID token to `/api/auth/firebase` and receives
 * a backend access/refresh pair. No guest credentials are stored locally.
 *
 * Backend error bodies are `{ detail: { code, message, suggestions } }`.
 */

import { auth } from '../firebase.config';

const DEFAULT_BACKEND_URL = import.meta.env.DEV ? 'http://localhost:8000' : '';
const BACKEND_URL = (import.meta.env.VITE_BACKEND_URL ?? DEFAULT_BACKEND_URL).replace(/\/$/, '');

const TOKEN_KEY = 'apex-quiz-backend-tokens';
const LEGACY_CRED_KEY = 'apex-quiz-backend-guest';

export const isBackendConfigured = () => true;

export class BackendUnavailableError extends Error {
  constructor(message = 'Backend is not reachable') {
    super(message);
    this.name = 'BackendUnavailableError';
    this.code = 'BACKEND_UNAVAILABLE';
  }
}

export class BackendApiError extends Error {
  constructor({ code = 'UNKNOWN', message = 'Request failed', status = 0, suggestions = [] } = {}) {
    super(message);
    this.name = 'BackendApiError';
    this.code = code;
    this.status = status;
    this.suggestions = suggestions;
  }
}

function readTokens() {
  try {
    return JSON.parse(localStorage.getItem(TOKEN_KEY) || 'null');
  } catch {
    return null;
  }
}

function writeTokens(tokens) {
  try {
    if (tokens) localStorage.setItem(TOKEN_KEY, JSON.stringify(tokens));
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // storage unavailable
  }
}

function clearLegacyCredentials() {
  try {
    localStorage.removeItem(LEGACY_CRED_KEY);
  } catch {
    // ignore
  }
}

/** Remove all backend session material (call on logout). */
export function clearBackendSession() {
  writeTokens(null);
  clearLegacyCredentials();
}

function parseError(status, body) {
  const rawDetail = body?.detail ?? body?.error ?? {};
  const detail = typeof rawDetail === 'string' ? { message: rawDetail } : rawDetail;
  return new BackendApiError({
    code: detail.code || (status === 403 ? 'FORBIDDEN' : status === 401 ? 'UNAUTHORIZED' : 'REQUEST_FAILED'),
    message: detail.message || `Request failed (${status})`,
    status,
    suggestions: detail.suggestions || [],
  });
}

async function rawFetch(path, { method = 'GET', json, formData, token, headers: extraHeaders } = {}) {
  const headers = { ...(extraHeaders || {}) };
  let body;
  if (formData) {
    body = formData;
  } else if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(json);
  }
  if (token) headers.Authorization = `Bearer ${token}`;

  let res;
  try {
    res = await fetch(`${BACKEND_URL}${path}`, { method, headers, body });
  } catch {
    throw new BackendUnavailableError(`Cannot reach the quiz backend at ${BACKEND_URL}. Start it with: uvicorn app.main:app --reload`);
  }

  let data = null;
  try {
    data = await res.json();
  } catch {
    // empty body
  }

  if (!res.ok) throw parseError(res.status, data);
  return data?.data !== undefined ? data : { data };
}

async function getFirebaseUser() {
  // Firebase restores its session asynchronously; wait for it before deciding
  // that the visitor is signed out.
  if (typeof auth.authStateReady === 'function') {
    await auth.authStateReady();
  }
  return auth.currentUser;
}

async function loginWithFirebase(firebaseUser, forceRefresh = false) {
  const idToken = await firebaseUser.getIdToken(forceRefresh);
  try {
    const response = await rawFetch('/api/auth/firebase', {
      method: 'POST',
      json: { id_token: idToken },
    });
    writeTokens({ ...response.data, firebase_uid: firebaseUser.uid });
    return response.data.access_token;
  } catch (err) {
    console.error('Firebase session exchange failed:', err);
    throw err;
  }
}

let sessionPromise = null;

/**
 * Verifies the stored session, refreshing or exchanging the Firebase token.
 * Concurrent callers share one exchange so mobile startups do not fire a burst
 * of /auth/me, /auth/refresh, and /auth/firebase requests.
 * @returns {Promise<string|null>} access token, or null when signed out/backend down.
 */
export function ensureBackendSession() {
  if (!sessionPromise) {
    sessionPromise = ensureBackendSessionInner().finally(() => {
      sessionPromise = null;
    });
  }
  return sessionPromise;
}

async function ensureBackendSessionInner() {
  const firebaseUser = await getFirebaseUser();
  if (!firebaseUser) {
    clearBackendSession();
    return null;
  }

  let tokens = readTokens();
  if (tokens && tokens.firebase_uid !== firebaseUser.uid) {
    clearBackendSession();
    tokens = null;
  }
  if (tokens?.access_token) {
    try {
      await rawFetch('/api/auth/me', { token: tokens.access_token });
      return tokens.access_token;
    } catch (err) {
      if (err instanceof BackendUnavailableError) return null;
      // fall through to refresh / Firebase exchange
    }
  }

  if (tokens?.refresh_token) {
    try {
      const refreshed = await rawFetch('/api/auth/refresh', {
        method: 'POST',
        json: { refresh_token: tokens.refresh_token },
      });
      writeTokens({ ...refreshed.data, firebase_uid: firebaseUser.uid });
      return refreshed.data.access_token;
    } catch (err) {
      if (err instanceof BackendUnavailableError) return null;
      // fall through to a fresh Firebase exchange
    }
  }

  try {
    return await loginWithFirebase(firebaseUser);
  } catch (err) {
    if (err instanceof BackendUnavailableError) return null;
    throw err;
  }
}

/**
 * Unauthenticated request for guest-safe endpoints and participant-token APIs.
 * Throws BackendUnavailableError when the backend is down.
 */
export async function publicApiFetch(path, { method = 'GET', json, formData, headers } = {}) {
  return rawFetch(path, { method, json, formData, headers });
}

/**
 * Authenticated request. Refreshes the token once on 401.
 * Throws BackendUnavailableError when the backend is down.
 */
export async function apiFetch(path, { method = 'GET', json, formData, headers } = {}) {
  const token = await ensureBackendSession();
  if (!token) {
    throw new BackendUnavailableError();
  }
  try {
    return await rawFetch(path, { method, json, formData, token, headers });
  } catch (err) {
    if (err instanceof BackendApiError && err.status === 401) {
      const firebaseUser = await getFirebaseUser();
      if (!firebaseUser) throw new BackendApiError({ status: 401, code: 'UNAUTHORIZED', message: 'Sign in required' });
      clearBackendSession();
      try {
        const retryToken = await loginWithFirebase(firebaseUser, true);
        return await rawFetch(path, { method, json, formData, token: retryToken, headers });
      } catch (exchangeError) {
        if (exchangeError instanceof BackendUnavailableError) throw exchangeError;
        throw exchangeError;
      }
    }
    throw err;
  }
}

/** Lightweight reachability check (no auth needed). */
export async function isBackendReachable() {
  try {
    const res = await fetch(`${BACKEND_URL}/api/health`, { method: 'GET' });
    return res.ok;
  } catch {
    // fall back to a cheap authenticated probe below
  }
  try {
    await rawFetch('/api/auth/me', { token: readTokens()?.access_token || 'probe' });
    return true;
  } catch (err) {
    return err instanceof BackendApiError;
  }
}

export { BACKEND_URL };
