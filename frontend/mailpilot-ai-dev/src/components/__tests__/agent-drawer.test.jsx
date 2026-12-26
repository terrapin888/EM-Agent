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
});
