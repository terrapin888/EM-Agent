"""REST API routes for proactive briefings, watch/schedule rules, and agent timeline messages."""

from flask import Blueprint, Response, jsonify, request

from services.agent.agent_service import AgentService
from services.agent.report_export_service import export_report_csv, export_report_xlsx
from utils.auth_utils import require_user_session


def create_agent_routes(session_manager, agent_service=None):
    agent_bp = Blueprint("agent", __name__)
    service = agent_service or AgentService()

    def _require_auth(email: str | None):
        if not email:
            return jsonify({"success": False, "error": "Email is required."}), 400
        return require_user_session(session_manager, email, include_success=True)

    @agent_bp.route("/api/agent/briefing", methods=["GET"])
    def get_briefing():
        user_email = request.args.get("email")
        err = _require_auth(user_email)
        if err:
            return err

        save_msg = request.args.get("save", "false").lower() in ("1", "true", "yes")
        use_llm = request.args.get("use_llm", "false").lower() in ("1", "true", "yes")
        briefing = service.generate_briefing(user_email, save_message=save_msg, use_llm=use_llm)
        return jsonify({"success": True, "briefing": briefing}), 200

    @agent_bp.route("/api/agent/messages", methods=["GET", "POST"])
    def manage_messages():
        if request.method == "GET":
            user_email = request.args.get("email")
            err = _require_auth(user_email)
            if err:
                return err
            try:
                limit = int(request.args.get("limit", 50))
            except ValueError:
                return jsonify({"success": False, "error": "limit must be an integer."}), 400
            return jsonify({"success": True, "messages": service.list_messages(user_email, limit=limit)}), 200

        data = request.get_json(silent=True) or {}
        user_email = data.get("email")
        err = _require_auth(user_email)
        if err:
            return err
        content = (data.get("content") or "").strip()
        if not content:
            return jsonify({"success": False, "error": "Message content is required."}), 400
        msg = service.add_message(
            user_email=user_email,
            sender=data.get("sender") if data.get("sender") in ("user", "agent") else "user",
            kind=data.get("kind") if data.get("kind") in ("chat", "briefing", "watch_alert") else "chat",
            content=content,
            metadata=data.get("metadata") if isinstance(data.get("metadata"), dict) else {},
        )
        return jsonify({"success": True, "message": msg}), 201

    @agent_bp.route("/api/agent/rules", methods=["GET", "POST"])
    def manage_rules():
        if request.method == "GET":
            user_email = request.args.get("email")
            err = _require_auth(user_email)
            if err:
                return err
            return jsonify({"success": True, "rules": service.list_rules(user_email)}), 200

        data = request.get_json(silent=True) or {}
        user_email = data.get("email")
        err = _require_auth(user_email)
        if err:
            return err
        try:
            rule = service.create_rule(
                user_email,
                command=data.get("command"),
                rule_type=data.get("rule_type"),
                name=data.get("name"),
                condition=data.get("condition"),
                enabled=data.get("enabled", True),
            )
            return jsonify({"success": True, "rule": rule}), 201
        except ValueError as ve:
            return jsonify({"success": False, "error": str(ve)}), 400

    @agent_bp.route("/api/agent/rules/<int:rule_id>", methods=["PUT", "DELETE"])
    def manage_single_rule(rule_id: int):
        data = request.get_json(silent=True) or {}
        user_email = data.get("email") or request.args.get("email")
        err = _require_auth(user_email)
        if err:
            return err

        if request.method == "PUT":
            try:
                updated = service.update_rule(
                    user_email,
                    rule_id,
                    enabled=data.get("enabled"),
                    name=data.get("name"),
                    command=data.get("command"),
                    rule_type=data.get("rule_type"),
                    condition=data.get("condition") if isinstance(data.get("condition"), dict) else None,
                )
            except ValueError as ve:
                return jsonify({"success": False, "error": str(ve)}), 400
            if updated is None:
                return jsonify({"success": False, "error": "Rule not found."}), 404
            return jsonify({"success": True, "rule": updated}), 200

        deleted = service.delete_rule(user_email, rule_id)
        if not deleted:
            return jsonify({"success": False, "error": "Rule not found."}), 404
        return jsonify({"success": True}), 200

    @agent_bp.route("/api/agent/watch/check", methods=["POST"])
    def check_watch_rules():
        data = request.get_json(silent=True) or {}
        user_email = data.get("email")
        err = _require_auth(user_email)
        if err:
            return err
        save_alerts = bool(data.get("save_alerts", False))
        alerts = service.evaluate_watch_rules(user_email, save_alerts=save_alerts)
        return jsonify({"success": True, "alerts": alerts, "count": len(alerts)}), 200

    @agent_bp.route("/api/agent/export", methods=["GET"])
    def export_operations_report():
        """Export stored mail signals, summaries, and todos as CSV or Excel (.xlsx)."""
        user_email = request.args.get("email")
        err = _require_auth(user_email)
        if err:
            return err

        fmt = (request.args.get("format") or "csv").strip().lower()
        if fmt == "csv":
            payload = export_report_csv(user_email)
            return Response(
                payload,
                mimetype="text/csv; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="em-agent-report.csv"'},
            )
        if fmt == "xlsx":
            payload = export_report_xlsx(user_email)
            return Response(
                payload,
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": 'attachment; filename="em-agent-report.xlsx"'},
            )
        return jsonify({"success": False, "error": f"Unsupported export format: {fmt}"}), 400

    return agent_bp
