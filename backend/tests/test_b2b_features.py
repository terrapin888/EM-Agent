"""Tests for B2B mail provider presets, corporate IMAP/SMTP STARTTLS, and CSV/Excel report export."""

import io
import zipfile
from datetime import date, datetime
from unittest.mock import MagicMock, patch

import pytest


def test_mail_provider_presets_and_resolution(client):
    resp = client.get("/api/mail-providers")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    ids = {p["id"] for p in data["providers"]}
    assert {"gmail", "outlook", "naver", "daum", "custom"}.issubset(ids)

    from services.email.mail_providers import resolve_mail_server_config

    outlook = resolve_mail_server_config(provider="outlook")
    assert outlook["imap_host"] == "outlook.office365.com"
    assert outlook["smtp_host"] == "smtp.office365.com"
    assert outlook["smtp_port"] == 587
    assert outlook["smtp_starttls"] is True

    auto_naver = resolve_mail_server_config(email="sales@naver.com")
    assert auto_naver["provider"] == "naver"
    assert auto_naver["imap_host"] == "imap.naver.com"

    custom = resolve_mail_server_config(
        provider="custom",
        imap_host="imap.corp.local",
        imap_port=993,
        smtp_host="smtp.corp.local",
        smtp_port=587,
    )
    assert custom["imap_host"] == "imap.corp.local"
    assert custom["smtp_host"] == "smtp.corp.local"
    assert custom["smtp_starttls"] is True


def test_email_service_connects_custom_imap_and_starttls_smtp():
    from config import Config
    from services.email.email_service import EmailService

    svc = EmailService(Config())
    cfg = {
        "provider": "outlook",
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
        "smtp_starttls": True,
    }

    fake_imap = MagicMock()
    with patch("services.email.email_service.imaplib.IMAP4_SSL", return_value=fake_imap) as mock_imap:
        svc.connect_imap("corp@company.com", "pw", server_cfg=cfg)
    mock_imap.assert_called_once_with("outlook.office365.com")
    fake_imap.login.assert_called_once_with("corp@company.com", "pw")

    fake_smtp = MagicMock()
    with patch("services.email.email_service.smtplib.SMTP", return_value=fake_smtp) as mock_smtp:
        svc.connect_smtp("corp@company.com", "pw", server_cfg=cfg)
    mock_smtp.assert_called_once_with("smtp.office365.com", 587)
    fake_smtp.starttls.assert_called_once()
    fake_smtp.login.assert_called_once_with("corp@company.com", "pw")


@pytest.mark.integration
def test_login_stores_custom_mail_server_and_exports_csv_and_xlsx(app, client):
    from db.database import db
    from db.tables import Mail, Todo

    email = "buyer@corp.example"
    login_resp = client.post(
        "/api/login",
        json={
            "email": email,
            "app_password": "corp-password",
            "mail_provider": "custom",
            "imap_host": "mail.corp.example",
            "imap_port": 993,
            "smtp_host": "smtp.corp.example",
            "smtp_port": 587,
        },
    )
    assert login_resp.status_code == 200
    assert login_resp.get_json()["mail_server"]["imap_host"] == "mail.corp.example"

    with app.app_context():
        db.session.add(
            Mail(
                user_email=email,
                mail_id="po-101",
                subject="URGENT: Revised Quote #PO-101",
                from_="vendor@supplier.com",
                date=datetime(2026, 12, 27, 9, 0, 0),
                body="Quote updated from $10,000 to $12,500. Approve by Friday.",
                summary="Vendor revised PO-101 from $10,000 to $12,500.",
                classification="company.",
                tag="important",
                mail_type="inbox",
            )
        )
        db.session.add(
            Todo(
                user_email=email,
                title="Approve PO-101 quote",
                type="deadline",
                event="Confirm revised amount $12,500",
                date=date(2026, 12, 30),
                priority="high",
                status="pending",
                mail_id="po-101",
            )
        )
        db.session.commit()

    # Unauthenticated and unsupported format checks
    assert client.get("/api/agent/export?email=nobody@example.com&format=csv").status_code == 401
    assert client.get(f"/api/agent/export?email={email}&format=pdf").status_code == 400

    # CSV export (UTF-8 BOM + mail signal + todo row)
    csv_resp = client.get(f"/api/agent/export?email={email}&format=csv")
    assert csv_resp.status_code == 200
    assert csv_resp.data.startswith(b"\xef\xbb\xbf")
    csv_text = csv_resp.data.decode("utf-8-sig")
    assert "Revised Quote #PO-101" in csv_text
    assert "$12,500" in csv_text
    assert "Approve PO-101 quote" in csv_text

    # Excel .xlsx export (valid 2-sheet OOXML zip archive)
    xlsx_resp = client.get(f"/api/agent/export?email={email}&format=xlsx")
    assert xlsx_resp.status_code == 200
    assert "spreadsheetml.sheet" in xlsx_resp.content_type
    with zipfile.ZipFile(io.BytesIO(xlsx_resp.data), "r") as zf:
        names = set(zf.namelist())
        assert "xl/worksheets/sheet1.xml" in names
        assert "xl/worksheets/sheet2.xml" in names
        sheet1 = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        sheet2 = zf.read("xl/worksheets/sheet2.xml").decode("utf-8")
        assert "Revised Quote #PO-101" in sheet1
        assert "Approve PO-101 quote" in sheet2
