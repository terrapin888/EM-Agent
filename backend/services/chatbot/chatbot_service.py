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


from services.chatbot.intent_router import ChatbotIntentMixin
from services.chatbot.extractors import ChatbotExtractorMixin
from services.chatbot.search_handlers import ChatbotSearchMixin
from services.chatbot.settings_handler import ChatbotSettingsMixin
from services.chatbot.learning import ChatbotLearningMixin


class ChatbotService(
    ChatbotIntentMixin,
    ChatbotExtractorMixin,
    ChatbotSearchMixin,
    ChatbotSettingsMixin,
    ChatbotLearningMixin,
):
    def __init__(self, config, ai_models, email_service):
        self.config = config
        self.ai_models = ai_models
        self.email_service = email_service
        
        # Initialize ONNX model
        self.onnx_session = None
        self.tokenizer = None
        if USE_ONNX and os.path.exists(ONNX_MODEL_PATH):
            try:
                print("[🚀 ONNX] loading Nomic embedding model...")
                self.onnx_session = ort.InferenceSession(ONNX_MODEL_PATH)
                self.tokenizer = AutoTokenizer.from_pretrained("bert-base-uncased")
                print("[✅ ONNX] model loaded!")
            except Exception as e:
                print(f"[❌ ONNX] model load failed: {e}")
                print("[⚠️ ONNX] falling back to Nomic API.")
        
        # Labels for chatbot intent classification (Korean)
        self.candidate_labels = [
            "Correct grammar and spelling errors in the text",
            "Search and find emails by keyword or subject",
            "Find emails sent by a specific person such as John Kim or Jane Park",
            "Search emails by date such as yesterday, today or last week",
            "Filter the email list, such as only the latest or only older emails",
            "Search emails only in the inbox or the sent folder",
            "Show email statistics such as today's mail count or total mail count",
            "Search emails by combining multiple conditions",
            "Change app settings such as font size, theme mode, sender name, items per page or Gmail fetch count"
        ]
        
        # Korean pattern matching
        self.korean_patterns = {
            "grammar": {
                "keywords": ["correct", "spelling", "grammar", "typo", "fix", "proofread"],
                "action": "grammar_correction"
            },
            "person_search": {
                "keywords": ["from ", "sent by"],
                "required": ["mail", "email"],
                "action": "person_search"
            },
            "general_search": {
                "keywords": ["find", "search", "look for"],
                "action": "email_search"
            },
            "email_stats": {
                "keywords": ["how many", "count", "statistics", "stats", "total", "number of"],
                "action": "email_statistics"
            },
            "date_search": {
                "keywords": ["yesterday", "today", "last week", "this week", "last month", "this month", "day before yesterday"],
                "action": "email_search",
                "detailed_intent": "search emails by date and time period"
            },
            "limit_search": {
                "keywords": ["only", "latest", "recent"],
                "action": "email_search",
                "detailed_intent": "search emails with quantity limits"
            },
            "type_search": {
                "keywords": ["inbox", "sent mail", "received"],
                "action": "email_search", 
                "detailed_intent": "search emails by type sent or received"
            },
            "settings_control": {
                "keywords": ["setting", "change", "switch", "adjust", "set ", "apply", "update", "to ", "size", "font"],
                "action": "settings_control",
                "detailed_intent": "change application settings"
            }
        }

    def process_user_input(self, user_input, user_email, app_password):
        """Process user input (learning-based)"""
        try:
            import time
            start_time = time.time()
            
            print(f"\n{'='*60}")
            print(f"[🤖 Chatbot request started] user: {user_email}")
            print(f"[📝 Input command] '{user_input}'")
            print(f"{'='*60}")
            
            if not user_input:
                return {"error": "Input is empty."}, 400
            
            # 🎯 Priority 1: check whether we are waiting for a settings input
            user_input_stripped = user_input.strip()
            
            # Check settings-input waiting state
            try:
                import os
                awaiting_name_file = os.path.join("user_sessions", f"{user_email}_awaiting_name.txt")
                awaiting_font_file = os.path.join("user_sessions", f"{user_email}_awaiting_font.txt")
                awaiting_theme_file = os.path.join("user_sessions", f"{user_email}_awaiting_theme.txt")
                
                # Waiting for sender name
                if os.path.exists(awaiting_name_file):
                    os.remove(awaiting_name_file)  # delete state file
                    print(f"[📧 Sender name input received] '{user_input_stripped}'")
                    
                    # Call sender name settings API
                    import requests
                    response = requests.put(
                        f'http://localhost:5001/api/settings/GENERAL/WRITE/senderName',
                        json={
                            'email': user_email,
                            'value': user_input_stripped
                        }
                    )
                    
                    if response.status_code == 200:
                        print(f"[✅ Settings applied] sender name set to '{user_input_stripped}'")
                        result_msg = f"✅ Sender name set to '{user_input_stripped}'! 👤"
                    else:
                        print(f"[❌ Settings failed] API response: {response.status_code}")
                        result_msg = f"❌ Failed to set sender name."
                    
                    processing_time = time.time() - start_time
                    return {
                        "response": result_msg,
                        "action": "settings_control",
                        "confidence": 0.95,
                        "processing_time": processing_time
                    }, 200
                
                
                # Waiting for font
                elif os.path.exists(awaiting_font_file):
                    os.remove(awaiting_font_file)  # delete state file
                    print(f"[🎨 Font input received] '{user_input_stripped}'")
                    
                    # Update font settings
                    from services.settings.settings_service import SettingsService
                    settings_service = SettingsService()
                    result = settings_service.set_setting_value(
                        user_email=user_email,
                        category='GENERAL',
                        subcategory='WRITE',
                        key='fontFamily',
                        value=user_input_stripped
                    )
                    
                    if result['success']:
                        print(f"[✅ Font settings applied] set to '{user_input_stripped}'")
                        result_msg = f"✅ Font set to '{user_input_stripped}'! 🎨"
                    else:
                        print(f"[❌ Font settings failed] {result.get('error', 'Unknown error')}")
                        result_msg = f"❌ Failed to set font: {result.get('error', 'Unknown error')}"
                    
                    processing_time = time.time() - start_time
                    return {
                        "response": result_msg,
                        "action": "settings_control",
                        "confidence": 0.95,
                        "processing_time": processing_time
                    }, 200
                
                # Waiting for theme
                elif os.path.exists(awaiting_theme_file):
                    os.remove(awaiting_theme_file)  # delete state file
                    print(f"[🌈 Theme input received] '{user_input_stripped}'")
                    
                    # Convert theme value
                    theme_mapping = {
                        'dark': 'dark', 'dark mode': 'dark', 'darker': 'dark', 'black': 'dark',
                        'light': 'light', 'light mode': 'light', 'brighter': 'light', 'white': 'light',
                        'system': 'auto', 'auto': 'auto', 'automatic': 'auto'
                    }
                    
                    theme_value = theme_mapping.get(user_input_stripped, user_input_stripped.lower())
                    if theme_value not in ['dark', 'light', 'auto']:
                        theme_value = 'light'  # default
                    
                    # Update theme settings
                    from services.settings.settings_service import SettingsService
                    settings_service = SettingsService()
                    result = settings_service.set_setting_value(
                        user_email=user_email,
                        category='GENERAL',
                        subcategory='THEME',
                        key='appearance',
                        value=theme_value
                    )
                    
                    if result['success']:
                        print(f"[✅ Theme settings applied] set to '{theme_value}'")
                        theme_name = {'dark': 'Dark mode', 'light': 'Light mode', 'auto': 'Follow system setting'}[theme_value]
                        result_msg = f"✅ Theme set to '{theme_name}'! 🌈"
                    else:
                        print(f"[❌ Theme settings failed] {result.get('error', 'Unknown error')}")
                        result_msg = f"❌ Failed to set theme: {result.get('error', 'Unknown error')}"
                    
                    processing_time = time.time() - start_time
                    return {
                        "response": result_msg,
                        "action": "settings_control",
                        "confidence": 0.95,
                        "processing_time": processing_time
                    }, 200
                    
            except Exception as e:
                print(f"[⚠️ State check failed] {e}")
            
            
            
            # 🧠 Step 1: look up learned patterns
            print(f"[🔍 Step 1] starting match search in learned patterns...")
            learned_result = self._try_learned_pattern(user_email, user_input, app_password)
            if learned_result:
                processing_time = time.time() - start_time
                print(f"[⚡ Learned pattern matched!] processing time: {processing_time:.3f}s (fast!)")
                print(f"[✅ Learning system effect] executed immediately without AI processing")
                print(f"{'='*60}\n")
                return {
                    **learned_result,
                    "method": "learned_pattern",
                    "processing_time": processing_time
                }, 200
            
            # 🔍 Step 2: Qwen-based intent classification
            print(f"[❌ Step 1 result] no learned pattern - proceeding to Qwen intent classification")
            print(f"[🧠 Step 2] starting Qwen-based intent classification...")
            
            # Qwen-based intent classification (accurate)
            intent_result = self._classify_intent_with_qwen(user_input)
            
            # Fall back to Nomic if Qwen fails
            if not intent_result:
                print(f"[⚠️ Qwen failed] switching to Nomic fallback")
                intent_result = self._analyze_intent(user_input)
            
            print(f"[🎯 Intent analysis result] {intent_result['action']} (confidence: {intent_result['confidence']:.3f})")
            print(f"[🔧 Analysis method] {intent_result['method']}")
            
            # Execute by feature (fine-grained intent handling)
            print(f"[⚙️ Feature execution] calling {intent_result['action']} handler...")
            print(f"[📋 Detailed intent] {intent_result.get('detailed_intent', 'general')}")
            
            if intent_result['action'] == "grammar_correction":
                response = self._handle_grammar_correction(user_input)
            elif intent_result['action'] == "email_search":
                # Handle differently depending on fine-grained search intent
                detailed_intent = intent_result.get('detailed_intent', '')
                
                if "date and time period" in detailed_intent:
                    response = self._handle_date_search(user_input, user_email, app_password)
                elif "quantity limits" in detailed_intent:
                    response = self._handle_limit_search(user_input, user_email, app_password)
                elif "type sent or received" in detailed_intent:
                    response = self._handle_type_search(user_input, user_email, app_password)
                elif "multiple conditions" in detailed_intent:
                    response = self._handle_complex_search(user_input, user_email, app_password)
                else:
                    response = self._handle_general_search(user_input, user_email, app_password)
            elif intent_result['action'] == "person_search":
                response = self._handle_person_search(user_input, user_email, app_password)
            elif intent_result['action'] == "email_statistics":
                response = self._handle_email_statistics(user_input, user_email, app_password)
            elif intent_result['action'] == "settings_control":
                response = self._handle_settings_control(user_input, user_email, intent_result.get('details', ''))
            else:
                response = self._handle_unknown_intent()
            
            # 🔥 Step 3: save learning data when AI processing succeeds (only if there are no errors)
            processing_time = time.time() - start_time
            
            # Save only if the response succeeded without errors
            if response and not isinstance(response, dict) or (isinstance(response, dict) and not response.get('error')):
                print(f"[💾 Step 3] successful response - starting to save learning data...")
                
                # Prepare response data to save
                save_response = response
                if isinstance(response, dict) and 'results' in response:
                    # For search results, save only a brief summary
                    save_response = f"Search complete: {len(response.get('results', []))} results"
                
                self._auto_save_learned_command(user_email, user_input, intent_result, save_response)
            else:
                print(f"[⚠️ Step 3] response has errors - skipping learning data save")
            
            print(f"[⏱️ Total processing time] {processing_time:.3f}s (including AI processing)")
            print(f"[📚 Next run] identical/similar commands will drop from {processing_time:.3f}s to 0.05s")
            print(f"{'='*60}\n")
            
            return {
                "response": response,
                "action": intent_result['action'],
                "confidence": float(intent_result['confidence']),
                "detected_intent": intent_result['action'],
                "detection_method": intent_result['method'],
                "method": "ai_processing",
                "processing_time": processing_time
            }, 200
            
        except Exception as e:
            print(f"[❗Chatbot error] {str(e)}")
            return {"error": str(e)}, 500
