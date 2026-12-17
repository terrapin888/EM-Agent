from flask import Blueprint, request, jsonify

def create_chatbot_routes(chatbot_service, reply_service, session_manager):
    chatbot_bp = Blueprint('chatbot', __name__)
    
    @chatbot_bp.route('/api/chatbot', methods=['POST'])
    def chatbot():
        """Handle chatbot conversation"""
        try:
            data = request.get_json()
            user_input = data.get("user_input", "").strip()
            user_email = data.get("email", "")
            app_password = data.get("app_password", "")
            
            if not user_input:
                return jsonify({"error": "Input is empty."}), 400
            
            # Check user session
            if not session_manager.session_exists(user_email):
                return jsonify({"error": "Login required."}), 401
            
            # Delegate to chatbot service
            response, status_code = chatbot_service.process_user_input(user_input, user_email, app_password)
            
            return jsonify(response), status_code
            
        except Exception as e:
            print(f"[❗Chatbot route error] {str(e)}")
            return jsonify({"error": str(e)}), 500
    
    @chatbot_bp.route('/api/generate-ai-reply', methods=['POST'])
    def generate_ai_reply():
        """Generate AI reply"""
        try:
            data = request.get_json()
            sender = data.get('sender', '')
            subject = data.get('subject', '')
            body = data.get('body', '')
            current_user_email = data.get('email', '')
            user_intent = data.get('user_intent', '')  # ✅ added user intent
            
            if not all([sender, subject, body, current_user_email]):
                return jsonify({'error': 'Sender, subject, body and user email are all required.'}), 400
            
            # Check user session
            if not session_manager.session_exists(current_user_email):
                return jsonify({'error': 'Login required.'}), 401
            
            # Delegate to reply service
            response, status_code = reply_service.generate_ai_reply(sender, subject, body, current_user_email, user_intent)
            
            print(f"[🔍 Router response] response: {response}, status: {status_code}")
            
            return jsonify(response), status_code
            
        except Exception as e:
            print(f"[❗AI reply route error] {str(e)}")
            return jsonify({'error': str(e)}), 500
    
    return chatbot_bp