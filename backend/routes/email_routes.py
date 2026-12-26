from flask import Blueprint, request, jsonify
from datetime import datetime
import json
from db.tables import db, Mail, Todo
from services.email.ai_helpers import (
    _parse_search_target,
    _summarize_with_qwen,
    extract_search_target_with_qwen,
)

def create_email_routes(email_service, ai_models, session_manager, attachment_service, todo_service):
    email_bp = Blueprint('email', __name__)


    @email_bp.route('/api/emails/stored', methods=['POST'])
    def get_stored_emails():
        """Fetch stored emails from DB (supports pagination)"""
        try:
            data = request.get_json()
            email = data.get("email")
            page = data.get("page", 1)  # page number (default: 1)
            offset = data.get("offset", 0)  # offset (default: 0)

            if not session_manager.session_exists(email):
                return jsonify({"error": "Login required."}), 401

            from db.tables import Mail, UserSettings  # ✅ move to top if needed

            # Get emails-per-page from user settings (for pagination)
            settings = UserSettings.get_or_create(email, 'GENERAL', 'READ')
            items_per_page = settings.settings_data.get('itemsPerPage', 10) if settings else 10
            
            print(f"[📊 DBMail] emails-per-page setting for {email}: {items_per_page} (page: {page}, offset: {offset})")

            # Apply pagination
            calculated_offset = (page - 1) * items_per_page + offset
            
            mails = Mail.query.filter_by(user_email=email)\
                            .order_by(Mail.date.desc())\
                            .offset(calculated_offset)\
                            .limit(items_per_page).all()
            
            # Get total mail count (for pagination info)
            total_count = Mail.query.filter_by(user_email=email).count()

            result = [{
                "id": mail.mail_id,
                "subject": mail.subject,
                "from": mail.from_,
                "date": mail.date.strftime('%Y-%m-%d %H:%M:%S'),
                "body": mail.body[:1000],
                "tag": mail.tag or "inbox",
                "summary": mail.summary or "No summary",
                "classification": mail.classification or "unknown",
                "attachments": json.loads(mail.attachments_data).get('files', []) if mail.attachments_data else [],
                "has_attachments": json.loads(mail.attachments_data).get('has_attachments', False) if mail.attachments_data else False,
                "attachment_summary": json.loads(mail.attachments_data).get('summary', '') if mail.attachments_data else ""
            } for mail in mails]

            return jsonify({
                "emails": result,
                "source": "database",
                "count": len(result),
                "total_count": total_count,
                "pagination": {
                    "page": page,
                    "items_per_page": items_per_page,
                    "total_pages": (total_count + items_per_page - 1) // items_per_page,
                    "has_next": calculated_offset + len(result) < total_count,
                    "has_prev": page > 1
                }
            })

        except Exception as e:
            print(f"[❗DB mail fetch error] {str(e)}")
            return jsonify({"error": str(e)}), 500
    
    @email_bp.route('/api/emails/sent', methods=['POST'])
    def get_sent_emails():
        """Fetch sent mails (no AI processing)"""
        try:
            data = request.get_json()
            email = data.get("email")
            count = data.get("count", 5)
            app_password = data.get("app_password")  # receive app password directly
            
            if not session_manager.session_exists(email):
                return jsonify({"error": "Login required."}), 401
            
            # Check existing sent mails in DB (for duplicate check)
            from db.tables import Mail
            existing_sent_mails_dict = {}
            existing_sent_mails = Mail.query.filter_by(
                user_email=email, 
                mail_type='sent'
            ).all()
            
            # Convert existing mails to a dict (keyed by mail_id)
            for mail in existing_sent_mails:
                existing_sent_mails_dict[mail.mail_id] = {
                    "id": mail.mail_id,
                    "subject": mail.subject,
                    "from": mail.from_,
                    "date": mail.date.strftime('%Y-%m-%d %H:%M:%S'),
                    "body": mail.body[:1000],
                    "tag": "sent",
                    "summary": "(Sent mail)",
                    "classification": "sent",
                    "attachments": [],
                    "has_attachments": False,
                    "attachment_summary": ""
                }
            
            print(f"[📤 DB existing sent mails] {len(existing_sent_mails_dict)} found")
            
            # Fetch from Gmail if not in DB
            print(f"[📤 Gmail sent mails] starting fetch...")
            
            if not app_password:
                return jsonify({"error": "App password is required."}), 400
            
            try:
                user_key = session_manager.get_user_key(email)
                server_cfg = session_manager.user_sessions.get(user_key, {}).get('mail_server')
                # Fetch sent mails (no AI processing)
                if server_cfg and server_cfg.get('provider') != 'gmail':
                    sent_emails = email_service.fetch_sent_emails(
                        email,
                        app_password,
                        count=count,
                        server_cfg=server_cfg,
                    )
                else:
                    sent_emails = email_service.fetch_sent_emails(
                        email,
                        app_password,
                        count=count,
                    )
                
                if sent_emails:
                    # Merge Gmail sent mails with existing DB mails
                    processed_emails = []
                    new_emails_saved = 0
                    
                    for email_data in sent_emails:
                        email_id = str(email_data['id'])
                        
                        # ✅ Check whether mail already exists
                        if email_id in existing_sent_mails_dict:
                            print(f"[🔄 Existing mail] {email_data['subject'][:30]}...")
                            processed_emails.append(existing_sent_mails_dict[email_id])
                        else:
                            # ✅ Save only new mails to DB
                            try:
                                new_mail = Mail(
                                    mail_id=email_id,
                                    user_email=email,
                                    subject=email_data["subject"],
                                    from_=email_data["from"],
                                    date=email_data["date_obj"],
                                    body=email_data["body"],
                                    tag="sent",
                                    summary="(Sent mail)",
                                    classification="sent",
                                    raw_message=(
                                        email_data.get('raw_message').as_string()
                                        if hasattr(email_data.get('raw_message'), 'as_string')
                                        else (email_data.get('raw_message') or '')
                                    ),
                                    attachments_data='{"summary":"","count":0,"has_attachments":false,"files":[]}',
                                    mail_type='sent'
                                )
                                db.session.add(new_mail)
                                db.session.commit()  # commit immediately to prevent duplicates
                                print(f"[💾 New sent mail saved] {email_data['subject'][:30]}...")
                                new_emails_saved += 1
                            except Exception as save_error:
                                db.session.rollback()
                                if "Duplicate entry" in str(save_error):
                                    print(f"[🔄 Duplicate detected, skipping] {email_data['subject'][:30]}...")
                                else:
                                    print(f"[❗ Save error] {email_data['subject'][:30]}...: {str(save_error)}")
                            
                            # Add data for response
                            processed_emails.append({
                                "id": email_data["id"],
                                "subject": email_data["subject"],
                                "from": email_data["from"],
                                "date": email_data["date"],
                                "body": email_data["body"][:1000],
                                "tag": "sent",
                                "summary": "(Sent mail)",
                                "classification": "sent",
                                "attachments": [],
                                "has_attachments": False,
                                "attachment_summary": ""
                            })
                    
                    print(f"[📤 Sent mails] {len(processed_emails)} processed (newly saved: {new_emails_saved})")
                    
                    return jsonify({
                        "emails": processed_emails,
                        "source": "gmail_sent_integrated",
                        "count": len(processed_emails)
                    })
                else:
                    return jsonify({
                        "emails": [],
                        "source": "gmail_sent",
                        "count": 0,
                        "message": "No sent mails."
                    })
                    
            except Exception as e:
                print(f"[❗Sent mail fetch error] {str(e)}")
                return jsonify({"error": f"Failed to fetch sent mails: {str(e)}"}), 500
                
        except Exception as e:
            print(f"[❗Sent mail API error] {str(e)}")
            return jsonify({"error": str(e)}), 500
    
    @email_bp.route('/api/summary', methods=['POST'])
    def get_email_summary():
        """Fetch, classify, summarize, and store emails (supports NDJSON streaming)."""
        from services.email.summary_pipeline import run_email_summary_pipeline
        data = request.get_json() or {}
        wants_stream = (
            "application/x-ndjson" in (request.headers.get("Accept") or "").lower()
            or bool(data.get("stream"))
        )
        return run_email_summary_pipeline(
            data,
            email_service,
            ai_models,
            session_manager,
            attachment_service,
            todo_service,
            summarize_fn=_summarize_with_qwen,
            stream=wants_stream,
        )

    @email_bp.route('/api/send', methods=['POST'])
    def send_email():
        """Send email"""
        try:
            data = request.get_json()
            sender_email = data["email"]
            app_password = data["app_password"]
            to = data["to"]
            subject = data["subject"]
            body = data["body"]
            
            # Check user session
            if not session_manager.session_exists(sender_email):
                return jsonify({"error": "Login required."}), 401
            
            # Get user settings
            from db.tables import UserSettings
            
            # Get write font settings
            write_settings = UserSettings.get_or_create(sender_email, 'GENERAL', 'WRITE')
            font_family = write_settings.settings_data.get('fontFamily', 'Arial') if write_settings else 'Arial'
            font_size = write_settings.settings_data.get('fontSize', '14px') if write_settings else '14px'
            sender_name = write_settings.settings_data.get('senderName', '') if write_settings else ''
            
            # Apply font style in HTML format
            styled_body = f"""
            <div style="font-family: {font_family}; font-size: {font_size};">
                {body}
            </div>
            """
            
            # Add signature (if enabled)
            from services.settings.signature_service import SignatureService
            signature_result = SignatureService.get_active_signature(sender_email)
            if signature_result['success'] and signature_result['signature']:
                signature = signature_result['signature']
                styled_body += f"""
                <br/><br/>
                <div style="border-top: 1px solid #ccc; padding-top: 10px; margin-top: 20px;">
                    {signature.get('html_content') if signature.get('is_html') else signature.get('content', '')}
                </div>
                """
            
            # Apply sender info (Gmail account + custom name)
            if sender_name:
                # If a name is set, use the "Name <Gmail account>" format
                from_header = f"{sender_name} <{sender_email}>"
            else:
                from_header = sender_email
            
            # Send email (using Gmail or configured corporate SMTP)
            user_key = session_manager.get_user_key(sender_email)
            server_cfg = session_manager.user_sessions.get(user_key, {}).get('mail_server')
            if server_cfg and server_cfg.get('provider') != 'gmail':
                success = email_service.send_email(
                    sender_email,
                    app_password,
                    to,
                    subject,
                    styled_body,
                    from_header=from_header,
                    is_html=True,
                    server_cfg=server_cfg,
                )
            else:
                success = email_service.send_email(
                    sender_email,  # use Gmail account
                    app_password,
                    to,
                    subject,
                    styled_body,
                    from_header=from_header,  # add sender header
                    is_html=True  # send as HTML
                )
            
            if success:
                return jsonify({"message": "✅ Mail sent successfully"}), 200
            else:
                return jsonify({"error": "Failed to send mail"}), 500
                
        except Exception as e:
            print("[❗Mail send failed]", str(e))
            return jsonify({"error": str(e)}), 500
    
    @email_bp.route('/api/email-search', methods=['POST'])
    def search_emails():
        """Search emails"""
        try:
            data = request.get_json()
            user_input = data.get("user_input", "").strip()
            user_email = data.get("email", "")
            app_password = data.get("app_password", "")
            
            if not all([user_input, user_email, app_password]):
                return jsonify({"error": "User input, email and app password are all required."}), 400
                
            # Check user session
            if not session_manager.session_exists(user_email):
                return jsonify({"error": "Login required."}), 401
            
            print(f"[🔍 DB email search] user: {user_email}, query: {user_input}")
            
            # ✅ Search DB directly (instead of Gmail IMAP)
            from db.tables import Mail
            
            try:
                # Handle search query (email address or keyword)
                import re
                email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
                email_found = re.search(email_pattern, user_input)
                
                if email_found:
                    # Search by email address
                    search_email = email_found.group()
                    print(f"[🎯 Email address search] {search_email}")
                    
                    db_results = Mail.query.filter(
                        Mail.user_email == user_email,
                        Mail.from_.contains(search_email)
                    ).order_by(Mail.date.desc()).limit(50).all()
                    
                else:
                    # Search subject/body by keyword
                    print(f"[🎯 Keyword search] {user_input}")
                    
                    db_results = Mail.query.filter(
                        Mail.user_email == user_email,
                        db.or_(
                            Mail.subject.contains(user_input),
                            Mail.body.contains(user_input),
                            Mail.from_.contains(user_input)
                        )
                    ).order_by(Mail.date.desc()).limit(50).all()
                
                # Format results
                found_emails = []
                for mail in db_results:
                    found_emails.append({
                        "id": mail.mail_id,
                        "subject": mail.subject[:60] + "..." if len(mail.subject) > 60 else mail.subject,
                        "from": mail.from_[:40] + "..." if len(mail.from_) > 40 else mail.from_,
                        "date": mail.date.strftime('%Y-%m-%d %H:%M:%S'),
                        "preview": mail.body[:200] + "..." if len(mail.body) > 200 else mail.body,
                        "classification": mail.classification,
                        "summary": mail.summary
                    })
                
                print(f"[✅ DB search complete] {len(found_emails)} results")
                
            except Exception as db_error:
                print(f"[❗ DB search failed] {str(db_error)}")
                found_emails = []
            
            return jsonify({
                "success": True,
                "search_target": user_input,
                "results": found_emails,
                "found_count": len(found_emails),
                "confidence": 1.0,
                "detected_intent": "db_search_completed",
                "source": "database"
            })
            
        except Exception as e:
            print(f"[❗Email search error] {str(e)}")
            return jsonify({"error": str(e)}), 500
    
    @email_bp.route('/api/delete-email', methods=['POST'])
    def delete_email():
        """Delete email"""
        try:
            data = request.get_json()
            user_email = data.get("email")
            email_id = data.get("email_id")
            
            if not user_email or not email_id:
                return jsonify({"error": "Email and mail ID are required."}), 400
            
            # Check user session
            if not session_manager.session_exists(user_email):
                return jsonify({"error": "Login required."}), 401
            
            print(f"[🗑️ Mail delete requested] user: {user_email}, mail ID: {email_id}")
            
            # Find and delete mail in DB
            from db.tables import Mail
            
            # Try finding by mail ID
            mail_to_delete = None
            try:
                # Try numeric ID first
                mail_to_delete = Mail.query.filter_by(
                    user_email=user_email,
                    mail_id=int(email_id)
                ).first()
            except ValueError:
                # If not numeric, find by subject
                mail_to_delete = Mail.query.filter_by(
                    user_email=user_email,
                    subject=email_id
                ).first()
            
            if not mail_to_delete:
                return jsonify({"error": "Mail to delete not found."}), 404
            
            # Delete mail
            deleted_subject = mail_to_delete.subject
            db.session.delete(mail_to_delete)
            db.session.commit()
            
            print(f"[✅ Mail deleted] subject: {deleted_subject}")
            
            return jsonify({
                "success": True,
                "message": "Mail deleted.",
                "deleted_subject": deleted_subject
            })
            
        except Exception as e:
            print(f"[❗Mail delete error] {str(e)}")
            db.session.rollback()
            return jsonify({"error": str(e)}), 500
    
    return email_bp

