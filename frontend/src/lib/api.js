import { apiErrorMessage } from './api-error';
import { API_ORIGIN } from '@/lib/config';
/**
 * Centralized API helper with Clerk auth token injection.
 * Wraps fetch() with automatic authorization headers.
 */

const API_BASE = API_ORIGIN;

export async function apiFetch(path, { getToken, method = 'GET', body = null, headers = {} } = {}) {
  const token = await getToken();
  const config = {
    method,
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
      ...headers,
    },
  };

  if (body && method !== 'GET') {
    config.body = JSON.stringify(body);
  }

  const res = await fetch(`${API_BASE}/api/v1${path}`, config);
  const json = await res.json().catch(() => ({}));

  if (!res.ok) {
    throw new Error(apiErrorMessage(json, res.status));
  }

  return json.data;
}
