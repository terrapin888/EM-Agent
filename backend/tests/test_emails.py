"""P0 REST API tests for email_routes.py."""

from datetime import datetime
from unittest.mock import patch

import pytest


def _seed_mail(app, user_email, mail_id="1", subject="Hello"):
    from db.database import db
    from db.tables import Mail

    with app.app_context():
        mail = Mail(
            user_email=user_email,
            mail_id=str(mail_id),
            subject=subject,
            from_="sender@example.com",
            date=datetime(2026, 1, 2, 10, 0, 0),
            body="Body text",
        )
        db.session.add(mail)
        db.session.commit()


@pytest.mark.integration
def test_get_stored_emails_returns_paginated_list(app, auth_client):
    client, email = auth_client
    _seed_mail(app, email, mail_id="1", subject="First Mail")

    resp = client.post("/api/emails/stored", json={"email": email, "page": 1})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["source"] == "database"
    assert data["total_count"] == 1
    assert data["emails"][0]["subject"] == "First Mail"


@pytest.mark.integration
def test_delete_email_removes_mail_from_db(app, auth_client):
    client, email = auth_client
    _seed_mail(app, email, mail_id="42", subject="Delete Me")

    resp = client.post("/api/delete-email", json={"email": email, "email_id": "42"})
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True


@pytest.mark.integration
def test_send_email_success_with_mocked_smtp(auth_client):
    client, email = auth_client
    with patch("services.email.email_service.EmailService.send_email", return_value=True):
        resp = client.post(
            "/api/send",
            json={
                "email": email,
                "app_password": "pw",
                "to": "dest@example.com",
                "subject": "Hi",
                "body": "Test body",
            },
        )
    assert resp.status_code == 200


@pytest.mark.exception
def test_stored_emails_unauthenticated_returns_401(client):
    resp = client.post("/api/emails/stored", json={"email": "nobody@example.com"})
    assert resp.status_code == 401


@pytest.mark.exception
def test_sent_emails_unauthenticated_returns_401(client):
    resp = client.post("/api/emails/sent", json={"email": "nobody@example.com"})
    assert resp.status_code == 401


@pytest.mark.exception
def test_send_email_unauthenticated_returns_401(client):
    resp = client.post(
        "/api/send",
        json={
            "email": "nobody@example.com",
            "app_password": "pw",
            "to": "dest@example.com",
            "subject": "Hi",
            "body": "Test",
        },
    )
    assert resp.status_code == 401


@pytest.mark.exception
def test_send_email_missing_fields_returns_500(auth_client):
    client, email = auth_client
    resp = client.post("/api/send", json={"email": email})
    assert resp.status_code == 500
    assert "error" in resp.get_json()


@pytest.mark.exception
def test_send_email_smtp_failure_returns_500(auth_client):
    client, email = auth_client
    with patch("services.email.email_service.EmailService.send_email", return_value=False):
        resp = client.post(
            "/api/send",
            json={
                "email": email,
                "app_password": "pw",
                "to": "dest@example.com",
                "subject": "Hi",
                "body": "Test",
            },
        )
    assert resp.status_code == 500


@pytest.mark.exception
def test_email_search_missing_params_returns_400(auth_client):
    client, email = auth_client
    resp = client.post("/api/email-search", json={"email": email})
    assert resp.status_code == 400


@pytest.mark.exception
def test_delete_email_missing_params_returns_400(auth_client):
    client, email = auth_client
    resp = client.post("/api/delete-email", json={"email": email})
    assert resp.status_code == 400


@pytest.mark.exception
def test_delete_email_not_found_returns_404(auth_client):
    client, email = auth_client
    resp = client.post("/api/delete-email", json={"email": email, "email_id": "99999"})
    assert resp.status_code == 404


@pytest.mark.integration
def test_sent_emails_serializes_raw_message_object(app, auth_client):
    from email.message import EmailMessage
    from db.tables import Mail

    client, email = auth_client
    raw_msg = EmailMessage()
    raw_msg["Subject"] = "Raw Sent"
    raw_msg["From"] = email
    raw_msg.set_content("Hello sent world")

    mocked = [
        {
            "id": "sent-msg-1",
            "subject": "Raw Sent",
            "from": email,
            "date": "2026-12-25 12:00:00",
            "date_obj": datetime(2026, 12, 25, 12, 0, 0),
            "body": "Hello sent world",
            "raw_message": raw_msg,
        }
    ]
    with patch("services.email.email_service.EmailService.fetch_sent_emails", return_value=mocked):
        resp = client.post(
            "/api/emails/sent",
            json={"email": email, "app_password": "pw", "count": 5},
        )

    assert resp.status_code == 200
    with app.app_context():
        saved = Mail.query.filter_by(user_email=email, mail_id="sent-msg-1").first()
        assert saved is not None
        assert isinstance(saved.raw_message, str)
        assert "Raw Sent" in saved.raw_message


@pytest.mark.integration
def test_summary_pipeline_serializes_raw_message_object(app, auth_client, mock_ai_models):
    from email.message import EmailMessage
    from db.tables import Mail

    client, email = auth_client
    raw_msg = EmailMessage()
    raw_msg["Subject"] = "Raw Inbox"
    raw_msg["From"] = "bob@example.com"
    raw_msg.set_content("Hello inbox world")

    mocked = [
        {
            "id": "inbox-msg-1",
            "subject": "Raw Inbox",
            "from": "bob@example.com",
            "date": "2026-12-25 12:00:00",
            "date_obj": datetime(2026, 12, 25, 12, 0, 0),
            "body": "Hello inbox world",
            "raw_message": raw_msg,
        }
    ]
    prev_return = mock_ai_models.classify_email.return_value
    mock_ai_models.classify_email.return_value = {"classification": "company.", "confidence": 1.0}
    try:
        with patch("services.email.email_service.EmailService.fetch_emails", return_value=mocked), \
             patch("routes.email_routes._summarize_with_qwen", return_value="Short summary"):
            resp = client.post(
                "/api/summary",
                json={"email": email, "app_password": "pw", "count": 5},
            )
    finally:
        mock_ai_models.classify_email.return_value = prev_return

    assert resp.status_code == 200
    with app.app_context():
        saved = Mail.query.filter_by(user_email=email, mail_id="inbox-msg-1").first()
        assert saved is not None
        assert isinstance(saved.raw_message, str)
        assert "Raw Inbox" in saved.raw_message


def test_npu_embed_skips_subprocess_when_qnn_dir_missing(tmp_path):
    from ai import embedding as emb_mod

    mixin = emb_mod.EmbeddingMixin()
    missing = str(tmp_path / "does_not_exist")
    with patch.object(emb_mod, "QNN_DIR_PATH", missing), \
         patch.object(emb_mod.subprocess, "run") as mock_run:
        assert mixin._run_npu_embed_via_subprocess(["hello"]) is None
        mock_run.assert_not_called()


def test_classify_email_with_llm_normalizes_and_falls_back_offline():
    from types import SimpleNamespace
    from ai.llm_provider import LLMUnavailableError
    from services.email import ai_helpers

    fake_router = SimpleNamespace(
        chat=lambda *args, **kwargs: SimpleNamespace(
            text="security alert", provider="ollama", model="qwen3:8b"
        )
    )
    with patch.object(ai_helpers, "get_llm_router", return_value=fake_router):
        res = ai_helpers.classify_email_with_llm("Suspicious login detected", subject="Alert")
    assert res["classification"] == "security alert."
    assert res["source"] == "ollama"

    offline_router = SimpleNamespace(
        chat=lambda *args, **kwargs: (_ for _ in ()).throw(LLMUnavailableError("offline"))
    )
    with patch.object(ai_helpers, "get_llm_router", return_value=offline_router):
        res_offline = ai_helpers.classify_email_with_llm("Hello", subject="Hi")
    assert res_offline["classification"] == "unknown"


@pytest.mark.integration
def test_summary_pipeline_uses_llm_classification_when_primary_unknown(app, auth_client, mock_ai_models):
    from db.tables import Mail

    client, email = auth_client
    mocked = [
        {
            "id": "cls-fallback-1",
            "subject": "Quarterly tax notice",
            "from": "finance@company.com",
            "date": "2026-12-25 12:00:00",
            "date_obj": datetime(2026, 12, 25, 12, 0, 0),
            "body": "Please review the attached quarterly tax summary.",
            "raw_message": "",
        }
    ]
    prev_return = mock_ai_models.classify_email.return_value
    mock_ai_models.classify_email.return_value = {"classification": "unknown", "confidence": 0.0}
    try:
        with patch("services.email.email_service.EmailService.fetch_emails", return_value=mocked), \
             patch("routes.email_routes._summarize_with_qwen", return_value="Tax summary"), \
             patch(
                 "services.email.ai_helpers.classify_email_with_llm",
                 return_value={"classification": "company.", "confidence": 0.75, "source": "ollama"},
             ) as mock_llm_cls:
            resp = client.post(
                "/api/summary",
                json={"email": email, "app_password": "pw", "count": 5},
            )
    finally:
        mock_ai_models.classify_email.return_value = prev_return

    assert resp.status_code == 200
    mock_llm_cls.assert_called_once()
    with app.app_context():
        saved = Mail.query.filter_by(user_email=email, mail_id="cls-fallback-1").first()
        assert saved is not None
        assert saved.classification == "company."


@pytest.mark.integration
def test_summary_endpoint_streams_ndjson_events_per_email(app, auth_client, mock_ai_models):
    import json as json_mod

    client, email = auth_client
    mocked = [
        {
            "id": "stream-1",
            "subject": "First Streamed Mail",
            "from": "a@example.com",
            "date": "2026-12-25 12:00:00",
            "date_obj": datetime(2026, 12, 25, 12, 0, 0),
            "body": "Body one",
            "raw_message": "",
        },
        {
            "id": "stream-2",
            "subject": "Second Streamed Mail",
            "from": "b@example.com",
            "date": "2026-12-25 12:01:00",
            "date_obj": datetime(2026, 12, 25, 12, 1, 0),
            "body": "Body two",
            "raw_message": "",
        },
    ]
    prev_return = mock_ai_models.classify_email.return_value
    mock_ai_models.classify_email.return_value = {"classification": "company.", "confidence": 1.0}
    try:
        with patch("services.email.email_service.EmailService.fetch_emails", return_value=mocked), \
             patch("routes.email_routes._summarize_with_qwen", return_value="Stream summary"):
            resp = client.post(
                "/api/summary",
                headers={"Accept": "application/x-ndjson"},
                json={"email": email, "app_password": "pw", "count": 5},
            )
            raw_body = resp.get_data(as_text=True)
    finally:
        mock_ai_models.classify_email.return_value = prev_return

    assert resp.status_code == 200
    assert "application/x-ndjson" in resp.content_type
    events = [json_mod.loads(line) for line in raw_body.splitlines() if line.strip()]
    assert [e["event"] for e in events] == ["start", "email", "email", "done"]
    assert events[0]["total"] == 2
    assert events[1]["index"] == 1
    assert events[1]["email"]["id"] == "stream-1"
    assert events[2]["index"] == 2
    assert events[2]["email"]["id"] == "stream-2"
