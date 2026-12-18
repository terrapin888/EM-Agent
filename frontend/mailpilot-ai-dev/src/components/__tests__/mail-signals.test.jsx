import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import MailDetail from "../MailDetail";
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

  it("renders 0ms signal badges inside MailDetail", () => {
    localStorage.setItem("email", USER_EMAIL);
    renderWithProviders(
      <MailDetail
        email={{
          subject: "URGENT: Revised Quote",
          from: "vendor@example.com",
          date: "2026-12-18",
          summary: "Revised quote to €2,100.",
          body: "Previously €2,400, now €2,100. See attached https://example.com/quote.",
          classification: "company.",
        }}
      />
    );

    expect(screen.getByText("Urgent")).toBeInTheDocument();
    expect(screen.getByText("Amount changed: €2,400 → €2,100")).toBeInTheDocument();
    expect(screen.getByText("Attachment mentioned")).toBeInTheDocument();
    expect(screen.getByText("1 external link(s)")).toBeInTheDocument();
  });

  it("ignores identical repeated amounts, hides absent badges, and differentiates normal vs info urgency", () => {
    expect(detectAmountRevision("Total is $1,000. Confirmed: $ 1,000.")).toBeNull();
    expect(detectAmountRevision("")).toBeNull();
    expect(detectMailSafetySignals("Status update", "Everything is on track.")).toEqual({
      mentionsAttachment: false,
      linkCount: 0,
    });

    expect(computeMailUrgency("Weekly digest", "FYI, no action needed.")).toBe("info");
    expect(computeMailUrgency("FYI", "Revised from $500 to $450.")).toBe("normal");
    expect(computeMailUrgency("안내", "내일 일정 확인 바랍니다.")).toBe("normal");

    localStorage.setItem("email", USER_EMAIL);
    renderWithProviders(
      <MailDetail
        email={{
          subject: "Weekly digest",
          from: "news@example.com",
          date: "2026-12-18",
          summary: "Digest summary.",
          body: "FYI, no action needed. Repeated amount $1,000 and $1,000.",
          classification: "company.",
        }}
      />
    );

    expect(screen.queryByText("Urgent")).not.toBeInTheDocument();
    expect(screen.queryByText(/Amount changed:/)).not.toBeInTheDocument();
    expect(screen.queryByText("Attachment mentioned")).not.toBeInTheDocument();
    expect(screen.queryByText(/external link\(s\)/)).not.toBeInTheDocument();
  });
});
