"""ChatbotSearchMixin extracted from chatbot_service.py."""

import re
from sklearn.metrics.pairwise import cosine_similarity
import onnxruntime as ort
from transformers import AutoTokenizer
import numpy as np
import os
import torch
from datetime import datetime

#0825 modified
from ai.llm import genie_analyze_intent, qwen_prompt_command, _ensure_utf8
from ai.llm_provider import LLMUnavailableError, get_llm_router
from ai.prompt_templates import (
    build_chatbot_intent_messages,
    build_grammar_correction_messages,
)

# Choose whether to use the Nomic API or ONNX
USE_ONNX = True  # True: use ONNX model, False: use Nomic API
ONNX_MODEL_PATH = "models/onnx_model/nomic_embed_text/model.onnx"

# For API fallback
try:
    from nomic import embed
    NOMIC_API_AVAILABLE = True
except ImportError:
    NOMIC_API_AVAILABLE = False


class ChatbotSearchMixin:
    def _handle_grammar_correction(self, user_input):
        """Handle grammar correction"""
        try:
            # Extract the exact text to correct with Qwen
            correction_text = self._extract_grammar_text_with_qwen(user_input)
            
            if not correction_text:
                return "📝 **Grammar and spelling correction**\n\nPlease enter the text you want corrected.\n\nExample: 'Correct this: I cant attend the meeting today'"

            # 1) Multi-processor LLMRouter
            try:
                router = get_llm_router()
                resp = router.chat(
                    build_grammar_correction_messages(correction_text),
                    temperature=0.2,
                    max_tokens=200,
                )
                if resp.text:
                    return f"""📝 **Grammar and spelling correction complete**

**Original:**
{correction_text}

**Corrected text:**
{resp.text}

✅ **AI correction complete!**"""
            except LLMUnavailableError:
                pass
            except Exception as re_exc:
                print(f"[⚠️ LLMRouter grammar correction failed] {re_exc}")

            # 2) Use local HF Qwen model fallback
            if self.ai_models.load_qwen_model():
                try:
                    prompt = f"""<|im_start|>system
You are a professional proofreader.
<|im_end|>
<|im_start|>user
Please correct the spelling, grammar and spacing of the following text.

Original text:
"{correction_text}"

Correction guidelines:
1. Fix spelling errors
2. Fix grammar errors
3. Fix spacing
4. Improve to natural expressions
5. Keep the original meaning

Corrected text:
<|im_end|>
<|im_start|>assistant
"""
                    
                    inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt").to(self.ai_models.qwen_model.device)
                    
                    import torch
                    with torch.no_grad():
                        outputs = self.ai_models.qwen_model.generate(
                            **inputs,
                            max_new_tokens=200,
                            temperature=0.3,
                            do_sample=True,
                            top_p=0.9,
                            eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id,
                            pad_token_id=self.ai_models.qwen_tokenizer.pad_token_id
                        )
                    
                    generated_text = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
                    
                    if "assistant" in generated_text:
                        corrected_text = generated_text.split("assistant")[-1].strip()
                    else:
                        corrected_text = generated_text[len(prompt):].strip()
                    
                    return f"""📝 **Grammar and spelling correction complete**

**Original:**
{correction_text}

**Corrected text:**
{corrected_text}

✅ **AI correction complete!**"""
                    
                except Exception as e:
                    print(f"[⚠️ Qwen grammar correction failed] {str(e)}")
                    return self._simple_grammar_correction(correction_text)
            else:
                # Simple rule-based correction when Qwen model fails to load
                return self._simple_grammar_correction(correction_text)
                
        except Exception as e:
            return "❌ An error occurred while processing grammar correction."

    def _simple_grammar_correction(self, text):
        """Simple rule-based correction"""
        simple_corrections = {
            "teh": "the", "recieve": "receive", "seperate": "separate",
            "definately": "definitely", "occured": "occurred", "untill": "until",
            "cant ": "can't ", "dont ": "don't "
        }
        
        corrected_simple = text
        applied_corrections = []
        
        for wrong, correct in simple_corrections.items():
            if wrong in corrected_simple:
                corrected_simple = corrected_simple.replace(wrong, correct)
                applied_corrections.append(f"'{wrong}' → '{correct}'")
        
        if applied_corrections:
            return f"""📝 **Simple spelling correction**

**Original:** {text}
**Corrected text:** {corrected_simple}

**Applied corrections:**
{chr(10).join('• ' + correction for correction in applied_corrections)}"""
        else:
            return f"📝 **Correction review complete**\n\nNo obvious errors were found in the current text."

    def _translate_korean_to_english(self, text):
        """Translate Korean to English"""
        korean_to_english = {}  # English-only app: input is already English
        
        english_text = text
        for korean, english in korean_to_english.items():
            if korean in text:
                english_text = english_text.replace(korean, english)
        
        # Generate a default prompt if Korean remains
        if any(ord(char) > 127 for char in english_text):
            english_text = f"a beautiful {text}"
        
        return english_text

    def _handle_general_search(self, user_input, user_email, app_password):
        """General email search (with advanced features)"""
        try:
            print(f"[🔍 Advanced search started] input: '{user_input}'")
            
            # Parse date and count limits with Qwen
            qwen_date = self._extract_date_with_qwen(user_input)
            date_filter = self._convert_date_type_to_filter(qwen_date) if qwen_date else None
            
            qwen_limit = self._extract_limit_with_qwen(user_input)
            limit_count = qwen_limit
            mail_type_filter = self._parse_mail_type_keywords(user_input)
            
            # Extract search keywords (remove parsed keywords)
            # Extract search keywords precisely with Qwen
            search_keywords = self._extract_keyword_with_qwen(user_input)
            
            if not search_keywords:
                # Fallback: extract the legacy way
                search_keywords = user_input.lower()
                remove_words = [
                    "find", "search", "show", "mail", "email",
                    "today", "yesterday", "this week", "last week", "this month", "last month",
                    "today", "yesterday", "this week", "last week", "this month", "last month",
                    "inbox", "sent", "received",
                    "only", "latest", "recent", "first", "top"
                ]
                import re
                search_keywords = re.sub(r'\b(?:only|top|latest|first)\s+\d+\b|\b\d+\s+(?:mails?|emails?)\b', '', search_keywords)
                search_keywords = re.sub(r'\b(?:last|past)\s+\d+\s+days?\b', '', search_keywords)
                for word in remove_words:
                    search_keywords = search_keywords.replace(word, "").strip()
                print(f"[⚠️ Fallback] keywords extracted the legacy way: '{search_keywords}'")
            
            # Show default guidance if no keywords remain
            if not search_keywords and not date_filter and not mail_type_filter:
                return "🔍 **Mail search**\n\nPlease enter the keyword you want to search for.\n\n💡 **Advanced search examples:**\n• 'Find mails about the meeting'\n• 'Show mail received yesterday'\n• 'Mail from John Kim last week'\n• 'Only the latest 5 mails'\n• 'Search inbox only'"
            
            # Proceed with search if there are date/type filters even without keywords
            if not search_keywords:
                search_keywords = ""  # empty string searches all mails
            
            print(f"[🎯 Final search keywords] '{search_keywords}'")
            
            # ✅ Run email search in DB (with advanced options)
            try:
                found_emails = self._search_emails_in_db(
                    user_email, 
                    search_keywords, 
                    max_results=50,
                    date_filter=date_filter,
                    mail_type_filter=mail_type_filter,
                    limit_count=limit_count
                )
                
                if found_emails:
                    # Build search condition info
                    search_info = []
                    
                    if search_keywords:
                        search_info.append(f"Keyword: '{search_keywords}'")
                    
                    if date_filter:
                        date_type = date_filter.get('type', 'unknown')
                        if date_type == 'today':
                            search_info.append("Date: today")
                        elif date_type == 'yesterday':
                            search_info.append("Date: yesterday")
                        elif date_type == 'this_week':
                            search_info.append("Date: this week")
                        elif date_type == 'last_week':
                            search_info.append("Date: last week")
                        elif date_type == 'this_month':
                            search_info.append("Date: this month")
                        elif date_type == 'last_month':
                            search_info.append("Date: last month")
                        elif 'recent_' in date_type and '_days' in date_type:
                            days = date_type.split('_')[1]
                            search_info.append(f"Date: last {days} days")
                    
                    if mail_type_filter:
                        type_name = "Inbox" if mail_type_filter == 'inbox' else "Sent"
                        search_info.append(f"Type: {type_name}")
                    
                    if limit_count:
                        search_info.append(f"Count: limited to {limit_count}")
                    
                    search_condition = " | ".join(search_info) if search_info else "All mail"
                    
                    result = f"🔍 **Advanced search results**\n\n📋 **Search conditions**: {search_condition}\n📧 **Mails found**: **{len(found_emails)}**\n\n"
                    
                    for i, mail_info in enumerate(found_emails[:5], 1):  # show at most 5
                        result += f"**📬 Mail #{i}**\n"
                        result += f"📋 **Subject**: {mail_info['subject']}\n"
                        result += f"👤 **From**: {mail_info['from']}\n"
                        result += f"📅 **Date**: {mail_info['date']}\n"
                        
                        # Show summary if available
                        if mail_info.get('summary') and mail_info['summary'] != 'No summary':
                            result += f"📝 **Summary**: {mail_info['summary']}\n"
                        elif mail_info['preview']:
                            result += f"💬 **Preview**: {mail_info['preview'][:100]}{'...' if len(mail_info['preview']) > 100 else ''}\n"
                        
                        # Show classification if available
                        if mail_info.get('classification') and mail_info['classification'] != 'unknown':
                            result += f"🏷️ **Classification**: {mail_info['classification']}\n"
                        
                        result += "─────────────\n"
                    
                    if len(found_emails) > 5:
                        result += f"📊 **More**: showing top 5 of {len(found_emails)}\n"
                    
                    result += "\n💡 Try more specific keywords for more accurate results."
                    return result
                else:
                    return f"🔍 **Search results**\n\nKeyword: '{search_keywords}'\n\n❌ No related mails found.\n\n💡 **Search tips**:\n• Try a different keyword\n• Search by sender name or email address\n• Search by part of the subject"
                    
            except Exception as e:
                return f"❌ An error occurred while searching mail.\n\nError: {str(e)}"
                
        except Exception as e:
            return "❌ An error occurred while processing the search."

    def _handle_person_search(self, user_input, user_email, app_password):
        """Search mail from a specific person"""
        try:
            # Extract person name/email precisely with Qwen
            extract_type, search_target = self._extract_person_or_email_with_qwen(user_input)
            
            if not search_target or len(search_target.strip()) < 2:
                # Simple extraction method
                words = user_input.split()
                potential_targets = []
                
                for word in words:
                    if "@" in word and "." in word:  # email address
                        potential_targets.append(word)
                    elif len(word) >= 2 and len(word) <= 4 and word.replace(" ", "").isalpha():  # Korean name
                        potential_targets.append(word)
                
                if potential_targets:
                    search_target = potential_targets[0]
                else:
                    return "👤 **Search mail by person**\n\nPlease clearly specify the name or email address of the person.\n\nExamples:\n• 'Mail from John Kim'\n• 'Mail from john@company.com'"
            
            try:
                # Parse advanced search options with Qwen
                qwen_date = self._extract_date_with_qwen(user_input)
                date_filter = self._convert_date_type_to_filter(qwen_date) if qwen_date else None
                
                qwen_limit = self._extract_limit_with_qwen(user_input)
                limit_count = qwen_limit
                mail_type_filter = self._parse_mail_type_keywords(user_input)
                
                print(f"[🔍 Advanced person search] type: {extract_type}, target: '{search_target}'")
                
                # ✅ Run person email search in DB (with advanced options)
                found_emails = self._search_emails_in_db(
                    user_email, 
                    search_target, 
                    max_results=100,
                    date_filter=date_filter,
                    mail_type_filter=mail_type_filter,
                    limit_count=limit_count
                )
                
                # Filter by sender info
                person_emails = []
                search_lower = search_target.lower()
                
                for email_info in found_emails:
                    from_field = email_info['from'].lower()
                    if (search_lower in from_field or 
                        any(part.strip() in from_field for part in search_lower.split() if part.strip())):
                        person_emails.append(email_info)
                        
                        if len(person_emails) >= 10:
                            break
                
                if person_emails:
                    result = f"👤 **Mail search by person**\n\n🎯 Target: **{search_target}**\n📧 Mails found: **{len(person_emails)}**\n\n"
                    
                    for i, mail_info in enumerate(person_emails[:5], 1):  # show at most 5
                        result += f"**📬 Mail #{i}**\n"
                        result += f"📋 **Subject**: {mail_info['subject']}\n"
                        result += f"👤 **From**: {mail_info['from']}\n"
                        result += f"📅 **Date**: {mail_info['date']}\n"
                        
                        # Show summary if available
                        if mail_info.get('summary') and mail_info['summary'] != 'No summary':
                            result += f"📝 **Summary**: {mail_info['summary']}\n"
                        elif mail_info['preview']:
                            result += f"💬 **Preview**: {mail_info['preview'][:100]}{'...' if len(mail_info['preview']) > 100 else ''}\n"
                        
                        # Show classification if available
                        if mail_info.get('classification') and mail_info['classification'] != 'unknown':
                            result += f"🏷️ **Classification**: {mail_info['classification']}\n"
                        
                        result += "─────────────\n"
                    
                    if len(person_emails) > 5:
                        result += f"📊 **More**: showing top 5 of {len(person_emails)}\n"
                    
                    result += "\n💡 Check the mail list to view a specific mail in detail."
                    return result
                else:
                    return f"👤 **Mail search by person**\n\n🎯 Target: **{search_target}**\n\n❌ No mails found from this person.\n\n💡 **Search tips**:\n• Retry with the exact name or email address\n• Enter the full email address\n• For Korean names, search by full name only"
                    
            except Exception as e:
                return f"❌ An error occurred while searching mail by person.\n\nError: {str(e)}"
                
        except Exception as e:
            return "❌ An error occurred while processing the person search."

    def _handle_email_statistics(self, user_input, user_email, app_password):
        """Handle email statistics"""
        try:
            from db.tables import Mail
            from db.database import db
            from datetime import datetime, timedelta
            import time
            
            start_time = time.time()
            
            print(f"\n{'='*50}")
            print(f"[📊 Stats request started] user: {user_email}")
            print(f"[📝 Stats command] '{user_input}'")
            print(f"{'='*50}")
            
            user_input_lower = user_input.lower()
            
            # Today's date
            today = datetime.now().date()
            yesterday = today - timedelta(days=1)
            this_week_start = today - timedelta(days=today.weekday())
            this_month_start = today.replace(day=1)
            
            print(f"[📅 Date calculation complete]")
            print(f"  • Today: {today}")
            print(f"  • Yesterday: {yesterday}")
            print(f"  • This week start: {this_week_start}")
            print(f"  • This month start: {this_month_start}")
            
            # Base query
            base_query = Mail.query.filter_by(user_email=user_email)
            print(f"[🗄️ DB query] preparing mail query for user '{user_email}'")
            
            # Store stats result
            stats_result = "📊 **Email statistics**\n\n"
            
            # 1. Today's stats
            if any(keyword in user_input_lower for keyword in ["today"]):
                print(f"[🎯 Stats type] today's mail stats requested")
                
                print(f"[🔍 DB query] counting today's inbox mails...")
                today_inbox = base_query.filter(
                    db.func.date(Mail.date) == today,
                    Mail.mail_type == 'inbox'
                ).count()
                
                print(f"[🔍 DB query] counting today's sent mails...")
                today_sent = base_query.filter(
                    db.func.date(Mail.date) == today,
                    Mail.mail_type == 'sent'
                ).count()
                
                print(f"[📊 Result] today inbox: {today_inbox}, sent: {today_sent}, total: {today_inbox + today_sent}")
                
                stats_result += f"📅 **Today ({today.strftime('%Y-%m-%d')})**\n"
                stats_result += f"📥 Received: **{today_inbox}**\n"
                stats_result += f"📤 Sent: **{today_sent}**\n"
                stats_result += f"📊 Total: **{today_inbox + today_sent}**\n\n"
            
            # 2. Yesterday's stats
            elif any(keyword in user_input_lower for keyword in ["yesterday"]):
                print(f"[🎯 Stats type] yesterday's mail stats requested")
                
                print(f"[🔍 DB query] counting yesterday's inbox mails...")
                yesterday_inbox = base_query.filter(
                    db.func.date(Mail.date) == yesterday,
                    Mail.mail_type == 'inbox'
                ).count()
                
                print(f"[🔍 DB query] counting yesterday's sent mails...")
                yesterday_sent = base_query.filter(
                    db.func.date(Mail.date) == yesterday,
                    Mail.mail_type == 'sent'
                ).count()
                
                print(f"[📊 Result] yesterday inbox: {yesterday_inbox}, sent: {yesterday_sent}, total: {yesterday_inbox + yesterday_sent}")
                
                stats_result += f"📅 **Yesterday ({yesterday.strftime('%Y-%m-%d')})**\n"
                stats_result += f"📥 Received: **{yesterday_inbox}**\n"
                stats_result += f"📤 Sent: **{yesterday_sent}**\n"
                stats_result += f"📊 Total: **{yesterday_inbox + yesterday_sent}**\n\n"
            
            # 3. This week's stats
            elif any(keyword in user_input_lower for keyword in ["this week"]):
                print(f"[🎯 Stats type] this week's mail stats requested")
                
                print(f"[🔍 DB query] counting this week's inbox mails...")
                week_inbox = base_query.filter(
                    Mail.date >= this_week_start,
                    Mail.mail_type == 'inbox'
                ).count()
                
                print(f"[🔍 DB query] counting this week's sent mails...")
                week_sent = base_query.filter(
                    Mail.date >= this_week_start,
                    Mail.mail_type == 'sent'
                ).count()
                
                print(f"[📊 Result] this week inbox: {week_inbox}, sent: {week_sent}, total: {week_inbox + week_sent}")
                
                stats_result += f"📅 **This week ({this_week_start.strftime('%Y-%m-%d')} ~ {today.strftime('%Y-%m-%d')})**\n"
                stats_result += f"📥 Received: **{week_inbox}**\n"
                stats_result += f"📤 Sent: **{week_sent}**\n"
                stats_result += f"📊 Total: **{week_inbox + week_sent}**\n\n"
            
            # 4. This month's stats
            elif any(keyword in user_input_lower for keyword in ["this month"]):
                print(f"[🎯 Stats type] this month's mail stats requested")
                
                print(f"[🔍 DB query] counting this month's inbox mails...")
                month_inbox = base_query.filter(
                    Mail.date >= this_month_start,
                    Mail.mail_type == 'inbox'
                ).count()
                
                print(f"[🔍 DB query] counting this month's sent mails...")
                month_sent = base_query.filter(
                    Mail.date >= this_month_start,
                    Mail.mail_type == 'sent'
                ).count()
                
                print(f"[📊 Result] this month inbox: {month_inbox}, sent: {month_sent}, total: {month_inbox + month_sent}")
                
                stats_result += f"📅 **This month ({this_month_start.strftime('%Y-%m')})**\n"
                stats_result += f"📥 Received: **{month_inbox}**\n"
                stats_result += f"📤 Sent: **{month_sent}**\n"
                stats_result += f"📊 Total: **{month_inbox + month_sent}**\n\n"
            
            # 5. Overall stats (default)
            else:
                print(f"[🎯 Stats type] overall mail stats requested")
                
                print(f"[🔍 DB query] counting all inbox mails...")
                total_inbox = base_query.filter_by(mail_type='inbox').count()
                
                print(f"[🔍 DB query] counting all sent mails...")
                total_sent = base_query.filter_by(mail_type='sent').count()
                
                print(f"[🔍 DB query] fetching recent mail info...")
                # Most recent mail date
                latest_mail = base_query.order_by(Mail.date.desc()).first()
                oldest_mail = base_query.order_by(Mail.date.asc()).first()
                
                print(f"[📊 Result] total inbox: {total_inbox}, sent: {total_sent}, total: {total_inbox + total_sent}")
                if latest_mail:
                    print(f"[📅 Latest mail] {latest_mail.date.strftime('%Y-%m-%d %H:%M')}")
                if oldest_mail:
                    print(f"[📅 Oldest mail] {oldest_mail.date.strftime('%Y-%m-%d %H:%M')}")
                
                stats_result += f"📊 **Overall email statistics**\n"
                stats_result += f"📥 Total received: **{total_inbox}**\n"
                stats_result += f"📤 Total sent: **{total_sent}**\n"
                stats_result += f"📈 Grand total: **{total_inbox + total_sent}**\n\n"
                
                if latest_mail:
                    stats_result += f"📅 **Latest mail**: {latest_mail.date.strftime('%Y-%m-%d %H:%M')}\n"
                if oldest_mail:
                    stats_result += f"📅 **Oldest mail**: {oldest_mail.date.strftime('%Y-%m-%d %H:%M')}\n\n"
                
                # Inbox vs sent ratio
                if total_inbox + total_sent > 0:
                    inbox_ratio = (total_inbox / (total_inbox + total_sent)) * 100
                    sent_ratio = (total_sent / (total_inbox + total_sent)) * 100
                    print(f"[📈 Ratio] inbox: {inbox_ratio:.1f}%, sent: {sent_ratio:.1f}%")
                    stats_result += f"📊 **Ratio**\n"
                    stats_result += f"📥 Received: {inbox_ratio:.1f}%\n"
                    stats_result += f"📤 Sent: {sent_ratio:.1f}%\n\n"
            
            # Additional info
            stats_result += "💡 **More detailed statistics**\n"
            stats_result += "• 'How many mails today?' - today's stats\n"
            stats_result += "• 'Mail count this week' - weekly stats\n"
            stats_result += "• 'Mail statistics this month' - monthly stats\n"
            stats_result += "• 'How many mails yesterday?' - yesterday's stats"
            
            # Compute processing time
            processing_time = time.time() - start_time
            print(f"[⏱️ Stats processing complete] total time: {processing_time:.3f}s")
            print(f"[✅ Stats response generated] response length: {len(stats_result)} chars")
            print(f"{'='*50}\n")
            
            return stats_result
            
        except Exception as e:
            print(f"[❗Stats processing error] {str(e)}")
            print(f"{'='*50}\n")
            return "❌ An error occurred while processing statistics."

    def _handle_date_search(self, user_input, user_email, app_password):
        """Handler dedicated to date-based search"""
        print(f"[📅 Date search] input: '{user_input}'")
        
        # Parse date filter first
        date_filter = self._parse_date_keywords(user_input)
        
        if not date_filter:
            # Default to today if there is no date keyword
            from datetime import datetime
            today = datetime.now()
            date_filter = {
                'type': 'today',
                'start_date': today.replace(hour=0, minute=0, second=0, microsecond=0),
                'end_date': today.replace(hour=23, minute=59, second=59, microsecond=999999)
            }
            
        # Parse additional filters
        limit_count = self._parse_limit_keywords(user_input)
        mail_type_filter = self._parse_mail_type_keywords(user_input)
        
        # Run date-focused search
        return self._execute_search_with_filters(
            user_email, app_password, user_input, 
            date_filter, limit_count, mail_type_filter,
            focus="date"
        )

    def _handle_limit_search(self, user_input, user_email, app_password):
        """Handler dedicated to count-limited search"""
        print(f"[🔢 Count-limited search] input: '{user_input}'")
        
        # Extract count limit with Qwen
        qwen_limit = self._extract_limit_with_qwen(user_input)
        limit_count = qwen_limit if qwen_limit else 5  # default 5
        
        # Extract date filter with Qwen
        qwen_date = self._extract_date_with_qwen(user_input)
        date_filter = self._convert_date_type_to_filter(qwen_date) if qwen_date else None
        
        mail_type_filter = self._parse_mail_type_keywords(user_input)
        
        # Count-limited search (latest mails only, no keywords)
        print(f"[🔢 Running limited search] count: {limit_count}")
        
        found_emails = self._search_emails_in_db(
            user_email, 
            search_keywords="",  # no keywords
            max_results=limit_count,
            date_filter=date_filter,
            mail_type_filter=mail_type_filter,
            limit_count=limit_count
        )
        
        if found_emails:
            result = f"📬 **Latest {limit_count} mails**\n\n"
            for i, mail_info in enumerate(found_emails, 1):
                result += f"**{i}. {mail_info['subject']}**\n"
                result += f"👤 {mail_info['from']}\n"
                result += f"📅 {mail_info['date']}\n\n"
            return result
        else:
            return f"📭 No mails."

    def _handle_type_search(self, user_input, user_email, app_password):
        """Handler dedicated to mail-type search"""
        print(f"[📧 Type search] input: '{user_input}'")
        
        # Parse mail type first
        mail_type_filter = self._parse_mail_type_keywords(user_input)
        
        if not mail_type_filter:
            # Default to inbox if no type is specified
            mail_type_filter = "inbox"
            
        # Parse additional filters
        date_filter = self._parse_date_keywords(user_input)
        limit_count = self._parse_limit_keywords(user_input)
        
        # Run type-focused search
        return self._execute_search_with_filters(
            user_email, app_password, user_input,
            date_filter, limit_count, mail_type_filter,
            focus="type"
        )

    def _handle_complex_search(self, user_input, user_email, app_password):
        """Handler dedicated to compound-condition search"""
        print(f"[🔄 Compound search] input: '{user_input}'")
        
        # Parse all filters equally
        date_filter = self._parse_date_keywords(user_input)
        limit_count = self._parse_limit_keywords(user_input)
        mail_type_filter = self._parse_mail_type_keywords(user_input)
        
        # Also extract person name
        person_name = self._extract_person_name(user_input)
        
        if person_name:
            # Person + compound conditions
            return self._handle_person_search_with_filters(
                user_input, user_email, app_password,
                person_name, date_filter, limit_count, mail_type_filter
            )
        else:
            # General compound search
            return self._execute_search_with_filters(
                user_email, app_password, user_input,
                date_filter, limit_count, mail_type_filter,
                focus="complex"
            )

    def _execute_search_with_filters(self, user_email, app_password, user_input, 
                                    date_filter, limit_count, mail_type_filter, focus="general"):
        """Run search with filters applied"""
        try:
            # Extract search keywords
            search_keywords = self._clean_search_keywords(user_input, date_filter, limit_count, mail_type_filter)
            
            print(f"[🎯 Running {focus} search] keywords: '{search_keywords}', date: {date_filter}, count: {limit_count}, type: {mail_type_filter}")
            
            # Run DB search
            results = self._search_emails_in_db(
                user_email, 
                search_keywords,
                date_filter=date_filter,
                mail_type_filter=mail_type_filter,
                limit_count=limit_count
            )
            
            # Format results
            return self._format_search_results(results, search_keywords, focus)
            
        except Exception as e:
            print(f"[❗Search execution error] {str(e)}")
            return f"An error occurred while searching: {str(e)}"

    def _clean_search_keywords(self, user_input, date_filter, limit_count, mail_type_filter):
        """Clean up search keywords - minimal processing only"""
        keywords = user_input
        
        # Remove only filter keywords that were already extracted (avoid duplicates)
        if date_filter:
            date_keywords = ["today", "yesterday", "day before yesterday", "last week", "this week", "this month", "last month", "recent"]
            for kw in date_keywords:
                if kw in keywords:
                    keywords = keywords.replace(kw, "")
        
        if limit_count:
            import re
            # Remove only number + count-suffix patterns (already extracted as limit_count)
            keywords = re.sub(r'\b(?:only|top|latest|first)\s+\d+\b|\b\d+\s+(?:mails?|emails?)\b', '', keywords)
            if "latest" in keywords:
                keywords = keywords.replace("latest", "")
        
        if mail_type_filter:
            # Remove only mail type keywords (already extracted as mail_type_filter)
            if "inbox" in keywords:
                keywords = keywords.replace("inbox", "")
            if "sent mail" in keywords:
                keywords = keywords.replace("sent mail", "")
        
        # Only normalize whitespace
        keywords = re.sub(r'\s+', ' ', keywords.strip())
        
        return keywords

    def _format_search_results(self, results, search_keywords, focus):
        """Format search results"""
        if not results:
            return f"❌ No mails found related to '{search_keywords}'."
        
        # Set title based on focus
        focus_titles = {
            "date": "📅 Date search results",
            "limit": "🔢 Count-limited search results",
            "type": "📧 Type search results",
            "complex": "🔄 Compound search results",
            "general": "🔍 Search results"
        }
        
        response = f"{focus_titles.get(focus, '🔍 Search results')}\n\n"
        response += f"Mails found: {len(results)}\n\n"
        
        for idx, mail in enumerate(results, 1):
            response += f"**{idx}. {mail['subject']}**\n"
            response += f"📤 From: {mail['from']}\n"
            response += f"📅 Date: {mail['date']}\n"
            if mail.get('mail_type'):
                type_label = "Inbox" if mail['mail_type'] == 'inbox' else "Sent"
                response += f"📧 Type: {type_label}\n"
            response += f"📝 Content: {mail['body'][:100]}...\n\n"
        
        return response

    def _handle_person_search_with_filters(self, user_input, user_email, app_password, 
                                          person_name, date_filter, limit_count, mail_type_filter):
        """Person search + additional filters"""
        try:
            print(f"[👤 Person compound search] person: '{person_name}', date: {date_filter}, count: {limit_count}, type: {mail_type_filter}")
            
            # Search by person name
            results = self._search_emails_in_db(
                user_email,
                person_name,
                date_filter=date_filter,
                mail_type_filter=mail_type_filter, 
                limit_count=limit_count
            )
            
            # Format results
            if not results:
                return f"❌ No mails found from '{person_name}'."
            
            response = f"👤 **Mail search results for {person_name}**\n\n"
            response += f"Mails found: {len(results)}\n\n"
            
            for idx, mail in enumerate(results, 1):
                response += f"**{idx}. {mail['subject']}**\n"
                response += f"📅 Date: {mail['date']}\n"
                response += f"📝 Content: {mail['body'][:100]}...\n\n"
            
            return response
            
        except Exception as e:
            print(f"[❗Person compound search error] {str(e)}")
            return f"An error occurred while searching: {str(e)}"

    def _handle_unknown_intent(self):
        """Handle unknown intent"""
        return """❓ Sorry, I didn't understand your request. Please try rephrasing.

🔧 **Available features:**
• **Grammar/spelling correction**: "correct this sentence"
• **Image generation**: "generate cat image"
• **Mail search**: "find meeting emails"
• **Mail by person**: "search john@company.com emails"

💡 **Examples:**
- "Correct this: I cant attend the meeting today"
- English: "correct the grammar: I can't attend meeting today"
- "find project emails" """

    def _search_emails_in_db(self, user_email, search_keywords, max_results=50, date_filter=None, mail_type_filter=None, limit_count=None):
        """Search emails in DB (supports date/type/count limits)"""
        try:
            from db.tables import Mail
            from db.database import db
            import re
            
            print(f"[🔍 Advanced search started] keywords: '{search_keywords}'")
            if date_filter:
                print(f"[📅 Date filter] {date_filter}")
            if mail_type_filter:
                print(f"[📧 Type filter] {mail_type_filter}")
            if limit_count:
                print(f"[🔢 Count limit] {limit_count}")
            
            # Build base query
            query = Mail.query.filter_by(user_email=user_email)
            
            # Add date filter
            if date_filter:
                start_date = date_filter.get('start_date')
                end_date = date_filter.get('end_date')
                
                if start_date and end_date:
                    print(f"[📅 Date range] {start_date} ~ {end_date}")
                    query = query.filter(
                        Mail.date >= start_date,
                        Mail.date <= end_date
                    )
                elif start_date:
                    print(f"[📅 Start date] after {start_date}")
                    query = query.filter(Mail.date >= start_date)
                elif end_date:
                    print(f"[📅 End date] before {end_date}")
                    query = query.filter(Mail.date <= end_date)
            
            # Add mail type filter
            if mail_type_filter:
                query = query.filter(Mail.mail_type == mail_type_filter)
            
            # Check for email address pattern
            email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
            email_found = re.search(email_pattern, search_keywords)
            
            if email_found:
                # Search by email address (by sender)
                search_email = email_found.group()
                print(f"[🎯 Email address search] {search_email}")
                
                query = query.filter(Mail.from_.contains(search_email))
                
            else:
                # Search subject/body/sender by keyword
                print(f"[🎯 Keyword search] {search_keywords}")
                
                query = query.filter(
                    db.or_(
                        Mail.subject.contains(search_keywords),
                        Mail.body.contains(search_keywords),
                        Mail.from_.contains(search_keywords),
                        Mail.summary.contains(search_keywords)
                    )
                )
            
            # Sort and limit count
            final_limit = limit_count if limit_count else max_results
            db_results = query.order_by(Mail.date.desc()).limit(final_limit).all()
            
            # Convert results to the existing format
            found_emails = []
            for mail in db_results:
                found_emails.append({
                    'id': mail.mail_id,
                    'subject': mail.subject[:60] + "..." if len(mail.subject) > 60 else mail.subject,
                    'from': mail.from_[:40] + "..." if len(mail.from_) > 40 else mail.from_,
                    'date': mail.date.strftime('%Y-%m-%d %H:%M:%S'),
                    'preview': mail.body[:200] + "..." if len(mail.body) > 200 else mail.body,
                    'classification': mail.classification,
                    'summary': mail.summary
                })
            
            print(f"[✅ Chatbot DB search] {len(found_emails)} results")
            return found_emails
            
        except Exception as e:
            print(f"[❗ Chatbot DB search failed] {str(e)}")
            return []
