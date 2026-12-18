import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import AgentDrawer from "../AgentDrawer";
import { API, server } from "../../test/server";
import { renderWithProviders } from "../../test/render";
import { USER_EMAIL } from "../../test/fixtures";
import {
  computeMailUrgency,
  detectAmountRevision,
  detectMailSafetySignals,
} from "../../utils/mailSignals";

describe("mailSignals", () => {
  it("detects amount revisions, urgency, and safety signals deterministically", () => {
    const body = "Initial quote €2,400. Revised quote €2,100. Attached: https://example.com/q";
    expect(detectAmountRevision(body)).toEqual({ previous: "€2,400", latest: "€2,100" });
    expect(computeMailUrgency("URGENT: Sign today", body)).toBe("urgent");
    expect(detectMailSafetySignals("Quote", body)).toEqual({
      mentionsAttachment: true,
      linkCount: 1,
    });
  });
});

describe("AgentDrawer", () => {
  it("loads briefing, adds and toggles rules, and sends quick agent chat", async () => {
    const createdRules = [];
    const sentChats = [];

    server.use(
      http.get(`${API}/agent/briefing`, () =>
        HttpResponse.json({
          success: true,
          briefing: {
            headline: "2 issue(s) need your attention today.",
            categories: { inbox: 3, important: 1 },
            issues: [
              {
                type: "amount_revision",
                title: "Revised Quote",
                detail: "Amount changed: €2,400 -> €2,100",
              },
            ],
          },
        })
      ),
      http.get(`${API}/agent/rules`, () =>
        HttpResponse.json({
          success: true,
          rules: [
            {
              id: 10,
              rule_type: "schedule",
              name: "Every morning at 09:00 send briefing",
              enabled: true,
            },
          ],
        })
      ),
      http.post(`${API}/agent/rules`, async ({ request }) => {
        const body = await request.json();
        const rule = {
          id: 11,
          rule_type: "watch",
          name: body.command,
          enabled: true,
        };
        createdRules.push(rule);
        return HttpResponse.json({ success: true, rule });
      }),
      http.put(`${API}/agent/rules/:id`, async ({ params, request }) => {
        const body = await request.json();
        return HttpResponse.json({
          success: true,
          rule: {
            id: Number(params.id),
            rule_type: "schedule",
            name: "Every morning at 09:00 send briefing",
            enabled: body.enabled,
          },
        });
      }),
      http.post(`${API}/chatbot`, async ({ request }) => {
        const body = await request.json();
        sentChats.push(body.user_input);
        return HttpResponse.json({ response: "Found 2 urgent mails." });
      })
    );

    const onClose = vi.fn();
    const { user } = renderWithProviders(
      <AgentDrawer
        email={USER_EMAIL}
        appPassword="pw"
        activeMail={{ subject: "Revised Quote", from: "vendor@example.com" }}
        isOpen={true}
        onClose={onClose}
      />
    );

    expect(await screen.findByText("2 issue(s) need your attention today.")).toBeInTheDocument();
    expect(screen.getByText(/Amount changed: €2,400 -> €2,100/)).toBeInTheDocument();
    expect(screen.getByText("Every morning at 09:00 send briefing")).toBeInTheDocument();

    await user.type(screen.getByLabelText("New agent rule"), "Notify me when professor emails");
    await user.click(screen.getByRole("button", { name: /add rule/i }));

    expect(await screen.findByText("Notify me when professor emails")).toBeInTheDocument();
    expect(createdRules).toHaveLength(1);

    const pauseButtons = screen.getAllByRole("button", { name: /^pause$/i });
    await user.click(pauseButtons[0]);
    expect(await screen.findByRole("button", { name: /^resume$/i })).toBeInTheDocument();

    await user.type(screen.getByLabelText("Quick agent message"), "Summarize this mail");
    await user.click(screen.getByRole("button", { name: /^send$/i }));

    expect(await screen.findByText("Found 2 urgent mails.")).toBeInTheDocument();
    await waitFor(() =>
      expect(sentChats[0]).toContain('[Context mail: "Revised Quote" from vendor@example.com]')
    );
  });
});
