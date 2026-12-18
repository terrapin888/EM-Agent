"""Shared authentication and UTC timestamp helpers for backend routes and services."""

from datetime import datetime, timezone
from flask import jsonify


def utc_now():
    """Return a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def require_user_session(session_manager, user_email, *, include_success=False):
    """Return a 401 Flask response tuple if the user session is missing, else None."""
    if not user_email or not session_manager.session_exists(user_email):
        payload = {"error": "Login required."}
        if include_success:
            payload = {"success": False, "error": "Login required."}
        return jsonify(payload), 401
    return None
