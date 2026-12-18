"""ChatbotExtractorMixin extracted from chatbot_service.py."""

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


class ChatbotExtractorMixin:
    def _extract_person_or_email_with_qwen(self, user_input):
        """Extract a person name or email address precisely using Qwen"""
        try:
            print(f"[🤖 Qwen extraction started] person/email extraction: '{user_input}'")
            
            # Load Qwen model
            if not hasattr(self.ai_models, 'qwen_model') or self.ai_models.qwen_model is None:
                print("[🤖 Loading Qwen model]")
                self.ai_models.load_qwen_model()
            
            prompt = f"""Extract a person name or email address from the command.
Format: type|value

Types:
- person: person name (e.g. John Kim, Jane Park, professor)
- email: email address (contains @)

Examples:
"Find emails from Alex Choi" → person|Alex Choi
"Show me mail from Mr. John Kim" → person|John Kim
"Mail from abc@gmail.com" → email|abc@gmail.com
"Mail from the professor" → person|professor
"John's mail" → person|John
"Team lead's email" → person|team lead

Input: "{user_input}"
Result:"""
            
            # Tokenize
            inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt")
            
            # Generate
            import torch
            with torch.no_grad():
                outputs = self.ai_models.qwen_model.generate(
                    inputs.input_ids,
                    max_new_tokens=20,  # only a short response is needed
                    do_sample=False,
                    temperature=0.1,
                    eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id,
                    pad_token_id=self.ai_models.qwen_tokenizer.pad_token_id
                )
            
            generated_text = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
            
            # Extract response
            if "Result:" in generated_text:
                qwen_response = generated_text.split("Result:")[-1].strip()
            else:
                qwen_response = generated_text[len(prompt):].strip()
            
            print(f"[🤖 Qwen response] {qwen_response}")
            
            # Parse response: "type|value" format
            lines = qwen_response.strip().split('\n')
            for line in lines:
                line = line.strip()
                if '|' in line and not line.startswith('-'):
                    parts = line.split('|', 1)
                    if len(parts) == 2:
                        extract_type = parts[0].strip()
                        extract_value = parts[1].strip()
                        
                        # Check whether type is valid
                        if extract_type in ['person', 'email']:
                            print(f"[✅ Extraction succeeded] {extract_type} = '{extract_value}'")
                            return extract_type, extract_value
            
            print(f"[❌ Extraction failed] unparseable response: '{qwen_response}'")
            return None, None
            
        except Exception as e:
            print(f"[❗ Qwen extraction error] {str(e)}")
            return None, None

    def _extract_grammar_text_with_qwen(self, user_input):
        """Extract only the text to correct precisely using Qwen"""
        try:
            print(f"[🤖 Qwen correction text extraction] '{user_input}'")
            
            # Load Qwen model
            if not hasattr(self.ai_models, 'qwen_model') or self.ai_models.qwen_model is None:
                print("[🤖 Loading Qwen model]")
                self.ai_models.load_qwen_model()
            
            prompt = f"""Extract only the text to correct from the command.
Format: text|text_to_correct

Rules:
- Remove command words such as "correct this", "spelling", "grammar"
- Extract only the text that actually needs correction

Examples:
"Hello. I don't think I can attend the meeting today, please correct it" → text|Hello. I don't think I can attend the meeting today
"Correct 'I can't attend meeting today'" → text|I can't attend meeting today
"Spell check: Helo there" → text|Helo there
"Check the grammar: what shuld we eat tonight" → text|what shuld we eat tonight

Input: "{user_input}"
Result:"""
            
            # Tokenize
            inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt")
            
            # Generate
            import torch
            with torch.no_grad():
                outputs = self.ai_models.qwen_model.generate(
                    inputs.input_ids,
                    max_new_tokens=100,  # text to correct may be long
                    do_sample=False,
                    temperature=0.1,
                    eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id,
                    pad_token_id=self.ai_models.qwen_tokenizer.pad_token_id
                )
            
            generated_text = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
            
            # Extract response
            if "Result:" in generated_text:
                qwen_response = generated_text.split("Result:")[-1].strip()
            else:
                qwen_response = generated_text[len(prompt):].strip()
            
            print(f"[🤖 Qwen response] {qwen_response}")
            
            # Parse response: "text|value" format
            lines = qwen_response.strip().split('\n')
            for line in lines:
                line = line.strip()
                if '|' in line and line.startswith('text|'):
                    parts = line.split('|', 1)
                    if len(parts) == 2:
                        extracted_text = parts[1].strip()
                        # Remove quotes
                        if extracted_text.startswith('"') and extracted_text.endswith('"'):
                            extracted_text = extracted_text[1:-1]
                        if extracted_text.startswith("'") and extracted_text.endswith("'"):
                            extracted_text = extracted_text[1:-1]
                        
                        print(f"[✅ Correction text extraction succeeded] '{extracted_text}'")
                        return extracted_text
            
            print(f"[❌ Correction text extraction failed] unparseable response: '{qwen_response}'")
            return None
            
        except Exception as e:
            print(f"[❗ Qwen correction text extraction error] {str(e)}")
            return None

    def _extract_keyword_with_qwen(self, user_input):
        """Extract only the search keywords precisely using Qwen"""
        try:
            print(f"[🤖 Qwen keyword extraction] '{user_input}'")
            
            # Load Qwen model
            if not hasattr(self.ai_models, 'qwen_model') or self.ai_models.qwen_model is None:
                print("[🤖 Loading Qwen model]")
                self.ai_models.load_qwen_model()
            
            prompt = f"""Extract only the search keywords from the command.
Format: keyword|extracted_keyword

Rules:
- Always remove words like mail, email, find, search, show
- Keep only the core search terms
- Keep English words as they are

Examples:
"Search mails about the meeting" → keyword|meeting
"Find ngrok emails" → keyword|ngrok
"Find notion team emails" → keyword|notion team
"zoom related mail" → keyword|zoom
"Find project updates" → keyword|project update
"Show ChatGPT mail" → keyword|ChatGPT

Input: "{user_input}"
Result:"""
            
            # Tokenize
            inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt")
            
            # Generate
            import torch
            with torch.no_grad():
                outputs = self.ai_models.qwen_model.generate(
                    inputs.input_ids,
                    max_new_tokens=30,  # keywords are short
                    do_sample=False,
                    temperature=0.1,
                    eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id,
                    pad_token_id=self.ai_models.qwen_tokenizer.pad_token_id
                )
            
            generated_text = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
            
            # Extract response
            if "Result:" in generated_text:
                qwen_response = generated_text.split("Result:")[-1].strip()
            else:
                qwen_response = generated_text[len(prompt):].strip()
            
            print(f"[🤖 Qwen response] {qwen_response}")
            
            # Parse response: "keyword|value" format
            lines = qwen_response.strip().split('\n')
            for line in lines:
                line = line.strip()
                if '|' in line and line.startswith('keyword|'):
                    parts = line.split('|', 1)
                    if len(parts) == 2:
                        extracted_keyword = parts[1].strip()
                        print(f"[✅ Keyword extraction succeeded] '{extracted_keyword}'")
                        return extracted_keyword
            
            print(f"[❌ Keyword extraction failed] unparseable response: '{qwen_response}'")
            return None
            
        except Exception as e:
            print(f"[❗ Qwen keyword extraction error] {str(e)}")
            return None

    def _extract_date_with_qwen(self, user_input):
        """Extract date info using Qwen"""
        try:
            print(f"[🤖 Qwen date extraction] '{user_input}'")
            
            # Load Qwen model
            if not hasattr(self.ai_models, 'qwen_model') or self.ai_models.qwen_model is None:
                print("[🤖 Loading Qwen model]")
                self.ai_models.load_qwen_model()
            
            prompt = f"""Extract date info from the command.
Format: date|date_type

Date types:
- today: today
- yesterday: yesterday
- this_week: this week
- last_week: last week
- this_month: this month
- last_month: last month
- none: no date

Examples:
"Find today's mail" → date|today
"Mail received yesterday" → date|yesterday
"Last week's meeting notes" → date|last_week
"This month's report" → date|this_month
"Find meeting mails" → date|none

Input: "{user_input}"
Result:"""
            
            # Tokenize
            inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt")
            
            # Generate
            import torch
            with torch.no_grad():
                outputs = self.ai_models.qwen_model.generate(
                    inputs.input_ids,
                    max_new_tokens=15,  # date info is very short
                    do_sample=False,
                    temperature=0.1,
                    eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id,
                    pad_token_id=self.ai_models.qwen_tokenizer.pad_token_id
                )
            
            generated_text = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
            
            # Extract response
            if "Result:" in generated_text:
                qwen_response = generated_text.split("Result:")[-1].strip()
            else:
                qwen_response = generated_text[len(prompt):].strip()
            
            print(f"[🤖 Qwen response] {qwen_response}")
            
            # Parse response: "date|value" format
            lines = qwen_response.strip().split('\n')
            for line in lines:
                line = line.strip()
                if '|' in line and line.startswith('date|'):
                    parts = line.split('|', 1)
                    if len(parts) == 2:
                        date_type = parts[1].strip()
                        if date_type != "none":
                            print(f"[✅ Date extraction succeeded] '{date_type}'")
                            return date_type
            
            print(f"[📅 No date] no date keyword found")
            return None
            
        except Exception as e:
            print(f"[❗ Qwen date extraction error] {str(e)}")
            return None

    def _extract_limit_with_qwen(self, user_input):
        """Extract count limit info using Qwen"""
        try:
            print(f"[🤖 Qwen count extraction] '{user_input}'")
            
            # Load Qwen model
            if not hasattr(self.ai_models, 'qwen_model') or self.ai_models.qwen_model is None:
                print("[🤖 Loading Qwen model]")
                self.ai_models.load_qwen_model()
            
            prompt = f"""Extract the count limit from the command.
Format: limit|number

Rules:
- Look for number + count patterns
- none if there is no count limit

Examples:
"Find only 5 mails" → limit|5
"Show the latest 10 mails" → limit|10
"Show only 3" → limit|3
"Find meeting mails" → limit|none
"Top 20 mails" → limit|20

Input: "{user_input}"
Result:"""
            
            # Tokenize
            inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt")
            
            # Generate
            import torch
            with torch.no_grad():
                outputs = self.ai_models.qwen_model.generate(
                    inputs.input_ids,
                    max_new_tokens=15,  # count info is very short
                    do_sample=False,
                    temperature=0.1,
                    eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id,
                    pad_token_id=self.ai_models.qwen_tokenizer.pad_token_id
                )
            
            generated_text = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
            
            # Extract response
            if "Result:" in generated_text:
                qwen_response = generated_text.split("Result:")[-1].strip()
            else:
                qwen_response = generated_text[len(prompt):].strip()
            
            print(f"[🤖 Qwen response] {qwen_response}")
            
            # Parse response: "limit|number" format
            lines = qwen_response.strip().split('\n')
            for line in lines:
                line = line.strip()
                if '|' in line and line.startswith('limit|'):
                    parts = line.split('|', 1)
                    if len(parts) == 2:
                        limit_str = parts[1].strip()
                        if limit_str != "none" and limit_str.isdigit():
                            limit_num = int(limit_str)
                            print(f"[✅ Count extraction succeeded] {limit_num}")
                            return limit_num
            
            print(f"[🔢 No count] no count limit")
            return None
            
        except Exception as e:
            print(f"[❗ Qwen count extraction error] {str(e)}")
            return None

    def _convert_date_type_to_filter(self, date_type):
        """Convert the date type extracted by Qwen into a filter"""
        from datetime import datetime, timedelta
        
        today = datetime.now()
        
        if date_type == "today":
            start_date = today.replace(hour=0, minute=0, second=0, microsecond=0)
            end_date = today.replace(hour=23, minute=59, second=59, microsecond=999999)
            return {
                'type': 'today',
                'start_date': start_date,
                'end_date': end_date
            }
        elif date_type == "yesterday":
            yesterday = today - timedelta(days=1)
            start_date = yesterday.replace(hour=0, minute=0, second=0, microsecond=0)
            end_date = yesterday.replace(hour=23, minute=59, second=59, microsecond=999999)
            return {
                'type': 'yesterday',
                'start_date': start_date,
                'end_date': end_date
            }
        elif date_type == "this_week":
            days_since_monday = today.weekday()
            this_monday = today - timedelta(days=days_since_monday)
            start_date = this_monday.replace(hour=0, minute=0, second=0, microsecond=0)
            end_date = today.replace(hour=23, minute=59, second=59, microsecond=999999)
            return {
                'type': 'this_week',
                'start_date': start_date,
                'end_date': end_date
            }
        elif date_type == "last_week":
            days_since_monday = today.weekday()
            last_monday = today - timedelta(days=days_since_monday + 7)
            last_sunday = last_monday + timedelta(days=6)
            start_date = last_monday.replace(hour=0, minute=0, second=0, microsecond=0)
            end_date = last_sunday.replace(hour=23, minute=59, second=59, microsecond=999999)
            return {
                'type': 'last_week',
                'start_date': start_date,
                'end_date': end_date
            }
        elif date_type == "this_month":
            first_day_this_month = today.replace(day=1)
            start_date = first_day_this_month.replace(hour=0, minute=0, second=0, microsecond=0)
            end_date = today.replace(hour=23, minute=59, second=59, microsecond=999999)
            return {
                'type': 'this_month',
                'start_date': start_date,
                'end_date': end_date
            }
        elif date_type == "last_month":
            first_day_this_month = today.replace(day=1)
            last_day_last_month = first_day_this_month - timedelta(days=1)
            first_day_last_month = last_day_last_month.replace(day=1)
            start_date = first_day_last_month.replace(hour=0, minute=0, second=0, microsecond=0)
            end_date = last_day_last_month.replace(hour=23, minute=59, second=59, microsecond=999999)
            return {
                'type': 'last_month',
                'start_date': start_date,
                'end_date': end_date
            }
        
        return None

    def _extract_search_target_with_qwen(self, text):
        """Extract search target using Qwen"""
        # Try loading the Qwen model if not loaded
        if not self.ai_models.load_qwen_model():
            print("[⚠️ No Qwen model - using simple extraction]")
            words = text.split()
            return " ".join(words[-2:]) if len(words) >= 2 else text
        
        try:
            import torch
            prompt = (
                "<|im_start|>system\nYou are an email assistant. "
                "Your job is to extract the email address or name the user is referring to. "
                "You must always respond in the format: The user is referring to ... \n"
                "<|im_end|>\n"
                f"<|im_start|>user\n{text}<|im_end|>\n"
                "<|im_start|>assistant\n"
            )
            
            inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt").to(self.ai_models.qwen_model.device)
            
            with torch.no_grad():
                outputs = self.ai_models.qwen_model.generate(
                    **inputs,
                    max_new_tokens=50,
                    do_sample=False,
                    eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id
                )
            
            decoded_output = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
            
            # Take only the text after "assistant"
            if "assistant" in decoded_output:
                after_assistant = decoded_output.split("assistant")[-1].strip()
                prefix = "The user is referring to "
                if prefix in after_assistant:
                    result = after_assistant.split(prefix)[-1].strip().rstrip(".").strip('"')
                    return result
            
            return text
            
        except Exception as e:
            print(f"[⚠️ Qwen extraction error] {str(e)}")
            # Fall back to simple keyword extraction on error
            words = text.split()
            return " ".join(words[-2:]) if len(words) >= 2 else text

    def _extract_person_name(self, user_input):
        """Extract a person name from input"""
        # When there is an honorific suffix (e.g. -nim, -ssi, professor, teacher)
        import re
        
        patterns = [
            r"([A-Za-z]+(?:\s[A-Za-z]+)?)'s\s+(?:mail|email)",
            r'from\s+([a-zA-Z\s]+)',
            r'sent\s+by\s+([a-zA-Z\s]+)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, user_input)
            if match:
                return match.group(1).strip()
        
        return None

    def _parse_date_keywords(self, user_input):
        """Parse date keywords from user input"""
        try:
            from datetime import datetime, timedelta
            
            user_input_lower = user_input.lower()
            today = datetime.now()
            
            print(f"[📅 Date parsing] input: '{user_input}'")
            
            # Today
            if any(keyword in user_input_lower for keyword in ["today"]):
                start_date = today.replace(hour=0, minute=0, second=0, microsecond=0)
                end_date = today.replace(hour=23, minute=59, second=59, microsecond=999999)
                print(f"[📅 Parse result] today: {start_date.date()}")
                return {
                    'type': 'today',
                    'start_date': start_date,
                    'end_date': end_date
                }
            
            # Yesterday
            elif any(keyword in user_input_lower for keyword in ["yesterday"]):
                yesterday = today - timedelta(days=1)
                start_date = yesterday.replace(hour=0, minute=0, second=0, microsecond=0)
                end_date = yesterday.replace(hour=23, minute=59, second=59, microsecond=999999)
                print(f"[📅 Parse result] yesterday: {start_date.date()}")
                return {
                    'type': 'yesterday',
                    'start_date': start_date,
                    'end_date': end_date
                }
            
            # Last week
            elif any(keyword in user_input_lower for keyword in ["last week"]):
                # From last Monday to Sunday
                days_since_monday = today.weekday()
                last_monday = today - timedelta(days=days_since_monday + 7)
                last_sunday = last_monday + timedelta(days=6)
                
                start_date = last_monday.replace(hour=0, minute=0, second=0, microsecond=0)
                end_date = last_sunday.replace(hour=23, minute=59, second=59, microsecond=999999)
                print(f"[📅 Parse result] last week: {start_date.date()} ~ {end_date.date()}")
                return {
                    'type': 'last_week',
                    'start_date': start_date,
                    'end_date': end_date
                }
            
            # This week
            elif any(keyword in user_input_lower for keyword in ["this week"]):
                days_since_monday = today.weekday()
                this_monday = today - timedelta(days=days_since_monday)
                
                start_date = this_monday.replace(hour=0, minute=0, second=0, microsecond=0)
                end_date = today.replace(hour=23, minute=59, second=59, microsecond=999999)
                print(f"[📅 Parse result] this week: {start_date.date()} ~ {end_date.date()}")
                return {
                    'type': 'this_week',
                    'start_date': start_date,
                    'end_date': end_date
                }
            
            # Last month
            elif any(keyword in user_input_lower for keyword in ["last month"]):
                # From the 1st to the last day of last month
                first_day_this_month = today.replace(day=1)
                last_day_last_month = first_day_this_month - timedelta(days=1)
                first_day_last_month = last_day_last_month.replace(day=1)
                
                start_date = first_day_last_month.replace(hour=0, minute=0, second=0, microsecond=0)
                end_date = last_day_last_month.replace(hour=23, minute=59, second=59, microsecond=999999)
                print(f"[📅 Parse result] last month: {start_date.date()} ~ {end_date.date()}")
                return {
                    'type': 'last_month',
                    'start_date': start_date,
                    'end_date': end_date
                }
            
            # This month
            elif any(keyword in user_input_lower for keyword in ["this month"]):
                first_day_this_month = today.replace(day=1)
                
                start_date = first_day_this_month.replace(hour=0, minute=0, second=0, microsecond=0)
                end_date = today.replace(hour=23, minute=59, second=59, microsecond=999999)
                print(f"[📅 Parse result] this month: {start_date.date()} ~ {end_date.date()}")
                return {
                    'type': 'this_month',
                    'start_date': start_date,
                    'end_date': end_date
                }
            
            # Last N days
            import re
            recent_pattern = re.search(r'\b(?:last|past)\s+(\d+)\s+days?\b', user_input_lower)
            if recent_pattern:
                days = int(recent_pattern.group(1))
                start_date = today - timedelta(days=days)
                end_date = today
                print(f"[📅 Parse result] last {days} days: {start_date.date()} ~ {end_date.date()}")
                return {
                    'type': f'recent_{days}_days',
                    'start_date': start_date,
                    'end_date': end_date
                }
            
            print(f"[📅 Parse result] no date keyword")
            return None
            
        except Exception as e:
            print(f"[❗Date parsing error] {str(e)}")
            return None

    def _parse_limit_keywords(self, user_input):
        """Parse count limit keywords from user input"""
        try:
            import re
            
            user_input_lower = user_input.lower()
            
            # "only N", "N", "up to N" count patterns
            limit_patterns = [
                r'\bonly\s+(\d+)\b',
                r'\bup\s+to\s+(\d+)\b',
                r'\b(\d+)\s+(?:mails?|emails?|items?)\b',
                r'\brecent\s+(\d+)\b',
                r'\blatest\s+(\d+)\b',
                r'\bfirst\s+(\d+)\b',
                r'\btop\s+(\d+)\b'
            ]
            
            for pattern in limit_patterns:
                match = re.search(pattern, user_input_lower)
                if match:
                    limit_count = int(match.group(1))
                    print(f"[🔢 Count limit parsing] limited to {limit_count}")
                    return limit_count
            
            print(f"[🔢 Count limit parsing] no limit")
            return None
            
        except Exception as e:
            print(f"[❗Count parsing error] {str(e)}")
            return None

    def _parse_mail_type_keywords(self, user_input):
        """Parse mail type keywords from user input"""
        try:
            user_input_lower = user_input.lower()
            
            # Inbox keywords
            if any(keyword in user_input_lower for keyword in ["inbox", "received"]):
                print(f"[📧 Type parsing] inbox only")
                return 'inbox'
            
            # Sent keywords
            elif any(keyword in user_input_lower for keyword in ["sent mail", "sent folder", "sent"]):
                print(f"[📧 Type parsing] sent only")
                return 'sent'
            
            print(f"[📧 Type parsing] all types")
            return None
            
        except Exception as e:
            print(f"[❗Type parsing error] {str(e)}")
            return None
