"""Mail provider presets and custom corporate IMAP/SMTP server resolution."""

from __future__ import annotations

from typing import Any

MAIL_PROVIDER_PRESETS: dict[str, dict[str, Any]] = {
    "gmail": {
        "id": "gmail",
        "label": "Gmail (Google)",
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 465,
        "smtp_starttls": False,
    },
    "outlook": {
        "id": "outlook",
        "label": "Outlook / Microsoft 365",
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
        "smtp_starttls": True,
    },
    "naver": {
        "id": "naver",
        "label": "Naver Mail / Naver Works",
        "imap_host": "imap.naver.com",
        "imap_port": 993,
        "smtp_host": "smtp.naver.com",
        "smtp_port": 465,
        "smtp_starttls": False,
    },
    "daum": {
        "id": "daum",
        "label": "Daum / Kakao Mail",
        "imap_host": "imap.daum.net",
        "imap_port": 993,
        "smtp_host": "smtp.daum.net",
        "smtp_port": 465,
        "smtp_starttls": False,
    },
    "custom": {
        "id": "custom",
        "label": "Custom Corporate IMAP / SMTP",
        "imap_host": "",
        "imap_port": 993,
        "smtp_host": "",
        "smtp_port": 587,
        "smtp_starttls": True,
    },
}

_DOMAIN_PRESET_MAP = {
    "gmail.com": "gmail",
    "googlemail.com": "gmail",
    "outlook.com": "outlook",
    "hotmail.com": "outlook",
    "live.com": "outlook",
    "office365.com": "outlook",
    "naver.com": "naver",
    "daum.net": "daum",
    "hanmail.net": "daum",
    "kakao.com": "daum",
}


def list_mail_providers() -> list[dict[str, Any]]:
    return [dict(v) for v in MAIL_PROVIDER_PRESETS.values()]


def _safe_port(val: Any, default: int) -> int:
    try:
        port = int(val)
        return port if 1 <= port <= 65535 else default
    except (TypeError, ValueError):
        return default


def resolve_mail_server_config(
    *,
    provider: str | None = None,
    email: str | None = None,
    imap_host: str | None = None,
    imap_port: Any = None,
    smtp_host: str | None = None,
    smtp_port: Any = None,
    smtp_starttls: Any = None,
) -> dict[str, Any]:
    """Resolve effective IMAP/SMTP host, port, and TLS mode for a login session."""
    key = (provider or "").strip().lower()
    if not key or key == "auto":
        domain = (email or "").split("@")[-1].strip().lower() if email and "@" in email else ""
        key = _DOMAIN_PRESET_MAP.get(domain, "gmail")

    preset = MAIL_PROVIDER_PRESETS.get(key, MAIL_PROVIDER_PRESETS["gmail"])
    resolved_imap = (imap_host or "").strip() or preset["imap_host"]
    resolved_smtp = (smtp_host or "").strip() or preset["smtp_host"]
    resolved_imap_port = _safe_port(imap_port, preset["imap_port"])
    resolved_smtp_port = _safe_port(smtp_port, preset["smtp_port"])
    if smtp_starttls is None:
        resolved_starttls = bool(preset["smtp_starttls"]) if not smtp_port else (resolved_smtp_port == 587)
    else:
        resolved_starttls = bool(smtp_starttls)

    return {
        "provider": key if key in MAIL_PROVIDER_PRESETS else "custom",
        "imap_host": resolved_imap,
        "imap_port": resolved_imap_port,
        "smtp_host": resolved_smtp,
        "smtp_port": resolved_smtp_port,
        "smtp_starttls": resolved_starttls,
    }
