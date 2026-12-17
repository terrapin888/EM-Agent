"""P2 REST API tests for mail_management_routes.py."""

import pytest


@pytest.mark.integration
def test_usage_and_cleanup_settings_authenticated(auth_client):
    client, _ = auth_client

    assert client.get("/api/usage/stats").status_code == 200
    assert client.get("/api/usage/daily").status_code == 200
    assert client.get("/api/mail-cleanup/settings").status_code == 200


@pytest.mark.exception
def test_mail_management_unauthenticated_returns_401(client):
    assert client.get("/api/usage/stats").status_code == 401
    assert client.get("/api/usage/daily").status_code == 401
    assert client.get("/api/mail-cleanup/settings").status_code == 401
    assert client.put("/api/mail-cleanup/settings", json={}).status_code == 401
    assert client.post("/api/mail-cleanup/preview", json={}).status_code == 401
    assert client.post("/api/mail-cleanup/execute", json={}).status_code == 401
