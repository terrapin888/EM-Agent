"""Unit and REST API integration tests for Proactive Agent (service, scheduler, routes)."""

from datetime import date, datetime, timezone

import pytest

from db.database import db
from db.tables import Mail, Todo, User
from services.agent import AgentScheduler, AgentService


def test_parse_rule_command_covers_schedule_watch_and_empty():
    svc = AgentService()

    sched_24 = svc.parse_rule_command("Every morning at 08:30 send briefing about todos")
    assert sched_24["rule_type"] == "schedule"
    assert sched_24["condition"]["time"] == "08:30"
    assert sched_24["condition"]["topic"] == "todos_and_deadlines"

    sched_pm = svc.parse_rule_command("Daily report at 2pm")
    assert sched_pm["rule_type"] == "schedule"
    assert sched_pm["condition"]["time"] == "14:00"

    watch = svc.parse_rule_command("Notify when email from alice@example.com arrives about revised quote")
    assert watch["rule_type"] == "watch"
    assert watch["condition"]["sender"] == "alice@example.com"
    assert watch["condition"]["watch_amount_change"] is True
    assert "revised quote" in watch["condition"]["keywords"]

    fallback_watch = svc.parse_rule_command("Watch invoice shipment")
    assert fallback_watch["rule_type"] == "watch"
    assert "invoice" in fallback_watch["condition"]["keywords"]

    with pytest.raises(ValueError, match="empty"):
        svc.parse_rule_command("   ")


def test_agent_briefing_watch_rules_and_scheduler(app):
    email = "agent-test@example.com"
    now = datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc)

    with app.app_context():
        db.session.add(User(email=email))
        db.session.add_all([
            Mail(
                user_email=email,
                mail_id="m1",
                subject="URGENT: Revised Quote #409",
                from_="vendor@example.com",
                body=(
                    "Initial quote €2,400, revised quote €2,100. "
                    "See https://a.example.com https://b.example.com https://c.example.com"
                ),
                date=now,
                tag="important",
                mail_type="inbox",
            ),
            Mail(
                user_email=email,
                mail_id="m-spam",
                subject="URGENT SPAM",
                from_="spam@bad.com",
                body="Old €100 now €50",
                date=now,
                tag="spam",
                mail_type="inbox",
            ),
            Mail(
                user_email=email,
                mail_id="m-sent",
                subject="URGENT SENT",
                from_=email,
                body="Sent copy",
                date=now,
                tag="sent",
                mail_type="sent",
            ),
            Todo(
                user_email=email,
                title="Approve vendor quote",
                type="deadline",
                date=date.today(),
                status="pending",
            ),
        ])
        db.session.commit()

        svc = AgentService()
        briefing = svc.generate_briefing(email, save_message=True)
        assert briefing["stats"]["total_mails"] == 3
        assert briefing["stats"]["urgent_mails"] == 1
        assert briefing["stats"]["amount_revisions"] == 1
        assert briefing["stats"]["pending_todos"] == 1
        assert briefing["stats"]["due_soon_todos"] == 1
        assert any(i["type"] == "many_links" for i in briefing["issues"])

        # Watch rule matches vendor amount revision, ignores spam and sent
        rule = svc.create_rule(email, command="Alert from vendor@example.com about quote")
        alerts = svc.evaluate_watch_rules(email, save_alerts=True)
        assert len(alerts) == 1
        assert alerts[0]["mail_id"] == "m1"
        assert "amount changed" in alerts[0]["reason"]
        assert "sender matches" in alerts[0]["reason"]

        msgs = svc.list_messages(email)
        assert any(m["kind"] == "briefing" for m in msgs)
        assert any(m["kind"] == "watch_alert" for m in msgs)

        # Scheduler fires once at matching HH:MM and skips duplicate on the same day
        svc.create_rule(email, command="Daily briefing at 09:00")
        scheduler = AgentScheduler(app, interval_sec=60)
        first = scheduler.run_once(now=now)
        second = scheduler.run_once(now=now)
        assert len(first) == 1
        assert second == []
        assert len(scheduler.run_once(now=datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc))) == 0


def test_agent_rest_api_endpoints_and_errors(auth_client, client):
    authed, email = auth_client

    # Unauthenticated and missing-email checks
    assert client.get("/api/agent/briefing").status_code == 400
    assert client.get("/api/agent/briefing?email=nobody@example.com").status_code == 401
    assert client.get("/api/agent/rules?email=nobody@example.com").status_code == 401
    assert client.post("/api/agent/watch/check", json={"email": "nobody@example.com"}).status_code == 401

    # Briefing
    b_resp = authed.get(f"/api/agent/briefing?email={email}&save=true")
    assert b_resp.status_code == 200
    assert b_resp.get_json()["success"] is True

    # Messages validation + CRUD
    assert authed.get(f"/api/agent/messages?email={email}&limit=bad").status_code == 400
    assert authed.post("/api/agent/messages", json={"email": email, "content": "  "}).status_code == 400
    m_post = authed.post("/api/agent/messages", json={"email": email, "content": "Hello agent"})
    assert m_post.status_code == 201
    m_get = authed.get(f"/api/agent/messages?email={email}")
    assert m_get.status_code == 200
    assert any(m["content"] == "Hello agent" for m in m_get.get_json()["messages"])

    # Rules CRUD + 400/404
    assert authed.post("/api/agent/rules", json={"email": email, "rule_type": "invalid", "name": "x"}).status_code == 400
    create = authed.post("/api/agent/rules", json={"email": email, "command": "Daily briefing at 09:00"})
    assert create.status_code == 201
    rule_id = create.get_json()["rule"]["id"]

    listed = authed.get(f"/api/agent/rules?email={email}")
    assert listed.status_code == 200
    assert any(r["id"] == rule_id for r in listed.get_json()["rules"])

    paused = authed.put(f"/api/agent/rules/{rule_id}", json={"email": email, "enabled": False})
    assert paused.status_code == 200
    assert paused.get_json()["rule"]["enabled"] is False

    edited = authed.put(
        f"/api/agent/rules/{rule_id}",
        json={"email": email, "command": "Alert from cfo@example.com about budget"},
    )
    assert edited.status_code == 200
    edited_rule = edited.get_json()["rule"]
    assert edited_rule["rule_type"] == "watch"
    assert edited_rule["name"] == "Alert from cfo@example.com about budget"
    assert edited_rule["condition"]["sender"] == "cfo@example.com"

    assert authed.put(f"/api/agent/rules/{rule_id}", json={"email": email, "rule_type": "bad"}).status_code == 400
    assert authed.put("/api/agent/rules/999999", json={"email": email, "enabled": False}).status_code == 404
    assert authed.delete(f"/api/agent/rules/999999?email={email}").status_code == 404
    assert authed.delete(f"/api/agent/rules/{rule_id}?email={email}").status_code == 200

    # Watch check
    watch = authed.post("/api/agent/watch/check", json={"email": email, "save_alerts": False})
    assert watch.status_code == 200
    assert watch.get_json()["count"] == 0


def test_agent_briefing_use_llm_and_offline_fallback(app, monkeypatch):
    from unittest.mock import MagicMock
    from ai.llm_provider import LLMResponse, LLMUnavailableError

    email = "llm-brief@example.com"
    with app.app_context():
        db.session.add(User(email=email))
        db.session.add(
            Mail(
                user_email=email,
                mail_id="mb1",
                subject="URGENT: Sign contract today",
                from_="legal@example.com",
                body="Please sign today.",
                date=datetime.now(timezone.utc),
                tag="important",
                mail_type="inbox",
            )
        )
        db.session.commit()

        fake_router = MagicMock()
        fake_router.chat.return_value = LLMResponse(
            text="One urgent contract email requires signature today.",
            provider="ollama",
            model="qwen3:8b",
            latency_ms=120.0,
        )
        monkeypatch.setattr("services.agent.agent_service.get_llm_router", lambda: fake_router)

        svc = AgentService()
        ok = svc.generate_briefing(email, save_message=True, use_llm=True)
        assert ok["llm_used"] is True
        assert "signature today" in ok["summary_text"]

        # Graceful fallback when LLM is unavailable
        fake_router.chat.side_effect = LLMUnavailableError("offline")
        fb = svc.generate_briefing(email, save_message=False, use_llm=True)
        assert fb["llm_used"] is False
        assert "issue(s) need your attention" in fb["headline"]
