"""P1 REST API tests for todo_routes.py."""

import pytest


@pytest.mark.integration
def test_todo_crud_lifecycle(auth_client):
    client, email = auth_client

    # Create
    create_resp = client.post(
        "/api/todos",
        json={"email": email, "title": "Write backend tests", "priority": "high"},
    )
    assert create_resp.status_code in (200, 201)
    created = create_resp.get_json()
    todo_id = created.get("id") or (created.get("todo") or {}).get("id")

    # Read
    get_resp = client.get(f"/api/todos?email={email}")
    assert get_resp.status_code == 200

    # Update & Delete if ID returned
    if todo_id is not None:
        put_resp = client.put(
            "/api/todos",
            json={"email": email, "id": todo_id, "completed": True},
        )
        assert put_resp.status_code == 200

        del_resp = client.delete(
            "/api/todos",
            json={"email": email, "id": todo_id},
        )
        assert del_resp.status_code == 200


@pytest.mark.exception
def test_todos_missing_email_returns_400(client):
    resp = client.get("/api/todos")
    assert resp.status_code == 400


@pytest.mark.exception
def test_todos_unauthenticated_returns_401(client):
    resp = client.get("/api/todos?email=nobody@example.com")
    assert resp.status_code == 401


@pytest.mark.exception
def test_todos_update_not_found_returns_404(auth_client):
    client, email = auth_client
    resp = client.put(
        "/api/todos",
        json={"email": email, "id": 999999, "title": "Missing"},
    )
    assert resp.status_code == 404


@pytest.mark.exception
def test_todos_delete_not_found_returns_404(auth_client):
    client, email = auth_client
    resp = client.delete(
        "/api/todos",
        json={"email": email, "id": 999999},
    )
    assert resp.status_code == 404


@pytest.mark.exception
def test_extract_todos_unauthenticated_returns_401(client):
    resp = client.post("/api/extract-todos", json={"email": "nobody@example.com"})
    assert resp.status_code == 401


@pytest.mark.exception
def test_cleanup_duplicates_missing_email_returns_400(client):
    resp = client.post("/api/todos/cleanup-duplicates", json={})
    assert resp.status_code == 400


@pytest.mark.exception
def test_cleanup_duplicates_unauthenticated_returns_401(client):
    resp = client.post(
        "/api/todos/cleanup-duplicates",
        json={"email": "nobody@example.com"},
    )
    assert resp.status_code == 401
