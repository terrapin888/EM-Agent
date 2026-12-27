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


@pytest.mark.integration
def test_desktop_static_frontend_serving(tmp_path, monkeypatch, mock_ai_models):
    from unittest.mock import patch
    from config import Config

    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>EM-Agent Desktop</body></html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")

    monkeypatch.setenv("FRONTEND_DIST_DIR", str(dist))
    orig_uri = Config.SQLALCHEMY_DATABASE_URI
    Config.SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    try:
        with patch("app.AIModels", return_value=mock_ai_models):
            from app import create_app
            desktop_app = create_app()
            desktop_app.config.update(TESTING=True)
            c = desktop_app.test_client()
            root_resp = c.get("/")
            assert root_resp.status_code == 200
            assert "EM-Agent Desktop" in root_resp.get_data(as_text=True)

            js_resp = c.get("/assets/app.js")
            assert js_resp.status_code == 200
            assert "console.log" in js_resp.get_data(as_text=True)

            health = c.get("/api/health")
            assert health.status_code == 200
            assert health.get_json()["desktop_ui"] is True
    finally:
        Config.SQLALCHEMY_DATABASE_URI = orig_uri
