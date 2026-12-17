import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import Chatbot from "../Chatbot";
import { API, server } from "../../test/server";
import { renderWithProviders } from "../../test/render";
import { APP_PASSWORD, USER_EMAIL } from "../../test/fixtures";

function renderChatbot() {
  return renderWithProviders(<Chatbot email={USER_EMAIL} appPassword={APP_PASSWORD} />);
}

const input = () => screen.getByPlaceholderText(/how can i help you/i);
const sendButton = () => screen.getByRole("button", { name: "📤" });

describe("Chatbot", () => {
  it("sends the question and shows the bot reply", async () => {
    let body;
    server.use(
      http.post(`${API}/chatbot`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ response: "You received 3 mails today.", action: "email_statistics", confidence: 0.9 });
      })
    );
    const { user } = renderChatbot();

    await user.type(input(), "How many mails today?");
    await user.click(sendButton());

    expect(await screen.findByText("You received 3 mails today.")).toBeInTheDocument();
    expect(screen.getByText("How many mails today?")).toBeInTheDocument();
    expect(body).toMatchObject({ email: USER_EMAIL, app_password: APP_PASSWORD, user_input: "How many mails today?" });
  });

  it("sends with the Enter key", async () => {
    server.use(http.post(`${API}/chatbot`, () => HttpResponse.json({ response: "Hello!", action: "unknown" })));
    const { user } = renderChatbot();

    await user.type(input(), "hi{Enter}");

    expect(await screen.findByText("Hello!")).toBeInTheDocument();
  });

  it("disables sending for an empty message", () => {
    renderChatbot();

    expect(sendButton()).toBeDisabled();
  });

  it("shows a fallback message when the server fails", async () => {
    server.use(http.post(`${API}/chatbot`, () => HttpResponse.json({ error: "boom" }, { status: 500 })));
    const { user } = renderChatbot();

    await user.type(input(), "find mails about the meeting{Enter}");

    expect(await screen.findByText("Sorry, there is a problem connecting to the server.")).toBeInTheDocument();
  });

  it("asks the user to log in again on 401", async () => {
    server.use(http.post(`${API}/chatbot`, () => HttpResponse.json({ error: "Login required." }, { status: 401 })));
    const { user } = renderChatbot();

    await user.type(input(), "hello{Enter}");

    expect(await screen.findByText("Your login session has expired. Please log in again.")).toBeInTheDocument();
  });

  it("notifies other components after a successful settings change", async () => {
    server.use(
      http.post(`${API}/chatbot`, () =>
        HttpResponse.json({ response: "✅ Theme changed to Dark mode! 🎨", action: "settings_control" })
      )
    );
    const listener = vi.fn();
    window.addEventListener("settingsUpdated", listener);
    const { user } = renderChatbot();

    await user.type(input(), "switch to dark mode{Enter}");

    await waitFor(() => expect(listener).toHaveBeenCalledTimes(1));
    window.removeEventListener("settingsUpdated", listener);
  });
});
