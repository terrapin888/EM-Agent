import { describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import App from "../App";
import { API, server } from "../test/server";
import { renderWithProviders } from "../test/render";
import { APP_PASSWORD, USER_EMAIL, inboxEmails, sentEmails } from "../test/fixtures";

function useMailApi({ summaryStatus = 200 } = {}) {
  const calls = { summary: [], sent: 0 };
  server.use(
    http.post(`${API}/summary`, async ({ request }) => {
      calls.summary.push(await request.json());
      return summaryStatus === 200
        ? HttpResponse.json({ emails: inboxEmails })
        : HttpResponse.json({ error: "Login required." }, { status: summaryStatus });
    }),
    http.post(`${API}/emails/sent`, () => {
      calls.sent += 1;
      return HttpResponse.json({ emails: sentEmails });
    })
  );
  return calls;
}

function renderApp() {
  const utils = renderWithProviders(<App email={USER_EMAIL} appPassword={APP_PASSWORD} onLogout={vi.fn()} />);
  const sidebar = utils.container.querySelector(".sidebar");
  const mailList = () => utils.container.querySelector(".mail-list");
  const clickTag = (name) => utils.user.click(within(sidebar).getByText(name, { exact: true }));
  const listedSubjects = () =>
    Array.from(mailList()?.querySelectorAll(".mail-subject") ?? []).map((el) => el.firstChild.textContent);
  return { ...utils, clickTag, listedSubjects };
}

describe("App mail flow", () => {
  it("fetches inbox and sent mail after login and lists the inbox", async () => {
    const calls = useMailApi();
    const { listedSubjects } = renderApp();

    await waitFor(() => expect(listedSubjects()).toEqual(["Project meeting tomorrow", "Limited time offer"]));
    expect(calls.sent).toBe(1);
    expect(calls.summary[0]).toMatchObject({ email: USER_EMAIL, app_password: APP_PASSWORD });
  });

  it("filters mails by sidebar tag", async () => {
    useMailApi();
    const { clickTag, listedSubjects } = renderApp();
    await waitFor(() => expect(listedSubjects()).toHaveLength(2));

    await clickTag("Sent");
    expect(listedSubjects()).toEqual(["Quarterly report draft"]);

    await clickTag("Important");
    expect(listedSubjects()).toEqual(["Project meeting tomorrow"]);

    await clickTag("Spam");
    expect(listedSubjects()).toEqual(["Limited time offer"]);

    await clickTag("Inbox");
    expect(listedSubjects()).toEqual(["Project meeting tomorrow", "Limited time offer"]);
  });

  it("filters mails by the search box", async () => {
    useMailApi();
    const { user, listedSubjects } = renderApp();
    await waitFor(() => expect(listedSubjects()).toHaveLength(2));

    await user.type(screen.getByPlaceholderText(/search mail/i), "shop");

    expect(listedSubjects()).toEqual(["Limited time offer"]);
  });

  it("opens a mail and goes back to the list", async () => {
    useMailApi();
    const { user, listedSubjects } = renderApp();
    await waitFor(() => expect(listedSubjects()).toHaveLength(2));

    await user.click(screen.getAllByText("Project meeting tomorrow")[0]);

    expect(screen.getByText("We have a project meeting tomorrow at 3 PM.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^reply$/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^back$/i }));
    expect(listedSubjects()).toHaveLength(2);
  });

  it("requests mail again when refresh is clicked", async () => {
    const calls = useMailApi();
    const { user, listedSubjects } = renderApp();
    await waitFor(() => expect(listedSubjects()).toHaveLength(2));

    await user.click(screen.getByRole("button", { name: /🔄/ }));

    await waitFor(() => expect(calls.summary).toHaveLength(2));
  });

  it("shows a session-expired error when the inbox request returns 401", async () => {
    useMailApi({ summaryStatus: 401 });
    renderApp();

    expect(await screen.findByText(/Your login session has expired/)).toBeInTheDocument();
  });

  it("displays sent mail immediately and shows loading status while inbox syncs", async () => {
    let resolveInbox;
    const inboxPromise = new Promise((resolve) => {
      resolveInbox = resolve;
    });
    server.use(
      http.post(`${API}/emails/sent`, () => HttpResponse.json({ emails: sentEmails })),
      http.post(`${API}/summary`, async () => {
        await inboxPromise;
        return HttpResponse.json({ emails: inboxEmails });
      })
    );

    const { clickTag, listedSubjects } = renderApp();

    // While inbox is still summarizing, status banner is visible
    expect(await screen.findByRole("status")).toHaveTextContent(/Syncing & summarizing inbox/i);

    // Sent mail is already available before inbox finishes
    await clickTag("Sent");
    await waitFor(() => expect(listedSubjects()).toEqual(["Quarterly report draft"]));

    // Once inbox resolves, all inbox mails are merged cleanly (not dropped!)
    resolveInbox();
    await clickTag("Inbox");
    await waitFor(() => expect(listedSubjects()).toEqual(["Project meeting tomorrow", "Limited time offer"]));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("streams inbox emails progressively when backend responds with NDJSON", async () => {
    const encoder = new TextEncoder();
    const lines = [
      JSON.stringify({ event: "start", total: 2 }) + "\n",
      JSON.stringify({ event: "email", index: 1, total: 2, email: inboxEmails[0] }) + "\n",
      JSON.stringify({ event: "email", index: 2, total: 2, email: inboxEmails[1] }) + "\n",
      JSON.stringify({ event: "done", total: 2 }) + "\n",
    ];
    server.use(
      http.post(`${API}/emails/sent`, () => HttpResponse.json({ emails: sentEmails })),
      http.post(`${API}/summary`, () => {
        const stream = new ReadableStream({
          start(controller) {
            for (const line of lines) controller.enqueue(encoder.encode(line));
            controller.close();
          },
        });
        return new HttpResponse(stream, {
          status: 200,
          headers: { "Content-Type": "application/x-ndjson" },
        });
      })
    );

    const { listedSubjects } = renderApp();
    await waitFor(() => expect(listedSubjects()).toEqual(["Project meeting tomorrow", "Limited time offer"]));
  });
});
