/**
 * Zero-latency deterministic email safety, urgency, and amount-revision signals.
 */

const ATTACHMENT_RE = /첨부|별첨|동봉|\b(?:attached|attachments?|enclosed|see attached)\b/i;
const WEB_LINK_RE = /(?<![\w@./])(?:https?:\/\/|www\.)[^\s<>"'“”‘’]+/gi;
const AMOUNT_RE = /(?:(?:USD|KRW|EUR|JPY|CNY|GBP)\s*\d(?:[\d,]*\d)?(?:\.\d+)?|[$₩€¥£]\s*\d(?:[\d,]*\d)?(?:\.\d+)?|\d(?:[\d,]*\d)?(?:\.\d+)?\s*(?:원|달러|엔|유로|USD|KRW|EUR|JPY))/gi;
const URGENT_RE = /\b(?:urgent|asap|immediately|today|tomorrow|overdue|action required|final notice|deadline)\b/i;
const INFO_RE = /\b(?:newsletter|digest|unsubscribe|no action needed|no action required|fyi)\b/i;

function normalizeAmount(val) {
  return String(val ?? "").replace(/\s+/g, "").toLowerCase();
}

export function detectAmountRevision(body) {
  const text = typeof body === "string" ? body : "";
  if (!text.trim()) return null;

  const matches = Array.from(text.matchAll(AMOUNT_RE), (m) => m[0].trim());
  if (matches.length < 2) return null;

  const latest = matches[matches.length - 1];
  const normLatest = normalizeAmount(latest);
  let previous = null;
  for (let i = 0; i < matches.length - 1; i++) {
    if (normalizeAmount(matches[i]) !== normLatest) {
      previous = matches[i];
    }
  }
  return previous ? { previous, latest } : null;
}

export function detectMailSafetySignals(subject, body) {
  const title = typeof subject === "string" ? subject : "";
  const text = typeof body === "string" ? body : "";
  const mentionsAttachment = ATTACHMENT_RE.test(title) || ATTACHMENT_RE.test(text);

  const uniqueLinks = new Set();
  for (const match of text.matchAll(WEB_LINK_RE)) {
    const cleaned = match[0].replace(/[.,;:!?)]+$/, "");
    if (cleaned) uniqueLinks.add(cleaned.toLowerCase());
  }

  return {
    mentionsAttachment,
    linkCount: uniqueLinks.size,
  };
}

export function computeMailUrgency(subject, body) {
  const combined = `${subject ?? ""}\n${body ?? ""}`;
  if (URGENT_RE.test(combined)) return "urgent";
  if (INFO_RE.test(combined) && !detectAmountRevision(body)) return "info";
  return "normal";
}
