from flask import Blueprint, request, jsonify, session, redirect
from urllib.parse import urlencode
from db.tables import User
from db.database import db

from services.email.email_service import EmailService
from services.email.mail_providers import (
    list_mail_providers,
    resolve_mail_server_config,
)
from services.auth.oauth_service import (
    OAUTH_TOKEN_PREFIX,
    build_google_auth_url,
    exchange_code_for_tokens,
    fetch_google_userinfo,
    get_oauth_config,
    is_oauth_configured,
    refresh_access_token,
)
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
            data = request.get_json() or {}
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

            # Resolve & store mail server config (Gmail, Outlook/M365, Naver, or custom corporate IMAP/SMTP)
            mail_server = resolve_mail_server_config(
                provider=data.get('mail_provider'),
                email=email,
                imap_host=data.get('imap_host'),
                imap_port=data.get('imap_port'),
                smtp_host=data.get('smtp_host'),
                smtp_port=data.get('smtp_port'),
                smtp_starttls=data.get('smtp_starttls'),
            )
            user_key = session_manager.get_user_key(email)
            if user_key in session_manager.user_sessions:
                session_manager.user_sessions[user_key]['mail_server'] = mail_server
            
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
                'restored': result['restored'],
                'mail_server': mail_server,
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

    @auth_bp.route('/api/mail-providers', methods=['GET'])
    def mail_providers():
        """List supported mail server presets (Gmail, Outlook/M365, Naver, Daum, Custom IMAP/SMTP)."""
        return jsonify({'success': True, 'providers': list_mail_providers()}), 200

    @auth_bp.route('/api/auth/google/status', methods=['GET'])
    def google_oauth_status():
        """Report whether Google OAuth2 credentials are configured on this server."""
        cfg = get_oauth_config()
        return jsonify({
            'success': True,
            'configured': is_oauth_configured(),
            'redirect_uri': cfg['redirect_uri'],
        }), 200

    @auth_bp.route('/api/auth/google/start', methods=['GET'])
    def google_oauth_start():
        """Start Google OAuth2 login flow (returns auth_url JSON or 302 with ?redirect=1)."""
        if not is_oauth_configured():
            return jsonify({
                'success': False,
                'error': 'Google OAuth2 is not configured. Set GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET.',
            }), 503
        state = str(uuid.uuid4())
        session['oauth_state'] = state
        auth_url = build_google_auth_url(state)
        if request.args.get('redirect') in ('1', 'true', 'yes'):
            return redirect(auth_url)
        return jsonify({'success': True, 'auth_url': auth_url, 'state': state}), 200

    @auth_bp.route('/api/auth/google/callback', methods=['GET'])
    def google_oauth_callback():
        """Handle Google OAuth2 callback, create app session, and redirect with URL fragment."""
        if not is_oauth_configured():
            return jsonify({'success': False, 'error': 'Google OAuth2 is not configured.'}), 503

        error = request.args.get('error')
        if error:
            return jsonify({'success': False, 'error': f'OAuth denied: {error}'}), 400

        code = request.args.get('code', '').strip()
        state = request.args.get('state', '').strip()
        expected_state = session.pop('oauth_state', None)
        if not code or not state or not expected_state or state != expected_state:
            return jsonify({'success': False, 'error': 'Invalid or missing OAuth state/code.'}), 400

        try:
            tokens = exchange_code_for_tokens(code)
            access_token = (tokens.get('access_token') or '').strip()
            if not access_token:
                return jsonify({'success': False, 'error': 'No access token returned by Google.'}), 502

            userinfo = fetch_google_userinfo(access_token)
            email = (userinfo.get('email') or '').strip()
            if not email:
                return jsonify({'success': False, 'error': 'Unable to determine Google account email.'}), 502

            session_manager.clear_user_session(email)
            session_id = str(uuid.uuid4())
            if not User.query.filter_by(email=email).first():
                db.session.add(User(email=email))
                db.session.commit()
            session_manager.create_or_restore_session(email, session_id)
            refresh_token = (tokens.get('refresh_token') or '').strip()
            if refresh_token:
                user_key = session_manager.get_user_key(email)
                if user_key in session_manager.user_sessions:
                    session_manager.user_sessions[user_key]['oauth_refresh_token'] = refresh_token
            session['email'] = email
            session['session_id'] = session_id

            cfg = get_oauth_config()
            fragment = urlencode({
                'oauth_email': email,
                'oauth_token': f'{OAUTH_TOKEN_PREFIX}{access_token}',
            })
            return redirect(f"{cfg['frontend_url']}/#{fragment}")
        except Exception as exc:
            print(f"[❌ Google OAuth callback] {exc}")
            return jsonify({'success': False, 'error': f'OAuth callback failed: {exc}'}), 502

    @auth_bp.route('/api/auth/google/refresh', methods=['POST'])
    def google_oauth_refresh():
        """Refresh an expired Google OAuth2 access token using the session refresh_token."""
        if not is_oauth_configured():
            return jsonify({'success': False, 'error': 'Google OAuth2 is not configured.'}), 503

        data = request.get_json(silent=True) or {}
        email = (data.get('email') or session.get('email') or '').strip()
        if not email:
            return jsonify({'success': False, 'error': 'Email is required.'}), 400
        if not session_manager.session_exists(email):
            return jsonify({'success': False, 'error': 'Login required.'}), 401

        user_key = session_manager.get_user_key(email)
        stored_refresh = session_manager.user_sessions.get(user_key, {}).get('oauth_refresh_token', '')
        refresh_token = (data.get('refresh_token') or stored_refresh or '').strip()
        if not refresh_token:
            return jsonify({'success': False, 'error': 'No refresh token available. Please sign in again.'}), 400

        try:
            refreshed = refresh_access_token(refresh_token)
            new_access = (refreshed.get('access_token') or '').strip()
            if not new_access:
                return jsonify({'success': False, 'error': 'Google did not return a new access token.'}), 502
            return jsonify({
                'success': True,
                'oauth_token': f'{OAUTH_TOKEN_PREFIX}{new_access}',
                'expires_in': refreshed.get('expires_in'),
            }), 200
        except Exception as exc:
            print(f"[❌ Google OAuth refresh] {exc}")
            return jsonify({'success': False, 'error': f'Token refresh failed: {exc}'}), 502

    return auth_bp