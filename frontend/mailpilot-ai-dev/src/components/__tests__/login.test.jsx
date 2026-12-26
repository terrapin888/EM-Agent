import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import Login from "../Login";
import { API, server } from "../../test/server";

describe("Login", () => {
  it("submits the entered credentials to onLogin", async () => {
    const user = userEvent.setup();
    const onLogin = vi.fn().mockResolvedValue(true);
    render(<Login onLogin={onLogin} />);

    await user.type(screen.getByPlaceholderText("Email address"), "tester@example.com");
    await user.type(screen.getByPlaceholderText("App password"), "abcd efgh ijkl mnop");
    await user.click(screen.getByRole("button", { name: /log in/i }));

    expect(onLogin).toHaveBeenCalledTimes(1);
    expect(onLogin).toHaveBeenCalledWith("tester@example.com", "abcd efgh ijkl mnop");
  });

  it("blocks submission and alerts when fields are empty", async () => {
    const user = userEvent.setup();
    const onLogin = vi.fn();
    render(<Login onLogin={onLogin} />);

    await user.click(screen.getByRole("button", { name: /log in/i }));

    expect(window.alert).toHaveBeenCalledWith("Please enter your email and password.");
    expect(onLogin).not.toHaveBeenCalled();
  });

  it("disables the form while login is pending", async () => {
    const user = userEvent.setup();
    const onLogin = vi.fn(() => new Promise(() => {})); // never resolves
    render(<Login onLogin={onLogin} />);

    await user.type(screen.getByPlaceholderText("Email address"), "tester@example.com");
    await user.type(screen.getByPlaceholderText("App password"), "secret");
    await user.click(screen.getByRole("button", { name: /log in/i }));

    expect(await screen.findByRole("button", { name: /logging in/i })).toBeDisabled();
    expect(screen.getByPlaceholderText("Email address")).toBeDisabled();
    expect(screen.getByPlaceholderText("App password")).toBeDisabled();
  });

  it("shows setup guidance when Google OAuth2 is clicked before server credentials are set", async () => {
    server.use(
      http.get(`${API}/auth/google/status`, () =>
        HttpResponse.json({ success: true, configured: false })
      )
    );
    const user = userEvent.setup();
    render(<Login onLogin={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: /sign in with google/i }));
    expect(await screen.findByRole("status")).toHaveTextContent(/GOOGLE_OAUTH_CLIENT_ID/i);
  });

  it("supports custom corporate IMAP/SMTP server login options", async () => {
    const user = userEvent.setup();
    const onLogin = vi.fn().mockResolvedValue(true);
    render(<Login onLogin={onLogin} />);

    await user.selectOptions(screen.getByLabelText("Mail provider"), "custom");
    await user.type(screen.getByPlaceholderText(/IMAP host/i), "imap.corp.local");
    await user.type(screen.getByPlaceholderText(/SMTP host/i), "smtp.corp.local");
    await user.type(screen.getByPlaceholderText("Email address"), "buyer@corp.local");
    await user.type(screen.getByPlaceholderText("App password"), "corp-pw");
    await user.click(screen.getByRole("button", { name: /log in/i }));

    expect(onLogin).toHaveBeenCalledWith("buyer@corp.local", "corp-pw", {
      mail_provider: "custom",
      imap_host: "imap.corp.local",
      imap_port: 993,
      smtp_host: "smtp.corp.local",
      smtp_port: 587,
      smtp_starttls: true,
    });
  });
});
