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
  http.get(`${API}/runtime-info`, () =>
    HttpResponse.json({
      llm_config: { provider: "auto", model: "", base_url: "", non_thinking: true },
      genie_npu: { available: false, bundle_dir: "" },
      local_servers: {},
      onnx_runtime: { installed: false, available_providers: [], selected_priority: ["CPUExecutionProvider"] },
      torch_accelerators: { cuda: false, mps: false },
    })
  ),
  http.put(`${API}/runtime-config`, () => HttpResponse.json({ success: true, runtime: {} })),
  http.get(`${API}/runtime-models`, () =>
    HttpResponse.json({ success: true, provider: "auto", available: false, models: [] })
  ),
  http.post(`${API}/runtime-test`, () =>
    HttpResponse.json({ success: true, provider: "ollama", model: "phi4-mini", latency_ms: 120, reply: "OK" })
  ),
  http.get(`${API}/agent/briefing`, () =>
    HttpResponse.json({
      success: true,
      briefing: { headline: "Inbox is clear — no urgent issues detected.", categories: {}, issues: [] },
    })
  ),
  http.get(`${API}/agent/rules`, () => HttpResponse.json({ success: true, rules: [] })),
  http.get(`${API}/agent/messages`, () => HttpResponse.json({ success: true, messages: [] })),
  http.post(`${API}/agent/messages`, async ({ request }) => {
    const body = await request.json();
    return HttpResponse.json(
      {
        success: true,
        message: {
          id: Date.now(),
          sender: body.sender || "user",
          kind: body.kind || "chat",
          content: body.content || "",
        },
      },
      { status: 201 }
    );
  }),
  http.post(`${API}/agent/watch/check`, () =>
    HttpResponse.json({ success: true, alerts: [], count: 0 })
  ),
];

export const server = setupServer(...defaultHandlers);
