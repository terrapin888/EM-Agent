"""ChatbotIntentMixin extracted from chatbot_service.py."""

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


class ChatbotIntentMixin:
    def _get_embeddings(self, texts):
        """Generate text embeddings (ONNX first, API fallback)"""
        if self.onnx_session and self.tokenizer:
            # Use ONNX model
            try:
                print(f"[🚀 Chatbot ONNX] starting embedding generation - {len(texts)} texts")
                embeddings = []
                for i, text in enumerate(texts):
                    inputs = self.tokenizer(
                        text, 
                        padding="max_length", 
                        max_length=128, 
                        truncation=True,
                        return_tensors="np"
                    )
                    
                    outputs = self.onnx_session.run(None, {
                        "input_tokens": inputs["input_ids"].astype(np.int32),
                        "attention_masks": inputs["attention_mask"].astype(np.float32)
                    })
                    embeddings.append(outputs[0][0])  # first vector of the first output
                    print(f"[✅ Chatbot ONNX] text {i+1}/{len(texts)} embedded")
                
                print(f"[🎉 Chatbot ONNX] all embeddings generated!")
                return {'embeddings': embeddings}
            except Exception as e:
                print(f"[⚠️ ONNX] embedding generation failed: {e}")
                # Fall back to API
        
        # Use Nomic API
        if NOMIC_API_AVAILABLE:
            from nomic import embed
            return embed.text(texts, model='nomic-embed-text-v1', task_type='classification')
        else:
            raise Exception("No embedding model available.")

    def _qwen_analyze_intent(self, user_input):
        """Accurate Qwen-based intent analysis"""
        try:
            # Check Qwen model is loaded
            if not self.ai_models.load_qwen_model():
                print("[⚠️ No Qwen model - falling back to legacy method]")
                return self._analyze_intent(user_input)
            
            print(f"[🤖 Qwen intent analysis] input: '{user_input}'")
            
            # Simple and effective Qwen prompt
            prompt = f"""Command: "{user_input}"

Intent classification:
1. grammar_correction: grammar/spelling correction
2. email_search: email search
3. person_search: find mail from a specific person
4. settings_control: change settings

Examples:
"Change the font to 18" → settings_control, font_size_18
"Switch to dark mode" → settings_control, theme_dark
"Mail from John Kim" → person_search, John Kim
"Search mail" → email_search, general

Response format: action, keyword

Analysis:"""

            # Run Qwen
            inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt", max_length=512, truncation=True).to(self.ai_models.qwen_model.device)
            
            with torch.no_grad():
                outputs = self.ai_models.qwen_model.generate(
                    inputs.input_ids,
                    max_new_tokens=150,
                    temperature=0.1,  # low temperature for consistency
                    do_sample=True,
                    eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id,
                    pad_token_id=self.ai_models.qwen_tokenizer.pad_token_id
                )
            
            generated_text = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
            
            print(f"[🔍 Debug] total generated text length: {len(generated_text)}")
            print(f"[🔍 Debug] prompt length: {len(prompt)}")
            print(f"[🔍 Debug] generated text excerpt: {generated_text[:200]}...")
            
            # Strip the prompt and extract only the response
            if "Analysis:" in generated_text:
                qwen_response = generated_text.split("Analysis:")[-1].strip()
                print(f"[🔍 Debug] split on the analysis anchor")
            else:
                qwen_response = generated_text[len(prompt):].strip()
                print(f"[🔍 Debug] split by prompt length")
            
            print(f"[🤖 Qwen raw response] {qwen_response}")
            
            # Parse new simple format: "action, keyword"
            import re
            
            # Parse "action, keyword" format
            if qwen_response:
                # Use only the first line (may be multi-line)
                first_line = qwen_response.split('\n')[0].strip()
                
                # Parse as "action, keyword"
                if ',' in first_line:
                    parts = first_line.split(',', 1)
                    if len(parts) >= 2:
                        action = parts[0].strip()
                        keyword = parts[1].strip()
                        
                        print(f"[✅ Qwen parse succeeded] action='{action}', keyword='{keyword}'")
                        
                        return {
                            'action': action,
                            'confidence': 0.9,
                            'method': 'qwen_ai_simple',
                            'detailed_intent': keyword,
                            'qwen_raw': qwen_response
                        }
            
            # Keyword-based analysis if parsing fails
            print(f"[🔄 Qwen fallback] response parse failed, switching to keyword-based analysis")
            return self._parse_qwen_response_fallback(user_input, qwen_response)
            
        except Exception as e:
            print(f"[❗ Qwen intent analysis error] {str(e)}")
            # Fall back to legacy method on error
            return self._analyze_intent(user_input)

    def _parse_qwen_response_fallback(self, user_input, qwen_response):
        """Fallback analysis when Qwen response parsing fails"""
        user_lower = user_input.lower()
        response_lower = qwen_response.lower()
        
        # Keyword-based intent decision
        if any(word in user_lower for word in ["inbox only", "inbox", "received"]) and "search" in user_lower:
            return {'action': 'type_search', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'received_only'}
        elif any(word in user_lower for word in ["sent only", "sent mail", "sent folder"]) and "search" in user_lower:
            return {'action': 'type_search', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'sent_only'}
        elif "from " in user_lower or "sent by" in user_lower:
            return {'action': 'person_search', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'person'}
        elif re.search(r'\b(?:only|top|latest|first)\s+\d+\b|\b\d+\s+(?:mails?|emails?)\b', user_lower) or "latest" in user_lower:
            return {'action': 'limit_search', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'limit'}
        elif any(word in user_lower for word in ["yesterday", "today", "last week", "this week"]):
            return {'action': 'date_search', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'date'}
        elif any(word in user_lower for word in ["correct", "spelling", "grammar"]):
            return {'action': 'grammar_correction', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'grammar'}
        elif any(word in user_lower for word in ["count", "statistics", "how many"]):
            return {'action': 'email_statistics', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'stats'}
        elif any(word in user_lower for word in ["font", "typeface", "size", "text"]) and any(word in user_lower for word in ["change", "switch", "set", "to "]):
            return {'action': 'settings_control', 'confidence': 0.85, 'method': 'qwen_fallback', 'detailed_intent': 'font_settings'}
        elif any(word in user_lower for word in ["dark mode", "light mode", "theme"]) and any(word in user_lower for word in ["change", "switch", "set"]):
            return {'action': 'settings_control', 'confidence': 0.85, 'method': 'qwen_fallback', 'detailed_intent': 'theme_settings'}
        else:
            return {'action': 'email_search', 'confidence': 0.7, 'method': 'qwen_fallback', 'detailed_intent': 'general'}

    def _qwen_analyze_intent(self, user_input):
        """Accurate intent classification using Qwen (main)"""
        try:
            if not self.ai_models.load_qwen_model():
                print("[⚠️ Qwen model load failed - falling back to Nomic]")
                return None
            
            prompt = f"""You are the chatbot of an email client. Accurately classify the intent of the user input.

Possible intents:
1. grammar_correction - spelling/grammar correction request
2. email_search - search emails by keyword
3. person_search - find emails from a specific person
4. email_statistics - view email statistics
5. settings_control - change app settings (font, theme, page, sender name, etc.)
6. date_search - search emails by date
7. type_search - search inbox/sent mail
8. limit_search - count-limited search

User input: "{user_input}"

Answer with the intent in one word only (e.g. settings_control):"""
            
            # Run Qwen
            inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt", max_length=512, truncation=True).to(self.ai_models.qwen_model.device)
            
            with torch.no_grad():
                outputs = self.ai_models.qwen_model.generate(
                    inputs.input_ids,
                    max_new_tokens=50,
                    temperature=0.1,
                    do_sample=True,
                    eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id,
                    pad_token_id=self.ai_models.qwen_tokenizer.pad_token_id
                )
            
            generated_text = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
            response = generated_text[len(prompt):].strip()
            intent = response.strip().lower()
            
            # Check whether intent is valid
            valid_intents = ['grammar_correction', 'email_search', 'person_search', 
                           'email_statistics', 'settings_control', 'date_search',
                           'type_search', 'limit_search']
            
            if intent in valid_intents:
                print(f"[✅ Qwen intent classification] {intent} (confidence: high)")
                return {'action': intent, 'confidence': 0.95, 'method': 'qwen_main'}
            else:
                print(f"[⚠️ Qwen ambiguous response] {intent}")
                return None
                
        except Exception as e:
            print(f"[❌ Qwen intent classification error] {str(e)}")
            return None

    def _analyze_intent(self, user_input):
        """Intent analysis (Qwen first, Nomic fallback)"""
        
        # 1. Analyze intent with Qwen (main)
        qwen_result = self._qwen_analyze_intent(user_input)
        if qwen_result and qwen_result['confidence'] >= 0.9:
            return qwen_result
        
        # 2. If Qwen is ambiguous, assist with Nomic embeddings
        # English embedding-based classification
        try:
            text_inputs = [user_input] + self.candidate_labels
            result = self._get_embeddings(text_inputs)
            
            embedding_list = result['embeddings']
            email_embedding = [embedding_list[0]]
            label_embeddings = embedding_list[1:]
            
            scores = cosine_similarity(email_embedding, label_embeddings)[0]
            best_index = scores.argmax()
            embedding_score = scores[best_index]
            embedding_label = self.candidate_labels[best_index]
            
        except Exception as e:
            print(f"[⚠️ Embedding classification failed] {str(e)}")
            embedding_score = 0.0
            embedding_label = "unknown"
        
        # 3. Korean keyword-based classification
        korean_result = self._analyze_korean_patterns(user_input)
        
        # 3. Final intent decision
        embedding_action_map = {
            "Correct grammar and spelling errors in the text": "grammar_correction",
            "Search and find emails by keyword or subject": "email_search",
            "Find emails sent by a specific person such as John Kim or Jane Park": "person_search",
            "Search emails by date such as yesterday, today or last week": "email_search",
            "Filter the email list, such as only the latest or only older emails": "email_search",
            "Search emails only in the inbox or the sent folder": "email_search",
            "Show email statistics such as today's mail count or total mail count": "email_statistics",
            "Search emails by combining multiple conditions": "email_search",
            "Change app settings such as font size, theme mode, sender name, items per page or Gmail fetch count": "settings_control"
        }
        
        embedding_action = embedding_action_map.get(embedding_label, "unknown")
        embedding_threshold = 0.25
        
        # 4. Final intent decision (Qwen result takes priority)
        # Use the Qwen result first if available
        if qwen_result:
            # Supplement with Nomic or Korean patterns
            if embedding_score >= 0.7 and embedding_action == qwen_result['action']:
                # Increase confidence when Qwen and Nomic agree
                qwen_result['confidence'] = min(0.99, qwen_result['confidence'] + 0.1)
                print(f"[🎯 Intent agreement] Qwen and Nomic agree - confidence increased")
            return qwen_result
        
        # Legacy logic when Qwen fails
        if korean_result["confidence"] >= 0.3 and korean_result["confidence"] > embedding_score:
            return {
                'action': korean_result["action"],
                'confidence': korean_result["confidence"],
                'method': 'korean_pattern',
                'detailed_intent': korean_result.get('detailed_intent', '')
            }
        elif embedding_score >= embedding_threshold:
            return {
                'action': embedding_action,
                'confidence': embedding_score,
                'method': 'nomic_fallback',
                'detailed_intent': embedding_label
            }
        else:
            # Use Qwen fallback if all methods fail
            return self._qwen_fallback_analyze(user_input)

    def _analyze_korean_patterns(self, user_input):
        """Korean pattern analysis"""
        user_input_lower = user_input.lower()
        
        korean_result = {"action": None, "confidence": 0.0, "matched_keywords": []}
        
        # Check number pattern (e.g. "5 items", "only 10 items")
        import re
        has_number_limit = bool(re.search(r'\b(?:only|top|latest|first)\s+\d+\b|\b\d+\s+(?:mails?|emails?)\b', user_input_lower))
        
        for pattern_name, pattern_info in self.korean_patterns.items():
            matched_keywords = []
            
            # General keyword matching
            for keyword in pattern_info["keywords"]:
                if keyword in user_input_lower:
                    matched_keywords.append(keyword)
            
            # Check required keywords (for person_search)
            if "required" in pattern_info:
                required_found = any(req in user_input_lower for req in pattern_info["required"])
                if not required_found:
                    continue
            
            # Compute confidence
            if matched_keywords:
                confidence = len(matched_keywords) / len(pattern_info["keywords"])
                
                # Special handling for person_search
                if pattern_name == "person_search" and "required" in pattern_info:
                    confidence += 0.3
                
                # Increase confidence for limit_search when a number pattern exists
                if pattern_name == "limit_search" and has_number_limit:
                    confidence += 0.5
                    matched_keywords.append("number_count")
                
                # Special handling for settings_control (font/theme/settings keyword combinations)
                if pattern_name == "settings_control":
                    # Define settings-related keywords
                    font_keywords = ["font", "typeface", "size", "text", "px", "point"]
                    theme_keywords = ["theme", "dark mode", "light mode", "dark", "light"]
                    sender_keywords = ["name", "sender", "from name", "display name"]
                    gmail_keywords = ["gmail", "mail", "count", "fetch"]
                    page_keywords = ["page", "list", "show", "display", "per page", "items"]
                    action_keywords = ["change", "switch", "set", "adjust", "to ", "update", "make"]
                    
                    has_font = any(kw in user_input_lower for kw in font_keywords)
                    has_theme = any(kw in user_input_lower for kw in theme_keywords)
                    has_sender = any(kw in user_input_lower for kw in sender_keywords)
                    has_gmail = any(kw in user_input_lower for kw in gmail_keywords)
                    has_page = any(kw in user_input_lower for kw in page_keywords)
                    has_action = any(kw in user_input_lower for kw in action_keywords)
                    
                    # Definite settings change patterns
                    if (has_font or has_theme or has_sender or has_gmail or has_page) and has_action:
                        confidence = 0.95  # set to very high confidence
                        matched_keywords.extend(["definite_settings_change"])
                        setting_type = ""
                        if has_font: setting_type = "font"
                        elif has_theme: setting_type = "theme"
                        elif has_sender: setting_type = "sender"
                        elif has_gmail: setting_type = "Gmail"
                        elif has_page: setting_type = "page"
                        print(f"[🎯 Settings boost] {setting_type}+action combination detected -> confidence 0.95")
                    elif has_action and len(matched_keywords) >= 2:
                        confidence += 0.4  # increase confidence for action keyword + multiple matches
                        print(f"[🎯 Settings boost] action + multiple keywords -> confidence +0.4")
                
                if confidence > korean_result["confidence"]:
                    korean_result = {
                        "action": pattern_info["action"],
                        "confidence": confidence,
                        "matched_keywords": matched_keywords,
                        "detailed_intent": pattern_info.get("detailed_intent", "")
                    }
        
        return korean_result

    @staticmethod
    def _parse_intent_response(raw_text):
        """Parse 'intent|<type>' from model output into a standardized intent result."""
        valid_intents = {
            'grammar_correction', 'email_search', 'person_search',
            'email_statistics', 'settings_control', 'generate_ai_reply'
        }
        for line in (raw_text or "").strip().splitlines():
            line = line.strip()
            if '|' in line and line.startswith('intent|'):
                intent_type = line.split('|', 1)[1].strip().rstrip('.')
                if intent_type in valid_intents:
                    return {
                        'action': intent_type,
                        'confidence': 0.9,
                        'method': 'qwen_intent',
                        'detailed_intent': f'{intent_type} classified by LLM',
                    }
        return None

    def _classify_intent_with_qwen(self, user_input):
        """Accurate LLM-based intent analysis via LLMRouter, Genie NPU, then HF Qwen."""
        try:
            router = get_llm_router()
            resp = router.chat(
                build_chatbot_intent_messages(user_input),
                temperature=0.0,
                max_tokens=32,
            )
            parsed = self._parse_intent_response(resp.text)
            if parsed:
                print(f"[✅ {resp.provider}] Intent classification succeeded: '{parsed['action']}'")
                return parsed
        except LLMUnavailableError:
            pass
        except Exception as re_exc:
            print(f"[⚠️ LLMRouter intent classification failed] {re_exc}")

        # Legacy NPU (Genie) path
        try:
            qwen_response = genie_analyze_intent(user_input)
            print(f"[🤖 NPU raw response] {qwen_response}")
            parsed = self._parse_intent_response(qwen_response)
            if parsed:
                print(f"[✅ Intent classification succeeded] '{parsed['action']}'")
                return parsed

        except Exception as ge:
            print(f"[⚠️ NPU (Genie) failed] {ge} -> falling back to HF (Qwen) path")
        try:
            print(f"[🤖 Qwen Intent classification] '{user_input}'")

            # Load Qwen model
            if not hasattr(self.ai_models, 'qwen_model') or self.ai_models.qwen_model is None:
                print("[🤖 Loading Qwen model]")
                self.ai_models.load_qwen_model()

            prompt = f"""Classify the intent of the command.
        Format: intent|intent_type

        Intent types:
        - grammar_correction: grammar/spelling correction request
        - email_search: search mail by keyword
        - person_search: search mail from a specific person
        - email_statistics: mail count/statistics lookup
        - settings_control: change app settings
        - generate_ai_reply: generate AI reply

        Examples:
        "Hello, please correct this" → intent|grammar_correction
        "Find mails about the meeting" → intent|email_search
        "Find notion team emails" → intent|email_search
        "Show mail from Mr. John Kim" → intent|person_search
        "How many mails today?" → intent|email_statistics
        "Change font size to 18" → intent|settings_control
        "Generate a reply" → intent|generate_ai_reply

        Input: "{user_input}"
        Result:"""

            # Tokenize
            inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt")

            # Generate
            import torch
            with torch.no_grad():
                outputs = self.ai_models.qwen_model.generate(
                    inputs.input_ids,
                    max_new_tokens=20,  # intent is short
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

            # Parse response: "intent|type" format
            lines = qwen_response.strip().split('\n')
            for line in lines:
                line = line.strip()
                if '|' in line and line.startswith('intent|'):
                    parts = line.split('|', 1)
                    if len(parts) == 2:
                        intent_type = parts[1].strip()
                        valid_intents = [
                            'grammar_correction', 'email_search', 'person_search',
                            'email_statistics', 'settings_control', 'generate_ai_reply'
                        ]
                        if intent_type in valid_intents:
                            print(f"[✅ Intent classification succeeded] '{intent_type}'")
                            return {
                                'action': intent_type,
                                'confidence': 0.9,  # Qwen has high confidence
                                'method': 'qwen_intent',
                                'detailed_intent': f'{intent_type} classified by Qwen'
                            }

            print(f"[❌ Intent classification failed] unparseable response: '{qwen_response}'")
            return None

        except Exception as e:
            print(f"[❗ Qwen Intent classification error] {str(e)}")
            return None
