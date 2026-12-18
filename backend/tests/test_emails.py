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
