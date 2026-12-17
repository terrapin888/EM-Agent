"""P1 REST API tests for settings_routes.py."""

import pytest


@pytest.mark.integration
def test_settings_structure_returns_200(client):
    resp = client.get("/api/settings/structure")
    assert resp.status_code == 200
    assert resp.get_json() is not None


@pytest.mark.integration
def test_get_and_reset_settings_authenticated(auth_client):
    client, email = auth_client

    get_resp = client.get(f"/api/settings?email={email}")
    assert get_resp.status_code == 200

    reset_resp = client.post("/api/settings/reset", json={"email": email})
    assert reset_resp.status_code == 200


@pytest.mark.exception
def test_settings_unauthenticated_returns_401(client):
    assert client.get("/api/settings").status_code == 401
    assert client.get("/api/settings/GENERAL").status_code == 401
    assert client.get("/api/settings/GENERAL/READ").status_code == 401
    assert client.get("/api/settings/GENERAL/READ/itemsPerPage").status_code == 401
    assert client.post("/api/settings/reset", json={}).status_code == 401


@pytest.mark.exception
def test_settings_update_missing_value_returns_400(auth_client):
    client, _ = auth_client
    resp = client.put("/api/settings/GENERAL/READ/itemsPerPage", json={})
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False
