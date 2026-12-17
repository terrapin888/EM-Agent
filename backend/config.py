# config.py - configuration management (fixes Nomic token error)

import os
from pathlib import Path

class Config:
    # Flask settings
    SECRET_KEY = 'your-secret-key-here'
    
    # Directory settings
    BASE_DIR = Path(__file__).parent
    USER_DATA_DIR = BASE_DIR / "user_sessions"
    ATTACHMENT_FOLDER = "static/attachments"
    
    # AI model settings
    YOLO_MODEL = 'yolov8n.pt'
    QWEN_MODEL = "Qwen/Qwen2-1.5B-Instruct"
    
    # API tokens (read from environment variables)
    NOMIC_TOKEN = os.getenv('NOMIC_TOKEN', 'token here')  # replace with real token
    
    # Email settings
    GMAIL_IMAP_SERVER = "imap.gmail.com"
    GMAIL_SMTP_SERVER = "smtp.gmail.com"
    SMTP_PORT = 465

    SQLALCHEMY_DATABASE_URI = 'mysql+pymysql://root:password@localhost/mailpilot'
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
