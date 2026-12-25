"""P0 REST API tests for auth_routes.py (/api/login, /api/logout)."""

from unittest.mock import patch

import pytest


@pytest.mark.integration
def test_login_and_logout_flow(client):
    login_resp = client.post(
        "/api/login",
        json={"email": "alice@example.com", "app_password": "secret-password"},
    )
    assert login_resp.status_code == 200
    body = login_resp.get_json()
    assert body["success"] is True
    assert body["session_id"]

    logout_resp = client.post("/api/logout", json={"email": "alice@example.com"})
    assert logout_resp.status_code == 200
    assert logout_resp.get_json()["success"] is True


@pytest.mark.exception
def test_login_missing_email_returns_400(client):
    resp = client.post("/api/login", json={"app_password": "secret"})
    assert resp.status_code == 400
    assert "error" in resp.get_json()


@pytest.mark.exception
def test_login_missing_app_password_returns_400(client):
    resp = client.post("/api/login", json={"email": "alice@example.com"})
    assert resp.status_code == 400
    assert "error" in resp.get_json()


@pytest.mark.exception
def test_logout_missing_email_returns_400(client):
    resp = client.post("/api/logout", json={})
    assert resp.status_code == 400
    assert "error" in resp.get_json()


@pytest.mark.exception
def test_login_unexpected_exception_returns_500(client):
    with patch("routes.auth_routes.User") as mock_user:
        mock_user.query.filter_by.side_effect = RuntimeError("DB connection lost")
        resp = client.post(
            "/api/login",
            json={"email": "alice@example.com", "app_password": "secret"},
        )
    assert resp.status_code == 500
    assert "DB connection lost" in resp.get_json()["error"]


@pytest.mark.integration
def test_login_does_not_log_plaintext_app_password(client, capsys):
    secret = "super-secret-app-pw-1234"
    resp = client.post(
        "/api/login",
        json={"email": "alice@example.com", "app_password": secret},
    )
    assert resp.status_code == 200
    captured = capsys.readouterr()
    assert secret not in captured.out
    assert secret not in captured.err
