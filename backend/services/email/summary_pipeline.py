"""Email summary pipeline extracted from routes/email_routes.py."""

from datetime import datetime
import json
from flask import Response, jsonify, stream_with_context
from db.tables import db, Mail, Todo


def _iter_email_summary_events(
    data,
    email_service,
    ai_models,
    session_manager,
    attachment_service,
    todo_service,
    summarize_fn,
    classify_fn=None,
):
    """Yield progress events for the email summary pipeline (used by JSON & NDJSON modes)."""
    try:
        username = data.get("email")
        app_password = data.get("app_password")

        if not session_manager.session_exists(username):
            yield {"event": "error", "error": "Login required.", "status": 401}
            return

        print(f"[📧 Mail request] user: {username}")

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

        from db.tables import UserSettings
        settings = UserSettings.get_or_create(username, 'GENERAL', 'READ')
        gmail_fetch_count = data.get('count') or (settings.settings_data.get('gmailFetchCount', 1) if settings else 1)
        count = gmail_fetch_count

        print(f"[🔍 Debug] attempting Gmail connection...")
        try:
            user_key = session_manager.get_user_key(username)
            server_cfg = session_manager.user_sessions.get(user_key, {}).get('mail_server')
            if server_cfg and server_cfg.get('provider') != 'gmail':
                raw_emails = email_service.fetch_emails(username, app_password, count, after_dt, server_cfg=server_cfg)
            else:
                raw_emails = email_service.fetch_emails(username, app_password, count, after_dt)
            print(f"[📥 Gmail] fetched {len(raw_emails)} raw mails")
        except Exception as gmail_error:
            print(f"[❗ Gmail connection failed] {str(gmail_error)}")
            yield {"event": "error", "error": f"Gmail connection failed: {str(gmail_error)}", "status": 500}
            return

        from db.tables import Mail
        existing_mails = {}
        try:
            try:
                db.session.rollback()
            except Exception:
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
        except Exception as e:
            print(f"[⚠️ DB fetch failed] {str(e)}")
            existing_mails = {}

        total = len(raw_emails)
        yield {"event": "start", "total": total}

        processed_emails = []
        new_emails_processed = 0

        for idx, email_data in enumerate(raw_emails, start=1):
            try:
                email_id = str(email_data['id'])
                if email_id in existing_mails:
                    item = existing_mails[email_id]
                    processed_emails.append(item)
                    yield {"event": "email", "index": idx, "total": total, "email": item}
                    continue

                mail_type = email_data.get('mail_type', 'inbox')
                if mail_type == 'sent':
                    classification_result = {'classification': 'sent'}
                    attachments_json = {"summary": "", "count": 0, "has_attachments": False, "files": []}
                    summary = ""
                else:
                    new_emails_processed += 1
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

                    attachments_json = {"summary": "", "count": 0, "has_attachments": False, "files": []}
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
                        except Exception as e:
                            print(f"[❗ Attachment error] {str(e)}")

                    summary = ""
                    try:
                        if not email_data['body']:
                            summary = "(No body)"
                        else:
                            full_content_for_summary = email_data['body']
                            if attachments_json.get('files'):
                                image_texts = [
                                    f"[Image: {att['filename']}]\n{att['extracted_text'].strip()}"
                                    for att in attachments_json['files']
                                    if att.get('type') == 'image' and att.get('extracted_text') and att.get('ocr_success') and att['extracted_text'].strip()
                                ]
                                if image_texts:
                                    full_content_for_summary += "\n\n--- Attached image text ---\n" + "\n\n".join(image_texts)
                            try:
                                summary = summarize_fn(
                                    full_content_for_summary,
                                    ai_models,
                                    subject=email_data.get("subject", ""),
                                )
                            except TypeError:
                                summary = summarize_fn(full_content_for_summary, ai_models)
                    except Exception as e:
                        print(f"[❗ AI summary error] {str(e)}")
                        summary = "(Summary generation failed)"

                    try:
                        full_content_for_todo = email_data['body']
                        if attachments_json.get('files'):
                            image_texts = [
                                f"[Image: {att['filename']}]\n{att['extracted_text'].strip()}"
                                for att in attachments_json['files']
                                if att.get('type') == 'image' and att.get('extracted_text') and att.get('ocr_success') and att['extracted_text'].strip()
                            ]
                            if image_texts:
                                full_content_for_todo += "\n\n--- Attached image text ---\n" + "\n\n".join(image_texts)
                        todo_result = todo_service.extract_todos_from_email(
                            email_body=full_content_for_todo,
                            email_subject=email_data['subject'],
                            email_from=email_data['from'],
                            email_date=email_data['date']
                        )
                        if todo_result['success'] and todo_result['todos']:
                            existing_todos = Todo.query.filter_by(user_email=username).all()
                            existing_keys = {f"{t.title.lower().strip()}_{t.type}" for t in existing_todos}
                            new_todos_count = 0
                            for todo in todo_result['todos']:
                                todo_key = f"{todo['title'].lower().strip()}_{todo['type']}"
                                if todo_key not in existing_keys:
                                    todo_date = None
                                    if todo.get('date'):
                                        try:
                                            todo_date = datetime.strptime(todo['date'], '%Y-%m-%d').date()
                                        except Exception:
                                            pass
                                    db.session.add(Todo(
                                        user_email=username,
                                        title=todo['title'],
                                        type=todo['type'],
                                        event=todo.get('description', ''),
                                        date=todo_date,
                                        time=todo.get('time'),
                                        priority=todo.get('priority', 'medium'),
                                        status='pending',
                                        mail_id=str(email_data['id'])
                                    ))
                                    existing_keys.add(todo_key)
                                    new_todos_count += 1
                            if new_todos_count > 0:
                                db.session.commit()
                    except Exception as e:
                        print(f"[❗ Todo extraction error] {str(e)}")

                tag = "sent"
                if mail_type == 'inbox':
                    tag = "inbox"
                    cls_low = classification_result['classification'].lower()
                    if "important" in cls_low:
                        tag = "important"
                    elif "spam" in cls_low:
                        tag = "spam"

                processed_email = {
                    "id": email_data["id"],
                    "subject": email_data["subject"],
                    "from": email_data["from"],
                    "date": email_data["date"],
                    "body": email_data["body"][:1000],
                    "tag": tag,
                    "summary": summary,
                    "classification": classification_result['classification'],
                    "attachments": attachments_json.get('files', []),
                    "has_attachments": attachments_json.get('has_attachments', False),
                    "attachment_summary": attachments_json.get('summary', '')
                }
                processed_emails.append(processed_email)

                try:
                    raw_msg = email_data.get('raw_message', '')
                    db.session.add(Mail(
                        mail_id=email_id,
                        user_email=username,
                        subject=email_data["subject"],
                        from_=email_data["from"],
                        date=email_data["date_obj"],
                        body=email_data["body"],
                        tag=tag,
                        summary=summary,
                        classification=classification_result['classification'],
                        raw_message=raw_msg.as_string() if hasattr(raw_msg, 'as_string') else (raw_msg or ''),
                        attachments_data=json.dumps(attachments_json, ensure_ascii=False),
                        mail_type=mail_type
                    ))
                    db.session.commit()
                except Exception as db_error:
                    print(f"[⚠️ DB save failed] {str(db_error)}")
                    try:
                        db.session.rollback()
                    except Exception:
                        pass

                yield {"event": "email", "index": idx, "total": total, "email": processed_email}
            except Exception as e:
                print(f"[⚠️ Email processing error] {str(e)}")
                email_id = str(email_data['id'])
                if email_id in existing_mails:
                    item = existing_mails[email_id]
                else:
                    item = {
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
                    }
                processed_emails.append(item)
                yield {"event": "email", "index": idx, "total": total, "email": item}

        processed_emails.sort(key=lambda x: x['date'], reverse=True)
        yield {
            "event": "done",
            "emails": processed_emails,
            "user_session": session_manager.get_user_key(username)[:8] + "...",
            "cache_info": f"DB: {len(processed_emails)-new_emails_processed}, newly processed: {new_emails_processed}",
            "fetch_info": {
                "gmail_fetched": len(raw_emails),
                "processed": len(processed_emails),
                "new_ai_processed": new_emails_processed
            }
        }
    except Exception as e:
        print("[❗Error occurred]", str(e))
        yield {"event": "error", "error": str(e), "status": 500}


def run_email_summary_pipeline(
    data,
    email_service,
    ai_models,
    session_manager,
    attachment_service,
    todo_service,
    summarize_fn,
    classify_fn=None,
    stream=False,
):
    """Fetch email list (supports standard JSON and progressive NDJSON streaming)."""
    events = _iter_email_summary_events(
        data,
        email_service,
        ai_models,
        session_manager,
        attachment_service,
        todo_service,
        summarize_fn,
        classify_fn=classify_fn,
    )
    if stream:
        def _generate():
            for evt in events:
                yield json.dumps(evt, ensure_ascii=False) + "\n"
        return Response(stream_with_context(_generate()), mimetype="application/x-ndjson")

    done_payload = None
    for evt in events:
        if evt["event"] == "error":
            return jsonify({"error": evt["error"]}), evt.get("status", 500)
        if evt["event"] == "done":
            done_payload = evt
    if done_payload is None:
        return jsonify({"error": "Summary pipeline returned no result."}), 500
    return jsonify({k: v for k, v in done_payload.items() if k != "event"})
