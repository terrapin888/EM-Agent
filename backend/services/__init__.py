"""
Business logic services module

This package contains the following services:
- EmailService: IMAP/SMTP email handling
- AttachmentService: attachments + AI analysis (YOLO, OCR)
- TodoService: extract todos from emails
- ChatbotService: chatbot and integrated AI features
"""

from .email_service import EmailService
from .attachment_service import AttachmentService
from .todo_service import TodoService
from .chatbot_service import ChatbotService

__all__ = [
    'EmailService',
    'AttachmentService', 
    'TodoService',
    'ChatbotService'
]

__version__ = '1.0.0'