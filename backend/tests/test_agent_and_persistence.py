"""Tests for SQLite RuntimeConfig persistence, body cleaning, 0ms signals, and proactive agent."""

from datetime import date, datetime
from unittest.mock import patch

from benchmarks.prompts import evaluate_case
from services.agent_scheduler import AgentScheduler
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


def test_agent_briefing_rules_watch_messages_and_scheduler(app, auth_client):
    from models.db import db
    from models.tables import Mail, Todo

    client, email = auth_client

    with app.app_context():
        db.session.add(
            Mail(
                user_email=email,
                mail_id="m-101",
                subject="Urgent: Revised Vendor Quote",
                from_="professor@univ.edu",
                body="Initial quote €2,400, revised quote €2,100. Please submit assignment today.",
                date=datetime(2026, 12, 18, 8, 30, 0),
                tag="important",
                mail_type="inbox",
            )
        )
        db.session.add(
            Todo(
                user_email=email,
                title="Submit assignment",
                type="deadline",
                date=date(2026, 12, 18),
                priority="high",
                status="pending",
                mail_id="m-101",
            )
        )
        db.session.commit()

    # 1. Briefing detects urgent mail + amount revision + due todo
    brief_resp = client.get(f"/api/agent/briefing?email={email}&save=true")
    assert brief_resp.status_code == 200
    briefing = brief_resp.get_json()["briefing"]
    assert briefing["stats"]["urgent_mails"] == 1
    assert briefing["stats"]["amount_revisions"] == 1
    assert briefing["stats"]["pending_todos"] == 1
    issue_types = {item["type"] for item in briefing["issues"]}
    assert {"urgent_mail", "amount_revision", "todo_due"}.issubset(issue_types)

    # 2. Natural-language schedule + watch rule creation
    sched_resp = client.post(
        "/api/agent/rules",
        json={"email": email, "command": "Every morning at 09:00 send briefing"},
    )
    assert sched_resp.status_code == 201
    sched_rule = sched_resp.get_json()["rule"]
    assert sched_rule["rule_type"] == "schedule"
    assert sched_rule["condition"]["time"] == "09:00"

    watch_resp = client.post(
        "/api/agent/rules",
        json={"email": email, "command": "Notify me when email from professor about assignment arrives"},
    )
    assert watch_resp.status_code == 201
    watch_rule = watch_resp.get_json()["rule"]
    assert watch_rule["rule_type"] == "watch"
    assert "professor" in watch_rule["condition"]["sender"].lower()

    # 3. Evaluate watch rule
    check_resp = client.post("/api/agent/watch/check", json={"email": email, "save_alerts": True})
    assert check_resp.status_code == 200
    check_data = check_resp.get_json()
    assert check_data["count"] == 1
    assert check_data["alerts"][0]["mail_id"] == "m-101"

    # 4. Toggle and delete rule
    toggle_resp = client.put(
        f"/api/agent/rules/{watch_rule['id']}",
        json={"email": email, "enabled": False},
    )
    assert toggle_resp.status_code == 200
    assert toggle_resp.get_json()["rule"]["enabled"] is False

    del_resp = client.delete(f"/api/agent/rules/{watch_rule['id']}?email={email}")
    assert del_resp.status_code == 200

    # 5. Scheduler triggers due 09:00 rule once per day and logs timeline message
    scheduler = AgentScheduler(app)
    triggered = scheduler.run_once(now=datetime(2026, 12, 18, 9, 0, 0))
    assert len(triggered) == 1
    assert triggered[0]["user_email"] == email

    # Second run at the same minute on the same day should not duplicate
    triggered_again = scheduler.run_once(now=datetime(2026, 12, 18, 9, 0, 30))
    assert triggered_again == []

    msgs_resp = client.get(f"/api/agent/messages?email={email}")
    assert msgs_resp.status_code == 200
    msgs = msgs_resp.get_json()["messages"]
    assert any(m["kind"] == "briefing" for m in msgs)
    assert any(m["kind"] == "watch_alert" for m in msgs)


def test_agent_endpoints_require_auth(client):
    assert client.get("/api/agent/briefing?email=nobody@example.com").status_code == 401
    assert client.get("/api/agent/rules?email=nobody@example.com").status_code == 401
    assert client.post("/api/agent/rules", json={"email": "nobody@example.com", "command": "daily at 9am"}).status_code == 401
    assert client.get("/api/agent/briefing").status_code == 400


def test_benchmark_chatbot_intent_evaluator():
    case = {
        "id": "INT-TEST",
        "task": "chatbot_intent",
        "input": "Switch the app theme to dark mode",
        "expected_intent": "settings_control",
    }
    assert evaluate_case(case, "intent|settings_control", "structured_guarded")["passed"] is True
    assert evaluate_case(case, "intent|email_search", "structured_guarded")["passed"] is False
