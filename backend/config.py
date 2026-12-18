# config.py - configuration management (fixes Nomic token error)

import os
from pathlib import Path

class Config:
    # Flask settings
    SECRET_KEY = 'your-secret-key-here'
    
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
    NOMIC_TOKEN = os.getenv('NOMIC_TOKEN', 'token here')  # replace with real token
    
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
        """Validate tokens"""
        issues = []
        
        if cls.NOMIC_TOKEN == 'your-token-here':
            issues.append("NOMIC_TOKEN is not set.")

        if cls.HF_TOKEN == 'your-hf-token-here':
            issues.append("HF_TOKEN is not set.")
            
        return issues
