import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LanguageProvider } from "../contexts/LanguageContext";

// Render inside the same providers main.jsx uses, and return a user-event instance.
export function renderWithProviders(ui) {
  const user = userEvent.setup();
  return { user, ...render(<LanguageProvider>{ui}</LanguageProvider>) };
}
