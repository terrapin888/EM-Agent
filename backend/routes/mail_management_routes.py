"""
Mail management routes (usage, deletion, etc.)
"""
from flask import Blueprint, request, jsonify, session
from services.mail_management.usage_service import UsageService
from services.mail_management.mail_cleanup_service import MailCleanupService

def create_mail_management_routes():
    """Create mail management routes"""
    
    mail_mgmt_routes = Blueprint('mail_management', __name__)
    
    # Usage routes
    @mail_mgmt_routes.route('/api/usage/stats', methods=['GET'])
    def get_usage_stats():
        """Get usage statistics"""
        print("[📊 UsageAPI] GET /api/usage/stats requested")
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = UsageService.get_usage_statistics(user_email)
        print(f"[📊 UsageAPI] stats result: success={result['success']}")
        return jsonify(result)
    
    @mail_mgmt_routes.route('/api/usage/daily', methods=['GET'])
    def get_daily_stats():
        """Get daily mail statistics"""
        print("[📊 UsageAPI] GET /api/usage/daily requested")
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        days = request.args.get('days', 30, type=int)
        result = UsageService.get_daily_mail_stats(user_email, days)
        print(f"[📊 UsageAPI] daily stats result: success={result['success']}")
        return jsonify(result)
    
    # Mail deletion routes
    @mail_mgmt_routes.route('/api/mail-cleanup/settings', methods=['GET'])
    def get_cleanup_settings():
        """Get mail deletion settings"""
        print("[🗑️ CleanupAPI] GET /api/mail-cleanup/settings requested")
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = MailCleanupService.get_deletion_settings(user_email)
        print(f"[🗑️ CleanupAPI] deletion settings result: success={result['success']}")
        return jsonify(result)
    
    @mail_mgmt_routes.route('/api/mail-cleanup/settings', methods=['PUT'])
    def update_cleanup_settings():
        """Update mail deletion settings"""
        print("[🗑️ CleanupAPI] PUT /api/mail-cleanup/settings requested")
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'Settings data is required.'}), 400
        
        result = MailCleanupService.update_deletion_settings(user_email, data)
        print(f"[🗑️ CleanupAPI] deletion settings update result: success={result['success']}")
        return jsonify(result)
    
    @mail_mgmt_routes.route('/api/mail-cleanup/preview', methods=['POST'])
    def preview_cleanup():
        """Preview number of mails to be deleted"""
        print("[🗑️ CleanupAPI] POST /api/mail-cleanup/preview requested")
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = MailCleanupService.preview_cleanup(user_email)
        print(f"[🗑️ CleanupAPI] deletion preview result: success={result['success']}")
        return jsonify(result)
    
    @mail_mgmt_routes.route('/api/mail-cleanup/execute', methods=['POST'])
    def execute_cleanup():
        """Run automatic mail deletion"""
        print("[🗑️ CleanupAPI] POST /api/mail-cleanup/execute requested")
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = MailCleanupService.cleanup_old_mails(user_email)
        print(f"[🗑️ CleanupAPI] mail deletion result: success={result['success']}")
        return jsonify(result)
    
    return mail_mgmt_routes