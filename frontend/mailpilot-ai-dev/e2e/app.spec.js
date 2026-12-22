// Critical user journeys against the real frontend + real Flask backend (external boundaries mocked).
import { expect, test } from "@playwright/test";

const BACKEND = "http://localhost:5001";

let dialogs;
let userEmail;

test.beforeEach(async ({ page }, testInfo) => {
  // A fresh user per test keeps DB rows (mails, todos, settings) isolated.
  userEmail = `e2e-${testInfo.title.replace(/\W+/g, "-").toLowerCase()}-${Date.now()}@example.com`;
  dialogs = [];
  page.on("dialog", async (dialog) => {
    dialogs.push(dialog.message());
    await dialog.accept();
  });
});

async function login(page) {
  await page.goto("/");
  await page.getByPlaceholder("Email address").fill(userEmail);
  await page.getByPlaceholder("App password").fill("e2e-app-password");
  await page.getByRole("button", { name: /log in/i }).click();
  await expect(page.locator(".mail-list")).toContainText("Project meeting tomorrow");
}

const sidebarTag = (page, name) => page.locator(".sidebar").getByText(name, { exact: true });
const listedSubjects = (page) => page.locator(".mail-list .mail-subject");

test("J1: login shows the inbox and tags filter mail", async ({ page }) => {
  await login(page);

  await expect(listedSubjects(page)).toHaveCount(2);
  await expect(listedSubjects(page).nth(0)).toContainText("Project meeting tomorrow");
  await expect(listedSubjects(page).nth(1)).toContainText("Limited time offer");

  await sidebarTag(page, "Sent").click();
  await expect(listedSubjects(page)).toHaveCount(1);
  await expect(listedSubjects(page)).toContainText("Quarterly report draft");

  await sidebarTag(page, "Important").click();
  await expect(listedSubjects(page)).toHaveCount(1);
  await expect(listedSubjects(page)).toContainText("Project meeting tomorrow");

  await sidebarTag(page, "Spam").click();
  await expect(listedSubjects(page)).toHaveCount(1);
  await expect(listedSubjects(page)).toContainText("Limited time offer");
});

test("J2: open a mail, reply and send", async ({ page, request }) => {
  await login(page);

  await listedSubjects(page).filter({ hasText: "Project meeting tomorrow" }).click();
  await expect(page.locator(".mail-body")).toContainText("project meeting tomorrow at 3 PM");

  await page.getByRole("button", { name: /^reply$/i }).click();
  await expect(page.getByPlaceholder("To")).toHaveValue("alice@example.com");
  await expect(page.getByPlaceholder("Subject")).toHaveValue("RE: Project meeting tomorrow");

  await page.getByRole("button", { name: /send/i }).click();
  await expect.poll(() => dialogs).toContain("✅ Mail sent successfully.");

  const sentLog = await (await request.get(`${BACKEND}/api/e2e/sent-log`)).json();
  expect(sentLog.sent).toContainEqual(
    expect.objectContaining({ from: userEmail, to: "alice@example.com", subject: "RE: Project meeting tomorrow" })
  );
});

test("J3: todos extracted from mail can be added to and completed", async ({ page }) => {
  await login(page);

  await sidebarTag(page, "Todos").click();
  // Extracted by the real TodoService from the meeting mail.
  await expect(page.locator(".todo-title", { hasText: "Project meeting tomorrow" })).toBeVisible();

  await page.getByRole("button", { name: /add todo/i }).click();
  await page.getByPlaceholder("Enter a todo...").fill("Book a meeting room");
  await page.getByRole("button", { name: /^✅ add$/i }).click();

  const newTodo = page.locator(".todo-item", { has: page.locator(".todo-title", { hasText: "Book a meeting room" }) });
  await expect(newTodo).toBeVisible();
  // The checkbox is controlled and only flips after the PUT succeeds, so click and wait.
  await newTodo.getByRole("checkbox").click();
  await expect(newTodo.getByRole("checkbox")).toBeChecked();

  // Completion is persisted: log in again and the todo is still completed.
  await page.reload();
  await login(page);
  await sidebarTag(page, "Todos").click();
  await expect(newTodo.getByRole("checkbox")).toBeChecked();
});

test("J4: switching to dark mode is applied and persisted", async ({ page }) => {
  await login(page);

  await page.getByRole("button", { name: /⚙️/ }).click();
  await page.locator(".settings-sidebar").getByText("Theme", { exact: true }).click();
  await page.getByLabel(/dark mode/i).check();
  await page.getByRole("button", { name: /^save$/i }).click();

  await expect.poll(() => dialogs).toContain("✅ Settings saved.");
  await expect(page.locator("html")).toHaveClass(/dark-theme/);

  await page.getByRole("button", { name: "✕" }).click();
  await page.getByRole("button", { name: /⚙️/ }).click();
  await page.locator(".settings-sidebar").getByText("Theme", { exact: true }).click();
  await expect(page.getByLabel(/dark mode/i)).toBeChecked();
});

test("J5: chatbot answers a question", async ({ page }) => {
  await login(page);

  await sidebarTag(page, "AI Chatbot").click();
  await page.getByPlaceholder(/how can i help you/i).fill("How many mails today?");
  await page.keyboard.press("Enter");

  await expect(page.getByText("E2E bot reply: How many mails today?")).toBeVisible();
});

test("J6: mail detail shows 0ms signals and AI Runtime persists config and handles offline test", async ({ page, request }) => {
  const pageErrors = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  await login(page);

  await listedSubjects(page).filter({ hasText: "Project meeting tomorrow" }).click();
  await expect(page.locator(".signal-badge.attachment")).toContainText("Attachment mentioned");

  try {
    await page.getByRole("button", { name: /⚙️/ }).click();
    await page.locator(".settings-sidebar").getByText("AI Runtime", { exact: true }).click();
    await expect(page.getByText("Detected Processors & Runtimes")).toBeVisible();

    await page.getByLabel("Provider").selectOption("huggingface");
    await page.getByLabel("Model", { exact: true }).fill("e2e-runtime-model");
    await page.getByRole("button", { name: /apply runtime/i }).click();
    await expect(page.getByText("AI runtime configuration applied.")).toBeVisible();

    await page.getByRole("button", { name: "✕" }).click();
    await page.getByRole("button", { name: /⚙️/ }).click();
    await page.locator(".settings-sidebar").getByText("AI Runtime", { exact: true }).click();
    await expect(page.getByLabel("Provider")).toHaveValue("huggingface");
    await expect(page.getByLabel("Model", { exact: true })).toHaveValue("e2e-runtime-model");

    await page.getByRole("button", { name: /test connection/i }).click();
    await expect(page.getByRole("status")).toContainText(/Connection failed:/);
  } finally {
    await request.put(`${BACKEND}/api/runtime-config`, {
      data: { provider: "auto", model: "", base_url: "", non_thinking: true },
    });
  }

  expect(pageErrors).toEqual([]);
});

test("J7: proactive agent drawer shows briefing, creates watch rule, checks alerts, and deletes rule", async ({ page }) => {
  const pageErrors = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  await login(page);

  await page.getByRole("button", { name: /toggle ai agent drawer/i }).click();
  const drawer = page.getByRole("complementary", { name: /proactive ai agent/i });
  await expect(drawer).toBeVisible();
  await expect(drawer).toContainText("Project meeting tomorrow");

  await drawer.getByLabel("New agent rule").fill("Alert when email from alice arrives about meeting");
  await drawer.getByRole("button", { name: /add rule/i }).click();
  await expect(drawer).toContainText("Alert when email from alice arrives about meeting");

  await drawer.getByRole("button", { name: /check rules/i }).click();
  await expect(drawer.getByRole("list", { name: /watch rule alerts/i })).toContainText("Project meeting tomorrow");
  await expect(drawer.getByRole("list", { name: /agent activity timeline/i })).toContainText("Watch alert");
  await expect(page.getByRole("button", { name: /toggle ai agent drawer/i }).locator(".agent-badge-count")).toHaveText("2");

  await drawer.getByRole("button", { name: /delete/i }).click();
  await expect(drawer).toContainText("No active watch or schedule rules yet.");

  await drawer.getByRole("button", { name: /close ai agent drawer/i }).click();
  await expect(drawer).toBeHidden();
  expect(pageErrors).toEqual([]);
});
