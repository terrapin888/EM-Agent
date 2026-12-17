import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Sidebar from "../Sidebar";
import { USER_EMAIL } from "../../test/fixtures";

function renderSidebar(overrides = {}) {
  const props = {
    selectedTag: "Inbox",
    setSelectedTag: vi.fn(),
    onCompose: vi.fn(),
    onLogout: vi.fn(),
    userEmail: USER_EMAIL,
    ...overrides,
  };
  const user = userEvent.setup();
  render(<Sidebar {...props} />);
  return { user, props };
}

describe("Sidebar", () => {
  it("renders every mailbox tag and the current user", () => {
    renderSidebar();

    for (const tag of ["Inbox", "Sent", "Important", "Spam", "Security alerts", "Todos", "AI Chatbot"]) {
      expect(screen.getByText(tag)).toBeInTheDocument();
    }
    expect(screen.getByText(USER_EMAIL)).toBeInTheDocument();
  });

  it("selects a tag when it is clicked", async () => {
    const { user, props } = renderSidebar();

    await user.click(screen.getByText("Todos"));

    expect(props.setSelectedTag).toHaveBeenCalledWith("Todos");
  });

  it("starts composing from the Compose button", async () => {
    const { user, props } = renderSidebar();

    await user.click(screen.getByRole("button", { name: /compose/i }));

    expect(props.onCompose).toHaveBeenCalledTimes(1);
  });

  it("logs out only after the user confirms", async () => {
    const { user, props } = renderSidebar();

    window.confirm.mockReturnValueOnce(false);
    await user.click(screen.getByRole("button", { name: /logout/i }));
    expect(props.onLogout).not.toHaveBeenCalled();

    window.confirm.mockReturnValueOnce(true);
    await user.click(screen.getByRole("button", { name: /logout/i }));
    expect(props.onLogout).toHaveBeenCalledTimes(1);
  });
});
