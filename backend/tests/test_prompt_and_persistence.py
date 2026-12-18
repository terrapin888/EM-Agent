"""Tests for SQLite RuntimeConfig persistence, body cleaning, 0ms mail signals, and benchmark v2."""

from datetime import date

from benchmarks.prompts import evaluate_case
from services.llm_provider import clear_runtime_override, load_runtime_override_from_db
from utils.mail_signals import (
    compute_urgency,
    detect_amount_revision,
    detect_safety_signals,
    verify_grounded_snippet,
)
from utils.text_utils import TextUtils


def test_runtime_config_persists_in_sqlite_across_reload(app, client):
    try:
        resp = client.put(
            "/api/runtime-config",
            json={"provider": "foundry_local", "model": "qwen2.5-7b-instruct", "non_thinking": False},
        )
        assert resp.status_code == 200
        assert resp.get_json()["persisted"] is True

        clear_runtime_override()
        with app.app_context():
            loaded = load_runtime_override_from_db()
        assert loaded is not None
        assert loaded["provider"] == "foundry_local"
        assert loaded["model"] == "qwen2.5-7b-instruct"
        assert loaded["non_thinking"] is False
    finally:
        clear_runtime_override()


def test_clean_email_body_strips_quotes_signatures_and_disclaimers():
    raw = (
        "Please approve the $3,450 order by Friday.\n\n"
        "Best regards,\n"
        "Alex\n"
        "Sent from my iPhone\n\n"
        "On Tue, Dec 15, 2026 at 10:00 AM Alex wrote:\n"
        "> Old thread message\n"
        "> Another quoted line"
    )
    cleaned = TextUtils.clean_email_body(raw)
    assert "$3,450 order by Friday" in cleaned
    assert "Old thread message" not in cleaned
    assert "Sent from my iPhone" not in cleaned


def test_mail_signals_zero_ms_helpers():
    body = "Initial quote was €2,400. Revised quote is €2,100. See attached https://example.com/quote."
    rev = detect_amount_revision(body)
    assert rev == {"previous": "€2,400", "latest": "€2,100"}

    safety = detect_safety_signals("Updated Quote", body)
    assert safety["mentions_attachment"] is True
    assert safety["link_count"] == 1

    assert compute_urgency("URGENT: Action required today", body) == "urgent"
    assert compute_urgency("Weekly digest", "No action needed.", reference_date=date(2026, 1, 1)) == "info"
    assert verify_grounded_snippet(body, "Revised quote is €2,100") is True
    assert verify_grounded_snippet(body, "Revised quote is €9,999") is False


def test_benchmark_chatbot_intent_evaluator():
    case = {
        "id": "INT-TEST",
        "task": "chatbot_intent",
        "input": "Switch the app theme to dark mode",
        "expected_intent": "settings_control",
    }
    assert evaluate_case(case, "intent|settings_control", "structured_guarded")["passed"] is True
    assert evaluate_case(case, "intent|email_search", "structured_guarded")["passed"] is False
