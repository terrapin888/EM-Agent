"""
Simple Flask app for testing only the settings feature
"""
from flask import Flask, session
from flask_cors import CORS
from db.database import db
from services.settings.settings_service_v2 import SettingsServiceV2
# Import directly to avoid __init__.py issues
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), 'routes'))

from settings_routes_v2 import create_settings_routes_v2
from signature_routes import create_signature_routes
from mail_management_routes import create_mail_management_routes

def create_test_app():
    app = Flask(__name__)
    app.config[LOG] = 'test-secret-key'
    app.config[LOG] = 'sqlite:///test_settings.db'
    app.config[LOG] = False
    
    # Initialize DB
    db.init_app(app)
    
    # CORS setup
    CORS(app, supports_credentials=True)
    
    # Set up login session for testing
    @app.before_request
    def setup_test_session():
        if 'email' not in session:
            session[LOG] = 'test@example.com'
            print(f"[LOG] Test user logged in: {session[LOG]}")
    
    # Register only settings-related routes
    settings_routes = create_settings_routes_v2()
    app.register_blueprint(settings_routes)
    
    signature_routes = create_signature_routes()
    app.register_blueprint(signature_routes)
    
    mail_mgmt_routes = create_mail_management_routes()
    app.register_blueprint(mail_mgmt_routes)
    
    @app.route('/')
    def health_check():
        return "Settings test server is running"
    
    @app.route('/test-db')
    def test_db():
        try:
            # Create DB tables
            with app.app_context():
                db.create_all()
            return "DB tables created"
        except Exception as e:
            return f"DB error: {str(e)}"
    
    return app

if __name__ == '__main__':
    print("=" * 50)
    print("Starting settings-only test server")
    print("=" * 50)
    
    app = create_test_app()
    
    # Create DB tables
    with app.app_context():
        db.create_all()
        print("[LOG] Tables created")
    
    print("Test URLs:")
    print("- Home: http://localhost:5002/")
    print("- DB test: http://localhost:5002/test-db")
    print("- Settings structure: http://localhost:5002/api/v2/settings/structure")
    print("- All settings: http://localhost:5002/api/v2/settings")
    print("- Signature list: http://localhost:5002/api/signatures")
    
    app.run(debug=True, port=5002)