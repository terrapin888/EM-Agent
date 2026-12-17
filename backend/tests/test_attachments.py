"""P0 REST API tests for attachment_routes.py."""

from datetime import datetime
import json

import pytest


def _seed_mail(app, user_email, mail_id, attachments_data):
    from models.db import db
    from models.tables import Mail

    with app.app_context():
        mail = Mail(
            user_email=user_email,
            mail_id=str(mail_id),
            subject="Attachment Test Mail",
            from_="sender@example.com",
            date=datetime(2026, 1, 1, 12, 0, 0),
            body="See attached.",
            attachments_data=attachments_data,
        )
        db.session.add(mail)
        db.session.commit()


@pytest.mark.integration
def test_attachment_info_returns_parsed_files(app, auth_client):
    client, email = auth_client
    payload = json.dumps(
        {"files": [{"filename": "report.pdf", "type": "document_pdf", "size": 1024}]}
    )
    _seed_mail(app, email, "101", payload)

    resp = client.post("/api/attachment-info", json={"email": email, "email_id": "101"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["attachment_count"] == 1
    assert data["attachments"][0]["filename"] == "report.pdf"


@pytest.mark.integration
def test_document_summary_returns_document_details(app, auth_client):
    client, email = auth_client
    payload = json.dumps(
        {
            "files": [
                {
                    "filename": "spec.pdf",
                    "type": "document_pdf",
                    "size": 2048,
                    "extraction_success": True,
                    "extracted_text": "Hello spec world",
                    "document_summary": "Summary of spec",
                    "pages": 3,
                }
            ]
        }
    )
    _seed_mail(app, email, "102", payload)

    resp = client.post(
        "/api/document-summary",
        json={"email": email, "email_id": "102", "filename": "spec.pdf"},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["document_summary"] == "Summary of spec"
    assert data["pages"] == 3


@pytest.mark.integration
def test_clear_cache_returns_200(client):
    resp = client.post("/api/clear-cache")
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True


@pytest.mark.exception
def test_attachment_info_unauthenticated_returns_401(client):
    resp = client.post(
        "/api/attachment-info",
        json={"email": "nobody@example.com", "email_id": "101"},
    )
    assert resp.status_code == 401


@pytest.mark.exception
def test_attachment_info_missing_mail_returns_404(auth_client):
    client, email = auth_client
    resp = client.post("/api/attachment-info", json={"email": email, "email_id": "999"})
    assert resp.status_code == 404


@pytest.mark.exception
def test_attachment_info_corrupted_json_returns_empty_list(app, auth_client):
    client, email = auth_client
    _seed_mail(app, email, "103", "{not-valid-json")

    resp = client.post("/api/attachment-info", json={"email": email, "email_id": "103"})
    assert resp.status_code == 200
    assert resp.get_json()["attachments"] == []


@pytest.mark.exception
def test_document_summary_corrupted_json_returns_500(app, auth_client):
    client, email = auth_client
    _seed_mail(app, email, "104", "{broken-json")

    resp = client.post(
        "/api/document-summary",
        json={"email": email, "email_id": "104", "filename": "a.pdf"},
    )
    assert resp.status_code == 500
    assert "error" in resp.get_json()


@pytest.mark.exception
def test_document_summary_missing_attachment_returns_404(app, auth_client):
    client, email = auth_client
    _seed_mail(app, email, "105", json.dumps({"files": [{"filename": "other.pdf"}]}))

    resp = client.post(
        "/api/document-summary",
        json={"email": email, "email_id": "105", "filename": "missing.pdf"},
    )
    assert resp.status_code == 404
