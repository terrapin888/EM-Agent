"""Background scheduler for running due proactive daily briefings."""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

from models.db import db
from models.tables import AgentRule
from services.agent_service import AgentService


class AgentScheduler:
    """Periodically checks enabled schedule rules and triggers due briefings."""

    def __init__(self, flask_app, interval_sec: int = 60):
        self.app = flask_app
        self.interval_sec = max(5, int(interval_sec))
        self.agent_service = AgentService()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def run_once(self, now: datetime | None = None) -> list[dict[str, Any]]:
        """Evaluate all enabled schedule rules against `now` (UTC/local matching HH:MM)."""
        current = now or datetime.now()
        hhmm = current.strftime("%H:%M")
        today_str = current.strftime("%Y-%m-%d")
        triggered: list[dict[str, Any]] = []

        with self.app.app_context():
            rules = AgentRule.query.filter_by(rule_type="schedule", enabled=True).all()
            for rule in rules:
                cond = rule.get_condition()
                target_time = (cond.get("time") or "09:00").strip()
                if target_time != hhmm:
                    continue
                if rule.last_triggered_at and rule.last_triggered_at.strftime("%Y-%m-%d") == today_str:
                    continue

                briefing = self.agent_service.generate_briefing(rule.user_email, save_message=True)
                rule.last_triggered_at = current
                db.session.commit()
                triggered.append({
                    "rule_id": rule.id,
                    "user_email": rule.user_email,
                    "headline": briefing["headline"],
                })

        return triggered

    def _loop(self) -> None:
        while not self._stop_event.wait(self.interval_sec):
            try:
                self.run_once()
            except Exception as exc:
                print(f"[⚠️ AgentScheduler] error: {exc}")

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="em-agent-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
