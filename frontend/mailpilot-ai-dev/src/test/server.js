import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

export const API = "http://localhost:5001/api";

// Default handlers: minimal successful responses for requests components make on mount.
// Individual tests override them with server.use(...).
export const defaultHandlers = [
  http.get(`${API}/settings/structure`, () => HttpResponse.json({ success: true, structure: {} })),
  http.get(`${API}/settings`, () => HttpResponse.json({ success: true, settings: {} })),
  http.get(`${API}/settings/:category/:subcategory`, () => HttpResponse.json({ success: true, settings: {} })),
  http.post(`${API}/emails/stored`, () => HttpResponse.json({ emails: [] })),
  http.post(`${API}/emails/sent`, () => HttpResponse.json({ emails: [] })),
  http.post(`${API}/summary`, () => HttpResponse.json({ emails: [] })),
  http.get(`${API}/signatures`, () => HttpResponse.json({ success: true, signatures: [] })),
  http.post(`${API}/signatures`, () => HttpResponse.json({ success: true, signatures: [] })),
];

export const server = setupServer(...defaultHandlers);
