"""Google OAuth2 helper for Gmail IMAP/SMTP XOAUTH2 authentication.

Uses standard `requests` + `urllib.parse` (zero extra dependencies) and reads
configuration from environment variables:
  - GOOGLE_OAUTH_CLIENT_ID
  - GOOGLE_OAUTH_CLIENT_SECRET
  - GOOGLE_OAUTH_REDIRECT_URI (default: http://localhost:5001/api/auth/google/callback)
  - FRONTEND_URL (default: http://localhost:5173)
"""

from __future__ import annotations

import base64
import os
from urllib.parse import urlencode

import requests

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_ENDPOINT = "https://www.googleapis.com/oauth2/v2/userinfo"
GOOGLE_GMAIL_SCOPES = "https://mail.google.com/ openid email"
OAUTH_TOKEN_PREFIX = "oauth2:"


def get_oauth_config() -> dict[str, str]:
    return {
        "client_id": (os.getenv("GOOGLE_OAUTH_CLIENT_ID") or "").strip(),
        "client_secret": (os.getenv("GOOGLE_OAUTH_CLIENT_SECRET") or "").strip(),
        "redirect_uri": (
            os.getenv("GOOGLE_OAUTH_REDIRECT_URI")
            or "http://localhost:5001/api/auth/google/callback"
        ).strip(),
        "frontend_url": (os.getenv("FRONTEND_URL") or "http://localhost:5173").strip().rstrip("/"),
    }


def is_oauth_configured() -> bool:
    cfg = get_oauth_config()
    return bool(cfg["client_id"] and cfg["client_secret"])


def build_google_auth_url(state: str) -> str:
    cfg = get_oauth_config()
    if not (cfg["client_id"] and cfg["client_secret"]):
        raise RuntimeError(
            "Google OAuth2 is not configured. Set GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET."
        )
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": cfg["redirect_uri"],
        "response_type": "code",
        "scope": GOOGLE_GMAIL_SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}"


def exchange_code_for_tokens(code: str, timeout: float = 15.0) -> dict:
    cfg = get_oauth_config()
    resp = requests.post(
        GOOGLE_TOKEN_ENDPOINT,
        data={
            "code": code,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "redirect_uri": cfg["redirect_uri"],
            "grant_type": "authorization_code",
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()


def refresh_access_token(refresh_token: str, timeout: float = 15.0) -> dict:
    """Exchange a Google OAuth2 refresh_token for a fresh access_token."""
    cfg = get_oauth_config()
    if not (cfg["client_id"] and cfg["client_secret"]):
        raise RuntimeError("Google OAuth2 is not configured.")
    resp = requests.post(
        GOOGLE_TOKEN_ENDPOINT,
        data={
            "refresh_token": refresh_token,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "grant_type": "refresh_token",
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()


def fetch_google_userinfo(access_token: str, timeout: float = 15.0) -> dict:
    resp = requests.get(
        GOOGLE_USERINFO_ENDPOINT,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()


def is_oauth_credential(secret: str | None) -> bool:
    return isinstance(secret, str) and secret.startswith(OAUTH_TOKEN_PREFIX) and len(secret) > len(OAUTH_TOKEN_PREFIX)


def extract_oauth_token(secret: str) -> str:
    return secret[len(OAUTH_TOKEN_PREFIX):]


def build_xoauth2_bytes(email: str, access_token: str) -> bytes:
    """Build raw SASL XOAUTH2 authentication string required by Gmail IMAP/SMTP."""
    return f"user={email}\x01auth=Bearer {access_token}\x01\x01".encode("utf-8")


def build_xoauth2_b64(email: str, access_token: str) -> str:
    """Base64-encoded SASL XOAUTH2 payload for SMTP AUTH XOAUTH2."""
    return base64.b64encode(build_xoauth2_bytes(email, access_token)).decode("ascii")
