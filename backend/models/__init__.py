"""
AI models and user session management module

This package contains:
- AIModels: integrated management of AI models such as YOLO, Qwen and OCR
- UserSessionManager: user sessions and file-based data storage
"""

from .ai_models import AIModels
from .user_session import UserSessionManager

# Classes available directly from the package
__all__ = [
    'AIModels',
    'UserSessionManager'
]

# Version info
__version__ = '1.0.0'