"""Email summary pipeline extracted from routes/email_routes.py."""

from datetime import datetime
import json
from flask import jsonify
from db.tables import db, Mail, Todo


def run_email_summary_pipeline(
    data,
    email_service,
    ai_models,
    session_manager,
    attachment_service,
    todo_service,
    summarize_fn,
    classify_fn=None,
):
    """Fetch email list (including attachment processing)"""
    try:
        # data passed from route
        username = data.get("email")
        app_password = data.get("app_password")
        
        # Check user session
        if not session_manager.session_exists(username):
            return jsonify({"error": "Login required."}), 401
        
        print(f"[📧 Mail request] user: {username}")
        
        # Handle date filtering
        after_date = data.get("after")
        after_dt = None
        if after_date:
            try:
                after_date_clean = after_date.replace("Z", "+00:00")
                after_dt = datetime.fromisoformat(after_date_clean)
                after_dt = after_dt.replace(tzinfo=None)
                print(f"[📅 Filter cutoff] fetching only mails after {after_dt}")
            except Exception as e:
                print("[⚠️ Failed to parse after_date]", e)
        
        # Get Gmail fetch count and DB save count from user settings
        from db.tables import UserSettings
        settings = UserSettings.get_or_create(username, 'GENERAL', 'READ')
        
        print(f"[📊 MailCount] READ settings data for {username}: {settings.settings_data}")
        
        # Prefer the count parameter from the frontend if provided (Gmail fetch count)
        gmail_fetch_count = data.get('count') or (settings.settings_data.get('gmailFetchCount', 1) if settings else 1)
        
        print(f"[📊 MailCount] Gmail fetch: {gmail_fetch_count}")
        print(f"[📊 MailCount] DB save: save all new mails (excluding duplicates)")
        
        # Fetch the configured number from Gmail, but limit DB saves to the DB save count
        count = gmail_fetch_count
        
        print(f"[📊 MailCount] actual number of mails to fetch from Gmail: {count} (after_dt={after_dt is not None})")
        
        # 1. Fetch raw mails from Gmail (no AI processing)
        print(f"[🔍 Debug] attempting Gmail connection...")
        try:
            raw_emails = email_service.fetch_emails(username, app_password, count, after_dt)
            print(f"[📥 Gmail] fetched {len(raw_emails)} raw mails")
        except Exception as gmail_error:
            print(f"[❗ Gmail connection failed] {str(gmail_error)}")
            return jsonify({"error": f"Gmail connection failed: {str(gmail_error)}"}), 500
        
        # 2. Fetch existing mails from DB
        print(f"[🔍 Debug] fetching existing mails from DB...")
        from db.tables import Mail
        existing_mails = {}
        try:
            # Check and recover DB session state
            try:
                db.session.rollback()  # clean up session after a previous error
            except:
                pass
                
            db_mails = Mail.query.filter_by(user_email=username).all()
            existing_mails = {mail.mail_id: {
                "id": mail.mail_id,
                "subject": mail.subject,
                "from": mail.from_,
                "date": mail.date.strftime('%Y-%m-%d %H:%M:%S'),
                "body": mail.body[:1000],
                "tag": mail.tag or "inbox",
                "summary": mail.summary or "No summary",
                "classification": mail.classification or "unknown",
                "raw_message": mail.raw_message,
                "attachments": json.loads(mail.attachments_data).get('files', []) if mail.attachments_data else [],
                "has_attachments": json.loads(mail.attachments_data).get('has_attachments', False) if mail.attachments_data else False,
                "attachment_summary": json.loads(mail.attachments_data).get('summary', '') if mail.attachments_data else ""
            } for mail in db_mails}
            print(f"[💾 DB] {len(existing_mails)} existing mails found")
        except Exception as e:
            print(f"[⚠️ DB fetch failed] {str(e)}")
            existing_mails = {}
        
        # 3. ✅ Unified processing: check DB per Gmail mail, then decide on AI processing
        processed_emails = []
        new_emails_processed = 0
        
        for email_data in raw_emails:
            try:
                email_id = str(email_data['id'])
                
                # 🔍 Debug: log Gmail ID vs DB ID comparison
                print(f"[🔍 ID compare] Gmail mail ID: {email_id}, subject: {email_data['subject'][:30]}...")
                print(f"[🔍 Existing DB IDs] {list(existing_mails.keys())[:3]}...") # show first 3 only
                
                # ✅ Check whether mail is in DB
                if email_id in existing_mails:
                    print(f"[♾️ Using DB - ID matched] {email_data['subject'][:30]}...")
                    processed_emails.append(existing_mails[email_id])
                    continue
                
                # ✅ New mail -> AI processing + DB save
                mail_type = email_data.get('mail_type', 'inbox')
                
                if mail_type == 'sent':
                    print(f"[📤 Sent mail - skipping AI processing] {email_data['subject'][:30]}...")
                    # Save only basic info for sent mails
                    classification_result = {'classification': 'sent'}
                    attachments_json = {
                        "summary": "",
                        "count": 0,
                        "has_attachments": False,
                        "files": []
                    }
                    summary = ""
                    todos_json = {"todos": []}
                else:
                    print(f"[🤖 AI processing started] {email_data['subject'][:30]}...")
                    new_emails_processed += 1
                    
                    # ✅ AI classification (ONNX/Nomic primary, LLMRouter fallback when unknown)
                    print(f"[🔍 AI classification] {email_data['subject'][:30]}...")
                    try:
                        classification_result = ai_models.classify_email(email_data['body'])
                    except Exception as e:
                        print(f"[❗ AI classification error] {str(e)}")
                        classification_result = {'classification': 'unknown'}

                    raw_cls = str((classification_result or {}).get('classification') or '').strip().lower()
                    if not raw_cls or raw_cls == 'unknown':
                        if classify_fn is None:
                            from services.email.ai_helpers import classify_email_with_llm
                            active_classify_fn = classify_email_with_llm
                        else:
                            active_classify_fn = classify_fn
                        llm_cls = active_classify_fn(
                            email_data.get('body', ''),
                            subject=email_data.get('subject', ''),
                        )
                        if llm_cls and str(llm_cls.get('classification') or '').lower() not in ('', 'unknown'):
                            classification_result = llm_cls
                    print(f"[✅ Classification complete] {classification_result['classification']}")
                
                    # ✅ Process attachments (inbox only, before generating AI summary)
                    print(f"[🔍 Attachments] {email_data['subject'][:30]}...")
                    attachments_json = {
                        "summary": "",
                        "count": 0,
                        "has_attachments": False,
                        "files": []
                    }
                    
                    if email_data.get('raw_message'):
                        try:
                            attachments = attachment_service.process_email_attachments(
                                email_data['raw_message'], 
                                email_data['subject'], 
                                str(email_data['id'])
                            )
                            
                            if attachments:
                                attachments_json = {
                                    "summary": attachment_service.generate_attachment_summary(attachments),
                                    "count": len(attachments),
                                    "has_attachments": True,
                                    "files": attachments
                                }
                                print(f"[✅ Attachments] {len(attachments)} processed")
                            else:
                                print(f"[📎 Attachments] none")
                        except Exception as e:
                            print(f"[❗ Attachment error] {str(e)}")
                    else:
                        print(f"[⚠️ No raw_message] {email_data['subject'][:30]}...")
                
                    # ✅ Generate AI summary (inbox only, including OCR text)
                    print(f"[🔍 AI summary] {email_data['subject'][:30]}...")
                    summary = ""
                    try:
                        if not email_data['body']:
                            summary = "(No body)"
                        else:
                            # Combine OCR text with email body
                            full_content_for_summary = email_data['body']
                            
                            # Add image OCR text
                            if attachments_json.get('files'):
                                image_texts = []
                                for attachment in attachments_json['files']:
                                    if (attachment.get('type') == 'image' and 
                                        attachment.get('extracted_text') and 
                                        attachment.get('ocr_success')):
                                        image_text = attachment['extracted_text'].strip()
                                        if image_text:
                                            image_texts.append(f"[Image: {attachment['filename']}]\n{image_text}")
                                
                                if image_texts:
                                    full_content_for_summary += f"\n\n--- Attached image text ---\n" + "\n\n".join(image_texts)
                                    print(f"[🖼️ OCR merged for summary] {len(image_texts)} image texts included")
                            
                            # Generate summary from content including OCR
                            try:
                                summary = summarize_fn(
                                    full_content_for_summary,
                                    ai_models,
                                    subject=email_data.get("subject", ""),
                                )
                            except TypeError:
                                summary = summarize_fn(full_content_for_summary, ai_models)
                            print(f"[✅ Summary complete] {summary[:50]}...")
                    except Exception as e:
                        print(f"[❗ AI summary error] {str(e)}")
                        summary = "(Summary generation failed)"
                    
                    # ✅ Extract todos (inbox only) - including OCR text
                    print(f"[📋 Todo extraction] {email_data['subject'][:30]}...")
                    try:
                        # Combine OCR text with email body
                        full_content_for_todo = email_data['body']
                        
                        # Add image OCR text
                        if attachments_json.get('files'):
                            image_texts = []
                            for attachment in attachments_json['files']:
                                if (attachment.get('type') == 'image' and 
                                    attachment.get('extracted_text') and 
                                    attachment.get('ocr_success')):
                                    image_text = attachment['extracted_text'].strip()
                                    if image_text:
                                        image_texts.append(f"[Image: {attachment['filename']}]\n{image_text}")
                            
                            if image_texts:
                                full_content_for_todo += f"\n\n--- Attached image text ---\n" + "\n\n".join(image_texts)
                                print(f"[🖼️ OCR merged for todos] {len(image_texts)} image texts included")
                        
                        todo_result = todo_service.extract_todos_from_email(
                            email_body=full_content_for_todo,  # combined content including OCR text
                            email_subject=email_data['subject'], 
                            email_from=email_data['from'],
                            email_date=email_data['date']
                        )
                        
                        if todo_result['success'] and todo_result['todos']:
                            # Check duplicates against existing todos
                            existing_todos = Todo.query.filter_by(user_email=username).all()
                            existing_keys = {f"{todo.title.lower().strip()}_{todo.type}" for todo in existing_todos}
                            
                            new_todos_count = 0
                            for todo in todo_result['todos']:
                                todo_key = f"{todo['title'].lower().strip()}_{todo['type']}"
                                
                                if todo_key not in existing_keys:
                                    # Save to DB if not a duplicate
                                    todo_date = None
                                    if todo.get('date'):
                                        try:
                                            todo_date = datetime.strptime(todo['date'], '%Y-%m-%d').date()
                                        except:
                                            pass
                                    
                                    new_todo = Todo(
                                        user_email=username,
                                        title=todo['title'],
                                        type=todo['type'], 
                                        event=todo.get('description', ''),
                                        date=todo_date,
                                        time=todo.get('time'),
                                        priority=todo.get('priority', 'medium'),
                                        status='pending',
                                        mail_id=str(email_data['id'])
                                    )
                                    
                                    db.session.add(new_todo)
                                    existing_keys.add(todo_key)  # also prevent duplicates in memory
                                    new_todos_count += 1
                            
                            if new_todos_count > 0:
                                db.session.commit()
                                print(f"[✅ Todo extraction complete] {new_todos_count} new todos created")
                            else:
                                print(f"[📋 Todo extraction] all duplicates, no new todos")
                        else:
                            print(f"[📋 Todo extraction] no todos")
                            
                    except Exception as e:
                        print(f"[❗ Todo extraction error] {str(e)}")
                        # Continue processing the email even if todo extraction fails
                        todos_json = {"todos": []}
                
                # Determine tag (inbox only)
                if mail_type == 'inbox':
                    tag = "inbox"
                    if "important" in classification_result['classification'].lower():
                        tag = "important"
                    elif "spam" in classification_result['classification'].lower():
                        tag = "spam"
                else:
                    tag = "sent"
                
                # Process mail body (only length limit applied)
                body_content = email_data["body"][:1000]
                
                processed_email = {
                    "id": email_data["id"],
                    "subject": email_data["subject"],
                    "from": email_data["from"],
                    "date": email_data["date"],
                    "body": body_content,
                    "tag": tag,
                    "summary": summary,
                    "classification": classification_result['classification'],
                    "attachments": attachments_json.get('files', []),
                    "has_attachments": attachments_json.get('has_attachments', False),
                    "attachment_summary": attachments_json.get('summary', '')
                }
                
                processed_emails.append(processed_email)
                
                # ✅ Save new mail to DB (save all new mails)
                print(f"[💾 DB save] {email_data['subject'][:30]}...")
                try:
                    new_mail = Mail(
                        mail_id=email_id,
                        user_email=username,
                        subject=email_data["subject"],
                        from_=email_data["from"],
                        date=email_data["date_obj"],  # use date object directly
                        body=email_data["body"],
                        tag=tag,
                        summary=summary,
                        classification=classification_result['classification'],
                        raw_message=(
                            email_data.get('raw_message').as_string()
                            if hasattr(email_data.get('raw_message'), 'as_string')
                            else (email_data.get('raw_message') or '')
                        ),
                        attachments_data=json.dumps(attachments_json, ensure_ascii=False),
                        mail_type=mail_type  # 'inbox' or 'sent'
                    )
                    db.session.add(new_mail)
                    db.session.commit()
                    print(f"[✅ DB save complete] {email_data['subject'][:30]}...")
                    
                except Exception as db_error:
                    print(f"[⚠️ DB save failed] {str(db_error)}")
                    try:
                        db.session.rollback()
                        print(f"[🔄 DB session rollback] continuing...")
                    except:
                        pass
                
            except Exception as e:
                print(f"[⚠️ Email processing error] {str(e)}")
                # Check DB, then apply basic processing
                email_id = str(email_data['id'])
                if email_id in existing_mails:
                    processed_emails.append(existing_mails[email_id])
                else:
                    # Include even basically-processed emails
                    processed_emails.append({
                        "id": email_data["id"],
                        "subject": email_data["subject"],
                        "from": email_data["from"],
                        "date": email_data["date"],
                        "body": email_data["body"][:1000],
                        "tag": "inbox",
                        "summary": email_data["body"][:150] + "..." if email_data["body"] else "(Processing failed)",
                        "classification": "unknown",
                        "attachments": [],
                        "has_attachments": False,
                        "attachment_summary": ""
                    })
        
        # Sort newest first
        processed_emails.sort(key=lambda x: x['date'], reverse=True)
        
        # Session save removed - all data is stored in DB
        
        print(f"[📊 Result] user: {username}, {len(processed_emails)} mails total (newly AI-processed: {new_emails_processed}, from DB: {len(processed_emails)-new_emails_processed})")
        
        return jsonify({
            "emails": processed_emails,
            "user_session": session_manager.get_user_key(username)[:8] + "...",
            "cache_info": f"DB: {len(processed_emails)-new_emails_processed}, newly processed: {new_emails_processed}",
            "fetch_info": {
                "gmail_fetched": len(raw_emails),
                "processed": len(processed_emails),
                "new_ai_processed": new_emails_processed
            }
        })
        
    except Exception as e:
        print("[❗Error occurred]", str(e))
        return jsonify({"error": str(e)}), 500
