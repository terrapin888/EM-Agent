"""P1 REST API tests for signature_routes.py."""

import pytest


@pytest.mark.integration
def test_signature_crud_and_status_flow(auth_client):
    client, _ = auth_client

    # Create
    create_resp = client.post(
        "/api/signatures",
        json={"name": "Work", "content": "Best regards, Test"},
    )
    assert create_resp.status_code in (200, 201)
    assert create_resp.get_json()["success"] is True

    # List
    list_resp = client.get("/api/signatures")
    assert list_resp.status_code == 200

    # Status toggle
    status_put = client.put("/api/signatures/status", json={"enabled": True})
    assert status_put.status_code == 200

    status_get = client.get("/api/signatures/status")
    assert status_get.status_code == 200

    active_get = client.get("/api/signatures/active")
    assert active_get.status_code == 200


@pytest.mark.exception
def test_signatures_unauthenticated_returns_401(client):
    assert client.get("/api/signatures").status_code == 401
    assert client.post("/api/signatures", json={"name": "A", "content": "B"}).status_code == 401
    assert client.put("/api/signatures/1", json={"name": "A"}).status_code == 401
    assert client.delete("/api/signatures/1").status_code == 401
    assert client.get("/api/signatures/status").status_code == 401
    assert client.put("/api/signatures/status", json={"enabled": True}).status_code == 401
    assert client.get("/api/signatures/active").status_code == 401


@pytest.mark.exception
def test_create_signature_missing_fields_returns_400(auth_client):
    client, _ = auth_client
    resp = client.post("/api/signatures", json={"name": ""})
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False


@pytest.mark.exception
def test_update_signature_empty_payload_returns_400(auth_client):
    client, _ = auth_client
    resp = client.put("/api/signatures/1", json={})
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False


@pytest.mark.exception
def test_update_signature_status_missing_enabled_returns_400(auth_client):
    client, _ = auth_client
    resp = client.put("/api/signatures/status", json={})
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False
