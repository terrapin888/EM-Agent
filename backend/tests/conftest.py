"""Shared pytest fixtures for backend integration and exception tests.

Stubs heavy ML/OCR modules when they are not installed (e.g., in CI) and
mocks AIModels so tests run fast without ONNX model files or external APIs.
"""

import sys
import types
from unittest.mock import MagicMock, patch

import pytest


# Optional heavy dependencies that may not be installed in lightweight CI.
_OPTIONAL_HEAVY_MODULES = [
    "torch",
    "transformers",
    "sklearn",
    "sklearn.metrics",
    "sklearn.metrics.pairwise",
    "huggingface_hub",
    "ultralytics",
    "cv2",
    "easyocr",
    "PIL",
    "PIL.Image",
    "numpy",
    "pandas",
    "pdfplumber",
    "PyPDF2",
    "docx",
    "pptx",
    "pdf2image",
    "nomic",
    "pymysql",
    "onnxruntime",
    "google",
    "google.auth",
    "google.auth.transport",
    "google.auth.transport.requests",
    "google.oauth2",
    "google.oauth2.credentials",
    "google_auth_oauthlib",
    "google_auth_oauthlib.flow",
    "googleapiclient",
    "googleapiclient.discovery",
    "googleapiclient.errors",
]


def _install_missing_module_stubs():
    """Register lightweight MagicMock stubs for missing optional modules."""
    for mod_name in _OPTIONAL_HEAVY_MODULES:
        if mod_name in sys.modules:
            continue
        try:
            __import__(mod_name)
        except ImportError:
            stub = types.ModuleType(mod_name)
            stub.__getattr__ = lambda name, _m=mod_name: MagicMock()
            sys.modules[mod_name] = stub


_install_missing_module_stubs()


@pytest.fixture
def mock_ai_models():
    """Return a mocked AIModels instance with no heavy model loading."""
    ai = MagicMock()
    ai.summarizer = MagicMock()
    ai.yolo_model = None
    ai.qwen_model = None
    ai.ocr_reader = None
    return ai


@pytest.fixture
def app(tmp_path, mock_ai_models, monkeypatch):
    """Create a Flask app configured with an in-memory SQLite DB and mocked AIModels."""
    from config import Config

    monkeypatch.setattr(Config, "SQLALCHEMY_DATABASE_URI", "sqlite:///:memory:", raising=False)
    monkeypatch.setattr(Config, "USER_SESSIONS_DIR", str(tmp_path / "user_sessions"), raising=False)
    monkeypatch.setenv("LLM_DISABLE_AUTO_PROBE", "1")

    with patch("app.AIModels", return_value=mock_ai_models):
        from app import create_app
        from db.database import db

        flask_app = create_app()
        flask_app.config.update(
            TESTING=True,
            SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        )

        with flask_app.app_context():
            db.create_all()
            yield flask_app
            db.session.remove()
            db.drop_all()


@pytest.fixture
def client(app):
    """Return a Flask test client."""
    return app.test_client()


@pytest.fixture
def auth_client(client):
    """Return (client, email) with an active logged-in session."""
    email = "test@example.com"
    resp = client.post(
        "/api/login",
        json={"email": email, "app_password": "test-app-password"},
    )
    assert resp.status_code == 200
    return client, email

