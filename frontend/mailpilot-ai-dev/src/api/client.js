/**
 * Centralized backend API client configuration.
 *
 * Reads VITE_API_BASE_URL when set, falling back to http://localhost:5001.
 * Set VITE_API_BASE_URL=same-origin for single-process desktop builds where
 * Flask serves the React bundle and API from the same origin.
 */

const rawBase = (import.meta.env?.VITE_API_BASE_URL ?? "http://localhost:5001").trim();

export const API_BASE_URL =
  rawBase === "same-origin" ? "" : rawBase.replace(/\/+$/, "");

export function apiUrl(path) {
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
}

export async function apiFetch(path, options = {}) {
  return fetch(apiUrl(path), options);
}
