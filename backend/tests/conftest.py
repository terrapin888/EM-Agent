"""Shared pytest fixtures for backend integration and exception tests.

Stubs heavy ML/OCR modules and mocks AIModels so tests run in seconds
without ONNX model files or external APIs.
"""

import os
import sys
import types
from unittest.mock import MagicMock, patch

import pytest


# Heavy ML/OCR/external modules that are never needed in REST API tests.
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


def _install_module_stubs():
    """Register lightweight MagicMock stubs for heavy optional modules."""
    for mod_name in _OPTIONAL_HEAVY_MODULES:
        if mod_name in sys.modules:
            continue
        stub = types.ModuleType(mod_name)
        stub.__getattr__ = lambda name, _m=mod_name: MagicMock()
        sys.modules[mod_name] = stub


_install_module_stubs()


@pytest.fixture(scope="session")
def mock_ai_models():
    """Return a mocked AIModels instance with no heavy model loading."""
    ai = MagicMock()
    ai.summarizer = MagicMock()
    ai.yolo_model = None
    ai.qwen_model = None
    ai.ocr_reader = None
    return ai


@pytest.fixture(scope="session")
def _base_app(tmp_path_factory, mock_ai_models):
    """Create the Flask app once per test session with in-memory SQLite."""
    from config import Config

    os.environ["LLM_DISABLE_AUTO_PROBE"] = "1"
    sessions_dir = tmp_path_factory.mktemp("user_sessions")
    orig_uri = Config.SQLALCHEMY_DATABASE_URI
    Config.SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    Config.USER_DATA_DIR = sessions_dir
    Config.USER_SESSIONS_DIR = str(sessions_dir)

    try:
        with patch("app.AIModels", return_value=mock_ai_models):
            from app import create_app

            flask_app = create_app()
            flask_app.config.update(
                TESTING=True,
                SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
            )
    finally:
        Config.SQLALCHEMY_DATABASE_URI = orig_uri

    yield flask_app


@pytest.fixture
def app(_base_app):
    """Provide a clean DB state for each test."""
    from db.database import db

    with _base_app.app_context():
        db.create_all()
        yield _base_app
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
