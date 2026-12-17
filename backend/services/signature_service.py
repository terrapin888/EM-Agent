"""
Signature management service
"""
from datetime import datetime
from models.tables import UserSettings
from models.db import db

class SignatureService:
    """Signature management service"""
    
    @staticmethod
    def get_signatures(user_email):
        """Get all signatures for a user"""
        try:
            print(f"[📝 Signature] fetching signature list for {user_email}")
            settings = UserSettings.get_or_create(user_email, 'MY_EMAIL', 'SIGNATURE_MANAGEMENT')
            signatures = settings.settings_data.get('signatures', [])
            print(f"[📝 Signature] found {len(signatures)} signatures")
            return {
                'success': True,
                'signatures': signatures,
                'next_id': settings.settings_data.get('next_id', 1)
            }
        except Exception as e:
            print(f"[❌ Signature] failed to fetch signatures: {e}")
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def add_signature(user_email, name, content, html_content='', is_html=False):
        """Add a new signature"""
        try:
            print(f"[📝 Signature] new signature requested by {user_email}: '{name}'")
            settings = UserSettings.get_or_create(user_email, 'MY_EMAIL', 'SIGNATURE_MANAGEMENT')
            
            signatures = settings.settings_data.get('signatures', [])
            next_id = settings.settings_data.get('next_id', 1)
            print(f"[📝 Signature] current signature count: {len(signatures)}, new ID: {next_id}")
            
            new_signature = {
                'id': next_id,
                'name': name,
                'content': content,
                'html_content': html_content,
                'is_html': is_html,
                'created_at': datetime.utcnow().isoformat(),
                'updated_at': datetime.utcnow().isoformat()
            }
            
            signatures.append(new_signature)
            
            settings.settings_data['signatures'] = signatures
            settings.settings_data['next_id'] = next_id + 1
            settings.updated_at = datetime.utcnow()
            
            db.session.commit()
            print(f"[✅ Signature] signature added: ID {next_id}, name '{name}'")
            
            return {
                'success': True,
                'signature': new_signature,
                'message': 'Signature added.'
            }
        except Exception as e:
            print(f"[❌ Signature] failed to add signature: {e}")
            db.session.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def update_signature(user_email, signature_id, name=None, content=None, html_content=None, is_html=None):
        """Update signature"""
        try:
            settings = UserSettings.get_or_create(user_email, 'MY_EMAIL', 'SIGNATURE_MANAGEMENT')
            signatures = settings.settings_data.get('signatures', [])
            
            for signature in signatures:
                if signature['id'] == signature_id:
                    if name is not None:
                        signature['name'] = name
                    if content is not None:
                        signature['content'] = content
                    if html_content is not None:
                        signature['html_content'] = html_content
                    if is_html is not None:
                        signature['is_html'] = is_html
                    signature['updated_at'] = datetime.utcnow().isoformat()
                    break
            else:
                return {'success': False, 'error': 'Signature not found.'}
            
            settings.settings_data['signatures'] = signatures
            settings.updated_at = datetime.utcnow()
            
            db.session.commit()
            
            return {
                'success': True,
                'message': 'Signature updated.'
            }
        except Exception as e:
            db.session.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def delete_signature(user_email, signature_id):
        """Delete signature"""
        try:
            settings = UserSettings.get_or_create(user_email, 'MY_EMAIL', 'SIGNATURE_MANAGEMENT')
            signatures = settings.settings_data.get('signatures', [])
            
            # Keep at least one signature
            if len(signatures) <= 1:
                return {'success': False, 'error': 'At least one signature must be kept.'}
            
            original_length = len(signatures)
            signatures = [sig for sig in signatures if sig['id'] != signature_id]
            
            if len(signatures) == original_length:
                return {'success': False, 'error': 'Signature not found.'}
            
            settings.settings_data['signatures'] = signatures
            settings.updated_at = datetime.utcnow()
            
            db.session.commit()
            
            return {
                'success': True,
                'message': 'Signature deleted.'
            }
        except Exception as e:
            db.session.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def get_signature_status(user_email):
        """Get signature usage status"""
        try:
            settings = UserSettings.get_or_create(user_email, 'MY_EMAIL', 'SIGNATURE_MANAGEMENT')
            return {
                'success': True,
                'enabled': settings.settings_data.get('enabled', True),
                'default_signature': settings.settings_data.get('defaultSignature', 0)
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def set_signature_status(user_email, enabled, default_signature=None):
        """Set signature usage status"""
        try:
            settings = UserSettings.get_or_create(user_email, 'MY_EMAIL', 'SIGNATURE_MANAGEMENT')
            
            settings.settings_data['enabled'] = enabled
            if default_signature is not None:
                settings.settings_data['defaultSignature'] = default_signature
            settings.updated_at = datetime.utcnow()
            
            db.session.commit()
            
            return {
                'success': True,
                'message': 'Signature settings updated.'
            }
        except Exception as e:
            db.session.rollback()
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def get_active_signature(user_email):
        """Get currently active signature"""
        try:
            print(f"[📝 Signature] fetching active signature for {user_email}")
            
            # Get signature settings
            settings = UserSettings.get_or_create(user_email, 'MY_EMAIL', 'SIGNATURE_MANAGEMENT')
            
            # Check whether signature is enabled
            enabled = settings.settings_data.get('enabled', True)
            print(f"[📝 Signature] signature enabled: {enabled}")
            
            if not enabled:
                print("[📝 Signature] signature is disabled")
                return {'success': True, 'signature': None}
            
            # Get signature list
            signatures = settings.settings_data.get('signatures', [])
            print(f"[📝 Signature] saved signature count: {len(signatures)}")
            
            if signatures:
                # Return first signature (only one is used)
                active_signature = signatures[0]
                print(f"[📝 Signature] active signature found: {active_signature.get('name', 'Unknown')}")
                return {
                    'success': True,
                    'signature': active_signature
                }
            
            print("[📝 Signature] no saved signatures")
            return {'success': True, 'signature': None}
        except Exception as e:
            print(f"[❌ Signature] failed to fetch active signature: {e}")
            return {'success': False, 'error': str(e)}