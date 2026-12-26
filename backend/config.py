# config.py - configuration management (fixes Nomic token error)

import os
import secrets
from pathlib import Path

_DEFAULT_EPHEMERAL_SECRET = secrets.token_hex(32)


def _parse_cors_origins(raw: str | None) -> list[str]:
    text = (raw or "http://localhost:5173,http://127.0.0.1:5173").strip()
    if text == "*":
        return ["*"]
    origins = [item.strip() for item in text.split(",") if item.strip()]
    return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]


class Config:
    # Flask settings (env-overridable; generates a cryptographically strong key if unset)
    SECRET_KEY = os.getenv('SECRET_KEY') or _DEFAULT_EPHEMERAL_SECRET
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv('SESSION_COOKIE_SAMESITE', 'Lax')
    CORS_ORIGINS = _parse_cors_origins(os.getenv('CORS_ORIGINS'))
    
    # Directory settings
    BASE_DIR = Path(__file__).parent
    INSTANCE_DIR = BASE_DIR / "instance"
    USER_DATA_DIR = BASE_DIR / "user_sessions"
    ATTACHMENT_FOLDER = "static/attachments"
    
    # AI model settings
    YOLO_MODEL = 'yolov8n.pt'
    QWEN_MODEL = "Qwen/Qwen2-1.5B-Instruct"

    # Multi-processor LLM & ONNX settings (env-overridable)
    LLM_PROVIDER = os.getenv('LLM_PROVIDER', 'auto')
    LLM_MODEL = os.getenv('LLM_MODEL', '')
    LLM_BASE_URL = os.getenv('LLM_BASE_URL', '')
    LLM_TIMEOUT_SEC = float(os.getenv('LLM_TIMEOUT_SEC', '45'))
    LLM_CACHE_SIZE = int(os.getenv('LLM_CACHE_SIZE', '64'))
    LLM_NON_THINKING = os.getenv('LLM_NON_THINKING', '1')
    ONNX_MODEL_DIR = os.getenv('ONNX_MODEL_DIR', '')
    ONNX_PROVIDER_ORDER = os.getenv('ONNX_PROVIDER_ORDER', '')
    
    # API tokens (read from environment variables)
    NOMIC_TOKEN = os.getenv('NOMIC_TOKEN', '')
    HF_TOKEN = os.getenv('HF_TOKEN', '')
    
    # Email settings
    GMAIL_IMAP_SERVER = "imap.gmail.com"
    GMAIL_SMTP_SERVER = "smtp.gmail.com"
    SMTP_PORT = 465

    SQLALCHEMY_DATABASE_URI = os.getenv(
        'DATABASE_URL',
        f"sqlite:///{(INSTANCE_DIR / 'mailpilot.db').as_posix()}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Cache settings
    MAX_CACHE_SIZE = 100
    
    # Classification labels
    CANDIDATE_LABELS = [
        "university.",
        "spam mail.",
        "company.",
        "security alert."
    ]
    
    
    @classmethod
    def init_directories(cls):
        """Create required directories"""
        cls.INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
        cls.USER_DATA_DIR.mkdir(exist_ok=True)
        os.makedirs(cls.ATTACHMENT_FOLDER, exist_ok=True)
        
    @classmethod
    def validate_tokens(cls):
        """Validate optional external tokens"""
        issues = []

        if not cls.NOMIC_TOKEN or cls.NOMIC_TOKEN in ('token here', 'your-token-here'):
            issues.append("NOMIC_TOKEN is not set.")

        if not cls.HF_TOKEN or cls.HF_TOKEN == 'your-hf-token-here':
            issues.append("HF_TOKEN is not set.")

        return issues
