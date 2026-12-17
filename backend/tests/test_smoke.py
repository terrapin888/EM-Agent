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
