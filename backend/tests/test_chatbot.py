"""P2 REST API tests for chatbot_routes.py."""

from unittest.mock import patch

import pytest


@pytest.mark.integration
def test_chatbot_success_with_mocked_service(auth_client):
    client, email = auth_client
    with patch(
        "services.chatbot.chatbot_service.ChatbotService.process_user_input",
        return_value=({"response": "Hello from mocked bot"}, 200),
    ):
        resp = client.post(
            "/api/chatbot",
            json={"email": email, "user_input": "Summarize my inbox"},
        )
    assert resp.status_code == 200
    assert resp.get_json()["response"] == "Hello from mocked bot"


@pytest.mark.exception
def test_chatbot_empty_input_returns_400(auth_client):
    client, email = auth_client
    resp = client.post("/api/chatbot", json={"email": email, "user_input": ""})
    assert resp.status_code == 400
    assert "error" in resp.get_json()


@pytest.mark.exception
def test_chatbot_unauthenticated_returns_401(client):
    resp = client.post(
        "/api/chatbot",
        json={"email": "nobody@example.com", "user_input": "Hello"},
    )
    assert resp.status_code == 401


@pytest.mark.exception
def test_chatbot_service_exception_returns_500(auth_client):
    client, email = auth_client
    with patch(
        "services.chatbot.chatbot_service.ChatbotService.process_user_input",
        side_effect=RuntimeError("Model timeout"),
    ):
        resp = client.post(
            "/api/chatbot",
            json={"email": email, "user_input": "Hello"},
        )
    assert resp.status_code == 500
    assert "Model timeout" in resp.get_json()["error"]


@pytest.mark.exception
def test_generate_ai_reply_missing_fields_returns_400(auth_client):
    client, email = auth_client
    resp = client.post("/api/generate-ai-reply", json={"email": email})
    assert resp.status_code == 400
    assert "error" in resp.get_json()
