"""Dedicated unit tests for backend/utils/mail_signals.py."""

from datetime import date, datetime

from utils.mail_signals import (
    compute_urgency,
    detect_amount_revision,
    detect_safety_signals,
    verify_grounded_snippet,
)


def test_detect_amount_revision_handles_currencies_and_edge_cases():
    assert detect_amount_revision(None) is None
    assert detect_amount_revision("") is None
    assert detect_amount_revision("Please review the attached proposal.") is None
    assert detect_amount_revision("Total invoice is $1,200.") is None

    # Identical amounts (ignoring whitespace) are not treated as revisions.
    assert detect_amount_revision("Quote is € 2,100. Confirmed total: €2,100.") is None

    # Multiple differing amounts return the last differing preceding amount and final amount.
    assert detect_amount_revision(
        "Initial quote $3,000, updated to $2,500, final approved USD 2,100."
    ) == {"previous": "$2,500", "latest": "USD 2,100"}

    assert detect_amount_revision("기존 견적 500,000원 -> 수정 견적 420,000원입니다.") == {
        "previous": "500,000원",
        "latest": "420,000원",
    }


def test_detect_safety_signals_attachments_and_unique_links():
    empty = detect_safety_signals("", "")
    assert empty == {"mentions_attachment": False, "link_count": 0}

    none_signals = detect_safety_signals(None, None)
    assert none_signals == {"mentions_attachment": False, "link_count": 0}

    # Attachment keyword in subject only, no links
    ko_subj = detect_safety_signals("견적서 첨부드립니다", "확인 부탁드립니다.")
    assert ko_subj == {"mentions_attachment": True, "link_count": 0}

    # Duplicate links differing only in case or trailing punctuation count once.
    links_body = (
        "See https://Example.com/docs/spec.pdf, "
        "and also (https://example.com/docs/spec.pdf) "
        "plus www.partner.org/portal!"
    )
    res = detect_safety_signals("Specs", links_body)
    assert res == {"mentions_attachment": False, "link_count": 2}


def test_compute_urgency_covers_deadlines_keywords_info_and_normal():
    ref = date(2026, 12, 18)

    # Deadline within 2 days -> urgent (str, date, datetime)
    assert compute_urgency("Review", "Body", deadline_date="2026-12-20", reference_date=ref) == "urgent"
    assert compute_urgency("Review", "Body", deadline_date=date(2026, 12, 18), reference_date=ref) == "urgent"
    assert compute_urgency("Review", "Body", deadline_date=datetime(2026, 12, 19, 17, 0), reference_date=ref) == "urgent"

    # Deadline > 2 days away falls through to keyword/normal rules
    assert compute_urgency("Review", "Regular update.", deadline_date="2026-12-25", reference_date=ref) == "normal"
    # Invalid deadline string does not crash
    assert compute_urgency("Review", "Regular update.", deadline_date="not-a-date", reference_date=ref) == "normal"

    # Urgent keywords override info keywords
    assert compute_urgency("FYI", "Payment is overdue, action required.", reference_date=ref) == "urgent"

    # Info keywords only return info when there is no amount revision
    assert compute_urgency("Weekly Newsletter", "Click unsubscribe anytime.", reference_date=ref) == "info"
    assert (
        compute_urgency(
            "FYI",
            "No action needed. Old €2,400 revised to €2,100.",
            reference_date=ref,
        )
        == "normal"
    )


def test_verify_grounded_snippet_verbatim_and_whitespace_normalized():
    body = "Please approve the revised quote of €2,100\nby January 15, 2027."
    assert verify_grounded_snippet(body, "revised quote of €2,100") is True
    assert verify_grounded_snippet(body, "quote of €2,100 by January 15, 2027.") is True
    assert verify_grounded_snippet(body, "quote of €9,999") is False
    assert verify_grounded_snippet(body, "") is False
    assert verify_grounded_snippet(body, "   ") is False
    assert verify_grounded_snippet(body, None) is False
    assert verify_grounded_snippet(None, "quote") is False
