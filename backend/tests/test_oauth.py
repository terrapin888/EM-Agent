"""Tests for Google OAuth2 login routes and Gmail XOAUTH2 IMAP/SMTP authentication."""

from unittest.mock import MagicMock, patch

import pytest


def test_google_oauth_status_and_start_unconfigured(client, monkeypatch):
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_SECRET", raising=False)

    status_resp = client.get("/api/auth/google/status")
    assert status_resp.status_code == 200
    assert status_resp.get_json()["configured"] is False

    start_resp = client.get("/api/auth/google/start")
    assert start_resp.status_code == 503
    assert "not configured" in start_resp.get_json()["error"].lower()


@pytest.mark.integration
def test_google_oauth_start_and_callback_creates_session(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:5173")

    status_resp = client.get("/api/auth/google/status")
    assert status_resp.status_code == 200
    assert status_resp.get_json()["configured"] is True

    start_resp = client.get("/api/auth/google/start")
    assert start_resp.status_code == 200
    payload = start_resp.get_json()
    assert payload["success"] is True
    assert "accounts.google.com" in payload["auth_url"]
    state = payload["state"]

    # Wrong state is rejected
    bad_resp = client.get(f"/api/auth/google/callback?code=abc&state=wrong-state")
    assert bad_resp.status_code == 400

    # Re-issue valid state and complete callback with mocked token/userinfo
    start_resp2 = client.get("/api/auth/google/start")
    state2 = start_resp2.get_json()["state"]

    with patch("routes.auth_routes.exchange_code_for_tokens", return_value={"access_token": "tok-xyz"}), \
         patch("routes.auth_routes.fetch_google_userinfo", return_value={"email": "oauth-user@gmail.com"}):
        cb_resp = client.get(f"/api/auth/google/callback?code=valid-code&state={state2}")

    assert cb_resp.status_code == 302
    loc = cb_resp.headers["Location"]
    assert loc.startswith("http://localhost:5173/#")
    assert "oauth_email=oauth-user%40gmail.com" in loc
    assert "oauth_token=oauth2%3Atok-xyz" in loc

    # Session is immediately active for subsequent authenticated calls
    briefing = client.get("/api/agent/briefing?email=oauth-user@gmail.com")
    assert briefing.status_code == 200


def test_email_service_uses_xoauth2_for_oauth_credentials():
    from config import Config
    from services.email.email_service import EmailService

    svc = EmailService(Config())
    fake_imap = MagicMock()
    with patch("services.email.email_service.imaplib.IMAP4_SSL", return_value=fake_imap):
        svc.connect_imap("user@gmail.com", "oauth2:my-access-token")
    fake_imap.login.assert_not_called()
    fake_imap.authenticate.assert_called_once()
    mech, cb = fake_imap.authenticate.call_args[0]
    assert mech == "XOAUTH2"
    assert cb(b"") == b"user=user@gmail.com\x01auth=Bearer my-access-token\x01\x01"

    fake_smtp = MagicMock()
    fake_smtp.docmd.return_value = (235, b"2.7.0 Accepted")
    with patch("services.email.email_service.smtplib.SMTP_SSL", return_value=fake_smtp):
        svc.connect_smtp("user@gmail.com", "oauth2:my-access-token")
    fake_smtp.login.assert_not_called()
    fake_smtp.docmd.assert_called_once()
    cmd, arg = fake_smtp.docmd.call_args[0]
    assert cmd == "AUTH"
    assert arg.startswith("XOAUTH2 ")


@pytest.mark.integration
def test_google_oauth_refresh_token_flow(client, monkeypatch):
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_SECRET", raising=False)
    assert client.post("/api/auth/google/refresh", json={"email": "u@gmail.com"}).status_code == 503

    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "test-client-secret")

    # Unauthenticated returns 401
    assert client.post("/api/auth/google/refresh", json={"email": "u@gmail.com"}).status_code == 401

    # Complete OAuth callback with a refresh_token stored in memory
    state = client.get("/api/auth/google/start").get_json()["state"]
    with patch(
        "routes.auth_routes.exchange_code_for_tokens",
        return_value={"access_token": "tok-old", "refresh_token": "ref-secret-1"},
    ), patch("routes.auth_routes.fetch_google_userinfo", return_value={"email": "u@gmail.com"}):
        cb = client.get(f"/api/auth/google/callback?code=c1&state={state}")
    assert cb.status_code == 302

    # Refresh uses stored refresh_token and returns fresh oauth2: token
    with patch(
        "routes.auth_routes.refresh_access_token",
        return_value={"access_token": "tok-new", "expires_in": 3600},
    ) as mock_ref:
        ref_resp = client.post("/api/auth/google/refresh", json={"email": "u@gmail.com"})
    assert ref_resp.status_code == 200
    body = ref_resp.get_json()
    assert body["success"] is True
    assert body["oauth_token"] == "oauth2:tok-new"
    assert body["expires_in"] == 3600
    mock_ref.assert_called_once_with("ref-secret-1")
