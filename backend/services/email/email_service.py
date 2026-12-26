import imaplib
import smtplib
import email as email_module
from email.header import decode_header
from email.utils import parseaddr, parsedate_to_datetime
from email.mime.text import MIMEText
from datetime import datetime, timezone, timedelta
from db.database import db
from db.tables import Mail
from services.auth.oauth_service import (
    build_xoauth2_b64,
    build_xoauth2_bytes,
    extract_oauth_token,
    is_oauth_credential,
)

class EmailService:
    def __init__(self, config, summarizer=None, ai_models=None):
        self.config = config
        self.summarizer = summarizer
        self.ai_models = ai_models
    
    def connect_imap(self, username, password, server_cfg=None):
        """IMAP connection (supports Gmail, Outlook/M365, Naver, and custom corporate servers)"""
        try:
            host = (server_cfg or {}).get("imap_host") or self.config.GMAIL_IMAP_SERVER
            port = int((server_cfg or {}).get("imap_port") or 993)
            print(f"[🔍 Debug] connecting to IMAP server: {host}:{port}")
            mail = imaplib.IMAP4_SSL(host, port) if port != 993 else imaplib.IMAP4_SSL(host)
            
            print(f"[🔍 Debug] attempting login: {username}")
            if is_oauth_credential(password):
                auth_bytes = build_xoauth2_bytes(username, extract_oauth_token(password))
                mail.authenticate("XOAUTH2", lambda _challenge: auth_bytes)
            else:
                mail.login(username, password)
            
            print(f"[🔍 Debug] selecting inbox...")
            mail.select("inbox")
            
            print(f"[✅ IMAP connected]")
            return mail
        except Exception as e:
            print(f"[❗IMAP connection failed] {str(e)}")
            raise
    
    def connect_smtp(self, username, password, server_cfg=None):
        """SMTP connection (supports SSL 465, STARTTLS 587, App Password, and OAuth2 XOAUTH2)"""
        try:
            host = (server_cfg or {}).get("smtp_host") or self.config.GMAIL_SMTP_SERVER
            port = int((server_cfg or {}).get("smtp_port") or self.config.SMTP_PORT)
            use_starttls = bool((server_cfg or {}).get("smtp_starttls", False))
            if use_starttls:
                server = smtplib.SMTP(host, port)
                server.ehlo()
                server.starttls()
                server.ehlo()
            else:
                server = smtplib.SMTP_SSL(host, port)
            if is_oauth_credential(password):
                server.ehlo()
                auth_b64 = build_xoauth2_b64(username, extract_oauth_token(password))
                code, resp = server.docmd("AUTH", f"XOAUTH2 {auth_b64}")
                if code != 235:
                    raise smtplib.SMTPAuthenticationError(code, resp)
            else:
                server.login(username, password)
            return server
        except Exception as e:
            print(f"[❗SMTP connection failed] {str(e)}")
            raise
    
    def fetch_emails(self, username, password, count=5, after_date=None, server_cfg=None):
        """Fetch inbox mails"""
        self.username = username
        mail = self.connect_imap(username, password, server_cfg=server_cfg)
        
        try:
            mail.select("inbox")  # select inbox
            status, data = mail.search(None, "ALL")
            all_mail_ids = data[0].split()
            mail_ids = all_mail_ids[-count:]
            mail_ids.reverse()  # newest first
            
            emails = []
            for msg_id in mail_ids:
                email_data = self._process_email(mail, msg_id, after_date, mail_type='inbox')
                if email_data:
                    emails.append(email_data)
            
            return emails
        finally:
            mail.close()
            mail.logout()
    
    def fetch_sent_emails(self, username, password, count=5, after_date=None, server_cfg=None):
        """Fetch sent mails (no AI processing)"""
        self.username = username
        
        try:
            host = (server_cfg or {}).get("imap_host") or self.config.GMAIL_IMAP_SERVER
            port = int((server_cfg or {}).get("imap_port") or 993)
            print(f"[🔍 Debug] connecting to IMAP server: {host}:{port}")
            mail = imaplib.IMAP4_SSL(host, port) if port != 993 else imaplib.IMAP4_SSL(host)
            
            print(f"[🔍 Debug] attempting login: {username}")
            if is_oauth_credential(password):
                auth_bytes = build_xoauth2_bytes(username, extract_oauth_token(password))
                mail.authenticate("XOAUTH2", lambda _challenge: auth_bytes)
            else:
                mail.login(username, password)
            
            # Select sent folder (Gmail, Outlook/M365, Naver, standard IMAP)
            folder_selected = False
            
            # First check the available folder list
            try:
                print("[🔍 Checking folder list]")
                status, folders = mail.list()
                for folder in folders[:10]:  # print only the first 10
                    print(f"[📁] {folder.decode()}")
            except Exception as e:
                print(f"[⚠️ Failed to list folders] {str(e)}")
            
            # Folder name attempt order (Gmail, Outlook, corporate IMAP)
            folders_to_try = [
                '"[Gmail]/&vPSwuNO4ycDVaA-"',  # Gmail sent folder (Korean locale)
                '"Sent Items"',                # Outlook / Microsoft 365 / Exchange
                'sent',
                'SENT',
                'Sent', 
                '"[Gmail]/Sent Mail"',
                'INBOX.Sent',
                '"Sent Messages"',
            ]
            
            for folder_name in folders_to_try:
                try:
                    print(f"[🔍 Trying folder] {folder_name}")
                    result = mail.select(folder_name)
                    if result[0] == 'OK':
                        print(f"[📤 Sent folder] {folder_name} selected")
                        folder_selected = True
                        break
                except Exception as e:
                    print(f"[⚠️ Folder failed] {folder_name}: {str(e)}")
                    continue
            
            if not folder_selected:
                print("[❗Sent folder] failed to select any folder")
                return []
            
            status, data = mail.search(None, "ALL")
            all_mail_ids = data[0].split()
            mail_ids = all_mail_ids[-count:]
            mail_ids.reverse()  # newest first
            
            emails = []
            for msg_id in mail_ids:
                email_data = self._process_email(mail, msg_id, after_date, mail_type='sent')
                if email_data:
                    emails.append(email_data)
            
            print(f"[📤 Sent mails] fetched {len(emails)}")
            return emails
        finally:
            try:
                mail.close()
                mail.logout()
            except Exception as e:
                print(f"[⚠️ IMAP logout error] {str(e)}")
                try:
                    mail.logout()
                except:
                    pass
    
    def _process_email(self, mail, msg_id, after_date=None, mail_type='inbox'):
        """Process a single email - returns raw Gmail data only"""
        try:
            status, msg_data = mail.fetch(msg_id, "(RFC822)")
            if not msg_data or not msg_data[0]:
                return None
            
            msg = email_module.message_from_bytes(msg_data[0][1])
            
            # Decode subject
            subject = self._decode_header(msg.get("Subject", ""))
            
            # Sender info
            # Also decode the From header
            raw_from = msg.get("From", "")
            decoded_from = self._decode_header(raw_from)
            name, addr = parseaddr(decoded_from)
            from_field = f"{name} <{addr}>" if name else addr
            
            # Date handling
            raw_date = msg.get("Date", "")
            date_obj, date_str = self._parse_date(raw_date)
            
            # Date filtering
            if after_date and date_obj:
                if date_obj <= after_date:
                    return None
            
            # Extract body
            body = self._extract_body(msg)

            # ✅ Use the Message-ID header as unique identifier (instead of IMAP UID)
            message_id_header = msg.get("Message-ID", "")
            if message_id_header:
                # Strip < > from Message-ID and shorten with a hash
                import hashlib
                clean_id = message_id_header.strip('<>')
                mail_id_str = hashlib.sha256(clean_id.encode()).hexdigest()[:16]  # 16-char hash
                print(f"[🔍 Message-ID → Hash] {clean_id} → {mail_id_str}")
            else:
                # Fallback when Message-ID is missing (rare)
                imap_uid = str(msg_id.decode()) if isinstance(msg_id, bytes) else str(msg_id)
                mail_id_str = f"imap_{imap_uid}"
                print(f"[⚠️ No Message-ID, using IMAP UID] {mail_id_str}")
            
            return {
                "id": mail_id_str,  # unified as string
                "subject": subject,
                "from": from_field,
                "date": date_str,
                "date_obj": date_obj,  # added exact date object
                "body": body,
                "raw_message": msg,
                "mail_type": mail_type  # 'inbox' or 'sent'
            }
            
        except Exception as e:
            print(f"[⚠️ Email processing error] {str(e)}")
            return None
    
    def _decode_header(self, raw_header):
        """Decode header"""
        try:
            decoded_parts = decode_header(raw_header)
            if decoded_parts and decoded_parts[0]:
                decoded_header = decoded_parts[0]
                if isinstance(decoded_header[0], bytes):
                    encoding = decoded_header[1] or 'utf-8'
                    return decoded_header[0].decode(encoding)
                else:
                    return str(decoded_header[0])
            return "(No subject)"
        except Exception:
            return raw_header if raw_header else "(No subject)"
    
    def _parse_date(self, raw_date):
        """Parse date"""
        try:
            date_obj = parsedate_to_datetime(raw_date)
                        
            # Convert to Korea Standard Time
            if date_obj.tzinfo:
                kst = timezone(timedelta(hours=9))
                date_obj = date_obj.astimezone(kst)  # ← convert everything to KST

            date_obj = date_obj.replace(tzinfo=None)                
            date_str = date_obj.strftime("%Y-%m-%d %H:%M:%S")
            return date_obj, date_str
        except Exception as e:
            print(f"[⚠️ Date parse error] {raw_date}: {e}")
            return None, raw_date[:19] if len(raw_date) >= 19 else raw_date
    
    def _extract_body(self, msg):
        """Extract body"""
        body = ""
        try:
            if msg.is_multipart():
                for part in msg.walk():
                    if (part.get_content_type() == "text/plain" and 
                        not part.get("Content-Disposition")):
                        charset = part.get_content_charset() or "utf-8"
                        body += part.get_payload(decode=True).decode(charset, errors="ignore")
            else:
                charset = msg.get_content_charset() or "utf-8"
                body = msg.get_payload(decode=True).decode(charset, errors="ignore")
            
            return body.strip()
        except Exception:
            return ""
    
    def send_email(self, username, password, to, subject, body, from_header=None, is_html=False, server_cfg=None):
        """Send email"""
        server = self.connect_smtp(username, password, server_cfg=server_cfg)
        
        try:
            # Build HTML or plain-text message
            if is_html:
                from email.mime.multipart import MIMEMultipart
                from email.mime.text import MIMEText
                
                msg = MIMEMultipart('alternative')
                msg["Subject"] = subject
                msg["From"] = from_header if from_header else username
                msg["To"] = to
                
                # Add HTML part
                html_part = MIMEText(body, 'html', 'utf-8')
                msg.attach(html_part)
            else:
                msg = MIMEText(body, 'plain', 'utf-8')
                msg["Subject"] = subject
                msg["From"] = from_header if from_header else username
                msg["To"] = to
            
            server.send_message(msg)
            print(f"[📤 Mail sent] {username} -> {to}")
            return True
        finally:
            server.quit()
    
    def search_emails(self, username, password, search_query, max_results=50):
        """Search emails"""
        mail = self.connect_imap(username, password)
        
        try:
            status, data = mail.search(None, "ALL")
            all_mail_ids = data[0].split()
            mail_ids = all_mail_ids[-max_results:]
            
            found_emails = []
            
            for msg_id in mail_ids:
                email_data = self._process_email(mail, msg_id)
                if email_data and self._matches_search(email_data, search_query):
                    found_emails.append({
                        "id": email_data["id"],
                        "subject": email_data["subject"][:60] + "..." if len(email_data["subject"]) > 60 else email_data["subject"],
                        "from": email_data["from"][:40] + "..." if len(email_data["from"]) > 40 else email_data["from"],
                        "date": email_data["date"],
                        "preview": email_data["body"][:200] + "..." if len(email_data["body"]) > 200 else email_data["body"]
                    })
                    
                    if len(found_emails) >= 10:
                        break
            
            return found_emails
        finally:
            mail.close()
            mail.logout()
    
    def _matches_search(self, email_data, search_query):
        """Match search query"""
        search_text = f"{email_data['subject']} {email_data['from']} {email_data['body']}".lower()
        search_lower = search_query.lower()
        
        # Include if any of the keywords match
        keywords = search_lower.split()
        return any(keyword in search_text for keyword in keywords)
    
    # ✅ AI summary removed - handled in email_routes.py
