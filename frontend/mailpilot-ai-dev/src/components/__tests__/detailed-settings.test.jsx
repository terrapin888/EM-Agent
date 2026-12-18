import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import DetailedSettings from "../DetailedSettings";
import { API, server } from "../../test/server";
import { renderWithProviders } from "../../test/render";
import { USER_EMAIL, settingsStructure } from "../../test/fixtures";

function useSettingsApi({ saveSucceeds = true } = {}) {
  const saved = [];
  server.use(
    http.get(`${API}/settings/structure`, () => HttpResponse.json({ success: true, structure: settingsStructure })),
    http.get(`${API}/settings`, () =>
      HttpResponse.json({ success: true, settings: { GENERAL: { THEME: { appearance: "light" } } } })
    ),
    http.put(`${API}/settings/:category/:subcategory/:field`, async ({ params, request }) => {
      saved.push({ ...params, body: await request.json() });
      return saveSucceeds
        ? HttpResponse.json({ success: true })
        : HttpResponse.json({ success: false, error: "DB error" });
    })
  );
  return saved;
}

async function renderSettings() {
  localStorage.setItem("email", USER_EMAIL);
  const onClose = vi.fn();
  const utils = renderWithProviders(<DetailedSettings onClose={onClose} />);
  await screen.findByText("Mail fetch settings");
  return { onClose, ...utils };
}

async function chooseDarkTheme(user) {
  await user.click(screen.getByText("Theme"));
  await user.click(screen.getByLabelText(/dark mode/i));
}

describe("DetailedSettings", () => {
  it("renders sections from the settings structure", async () => {
    useSettingsApi();
    await renderSettings();

    expect(screen.getByText("Emails per page (3-50)")).toBeInTheDocument();
  });

  it("saves a changed theme and notifies the app", async () => {
    const saved = useSettingsApi();
    const listener = vi.fn();
    window.addEventListener("settingsUpdated", listener);
    const { user } = await renderSettings();

    await chooseDarkTheme(user);
    expect(screen.getByText(/1 changes/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^save$/i }));

    await waitFor(() => expect(window.alert).toHaveBeenCalledWith("✅ Settings saved."));
    expect(saved).toEqual([
      { category: "GENERAL", subcategory: "THEME", field: "appearance", body: { value: "dark", email: USER_EMAIL } },
    ]);
    expect(listener).toHaveBeenCalledTimes(1);
    window.removeEventListener("settingsUpdated", listener);
  });

  it("alerts when saving fails", async () => {
    useSettingsApi({ saveSucceeds: false });
    const { user } = await renderSettings();

    await chooseDarkTheme(user);
    await user.click(screen.getByRole("button", { name: /^save$/i }));

    await waitFor(() =>
      expect(window.alert).toHaveBeenCalledWith(expect.stringContaining("❌ Failed to save settings"))
    );
  });

  it("discards pending changes on cancel", async () => {
    useSettingsApi();
    const { user } = await renderSettings();

    await chooseDarkTheme(user);
    await user.click(screen.getByRole("button", { name: /^cancel$/i }));

    expect(screen.queryByText(/1 changes/)).not.toBeInTheDocument();
    expect(screen.getByLabelText(/light mode/i)).toBeChecked();
  });

  it("displays detected processors and local LLM runtimes in AI Runtime", async () => {
    useSettingsApi();
    server.use(
      http.get(`${API}/runtime-info`, () =>
        HttpResponse.json({
          llm_config: { provider: "auto", model: "", base_url: "", non_thinking: true },
          genie_npu: { available: false, bundle_dir: "C:/Genie" },
          local_servers: {
            ollama: { available: true, models: ["qwen2.5:7b", "qwen3:4b"] },
            foundry_local: { available: false, models: [] },
          },
          onnx_runtime: {
            installed: true,
            available_providers: ["QNNExecutionProvider", "CPUExecutionProvider"],
            selected_priority: ["QNNExecutionProvider", "CPUExecutionProvider"],
          },
          torch_accelerators: { cuda: false, mps: false },
        })
      )
    );

    const { user } = await renderSettings();
    await user.click(screen.getByText("AI Runtime"));

    expect(await screen.findByText(/QNNExecutionProvider → CPUExecutionProvider/)).toBeInTheDocument();
    expect(screen.getByText(/Available \(2 models\)/)).toBeInTheDocument();
  });

  it("applies runtime configuration via PUT /api/runtime-config", async () => {
    useSettingsApi();
    const runtimeSaves = [];
    server.use(
      http.get(`${API}/runtime-info`, () =>
        HttpResponse.json({
          llm_config: { provider: "auto", model: "", base_url: "", non_thinking: true },
          genie_npu: { available: false, bundle_dir: "" },
          local_servers: { ollama: { available: true, models: ["qwen2.5:7b"] } },
          onnx_runtime: { installed: false, available_providers: [], selected_priority: ["CPUExecutionProvider"] },
          torch_accelerators: { cuda: false, mps: false },
        })
      ),
      http.put(`${API}/runtime-config`, async ({ request }) => {
        const body = await request.json();
        runtimeSaves.push(body);
        return HttpResponse.json({ success: true });
      })
    );

    const { user } = await renderSettings();
    await user.click(screen.getByText("AI Runtime"));
    await screen.findByLabelText("Provider");

    await user.selectOptions(screen.getByLabelText("Provider"), "ollama");
    await user.type(screen.getByLabelText("Model"), "qwen2.5:7b");
    await user.click(screen.getByRole("button", { name: /apply runtime/i }));

    expect(await screen.findByText("AI runtime configuration applied.")).toBeInTheDocument();
    expect(runtimeSaves).toEqual([
      { provider: "ollama", model: "qwen2.5:7b", base_url: "", non_thinking: true },
    ]);
  });

  it("fetches provider models into the Detected Models dropdown and fills Model on selection", async () => {
    useSettingsApi();
    server.use(
      http.get(`${API}/runtime-info`, () =>
        HttpResponse.json({
          llm_config: { provider: "auto", model: "", base_url: "", non_thinking: true },
          genie_npu: { available: false, bundle_dir: "" },
          local_servers: {},
          onnx_runtime: { installed: false, available_providers: [], selected_priority: ["CPUExecutionProvider"] },
          torch_accelerators: { cuda: false, mps: false },
        })
      ),
      http.get(`${API}/runtime-models`, ({ request }) => {
        const url = new URL(request.url);
        const provider = url.searchParams.get("provider");
        if (provider === "llamacpp") {
          return HttpResponse.json({
            success: true,
            provider: "llamacpp",
            available: true,
            models: ["phi4-mini-q4.gguf", "qwen2.5-7b-q4.gguf"],
          });
        }
        return HttpResponse.json({ success: true, provider, available: false, models: [] });
      })
    );

    const { user } = await renderSettings();
    await user.click(screen.getByText("AI Runtime"));
    await screen.findByLabelText("Provider");

    await user.selectOptions(screen.getByLabelText("Provider"), "llamacpp");
    await screen.findByRole("option", { name: "phi4-mini-q4.gguf" });
    await user.selectOptions(screen.getByLabelText("Detected Models"), "phi4-mini-q4.gguf");

    expect(screen.getByLabelText("Model")).toHaveValue("phi4-mini-q4.gguf");
  });

  it("tests the runtime connection via POST /api/runtime-test and renders latency", async () => {
    useSettingsApi();
    const testRequests = [];
    server.use(
      http.get(`${API}/runtime-info`, () =>
        HttpResponse.json({
          llm_config: { provider: "ollama", model: "phi4-mini", base_url: "", non_thinking: true },
          genie_npu: { available: false, bundle_dir: "" },
          local_servers: { ollama: { available: true, models: ["phi4-mini"] } },
          onnx_runtime: { installed: false, available_providers: [], selected_priority: ["CPUExecutionProvider"] },
          torch_accelerators: { cuda: false, mps: false },
        })
      ),
      http.post(`${API}/runtime-test`, async ({ request }) => {
        testRequests.push(await request.json());
        return HttpResponse.json({
          success: true,
          provider: "ollama",
          model: "phi4-mini",
          latency_ms: 312,
          reply: "OK",
        });
      })
    );

    const { user } = await renderSettings();
    await user.click(screen.getByText("AI Runtime"));
    await screen.findByRole("button", { name: /test connection/i });

    await user.click(screen.getByRole("button", { name: /test connection/i }));

    expect(await screen.findByText(/Connected: ollama \/ phi4-mini \(312 ms\) — OK/)).toBeInTheDocument();
    expect(testRequests).toEqual([
      { provider: "ollama", model: "phi4-mini", base_url: "", non_thinking: true },
    ]);
  });

  it("handles runtime-models, runtime-test 503, and runtime-config save failures gracefully", async () => {
    useSettingsApi();
    server.use(
      http.get(`${API}/runtime-info`, () =>
        HttpResponse.json({
          llm_config: { provider: "auto", model: "", base_url: "", non_thinking: true },
          genie_npu: { available: false, bundle_dir: "" },
          local_servers: {},
          onnx_runtime: { installed: false, available_providers: [], selected_priority: ["CPUExecutionProvider"] },
          torch_accelerators: { cuda: false, mps: false },
        })
      ),
      http.get(`${API}/runtime-models`, () =>
        HttpResponse.json({ success: false, error: "Probe failed" }, { status: 503 })
      ),
      http.post(`${API}/runtime-test`, () =>
        HttpResponse.json({ success: false, error: "Connection refused" }, { status: 503 })
      ),
      http.put(`${API}/runtime-config`, () =>
        HttpResponse.json({ success: false, error: "Unsupported provider" }, { status: 400 })
      )
    );

    const { user } = await renderSettings();
    await user.click(screen.getByText("AI Runtime"));
    await screen.findByLabelText("Provider");

    await user.click(screen.getByRole("button", { name: /fetch models/i }));
    await waitFor(() => expect(screen.getByLabelText("Detected Models")).toBeDisabled());
    expect(screen.getByRole("option", { name: /no models detected/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /test connection/i }));
    expect(await screen.findByText(/Connection failed: Connection refused/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /apply runtime/i }));
    expect(await screen.findByText(/Error: Unsupported provider/)).toBeInTheDocument();
  });
});
