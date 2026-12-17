"""
Flask routes module

This package contains the following route factories:
- create_auth_routes: authentication routes
- create_email_routes: email routes
- create_todo_routes: todo management routes
- create_chatbot_routes: chatbot routes
- create_attachment_routes: attachment routes
"""

from .auth_routes import create_auth_routes
from .email_routes import create_email_routes
from .todo_routes import create_todo_routes
from .chatbot_routes import create_chatbot_routes
from .attachment_routes import create_attachment_routes

__all__ = [
    'create_auth_routes',
    'create_email_routes',
    'create_todo_routes', 
    'create_chatbot_routes',
    'create_attachment_routes'
]

__version__ = '1.0.0'