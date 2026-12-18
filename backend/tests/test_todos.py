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


def test_todo_service_smart_date_iso_regression_and_offline_llm_fallback(monkeypatch):
    from ai.llm_provider import LLMUnavailableError
    from services.todo.todo_service import TodoService

    svc = TodoService(config={})
    assert svc._extract_smart_date("Submit report by 2027-01-15.") == "2027-01-15"
    assert svc._extract_smart_date("Target date 2027.3.5.") == "2027-03-05"
    assert svc._extract_smart_date("No specific date here.") is None

    class OfflineRouter:
        def chat(self, *_args, **_kwargs):
            raise LLMUnavailableError("offline")

    monkeypatch.setattr("services.todo.todo_service.get_llm_router", lambda: OfflineRouter())
    result = svc.extract_todos_from_email(
        "We have a project meeting on 2027-01-15 at 3 PM. Please submit the agenda by deadline 2027-01-15.",
        "Project meeting",
        "alice@example.com",
        "2026-12-18",
    )
    assert result["success"] is True
    assert result["extraction_method"] == "improved_ai_analysis"
    assert result["total_count"] >= 1
    assert any(t.get("date") == "2027-01-15" for t in result["todos"])
