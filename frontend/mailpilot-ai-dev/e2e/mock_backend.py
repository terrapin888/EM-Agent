"""Run the real Flask backend for E2E tests with external boundaries mocked.

Mocked: Gmail IMAP/SMTP, AI classification/summarization (ONNX/Qwen) and the
chatbot LLM pipeline. Real: routing, login sessions, SQLAlchemy (temp SQLite),
settings, signatures, todos and todo extraction.

Usage (from frontend/mailpilot-ai-dev): python e2e/mock_backend.py
"""

import copy
import os
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import MagicMock

# Backend logs contain emoji; avoid UnicodeEncodeError on non-UTF-8 consoles (e.g. Windows cp949).
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

E2E_DIR = Path(__file__).resolve().parent
BACKEND_DIR = E2E_DIR.parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(E2E_DIR))

# Heavy ML/OCR libraries are not needed because AI is mocked; stub them when absent.
_OPTIONAL_HEAVY_MODULES = [
    "torch", "transformers", "sklearn", "sklearn.metrics", "sklearn.metrics.pairwise",
    "huggingface_hub", "ultralytics", "cv2", "easyocr", "PIL", "PIL.Image", "numpy",
    "pandas", "pdfplumber", "PyPDF2", "docx", "pptx", "pdf2image", "nomic", "pymysql",
    "onnxruntime",
]
for _name in _OPTIONAL_HEAVY_MODULES:
    try:
        __import__(_name)
    except ImportError:
        _stub = types.ModuleType(_name)
        _stub.__getattr__ = lambda attr, _m=_name: MagicMock()
        sys.modules[_name] = _stub

import fixtures  # noqa: E402
from flask import jsonify  # noqa: E402

import app as app_module  # noqa: E402
import routes.email_routes as email_routes  # noqa: E402
from config import Config  # noqa: E402
from services.chatbot.chatbot_service import ChatbotService  # noqa: E402
from services.email.email_service import EmailService  # noqa: E402

PORT = 5001  # the frontend calls http://localhost:5001 directly
SENT_LOG = []


class FakeAIModels(MagicMock):
    """Stands in for AIModels: no model loading, deterministic classification."""

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.summarizer = None
        self.qwen_model = None
        self.yolo_model = None

    def classify_email(self, text):
        return {"classification": fixtures.CLASSIFICATION_BY_BODY.get(text, "company."), "confidence": 1.0}

    def load_qwen_model(self):
        return False


def _strip_fixture_fields(mails):
    mails = copy.deepcopy(mails)
    for mail in mails:
        mail.pop("classification", None)
    return mails


def fake_fetch_emails(self, username, password, count=5, after_date=None):
    return [] if after_date else _strip_fixture_fields(fixtures.INBOX)


def fake_fetch_sent_emails(self, username, password, count=5, after_date=None):
    return _strip_fixture_fields(fixtures.SENT)


def fake_send_email(self, username, password, to, subject, body, from_header=None, is_html=False):
    SENT_LOG.append({"from": username, "to": to, "subject": subject})
    return True


def fake_process_user_input(self, user_input, user_email, app_password):
    return {"response": f"E2E bot reply: {user_input}", "action": "unknown", "confidence": 1.0}, 200


def build_app():
    os.environ["LLM_DISABLE_AUTO_PROBE"] = "1"
    data_dir = Path(tempfile.mkdtemp(prefix="emagent-e2e-"))
    Config.SQLALCHEMY_DATABASE_URI = f"sqlite:///{(data_dir / 'e2e.db').as_posix()}"
    Config.USER_DATA_DIR = data_dir / "user_sessions"
    Config.USER_DATA_DIR.mkdir()

    app_module.AIModels = FakeAIModels
    email_routes._summarize_with_qwen = lambda text, ai_models=None, **_kwargs: f"Summary: {text[:60]}"
    EmailService.fetch_emails = fake_fetch_emails
    EmailService.fetch_sent_emails = fake_fetch_sent_emails
    EmailService.send_email = fake_send_email
    ChatbotService.process_user_input = fake_process_user_input

    flask_app = app_module.create_app()
    flask_app.config["SQLALCHEMY_DATABASE_URI"] = Config.SQLALCHEMY_DATABASE_URI

    @flask_app.route("/api/e2e/health")
    def e2e_health():
        return jsonify({"ok": True})

    @flask_app.route("/api/e2e/sent-log")
    def e2e_sent_log():
        return jsonify({"sent": SENT_LOG})

    with flask_app.app_context():
        from db.database import db

        db.create_all()

    return flask_app


if __name__ == "__main__":
    build_app().run(host="127.0.0.1", port=PORT, debug=False, use_reloader=False)
