from flask import Blueprint, request, jsonify
from services.settings.settings_service import SettingsService

def create_settings_routes(session_manager):
    """Create hierarchical settings routes"""
    
    settings_routes = Blueprint('settings', __name__)
    settings_service = SettingsService()
    
    # Get all settings
    @settings_routes.route('/api/settings', methods=['GET'])
    def get_all_settings():
        """Get all settings"""
        # For GET requests, read user email from query parameters
        user_email = request.args.get('email')
        
        if not user_email or not session_manager.session_exists(user_email):
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = settings_service.get_all_settings(user_email)
        return jsonify(result)
    
    # Get settings by category
    @settings_routes.route('/api/settings/<category>', methods=['GET'])
    def get_category_settings(category):
        """Get all settings for a category"""
        # For GET requests, read user email from query parameters
        user_email = request.args.get('email')
        
        if not user_email or not session_manager.session_exists(user_email):
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = settings_service.get_category_settings(user_email, category)
        return jsonify(result)
    
    # Get specific settings
    @settings_routes.route('/api/settings/<category>/<subcategory>', methods=['GET'])
    def get_specific_settings(category, subcategory):
        """Get settings for a specific category/subcategory"""
        # For GET requests, read user email from query parameters
        user_email = request.args.get('email')
        
        if not user_email or not session_manager.session_exists(user_email):
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        # For signature requests, call the signature API
        if category == 'MY_EMAIL' and subcategory == 'SIGNATURE_MANAGEMENT':
            print(f"[🔄 Settings] signature data request detected, calling signature API: {user_email}")
            from services.settings.signature_service import SignatureService
            signature_result = SignatureService.get_signatures(user_email)
            if signature_result['success']:
                # Convert to settings format and return
                return jsonify({
                    'success': True,
                    'settings': {
                        'signatures': signature_result['signatures']
                    }
                })
            else:
                return jsonify(signature_result)
        
        result = settings_service.get_specific_settings(user_email, category, subcategory)
        return jsonify(result)
    
    # Update settings
    @settings_routes.route('/api/settings/<category>/<subcategory>', methods=['PUT'])
    def update_settings(category, subcategory):
        """Update settings"""
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided.'}), 400
            
        user_email = data.get('email')
        if not user_email or not session_manager.session_exists(user_email):
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        # For signature updates, call the signature API
        if category == 'MY_EMAIL' and subcategory == 'SIGNATURE_MANAGEMENT':
            print(f"[🔄 Settings] signature update request detected, calling signature API: {user_email}")
            from services.settings.signature_service import SignatureService
            
            # Handle based on signature data structure
            if 'signatures' in data:
                signatures_data = data['signatures']
                if isinstance(signatures_data, list) and len(signatures_data) > 0:
                    # Update first signature (edit existing signature)
                    first_sig = signatures_data[0]
                    result = SignatureService.update_signature(
                        user_email, 
                        first_sig.get('id', 1),
                        name=first_sig.get('name'),
                        content=first_sig.get('content'),
                        html_content=first_sig.get('html_content', ''),
                        is_html=first_sig.get('is_html', False)
                    )
                else:
                    result = {'success': False, 'error': 'Invalid signature data.'}
            else:
                result = {'success': False, 'error': 'Signature data not found.'}
            
            return jsonify(result)
        
        result = settings_service.update_settings(user_email, category, subcategory, data)
        return jsonify(result)
    
    # Get a single setting value
    @settings_routes.route('/api/settings/<category>/<subcategory>/<key>', methods=['GET'])
    def get_setting_value(category, subcategory, key):
        """Get a single setting value"""
        data = request.get_json() if request.is_json else {}
        user_email = data.get('email') if data else request.args.get('email')
        
        if not user_email or not session_manager.session_exists(user_email):
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = settings_service.get_setting_value(user_email, category, subcategory, key)
        return jsonify(result)
    
    # Set a single setting value
    @settings_routes.route('/api/settings/<category>/<subcategory>/<key>', methods=['PUT'])
    def set_setting_value(category, subcategory, key):
        """Set a single setting value"""
        data = request.get_json()
        if not data or 'value' not in data:
            return jsonify({'success': False, 'error': 'value is required.'}), 400
            
        user_email = data.get('email')
        if not user_email or not session_manager.session_exists(user_email):
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = settings_service.set_setting_value(
            user_email, category, subcategory, key, data['value']
        )
        return jsonify(result)
    
    # Reset settings
    @settings_routes.route('/api/settings/reset', methods=['POST'])
    def reset_settings():
        """Reset settings"""
        data = request.get_json() or {}
        user_email = data.get('email')
        
        if not user_email or not session_manager.session_exists(user_email):
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        data = request.get_json() or {}
        category = data.get('category')
        subcategory = data.get('subcategory')
        
        result = settings_service.reset_settings(user_email, category, subcategory)
        return jsonify(result)
    
    # Provide settings structure info (for frontend)
    @settings_routes.route('/api/settings/structure', methods=['GET'])
    def get_settings_structure():
        """Provide settings structure info"""
        print("[🏗️ SettingsStructure] settings structure requested")
        from db.settings_schema import SETTINGS_STRUCTURE
        print(f"[🏗️ SettingsStructure] structure category count: {len(SETTINGS_STRUCTURE)}")
        return jsonify({'success': True, 'structure': SETTINGS_STRUCTURE})
    
    return settings_routes