"""Baseline smoke and error-handling tests for the backend Flask app."""

import pytest


@pytest.mark.integration
def test_health_check_returns_200(client):
    response = client.get("/")
    assert response.status_code == 200


@pytest.mark.integration
def test_session_info_returns_expected_keys(client):
    response = client.get("/api/session-info")
    assert response.status_code == 200
    data = response.get_json()
    assert "active_sessions" in data
    assert "yolo_model_loaded" in data
    assert "qwen_model_loaded" in data
    assert "ocr_model_loaded" in data


@pytest.mark.exception
def test_unknown_route_returns_404(client):
    response = client.get("/api/this-route-does-not-exist")
    assert response.status_code == 404


def test_security_defaults_and_cors_config(app):
    from config import Config, _parse_cors_origins

    assert app.secret_key
    assert app.secret_key not in ("your-secret-key-here", "dev-secret-key-for-sessions-2024")
    assert len(app.secret_key) >= 32
    assert app.config.get("SESSION_COOKIE_HTTPONLY") is True
    assert "http://localhost:5173" in Config.CORS_ORIGINS
    assert _parse_cors_origins("https://a.example, https://b.example") == [
        "https://a.example",
        "https://b.example",
    ]
