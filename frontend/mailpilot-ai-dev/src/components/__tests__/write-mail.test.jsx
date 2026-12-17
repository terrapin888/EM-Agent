import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import WriteMail from "../WriteMail";
import { API, server } from "../../test/server";
import { renderWithProviders } from "../../test/render";
import { APP_PASSWORD, USER_EMAIL } from "../../test/fixtures";

function renderWriteMail(selectedEmail = null) {
  const onBack = vi.fn();
  const utils = renderWithProviders(
    <WriteMail onBack={onBack} email={USER_EMAIL} appPassword={APP_PASSWORD} selectedEmail={selectedEmail} />
  );
  return { onBack, ...utils };
}

async function fillAndSend(user) {
  await user.type(screen.getByPlaceholderText("To"), "bob@example.com");
  await user.type(screen.getByPlaceholderText("Subject"), "Hello");
  await user.type(screen.getByPlaceholderText("Body"), "Hi Bob");
  await user.click(screen.getByRole("button", { name: /send/i }));
}

describe("WriteMail", () => {
  it("requires recipient, subject and body", async () => {
    let requested = false;
    server.use(http.post(`${API}/send`, () => { requested = true; return HttpResponse.json({}); }));
    const { user } = renderWriteMail();

    await user.click(screen.getByRole("button", { name: /send/i }));

    expect(window.alert).toHaveBeenCalledWith("Please fill in all fields.");
    expect(requested).toBe(false);
  });

  it("sends the mail and returns to the previous screen", async () => {
    let payload;
    server.use(
      http.post(`${API}/send`, async ({ request }) => {
        payload = await request.json();
        return HttpResponse.json({ message: "✅ Mail sent successfully" });
      })
    );
    const { user, onBack } = renderWriteMail();

    await fillAndSend(user);

    await waitFor(() => expect(onBack).toHaveBeenCalledTimes(1));
    expect(payload).toMatchObject({
      email: USER_EMAIL,
      app_password: APP_PASSWORD,
      to: "bob@example.com",
      subject: "Hello",
      body: "Hi Bob",
    });
    expect(window.alert).toHaveBeenCalledWith("✅ Mail sent successfully.");
  });

  it("alerts and stays on the screen when the server fails", async () => {
    server.use(http.post(`${API}/send`, () => HttpResponse.json({ error: "SMTP down" }, { status: 500 })));
    const { user, onBack } = renderWriteMail();

    await fillAndSend(user);

    await waitFor(() => expect(window.alert).toHaveBeenCalledWith("❗Mail send failed: SMTP down"));
    expect(onBack).not.toHaveBeenCalled();
  });

  it("tells the user to log in again on 401", async () => {
    server.use(http.post(`${API}/send`, () => HttpResponse.json({ error: "Login required." }, { status: 401 })));
    const { user, onBack } = renderWriteMail();

    await fillAndSend(user);

    await waitFor(() =>
      expect(window.alert).toHaveBeenCalledWith("❗ Your login session has expired. Please log in again.")
    );
    expect(onBack).not.toHaveBeenCalled();
  });

  it("prefills the form when replying", async () => {
    renderWriteMail({ to: "alice@example.com", subject: "RE: Project meeting", body: "> original" });

    expect(await screen.findByDisplayValue("alice@example.com")).toBeInTheDocument();
    expect(screen.getByDisplayValue("RE: Project meeting")).toBeInTheDocument();
    expect(screen.getByPlaceholderText("Body")).toHaveValue("> original");
  });
});
