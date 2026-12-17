import { defineConfig, devices } from "@playwright/test";

const isCI = !!process.env.CI;
const python = process.env.PYTHON ?? "python";

export default defineConfig({
  testDir: "./e2e",
  // Journeys share one backend process; each test logs in as its own user to stay isolated.
  workers: 1,
  retries: isCI ? 1 : 0,
  reporter: isCI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://localhost:5173",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `${python} e2e/mock_backend.py`,
      url: "http://localhost:5001/api/e2e/health",
      reuseExistingServer: !isCI,
      timeout: 120_000,
    },
    {
      command: "npm run dev -- --port 5173 --strictPort",
      url: "http://localhost:5173",
      reuseExistingServer: !isCI,
      timeout: 120_000,
    },
  ],
});
