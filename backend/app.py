import os
from pathlib import Path
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS

from db.database import db, configure_sqlite_pragmas  
from db.tables import User, Mail, Todo, RuntimeConfig, ChatMessage, AgentRule  # to be used inside the app context

# Module imports
from config import Config
from ai.models import AIModels
from services.auth.session_service import UserSessionManager
from services.email.email_service import EmailService
from services.attachment.attachment_service import AttachmentService
from services.todo.todo_service import TodoService
from services.chatbot.chatbot_service import ChatbotService
from ai.llm_provider import (
    VALID_PROVIDERS,
    detect_runtime_capabilities,
    discover_provider_models,
    load_runtime_override_from_db,
    save_runtime_override_to_db,
    set_runtime_override,
    test_runtime_connection,
)
from services.agent.agent_service import AgentService
from services.agent.agent_scheduler import AgentScheduler
from services.email.reply_service import ReplyService

# Route imports
from routes.auth_routes import create_auth_routes
from routes.email_routes import create_email_routes
from routes.todo_routes import create_todo_routes
from routes.chatbot_routes import create_chatbot_routes
from routes.attachment_routes import create_attachment_routes
from routes.settings_routes import create_settings_routes
from routes.signature_routes import create_signature_routes
from routes.mail_management_routes import create_mail_management_routes
from routes.agent_routes import create_agent_routes

def create_app():
    """Flask application factory"""
    app = Flask(__name__)
    
    # Load config
    config = Config()
    app.config.from_object(config)
    
    # Set SECRET_KEY for Flask sessions (env-overridable; strong ephemeral fallback in Config)
    app.secret_key = config.SECRET_KEY

    # Ensure parent folder exists for file-backed SQLite databases and enable WAL/busy_timeout
    db_uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if db_uri.startswith("sqlite:///") and db_uri != "sqlite:///:memory:":
        db_path = db_uri[len("sqlite:///"):]
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    configure_sqlite_pragmas()

     # Initialize SQLAlchemy
    db.init_app(app)
    with app.app_context():
        load_runtime_override_from_db()
    
    # CORS setup (explicit allowed origins via CORS_ORIGINS env)
    CORS(app, supports_credentials=True, origins=config.CORS_ORIGINS)
    
    # Initialize models and services
    print("[🔧 Initializing models and services]")
    ai_models = AIModels(config)
    session_manager = UserSessionManager(config)
    email_service = EmailService(config, summarizer=ai_models.summarizer)
    attachment_service = AttachmentService(config, ai_models)
    todo_service = TodoService(config)
    chatbot_service = ChatbotService(config, ai_models, email_service)
    reply_service = ReplyService(ai_models)
    
    print("[🛣️ Registering routes]")
    # Register routes
    auth_routes = create_auth_routes(session_manager, ai_models)
    app.register_blueprint(auth_routes)
    
    email_routes = create_email_routes(email_service, ai_models, session_manager, attachment_service, todo_service)
    app.register_blueprint(email_routes)
    
    todo_routes = create_todo_routes(session_manager, todo_service)
    app.register_blueprint(todo_routes)
    
    chatbot_routes = create_chatbot_routes(chatbot_service, reply_service, session_manager)
    app.register_blueprint(chatbot_routes)
    
    attachment_routes = create_attachment_routes(attachment_service, session_manager)
    app.register_blueprint(attachment_routes)
    
    # Register settings system routes
    settings_routes = create_settings_routes(session_manager)
    app.register_blueprint(settings_routes)
    
    signature_routes = create_signature_routes()
    app.register_blueprint(signature_routes)
    
    mail_mgmt_routes = create_mail_management_routes()
    app.register_blueprint(mail_mgmt_routes)

    agent_routes = create_agent_routes(session_manager, AgentService())
    app.register_blueprint(agent_routes)
    
    # Optional single-process desktop mode: serve built React dist/ when FRONTEND_DIST_DIR is set
    frontend_dist_raw = (os.getenv("FRONTEND_DIST_DIR") or "").strip()
    frontend_dist = Path(frontend_dist_raw) if frontend_dist_raw else None
    has_frontend_dist = bool(frontend_dist and (frontend_dist / "index.html").is_file())

    @app.route('/api/health', methods=['GET'])
    def api_health_check():
        return jsonify({"status": "ok", "desktop_ui": has_frontend_dist}), 200

    # Default route
    @app.route('/', methods=['GET'])
    def health_check():
        if has_frontend_dist:
            return send_from_directory(str(frontend_dist), "index.html")
        return "✅ Modular backend is running", 200

    if has_frontend_dist:
        @app.route('/<path:asset_path>', methods=['GET'])
        def serve_desktop_asset(asset_path):
            if asset_path.startswith("api/"):
                return jsonify({"error": "Not found"}), 404
            candidate = (frontend_dist / asset_path).resolve()
            root_resolved = frontend_dist.resolve()
            if str(candidate).startswith(str(root_resolved)) and candidate.is_file():
                return send_from_directory(str(frontend_dist), asset_path)
            return send_from_directory(str(frontend_dist), "index.html")
    
    @app.route('/api/session-info', methods=['GET'])
    def session_info():
        """Return current active session info"""
        return jsonify({
            "active_sessions": len(session_manager.user_sessions),
            "session_keys": [key[:8] + "..." for key in session_manager.user_sessions.keys()],
            "yolo_model_loaded": ai_models.yolo_model is not None,
            "qwen_model_loaded": ai_models.qwen_model is not None,
            "ocr_model_loaded": ai_models.ocr_reader is not None
        })

    @app.route('/api/runtime-info', methods=['GET'])
    def runtime_info():
        """Return detected LLM runtimes, NPU/GPU/CPU ONNX providers, and Torch accelerators."""
        return jsonify(
            detect_runtime_capabilities(probe_local_servers=not app.config.get("TESTING", False))
        )

    @app.route('/api/runtime-config', methods=['PUT'])
    def runtime_config():
        """Update active in-process LLM provider/model/endpoint configuration."""
        from flask import request

        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict) or not data:
            return jsonify({"success": False, "error": "Request JSON body is required."}), 400

        provider = data.get("provider")
        if provider is not None:
            if not isinstance(provider, str) or provider.strip().lower() not in VALID_PROVIDERS:
                return jsonify({"success": False, "error": f"Unsupported provider: {provider}"}), 400

        set_runtime_override(
            provider=provider,
            model=data.get("model"),
            base_url=data.get("base_url"),
            non_thinking=data.get("non_thinking"),
        )
        persisted = save_runtime_override_to_db()
        return jsonify({
            "success": True,
            "persisted": persisted,
            "runtime": detect_runtime_capabilities(probe_local_servers=not app.config.get("TESTING", False)),
        }), 200

    @app.route('/api/runtime-models', methods=['GET'])
    def runtime_models():
        """Discover installed/loaded models for a specific local LLM provider."""
        from flask import request

        provider = (request.args.get("provider") or "auto").strip().lower()
        base_url = (request.args.get("base_url") or "").strip()
        if provider not in VALID_PROVIDERS:
            return jsonify({"success": False, "error": f"Unsupported provider: {provider}"}), 400
        try:
            info = discover_provider_models(provider=provider, base_url=base_url)
            return jsonify({"success": True, **info}), 200
        except Exception as exc:
            return jsonify({"success": False, "error": str(exc)}), 500

    @app.route('/api/runtime-test', methods=['POST'])
    def runtime_test():
        """Execute a lightweight live completion check against the requested runtime."""
        from flask import request

        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return jsonify({"success": False, "error": "Invalid JSON body."}), 400

        provider = data.get("provider")
        if provider is not None:
            if not isinstance(provider, str) or provider.strip().lower() not in VALID_PROVIDERS:
                return jsonify({"success": False, "error": f"Unsupported provider: {provider}"}), 400

        result = test_runtime_connection(
            provider=provider,
            model=data.get("model"),
            base_url=data.get("base_url"),
            non_thinking=data.get("non_thinking"),
        )
        status_code = 200 if result.get("success") else 503
        return jsonify(result), status_code
    
    @app.route('/api/test', methods=['POST'])
    def test():
        """Test endpoint"""
        from flask import request
        
        data = request.get_json()
        text = data.get("text", "")
        email = data.get("email", "")
        
        user_key = session_manager.get_user_key(email) if email else "anonymous"
        
        return jsonify({
            "message": f"✅ Modular backend is running: {text[:20]}...",
            "user_session": user_key[:8] + "..." if email else "no_session",
            "modules_loaded": {
                "ai_models": "✅",
                "session_manager": "✅", 
                "email_service": "✅",
                "attachment_service": "✅",
                "todo_service": "✅",
                "chatbot_service": "✅"
            }
        })
    
    return app

if __name__ == '__main__':
    

    print("=" * 60)
    print("🚀 Starting modular mail system")
    print("=" * 60)
    
    app = create_app()
    
    with app.app_context():
        db.create_all()

    import os
    if os.getenv("AGENT_DISABLE_SCHEDULER", "0") != "1":
        AgentScheduler(app).start()

    # Preload YOLO model (optional)
    print("[🔄 Attempting to preload YOLO model...]")
    # ai_models.load_yolo_model()  # uncomment if needed
    
    print("=" * 60)
    print("🌐 Server started: http://localhost:5001")
    print("=" * 60)
    app.run(debug=True, host="0.0.0.0", port=5001)
