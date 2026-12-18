"""Zero-latency deterministic email safety, urgency, amount-revision, and grounding helpers."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

_AMOUNT_RE = re.compile(
    r"(?:(?:USD|KRW|EUR|JPY|CNY|GBP)\s*\d(?:[\d,]*\d)?(?:\.\d+)?|"
    r"[$₩€¥£]\s*\d(?:[\d,]*\d)?(?:\.\d+)?|"
    r"\d(?:[\d,]*\d)?(?:\.\d+)?\s*(?:원|달러|엔|유로|USD|KRW|EUR|JPY))",
    re.IGNORECASE,
)

_ATTACHMENT_RE = re.compile(
    r"첨부|별첨|동봉|\b(?:attached|attachments?|enclosed|see attached)\b",
    re.IGNORECASE,
)

_URL_RE = re.compile(
    r"(?<![\w@./])(?:https?://|www\.)[^\s<>\"'“”‘’]+",
    re.IGNORECASE,
)

_URGENT_RE = re.compile(
    r"\b(?:urgent|asap|immediately|today|tomorrow|overdue|action required|final notice|deadline)\b",
    re.IGNORECASE,
)

_INFO_RE = re.compile(
    r"\b(?:newsletter|digest|unsubscribe|no action needed|no action required|fyi)\b",
    re.IGNORECASE,
)


def _normalize_amount(value: str) -> str:
    return re.sub(r"\s+", "", value or "").lower()


def detect_amount_revision(body: str) -> dict[str, str] | None:
    """Detect when a body contains an earlier differing currency amount before the final amount."""
    text = body if isinstance(body, str) else ""
    if not text.strip():
        return None

    matches = [m.group(0).strip() for m in _AMOUNT_RE.finditer(text)]
    if len(matches) < 2:
        return None

    latest = matches[-1]
    norm_latest = _normalize_amount(latest)
    previous = None
    for candidate in matches[:-1]:
        if _normalize_amount(candidate) != norm_latest:
            previous = candidate

    if not previous:
        return None
    return {"previous": previous, "latest": latest}


def detect_safety_signals(subject: str, body: str) -> dict[str, Any]:
    """Detect attachment mentions and count unique external web links without network calls."""
    title = subject if isinstance(subject, str) else ""
    text = body if isinstance(body, str) else ""
    mentions_attachment = bool(_ATTACHMENT_RE.search(title) or _ATTACHMENT_RE.search(text))

    seen: set[str] = set()
    for m in _URL_RE.finditer(text):
        cleaned = m.group(0).rstrip(".,;:!?)]}")
        if cleaned:
            seen.add(cleaned.lower())

    return {
        "mentions_attachment": mentions_attachment,
        "link_count": len(seen),
    }


def compute_urgency(
    subject: str,
    body: str,
    deadline_date: date | str | None = None,
    reference_date: date | None = None,
) -> str:
    """Deterministically classify urgency into 'urgent', 'normal', or 'info'."""
    combined = f"{subject or ''}\n{body or ''}"
    ref = reference_date or date.today()

    if deadline_date:
        parsed_date: date | None = None
        if isinstance(deadline_date, datetime):
            parsed_date = deadline_date.date()
        elif isinstance(deadline_date, date):
            parsed_date = deadline_date
        elif isinstance(deadline_date, str):
            try:
                parsed_date = datetime.fromisoformat(deadline_date.strip()[:10]).date()
            except ValueError:
                parsed_date = None
        if parsed_date is not None and (parsed_date - ref).days <= 2:
            return "urgent"

    if _URGENT_RE.search(combined):
        return "urgent"

    if _INFO_RE.search(combined) and not detect_amount_revision(body or ""):
        return "info"

    return "normal"


def verify_grounded_snippet(body: str, snippet: str | None) -> bool:
    """Return True only when snippet appears verbatim (or whitespace-normalized) in body."""
    if not snippet or not isinstance(snippet, str) or not isinstance(body, str):
        return False
    if snippet in body:
        return True
    norm_body = re.sub(r"\s+", "", body)
    norm_snippet = re.sub(r"\s+", "", snippet)
    return bool(norm_snippet) and norm_snippet in norm_body
