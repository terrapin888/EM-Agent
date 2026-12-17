import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import TodoDashboard from "../TodoDashboard";
import { API, server } from "../../test/server";
import { renderWithProviders } from "../../test/render";
import { APP_PASSWORD, USER_EMAIL, todos } from "../../test/fixtures";

// In-memory todo store so GET reflects POST/PUT/DELETE like the real backend.
function useTodoStore(initial = todos) {
  const store = { items: initial.map((t) => ({ ...t })), requests: [] };
  server.use(
    http.get(`${API}/todos`, () =>
      HttpResponse.json({ success: true, todos: store.items, total_count: store.items.length })
    ),
    http.post(`${API}/todos`, async ({ request }) => {
      const body = await request.json();
      store.requests.push({ method: "POST", body });
      store.items.push({ ...body, id: 999, source_email: { from: "manual" } });
      return HttpResponse.json({ success: true, message: "Todo added." });
    }),
    http.put(`${API}/todos`, async ({ request }) => {
      const body = await request.json();
      store.requests.push({ method: "PUT", body });
      return HttpResponse.json({ success: true, message: "Todo updated." });
    }),
    http.delete(`${API}/todos`, async ({ request }) => {
      const body = await request.json();
      store.requests.push({ method: "DELETE", body });
      store.items = store.items.filter((t) => t.id !== body.id);
      return HttpResponse.json({ success: true, message: "Todo deleted." });
    })
  );
  return store;
}

function renderDashboard() {
  return renderWithProviders(<TodoDashboard email={USER_EMAIL} appPassword={APP_PASSWORD} />);
}

function todoItem(title) {
  return screen.getByRole("heading", { name: title }).closest(".todo-item");
}

describe("TodoDashboard", () => {
  it("loads and lists the user's todos", async () => {
    useTodoStore();
    renderDashboard();

    expect(await screen.findByRole("heading", { name: "Project meeting" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Review design document" })).toBeInTheDocument();
  });

  it("adds a todo and reloads the list", async () => {
    const store = useTodoStore();
    const { user } = renderDashboard();
    await screen.findByRole("heading", { name: "Project meeting" });

    await user.click(screen.getByRole("button", { name: /add todo/i }));
    await user.type(screen.getByPlaceholderText("Enter a todo..."), "Book a meeting room");
    await user.click(screen.getByRole("button", { name: /^✅ add$/i }));

    expect(await screen.findByRole("heading", { name: "Book a meeting room" })).toBeInTheDocument();
    expect(store.requests[0]).toMatchObject({
      method: "POST",
      body: { email: USER_EMAIL, title: "Book a meeting room", status: "pending" },
    });
  });

  it("marks a todo as completed", async () => {
    const store = useTodoStore();
    const { user } = renderDashboard();
    await screen.findByRole("heading", { name: "Project meeting" });

    const checkbox = within(todoItem("Project meeting")).getByRole("checkbox");
    await user.click(checkbox);

    await waitFor(() => expect(checkbox).toBeChecked());
    expect(store.requests[0]).toMatchObject({
      method: "PUT",
      body: { id: 101, status: "completed", email: USER_EMAIL },
    });
  });

  it("deletes a todo", async () => {
    const store = useTodoStore();
    const { user } = renderDashboard();
    await screen.findByRole("heading", { name: "Review design document" });

    await user.click(within(todoItem("Review design document")).getByTitle("Delete todo"));

    await waitFor(() =>
      expect(screen.queryByRole("heading", { name: "Review design document" })).not.toBeInTheDocument()
    );
    expect(store.requests[0]).toMatchObject({ method: "DELETE", body: { id: 102, email: USER_EMAIL } });
  });

  it("shows an error when the list cannot be loaded", async () => {
    server.use(http.get(`${API}/todos`, () => HttpResponse.json({ error: "DB error" }, { status: 500 })));
    renderDashboard();

    expect(await screen.findByText(/Failed to load todo list: DB error/)).toBeInTheDocument();
  });
});
