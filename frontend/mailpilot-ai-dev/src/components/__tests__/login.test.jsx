import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Login from "../Login";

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
});
