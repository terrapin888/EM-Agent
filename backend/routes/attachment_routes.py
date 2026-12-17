from flask import Blueprint, request, jsonify
import json
from models.tables import db, Mail

def create_attachment_routes(attachment_service, session_manager):
    attachment_bp = Blueprint('attachment', __name__)
    
    @attachment_bp.route('/api/attachment-info', methods=['POST'])
    def get_attachment_info():
        """Return attachment details for a given mail - DB based"""
        try:
            data = request.get_json()
            email_id = data.get("email_id")
            user_email = data.get("email", "")
            
            # Check user session
            if not session_manager.session_exists(user_email):
                return jsonify({"error": "Login required."}), 401
            
            # Find the mail in DB
            target_mail = Mail.query.filter_by(
                user_email=user_email, 
                mail_id=str(email_id)
            ).first()
            
            if not target_mail:
                return jsonify({"error": "Mail not found."}), 404
            
            # Parse attachment data
            attachments = []
            if target_mail.attachments_data:
                try:
                    attachment_data = json.loads(target_mail.attachments_data)
                    attachments = attachment_data.get('files', [])
                except json.JSONDecodeError:
                    attachments = []
            
            return jsonify({
                "success": True,
                "email_id": email_id,
                "subject": target_mail.subject or '',
                "attachments": attachments,
                "attachment_count": len(attachments),
                "has_yolo_detections": any(att.get('yolo_detections') for att in attachments)
            })
            
        except Exception as e:
            print(f"[❗Attachment info error] {str(e)}")
            return jsonify({"error": str(e)}), 500
    
    @attachment_bp.route('/api/document-summary', methods=['POST'])
    def get_document_summary():
        """Return detailed document summary for a given attachment - DB based"""
        try:
            data = request.get_json()
            email_id = data.get("email_id")
            filename = data.get("filename", "")
            user_email = data.get("email", "")
            
            # Check user session
            if not session_manager.session_exists(user_email):
                return jsonify({"error": "Login required."}), 401
            
            # Find the mail in DB
            target_mail = Mail.query.filter_by(
                user_email=user_email, 
                mail_id=str(email_id)
            ).first()
            
            if not target_mail or not target_mail.attachments_data:
                return jsonify({"error": "Mail or attachment not found."}), 404
            
            # Find the file in attachment data
            target_attachment = None
            try:
                attachment_data = json.loads(target_mail.attachments_data)
                for attachment in attachment_data.get('files', []):
                    if attachment.get('filename') == filename:
                        target_attachment = attachment
                        break
            except json.JSONDecodeError:
                return jsonify({"error": "Failed to parse attachment data"}), 500
            
            if not target_attachment:
                return jsonify({"error": "Attachment not found."}), 404
            
            # Return document summary info
            response_data = {
                "success": True,
                "filename": filename,
                "file_type": target_attachment.get('type', 'unknown'),
                "size": target_attachment.get('size', 0),
                "extraction_success": target_attachment.get('extraction_success', False)
            }
            
            # Add type-specific details
            if target_attachment.get('type') == 'image':
                response_data.update({
                    "yolo_detections": target_attachment.get('detected_objects', []),
                    "object_count": target_attachment.get('object_count', 0),
                    "ocr_text": target_attachment.get('extracted_text', ''),
                    "text_summary": target_attachment.get('text_summary', '')
                })
            
            elif target_attachment.get('type', '').startswith('document_'):
                response_data.update({
                    "extracted_text": target_attachment.get('extracted_text', '')[:1000],  # first 1000 chars only
                    "document_summary": target_attachment.get('document_summary', ''),
                    "extraction_method": target_attachment.get('extraction_method', ''),
                    "full_text_available": len(target_attachment.get('extracted_text', '')) > 1000
                })
                
                # Extra info per file type
                if target_attachment.get('pages'):
                    response_data['pages'] = target_attachment['pages']
                if target_attachment.get('slides'):
                    response_data['slides'] = target_attachment['slides']
                if target_attachment.get('sheets'):
                    response_data['sheets'] = target_attachment['sheets']
            
            return jsonify(response_data)
            
        except Exception as e:
            print(f"[❗Document summary API error] {str(e)}")
            return jsonify({"error": str(e)}), 500
    
    @attachment_bp.route('/api/clear-cache', methods=['POST'])
    def clear_attachment_cache():
        """Clear attachment cache"""
        try:
            cache_count = attachment_service.clear_cache()
            
            return jsonify({
                "success": True,
                "message": f"{cache_count} cache entries cleared.",
                "cleared_items": cache_count
            })
            
        except Exception as e:
            print(f"[❗Cache clear error] {str(e)}")
            return jsonify({"error": str(e)}), 500
    
    return attachment_bp