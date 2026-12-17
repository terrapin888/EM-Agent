import json
import hashlib
from datetime import datetime
from pathlib import Path

class UserSessionManager:
    def __init__(self, config):
        self.config = config
        self.user_sessions = {}
        self.config.init_directories()
    
    def get_user_key(self, email):
        """Generate a user key from email"""
        return hashlib.md5(email.encode()).hexdigest()
    
    def get_user_file_path(self, user_email):
        """Per-user data file path"""
        user_hash = hashlib.md5(user_email.encode()).hexdigest()[:16]
        return self.config.USER_DATA_DIR / f"user_{user_hash}.json"
    
    def save_user_session_to_file(self, user_email):
        """Save current session to file"""
        try:
            user_key = self.get_user_key(user_email)
            if user_key not in self.user_sessions:
                return False
                
            file_path = self.get_user_file_path(user_email)
            session_data = self.user_sessions[user_key]
            
            save_data = {
                'user_email': user_email,
                'last_update': datetime.now().isoformat(),
                'login_time': session_data.get('login_time'),
                'session_id': session_data.get('session_id')
            }
            
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(save_data, f, ensure_ascii=False, indent=2)
            
            print(f"[💾 Session saved] {user_email}: saving basic session info only (DB-centric)")
            return True
            
        except Exception as e:
            print(f"[❗Save failed] {user_email}: {str(e)}")
            return False
    
    def load_user_session_from_file(self, user_email):
        """Load session data from file"""
        try:
            file_path = self.get_user_file_path(user_email)
            
            if not file_path.exists():
                print(f"[📁 New user] {user_email}")
                return None
            
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if data.get('user_email') == user_email:
                print(f"[📂 Session restored] {user_email}: ignoring todo data (DB-centric structure)")
                # Drop extracted_todos and restore only basic session data
                clean_data = {
                    'user_email': user_email,
                    'login_time': data.get('login_time'),
                    'session_id': data.get('session_id')
                }
                return clean_data
                
            return None
            
        except Exception as e:
            print(f"[❗Load failed] {user_email}: {str(e)}")
            return None
    
    def clear_user_session(self, email):
        """Clean up a specific user's session"""
        user_key = self.get_user_key(email)
        if user_key in self.user_sessions:
            self.save_user_session_to_file(email)
            del self.user_sessions[user_key]
            print(f"[🗑️ Session cleanup] {email} - cleared memory after saving to file")
    
    def create_or_restore_session(self, email, session_id):
        """Create or restore session (DB-centric structure)"""
        user_key = self.get_user_key(email)
        saved_data = self.load_user_session_from_file(email)
        
        # Keep only simple session data (for authentication)
        self.user_sessions[user_key] = {
            'email': email,
            'session_id': session_id,
            'login_time': datetime.now().isoformat()
        }
        
        if saved_data:
            return {
                'restored': True,
                'message': 'Login successful - loaded data from DB'
            }
        else:
            return {
                'restored': False,
                'message': 'Login successful - new user'
            }
    
    def get_session(self, email):
        """Get user session"""
        user_key = self.get_user_key(email)
        return self.user_sessions.get(user_key)
    
    def session_exists(self, email):
        """Check whether session exists"""
        user_key = self.get_user_key(email)
        return user_key in self.user_sessions