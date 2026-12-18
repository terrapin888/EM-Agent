from flask import Blueprint, request, jsonify, session
from db.tables import User
from db.database import db

from services.email.email_service import EmailService
from config import Config  # config including Gmail server addresses, etc.
from transformers import pipeline  # summarization model
import torch

import uuid

def create_auth_routes(session_manager, ai_models=None):
    auth_bp = Blueprint('auth', __name__)
    
    @auth_bp.route('/api/login', methods=['POST'])
    def login_user():
        """User login"""
        try:
            data = request.get_json()
            print(f"[🔍 Received data] {data}")
            
            email = data.get('email', '')
            app_password = data.get('app_password', '')
            
            print(f"[🔍 Parsed data] email: {email}, app password: {'***' if app_password else '(empty)'}")
            print(f"[🔍 App password length] {len(app_password) if app_password else 0}")
            
            if not email:
                return jsonify({'error': 'Email is required.'}), 400
            
            if not app_password:
                return jsonify({'error': 'App password is required.'}), 400
            
            # Clean up previous session
            session_manager.clear_user_session(email)
            
            # Generate new session ID
            session_id = str(uuid.uuid4())

            # ✅ Register user in DB (only if not exists)
            if not User.query.filter_by(email=email).first():
                db.session.add(User(email=email))
                db.session.commit()
            
            # Create or restore session
            result = session_manager.create_or_restore_session(email, session_id)
            
            # Also store in Flask session
            session['email'] = email
            session['session_id'] = session_id

            # ✅ Initialize AI models only (mail processing happens in a separate request)
            print(f"[🔐 Received login info] email: {email}, app password: {'***' if app_password else '(empty)'}")
            print(f"[📬 Login complete] mail processing will run in a separate request")
            
            # Debug: verify session creation
            print(f"[✅ Session created] user: {email}, session ID: {session_id}")
            print(f"[✅ Session check] session_exists: {session_manager.session_exists(email)}")
            print(f"[✅ Active sessions] {list(session_manager.user_sessions.keys())}")


            return jsonify({
                'success': True,
                'message': result['message'],
                'session_id': session_id,
                'restored': result['restored']
            })
            
        except Exception as e:
            print(f"[❌ Login] {str(e)}")
            return jsonify({'error': str(e)}), 500
    
    @auth_bp.route('/api/logout', methods=['POST'])
    def logout_user():
        """User logout"""
        try:
            data = request.get_json()
            email = data.get('email', '')
            
            if email:
                session_manager.clear_user_session(email)
                session.clear()
                
                return jsonify({
                    'success': True,
                    'message': 'Logout successful'
                })
            else:
                return jsonify({'error': 'Email is required.'}), 400
                
        except Exception as e:
            print(f"[❌ Logout] {str(e)}")
            return jsonify({'error': str(e)}), 500
    
    return auth_bp