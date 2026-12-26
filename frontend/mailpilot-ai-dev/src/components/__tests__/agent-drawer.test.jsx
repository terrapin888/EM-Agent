import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import AgentDrawer from "../AgentDrawer";
import { API, server } from "../../test/server";
import { renderWithProviders } from "../../test/render";
import { APP_PASSWORD, USER_EMAIL } from "../../test/fixtures";

describe("AgentDrawer", () => {
  it("loads briefing, categories, and issues when opened", async () => {
    server.use(
      http.get(`${API}/agent/briefing`, () =>
        HttpResponse.json({
          success: true,
          briefing: {
            headline: "2 issue(s) need your attention today.",
            categories: { important: 1, spam: 1 },
            issues: [
              { type: "urgent_mail", title: "Revised Quote #409", detail: "Amount changed: €2,400 -> €2,100" },
            ],
          },
        })
      )
    );

    renderWithProviders(
      <AgentDrawer
        email={USER_EMAIL}
        appPassword={APP_PASSWORD}
        activeMail={{ subject: "Revised Quote #409", from: "vendor@example.com" }}
        isOpen={true}
        onClose={vi.fn()}
      />
    );

    expect(await screen.findByText("2 issue(s) need your attention today.")).toBeInTheDocument();
    expect(screen.getByText("important: 1")).toBeInTheDocument();
    expect(screen.getByText("Revised Quote #409")).toBeInTheDocument();
    expect(screen.getByText(/Context: Revised Quote #409/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /export csv/i })).toHaveAttribute(
      "href",
      expect.stringContaining("/api/agent/export?")
    );
    expect(screen.getByRole("link", { name: /export excel/i })).toHaveAttribute(
      "href",
      expect.stringContaining("format=xlsx")
    );
  });

  it("adds, pauses, checks, and deletes watch/schedule rules", async () => {
    let rules = [];
    server.use(
      http.get(`${API}/agent/rules`, () => HttpResponse.json({ success: true, rules })),
      http.post(`${API}/agent/rules`, async ({ request }) => {
        const body = await request.json();
        const created = { id: 1, rule_type: "watch", name: body.command, enabled: true };
        rules = [created];
        return HttpResponse.json({ success: true, rule: created }, { status: 201 });
      }),
      http.put(`${API}/agent/rules/1`, async ({ request }) => {
        const body = await request.json();
        const updated = {
          ...rules[0],
          ...(typeof body.enabled === "boolean" ? { enabled: body.enabled } : {}),
          ...(body.command ? { name: body.command } : {}),
        };
        rules = [updated];
        return HttpResponse.json({ success: true, rule: updated });
      }),
      http.delete(`${API}/agent/rules/1`, () => {
        rules = [];
        return HttpResponse.json({ success: true });
      }),
      http.post(`${API}/agent/watch/check`, () =>
        HttpResponse.json({
          success: true,
          count: 1,
          alerts: [{ rule_id: 1, mail_id: "m1", subject: "Quote Update", reason: "keywords matched: quote" }],
        })
      )
    );

    const { user } = renderWithProviders(
      <AgentDrawer email={USER_EMAIL} appPassword={APP_PASSWORD} activeMail={null} isOpen={true} onClose={vi.fn()} />
    );

    await user.type(screen.getByLabelText("New agent rule"), "Alert about quote");
    await user.click(screen.getByRole("button", { name: /add rule/i }));
    expect(await screen.findByText("Alert about quote")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /check rules/i }));
    expect(await screen.findByText("Quote Update")).toBeInTheDocument();
    expect(screen.getByText("keywords matched: quote")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /edit/i }));
    const editInput = screen.getByLabelText("Edit agent rule");
    await user.clear(editInput);
    await user.type(editInput, "Alert about budget");
    await user.click(screen.getByRole("button", { name: /^save$/i }));
    expect(await screen.findByText("Alert about budget")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /pause/i }));
    expect(await screen.findByRole("button", { name: /resume/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /delete/i }));
    await waitFor(() => expect(screen.queryByText("Alert about budget")).not.toBeInTheDocument());
  });

  it("sends contextual quick chat and displays errors when briefing fails", async () => {
    const sentInputs = [];
    server.use(
      http.get(`${API}/agent/briefing`, () =>
        HttpResponse.json({ success: false, error: "Service unavailable" }, { status: 503 })
      ),
      http.post(`${API}/chatbot`, async ({ request }) => {
        const body = await request.json();
        sentInputs.push(body.user_input);
        return HttpResponse.json({ response: "Agent summary ready." });
      })
    );

    const { user } = renderWithProviders(
      <AgentDrawer
        email={USER_EMAIL}
        appPassword={APP_PASSWORD}
        activeMail={{ subject: "Budget Approval", from: "cfo@example.com" }}
        isOpen={true}
        onClose={vi.fn()}
      />
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("Service unavailable");

    await user.type(screen.getByLabelText("Quick agent message"), "Summarize this");
    await user.click(screen.getByRole("button", { name: /^send$/i }));

    expect(await screen.findByText("Agent summary ready.")).toBeInTheDocument();
    expect(sentInputs[0]).toContain('Context mail: "Budget Approval" from cfo@example.com');
  });

  it("requests AI Summary, renders Activity Timeline, and reports issue count", async () => {
    const onIssueCountChange = vi.fn();
    let messages = [
      { id: 1, kind: "watch_alert", content: "Watch alert: Quote updated" },
    ];
    server.use(
      http.get(`${API}/agent/briefing`, ({ request }) => {
        const url = new URL(request.url);
        const useLlm = url.searchParams.get("use_llm") === "true";
        if (useLlm) {
          messages = [...messages, { id: 2, kind: "briefing", content: "AI briefing executive summary." }];
        }
        return HttpResponse.json({
          success: true,
          briefing: {
            headline: "1 issue(s) need your attention today.",
            summary_text: useLlm ? "AI briefing executive summary." : "Deterministic headline",
            llm_used: useLlm,
            categories: { important: 1 },
            issues: [{ type: "urgent_mail", title: "Sign today", detail: "Urgent keyword" }],
          },
        });
      }),
      http.get(`${API}/agent/messages`, () => HttpResponse.json({ success: true, messages }))
    );

    const { user } = renderWithProviders(
      <AgentDrawer
        email={USER_EMAIL}
        appPassword={APP_PASSWORD}
        activeMail={null}
        isOpen={true}
        onClose={vi.fn()}
        onIssueCountChange={onIssueCountChange}
      />
    );

    expect(await screen.findByText("Watch alert: Quote updated")).toBeInTheDocument();
    expect(onIssueCountChange).toHaveBeenCalledWith(1);

    await user.click(screen.getByRole("button", { name: /ai summary/i }));
    expect(await screen.findAllByText("AI briefing executive summary.")).not.toHaveLength(0);
  });

  it("enables desktop alerts and dispatches a Notification when watch rules match", async () => {
    const originalNotification = window.Notification;
    window.localStorage.clear();
    const sent = [];
    class FakeNotification {
      static permission = "default";
      static requestPermission = vi.fn(async () => {
        FakeNotification.permission = "granted";
        return "granted";
      });
      constructor(title, opts) {
        sent.push({ title, opts });
      }
    }
    window.Notification = FakeNotification;

    server.use(
      http.post(`${API}/agent/watch/check`, () =>
        HttpResponse.json({
          success: true,
          count: 1,
          alerts: [
            { rule_id: 7, mail_id: "m-7", subject: "Urgent Invoice", reason: "amount changed" },
          ],
        })
      )
    );

    try {
      const { user } = renderWithProviders(
        <AgentDrawer
          email={USER_EMAIL}
          appPassword={APP_PASSWORD}
          activeMail={null}
          isOpen={true}
          onClose={vi.fn()}
        />
      );

      await user.click(screen.getByRole("button", { name: /alerts off/i }));
      expect(await screen.findByRole("button", { name: /alerts on/i })).toBeInTheDocument();

      await user.click(screen.getByRole("button", { name: /check rules/i }));
      expect(await screen.findByText("Urgent Invoice")).toBeInTheDocument();
      expect(sent.some((n) => n.title.includes("Watch Alert"))).toBe(true);
    } finally {
      window.localStorage.clear();
      if (originalNotification === undefined) {
        delete window.Notification;
      } else {
        window.Notification = originalNotification;
      }
    }
  });

  it("hydrates persisted multi-turn chat and triggers 1-click Todo, Rule, and Reply Draft actions", async () => {
    const persisted = [];
    const createdTodos = [];
    const createdRules = [];
    const onOpenReplyDraft = vi.fn();

    server.use(
      http.get(`${API}/agent/messages`, () =>
        HttpResponse.json({
          success: true,
          messages: [
            { id: 10, sender: "user", kind: "chat", content: "Check Q4 invoice" },
            { id: 11, sender: "agent", kind: "chat", content: "Please approve the Q4 invoice by Friday." },
          ],
        })
      ),
      http.post(`${API}/agent/messages`, async ({ request }) => {
        const body = await request.json();
        persisted.push(body);
        return HttpResponse.json({ success: true, message: { id: 12, ...body } }, { status: 201 });
      }),
      http.post(`${API}/chatbot`, () =>
        HttpResponse.json({ response: "Thanks, I approve the Q4 invoice." })
      ),
      http.post(`${API}/todos`, async ({ request }) => {
        const body = await request.json();
        createdTodos.push(body);
        return HttpResponse.json({ success: true, todo: { id: 99, ...body } }, { status: 201 });
      }),
      http.post(`${API}/agent/rules`, async ({ request }) => {
        const body = await request.json();
        createdRules.push(body);
        return HttpResponse.json(
          { success: true, rule: { id: 55, rule_type: "watch", name: body.command, enabled: true } },
          { status: 201 }
        );
      })
    );

    const { user } = renderWithProviders(
      <AgentDrawer
        email={USER_EMAIL}
        appPassword={APP_PASSWORD}
        activeMail={{ id: "m-42", subject: "Q4 Invoice", from: "billing@example.com" }}
        isOpen={true}
        onClose={vi.fn()}
        onOpenReplyDraft={onOpenReplyDraft}
      />
    );

    expect(await screen.findByText("Please approve the Q4 invoice by Friday.")).toBeInTheDocument();

    // Send a follow-up turn and confirm persistence
    await user.type(screen.getByLabelText("Quick agent message"), "Draft approval");
    await user.click(screen.getByRole("button", { name: /^send$/i }));
    expect(await screen.findByText("Thanks, I approve the Q4 invoice.")).toBeInTheDocument();
    await waitFor(() => expect(persisted.length).toBeGreaterThanOrEqual(2));

    // Trigger 1-click actions on the latest agent reply
    const todoButtons = screen.getAllByRole("button", { name: /\+ todo/i });
    await user.click(todoButtons[todoButtons.length - 1]);
    expect(await screen.findByRole("status")).toHaveTextContent(/Saved Todo/i);
    expect(createdTodos[0]).toMatchObject({ email: USER_EMAIL, mail_id: "m-42" });

    const ruleButtons = screen.getAllByRole("button", { name: /save rule/i });
    await user.click(ruleButtons[ruleButtons.length - 1]);
    await waitFor(() => expect(createdRules).toHaveLength(1));

    const replyButtons = screen.getAllByRole("button", { name: /reply draft/i });
    await user.click(replyButtons[replyButtons.length - 1]);
    expect(onOpenReplyDraft).toHaveBeenCalledWith({
      to: "billing@example.com",
      subject: "Re: Q4 Invoice",
      body: "Thanks, I approve the Q4 invoice.",
      isAIGenerated: true,
    });
  });

  it("polls watch rules in the background and fires desktop notification even when drawer is closed", async () => {
    const originalNotification = window.Notification;
    window.localStorage.setItem("em_agent_notifications_enabled", "true");
    const sent = [];
    class FakeNotification {
      static permission = "granted";
      constructor(title, opts) {
        sent.push({ title, opts });
      }
    }
    window.Notification = FakeNotification;

    server.use(
      http.post(`${API}/agent/watch/check`, () =>
        HttpResponse.json({
          success: true,
          count: 1,
          alerts: [
            { rule_id: 9, mail_id: "bg-1", subject: "Background Urgent Alert", reason: "sender matches" },
          ],
        })
      )
    );

    try {
      renderWithProviders(
        <AgentDrawer
          email={USER_EMAIL}
          appPassword={APP_PASSWORD}
          activeMail={null}
          isOpen={false}
          onClose={vi.fn()}
          watchPollIntervalMs={30}
        />
      );

      await waitFor(() => expect(sent.some((n) => n.title.includes("Watch Alert"))).toBe(true), {
        timeout: 2000,
      });
    } finally {
      window.localStorage.clear();
      if (originalNotification === undefined) {
        delete window.Notification;
      } else {
        window.Notification = originalNotification;
      }
    }
  });
});
