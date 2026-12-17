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
});
