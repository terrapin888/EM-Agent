/**
 * Centralized backend API client configuration.
 *
 * Reads VITE_API_BASE_URL when set, falling back to http://localhost:5001.
 */

export const API_BASE_URL = (
  import.meta.env?.VITE_API_BASE_URL || "http://localhost:5001"
).replace(/\/+$/, "");

export function apiUrl(path) {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
}

export async function apiFetch(path, options = {}) {
  return fetch(apiUrl(path), options);
}
