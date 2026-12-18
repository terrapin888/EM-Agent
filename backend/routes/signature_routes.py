"""
Signature management routes
"""
from flask import Blueprint, request, jsonify, session
from services.settings.signature_service import SignatureService

def create_signature_routes():
    """Create signature management routes"""
    
    signature_routes = Blueprint('signature', __name__)
    
    @signature_routes.route('/api/signatures', methods=['GET'])
    def get_signatures():
        """Get all signatures"""
        print("[🔗 SignatureAPI] GET /api/signatures requested")
        user_email = session.get('email')
        print(f"[🔗 SignatureAPI] user email: {user_email}")
        if not user_email:
            print("[🔗 SignatureAPI] login required - returning 401")
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = SignatureService.get_signatures(user_email)
        print(f"[🔗 SignatureAPI] signature fetch result: success={result['success']}")
        return jsonify(result)
    
    @signature_routes.route('/api/signatures', methods=['POST'])
    def add_or_get_signatures():
        """Add or fetch signatures (WriteMail compatibility)"""
        print("[🔗 SignatureAPI] POST /api/signatures requested")
        
        data = request.get_json()
        
        # Handle fetch requests from WriteMail ({email: userEmail})
        if data and 'email' in data and len(data) == 1:
            user_email = data['email']
            print(f"[🔗 SignatureAPI] signature fetch request - user: {user_email}")
            result = SignatureService.get_signatures(user_email)
            print(f"[🔗 SignatureAPI] signature fetch result: success={result['success']}")
            return jsonify(result)
        
        # Existing signature add logic
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        if not data or 'name' not in data or 'content' not in data:
            return jsonify({'success': False, 'error': 'Signature name and content are required.'}), 400
        
        result = SignatureService.add_signature(
            user_email,
            data['name'],
            data['content'],
            data.get('html_content', ''),
            data.get('is_html', False)
        )
        print(f"[🔗 SignatureAPI] signature add result: success={result['success']}")
        return jsonify(result)
    
    @signature_routes.route('/api/signatures/<int:signature_id>', methods=['PUT'])
    def update_signature(signature_id):
        """Update signature"""
        print(f"[🔗 SignatureAPI] PUT /api/signatures/{signature_id} requested")
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data to update.'}), 400
        
        result = SignatureService.update_signature(
            user_email,
            signature_id,
            data.get('name'),
            data.get('content'),
            data.get('html_content'),
            data.get('is_html')
        )
        print(f"[🔗 SignatureAPI] signature update result: success={result['success']}")
        return jsonify(result)
    
    @signature_routes.route('/api/signatures/<int:signature_id>', methods=['DELETE'])
    def delete_signature(signature_id):
        """Delete signature"""
        print(f"[🔗 SignatureAPI] DELETE /api/signatures/{signature_id} requested")
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = SignatureService.delete_signature(user_email, signature_id)
        print(f"[🔗 SignatureAPI] signature delete result: success={result['success']}")
        return jsonify(result)
    
    @signature_routes.route('/api/signatures/status', methods=['GET'])
    def get_signature_status():
        """Get signature usage status"""
        print("[🔗 SignatureAPI] GET /api/signatures/status requested")
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = SignatureService.get_signature_status(user_email)
        print(f"[🔗 SignatureAPI] signature status result: success={result['success']}")
        return jsonify(result)
    
    @signature_routes.route('/api/signatures/status', methods=['PUT'])
    def set_signature_status():
        """Set signature usage status"""
        print("[🔗 SignatureAPI] PUT /api/signatures/status requested")
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        data = request.get_json()
        if not data or 'enabled' not in data:
            return jsonify({'success': False, 'error': 'Enabled flag is required.'}), 400
        
        result = SignatureService.set_signature_status(
            user_email,
            data['enabled'],
            data.get('default_signature')
        )
        print(f"[🔗 SignatureAPI] signature status update result: success={result['success']}")
        return jsonify(result)
    
    @signature_routes.route('/api/signatures/active', methods=['GET'])
    def get_active_signature():
        """Get currently active signature"""
        print("[🔗 SignatureAPI] GET /api/signatures/active requested")
        user_email = session.get('email')
        if not user_email:
            return jsonify({'success': False, 'error': 'Login required.'}), 401
        
        result = SignatureService.get_active_signature(user_email)
        print(f"[🔗 SignatureAPI] active signature result: success={result['success']}")
        return jsonify(result)
    
    return signature_routes