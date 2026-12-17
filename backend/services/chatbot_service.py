import re
from sklearn.metrics.pairwise import cosine_similarity
import onnxruntime as ort
from transformers import AutoTokenizer
import numpy as np
import os
import torch
from datetime import datetime

#0825 modified
from services.genie_qwen import genie_analyze_intent, qwen_prompt_command, _ensure_utf8

# Choose whether to use the Nomic API or ONNX
USE_ONNX = True  # True: use ONNX model, False: use Nomic API
ONNX_MODEL_PATH = "C:/Users/<user>/Downloads/nomic_embed_text.onnx/model.onnx/model.onnx"

# For API fallback
try:
    from nomic import embed
    NOMIC_API_AVAILABLE = True
except ImportError:
    NOMIC_API_AVAILABLE = False

class ChatbotService:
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
            "한국어 문법과 맞춤법 오류를 교정하고 수정해주세요",
            "키워드나 제목으로 이메일을 검색하고 찾아주세요",
            "김철수, 박영희 같은 특정 사람이 보낸 이메일을 찾아주세요",
            "어제, 오늘, 지난주 등 날짜로 이메일을 검색해주세요", 
            "최신 메일만, 오래된 메일만 등으로 이메일 목록을 필터링해주세요",
            "받은메일함 또는 보낸메일함에서만 이메일을 검색해주세요",
            "오늘 메일 개수, 총 메일 통계 등을 보여주세요",
            "여러 조건을 조합해서 복합적으로 이메일을 검색해주세요",
            "폰트 크기, 테마 모드, 발신자 이름, 페이지당 표시 개수, Gmail 개수 등 앱 설정을 변경해주세요"
        ]
        
        # Korean pattern matching
        self.korean_patterns = {
            "grammar": {
                "keywords": ["교정", "맞춤법", "문법", "틀렸", "고쳐", "수정"],
                "action": "grammar_correction"
            },
            "person_search": {
                "keywords": ["님", "씨"],
                "required": ["메일", "이메일"],
                "action": "person_search"
            },
            "general_search": {
                "keywords": ["찾아", "검색", "찾기"],
                "action": "email_search"
            },
            "email_stats": {
                "keywords": ["몇 개", "개수", "통계", "얼마나", "몇", "총", "합계"],
                "action": "email_statistics"
            },
            "date_search": {
                "keywords": ["어제", "오늘", "지난주", "이번주", "지난달", "이번달", "그제"],
                "action": "email_search",
                "detailed_intent": "search emails by date and time period"
            },
            "limit_search": {
                "keywords": ["개만", "최신", "최근"],
                "action": "email_search",
                "detailed_intent": "search emails with quantity limits"
            },
            "type_search": {
                "keywords": ["받은메일", "보낸메일"],
                "action": "email_search", 
                "detailed_intent": "search emails by type sent or received"
            },
            "settings_control": {
                "keywords": ["설정", "변경", "바꿔", "바꾸", "조절", "수정", "설정해", "적용", "바꿔줘", "바꿔주세요", "으로", "크기를", "폰트"],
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
                    from services.settings_service import SettingsService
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
                        '다크': 'dark', '다크모드': 'dark', '어둡게': 'dark', '검정': 'dark',
                        '라이트': 'light', '라이트모드': 'light', '밝게': 'light', '흰색': 'light',
                        '시스템': 'auto', '자동': 'auto', '자동설정': 'auto'
                    }
                    
                    theme_value = theme_mapping.get(user_input_stripped, user_input_stripped.lower())
                    if theme_value not in ['dark', 'light', 'auto']:
                        theme_value = 'light'  # default
                    
                    # Update theme settings
                    from services.settings_service import SettingsService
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
        if any(word in user_lower for word in ["받은메일만", "받은메일", "받은편지함"]) and "검색" in user_lower:
            return {'action': 'type_search', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'received_only'}
        elif any(word in user_lower for word in ["보낸메일만", "보낸메일", "보낸편지함"]) and "검색" in user_lower:
            return {'action': 'type_search', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'sent_only'}
        elif "님" in user_lower or "씨" in user_lower:
            return {'action': 'person_search', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'person'}
        elif re.search(r'\d+개', user_lower) or "최신" in user_lower:
            return {'action': 'limit_search', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'limit'}
        elif any(word in user_lower for word in ["어제", "오늘", "지난주", "이번주"]):
            return {'action': 'date_search', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'date'}
        elif any(word in user_lower for word in ["교정", "맞춤법", "문법"]):
            return {'action': 'grammar_correction', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'grammar'}
        elif any(word in user_lower for word in ["개수", "통계", "몇개"]):
            return {'action': 'email_statistics', 'confidence': 0.8, 'method': 'qwen_fallback', 'detailed_intent': 'stats'}
        elif any(word in user_lower for word in ["폰트", "글꼴", "크기", "글자"]) and any(word in user_lower for word in ["바꿔", "바꿔줘", "설정", "변경", "으로"]):
            return {'action': 'settings_control', 'confidence': 0.85, 'method': 'qwen_fallback', 'detailed_intent': 'font_settings'}
        elif any(word in user_lower for word in ["다크모드", "라이트모드", "테마"]) and any(word in user_lower for word in ["바꿔", "바꿔줘", "설정", "변경"]):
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
            "한국어 문법과 맞춤법 오류를 교정하고 수정해주세요": "grammar_correction",
            "키워드나 제목으로 이메일을 검색하고 찾아주세요": "email_search",
            "김철수, 박영희 같은 특정 사람이 보낸 이메일을 찾아주세요": "person_search",
            "어제, 오늘, 지난주 등 날짜로 이메일을 검색해주세요": "email_search", 
            "최신 메일만, 오래된 메일만 등으로 이메일 목록을 필터링해주세요": "email_search",
            "받은메일함 또는 보낸메일함에서만 이메일을 검색해주세요": "email_search",
            "오늘 메일 개수, 총 메일 통계 등을 보여주세요": "email_statistics",
            "여러 조건을 조합해서 복합적으로 이메일을 검색해주세요": "email_search",
            "폰트 크기, 테마 모드, 발신자 이름, 페이지당 표시 개수, Gmail 개수 등 앱 설정을 변경해주세요": "settings_control"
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
        has_number_limit = bool(re.search(r'\d+개', user_input_lower))
        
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
                    font_keywords = ["폰트", "글꼴", "크기", "글자", "px", "포인트"]
                    theme_keywords = ["테마", "다크모드", "라이트모드", "어두운", "밝은"]
                    sender_keywords = ["이름", "발신자", "보내는", "사람", "sender"]
                    gmail_keywords = ["gmail", "메일", "개수", "가져오", "fetch"]
                    page_keywords = ["페이지", "목록", "리스트", "보여", "표시", "개씩", "씩", "한 페이지"]
                    action_keywords = ["바꿔", "바꿔줘", "바꿔주세요", "변경", "설정", "조절", "으로", "설정해", "설정해줘", "해줘"]
                    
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
    
    def _handle_grammar_correction(self, user_input):
        """Handle grammar correction"""
        try:
            # Extract the exact text to correct with Qwen
            correction_text = self._extract_grammar_text_with_qwen(user_input)
            
            if not correction_text:
                return "📝 **Grammar and spelling correction**\n\nPlease enter the text you want corrected.\n\nExample: '안녕하세요. 제가 오늘 회의에 참석못할것 같습니다' 교정해주세요"
            
            # Use local Qwen model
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
            "데이타": "데이터", "컴퓨타": "컴퓨터", "셋팅": "설정",
            "미팅": "회의", "해야되는": "해야 하는", "할수있는": "할 수 있는",
            "못할것": "못할 것", "참석못할": "참석하지 못할"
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
        korean_to_english = {
            "고양이": "cute cat", "강아지": "cute dog", "꽃": "beautiful flowers",
            "바다": "ocean and waves", "산": "mountains and nature", "석양": "beautiful sunset",
            "하늘": "blue sky with clouds", "숲": "forest and trees", "도시": "modern city",
            "자동차": "modern car", "집": "beautiful house", "사람": "person"
        }
        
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
                    "찾아줘", "찾아주세요", "검색해줘", "검색", "find", "search", "메일", "이메일", "email",
                    "오늘", "어제", "이번주", "이번 주", "지난주", "이번달", "이번 달", "지난달",
                    "today", "yesterday", "this week", "last week", "this month", "last month",
                    "받은", "보낸", "받은메일", "보낸메일", "수신", "발신", "inbox", "sent",
                    "개만", "개까지", "최근", "최신", "처음", "상위"
                ]
                import re
                search_keywords = re.sub(r'\d+\s*개\s*(만|까지)*', '', search_keywords)
                search_keywords = re.sub(r'최근\s*\d+\s*일', '', search_keywords)
                for word in remove_words:
                    search_keywords = search_keywords.replace(word, "").strip()
                print(f"[⚠️ Fallback] keywords extracted the legacy way: '{search_keywords}'")
            
            # Show default guidance if no keywords remain
            if not search_keywords and not date_filter and not mail_type_filter:
                return "🔍 **Mail search**\n\nPlease enter the keyword you want to search for.\n\n💡 **Advanced search examples:**\n• '회의 관련 메일 찾아줘'\n• '어제 받은 메일 보여줘'\n• '김철수님 지난주 메일'\n• '최근 5개 메일만'\n• '받은메일만 검색'"
            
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
                        if mail_info.get('summary') and mail_info['summary'] != '요약 없음':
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
                    return "👤 **Search mail by person**\n\nPlease clearly specify the name or email address of the person.\n\nExamples:\n• '김철수님의 메일'\n• 'john@company.com 메일'"
            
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
                        if mail_info.get('summary') and mail_info['summary'] != '요약 없음':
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

#     def _classify_intent_with_qwen(self, user_input):
#         """Classify user intent using Qwen"""
#         try:
#             print(f"[🤖 Qwen Intent classification] '{user_input}'")
            
#             # Load Qwen model
#             if not hasattr(self.ai_models, 'qwen_model') or self.ai_models.qwen_model is None:
#                 print("[🤖 Loading Qwen model]")
#                 self.ai_models.load_qwen_model()
            
#             prompt = f"""Classify the intent of the Korean command.
# Format: intent|intent_type

# Intent types:
# - grammar_correction: grammar/spelling correction request
# - email_search: search mail by keyword
# - person_search: search mail from a specific person
# - email_statistics: mail count/statistics lookup
# - settings_control: change app settings
# - generate_ai_reply: generate AI reply

# Examples:
# "Hello, please correct this" → intent|grammar_correction
# "Find mails about the meeting" → intent|email_search
# "Find notion team emails" → intent|email_search
# "Show mail from Mr. John Kim" → intent|person_search
# "How many mails today?" → intent|email_statistics
# "Change font size to 18" → intent|settings_control
# "Generate a reply" → intent|generate_ai_reply

# Input: "{user_input}"
# Result:"""
            
#             # Tokenize
#             inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt")
            
#             # Generate
#             import torch
#             with torch.no_grad():
#                 outputs = self.ai_models.qwen_model.generate(
#                     inputs.input_ids,
#                     max_new_tokens=20,  # intent is short
#                     do_sample=False,
#                     temperature=0.1,
#                     eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id,
#                     pad_token_id=self.ai_models.qwen_tokenizer.pad_token_id
#                 )
            
#             generated_text = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
            
#             # Extract response
#             if "Result:" in generated_text:
#                 qwen_response = generated_text.split("Result:")[-1].strip()
#             else:
#                 qwen_response = generated_text[len(prompt):].strip()
            
#             print(f"[🤖 Qwen response] {qwen_response}")
            
#             # Parse response: "intent|type" format
#             lines = qwen_response.strip().split('\n')
#             for line in lines:
#                 line = line.strip()
#                 if '|' in line and line.startswith('intent|'):
#                     parts = line.split('|', 1)
#                     if len(parts) == 2:
#                         intent_type = parts[1].strip()
#                         valid_intents = [
#                             'grammar_correction', 'email_search', 'person_search',
#                             'email_statistics', 'settings_control', 'generate_ai_reply'
#                         ]
#                         if intent_type in valid_intents:
#                             print(f"[✅ Intent classification succeeded] '{intent_type}'")
#                             return {
#                                 'action': intent_type,
#                                 'confidence': 0.9,  # Qwen has high confidence
#                                 'method': 'qwen_intent',
#                                 'detailed_intent': f'{intent_type} classified by Qwen'
#                             }
            
#             print(f"[❌ Intent classification failed] unparseable response: '{qwen_response}'")
#             return None
            
#         except Exception as e:
#             print(f"[❗ Qwen Intent classification error] {str(e)}")
#             return None

#0826 modified
    def _classify_intent_with_qwen(self, user_input):
        """Accurate Qwen-based intent analysis"""
        # Parse new simple format: "action, keyword"
        try:
            # Assume the NPU returns "only the response" without the prompt
            qwen_response = genie_analyze_intent(user_input)
            # Clean up anchor
            #qwen_response = npu_out.split("Result:", 1)[-1].strip() if "Result:" in npu_out else npu_out.strip()

            # Debug (full string for logging)
            # debug_prompt = qwen_prompt_command(user_input)
            # generated_text = _ensure_utf8(debug_prompt) + qwen_response
            # print(f"[🔍 Debug] total generated text length: {len(generated_text)}")
            # print(f"[🔍 Debug] generated text excerpt: {generated_text[:200]}...")
            print(f"[🤖 NPU raw response] {qwen_response}")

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

            # NPU response parse failed -> internal keyword fallback
            #print("[🔄 NPU fallback] response parse failed, switching to keyword-based analysis")
            #return self._parse_qwen_response_fallback(user_input, qwen_response)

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
        #0826 end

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
    
    def _handle_email_statistics(self, user_input, user_email, app_password):
        """Handle email statistics"""
        try:
            from models.tables import Mail
            from models.db import db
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
            if any(keyword in user_input_lower for keyword in ["오늘", "today"]):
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
            elif any(keyword in user_input_lower for keyword in ["어제", "yesterday"]):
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
            elif any(keyword in user_input_lower for keyword in ["이번주", "이번 주", "this week"]):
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
            elif any(keyword in user_input_lower for keyword in ["이번달", "이번 달", "this month"]):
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
            stats_result += "• '오늘 메일 몇 개?' - today's stats\n"
            stats_result += "• '이번주 메일 개수' - weekly stats\n"
            stats_result += "• '이번달 메일 통계' - monthly stats\n"
            stats_result += "• '어제 메일 몇 개?' - yesterday's stats"
            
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
            date_keywords = ["오늘", "어제", "그제", "지난주", "이번주", "이번달", "지난달", "최근"]
            for kw in date_keywords:
                if kw in keywords:
                    keywords = keywords.replace(kw, "")
        
        if limit_count:
            import re
            # Remove only number + count-suffix patterns (already extracted as limit_count)
            keywords = re.sub(r'\d+개\s*만?', '', keywords)
            if "최신" in keywords:
                keywords = keywords.replace("최신", "")
        
        if mail_type_filter:
            # Remove only mail type keywords (already extracted as mail_type_filter)
            if "받은메일" in keywords:
                keywords = keywords.replace("받은메일", "")
            if "보낸메일" in keywords:
                keywords = keywords.replace("보낸메일", "")
        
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
    
    def _extract_person_name(self, user_input):
        """Extract a person name from input"""
        # When there is an honorific suffix (e.g. -nim, -ssi, professor, teacher)
        import re
        
        patterns = [
            r'([가-힣]+)(?:님|씨|교수|선생)',
            r'([a-zA-Z\s]+)(?:님|씨)',
            r'from\s+([a-zA-Z\s]+)',
            r'([가-힣]{2,4})(?:\s|의|에게|한테|로부터)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, user_input)
            if match:
                return match.group(1).strip()
        
        return None
    
    def _handle_unknown_intent(self):
        """Handle unknown intent"""
        return """❓ Sorry, I didn't understand your request. Please try rephrasing.

🔧 **Available features:**
• **Grammar/spelling correction**: "이 문장 교정해주세요" / "correct this sentence"
• **Image generation**: "고양이 그림 그려줘" / "generate cat image"
• **Mail search**: "회의 관련 메일 찾아줘" / "find meeting emails"
• **Mail by person**: "김철수님 메일 검색" / "search john@company.com emails"

💡 **Examples:**
- Korean: "안녕하세요. 제가 오늘 회의에 참석못할것 같습니다 교정해주세요"
- English: "correct the grammar: I can't attend meeting today"
- Mixed: "find 프로젝트 관련 emails" """

    

    def _search_emails_in_db(self, user_email, search_keywords, max_results=50, date_filter=None, mail_type_filter=None, limit_count=None):
        """Search emails in DB (supports date/type/count limits)"""
        try:
            from models.tables import Mail
            from models.db import db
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
    
    def _parse_date_keywords(self, user_input):
        """Parse date keywords from user input"""
        try:
            from datetime import datetime, timedelta
            
            user_input_lower = user_input.lower()
            today = datetime.now()
            
            print(f"[📅 Date parsing] input: '{user_input}'")
            
            # Today
            if any(keyword in user_input_lower for keyword in ["오늘", "today"]):
                start_date = today.replace(hour=0, minute=0, second=0, microsecond=0)
                end_date = today.replace(hour=23, minute=59, second=59, microsecond=999999)
                print(f"[📅 Parse result] today: {start_date.date()}")
                return {
                    'type': 'today',
                    'start_date': start_date,
                    'end_date': end_date
                }
            
            # Yesterday
            elif any(keyword in user_input_lower for keyword in ["어제", "yesterday"]):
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
            elif any(keyword in user_input_lower for keyword in ["지난주", "last week"]):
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
            elif any(keyword in user_input_lower for keyword in ["이번주", "이번 주", "this week"]):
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
            elif any(keyword in user_input_lower for keyword in ["지난달", "last month"]):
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
            elif any(keyword in user_input_lower for keyword in ["이번달", "이번 달", "this month"]):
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
            recent_pattern = re.search(r'최근\s*(\d+)\s*일', user_input_lower)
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
                r'(\d+)\s*개\s*만',
                r'(\d+)\s*개\s*까지',
                r'(\d+)\s*개(?!\s*[이가는을])',  # when no particle follows the count suffix
                r'최근\s*(\d+)\s*개',
                r'최신\s*(\d+)\s*개',
                r'처음\s*(\d+)\s*개',
                r'상위\s*(\d+)\s*개'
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
    
    def _extract_settings_with_keywords(self, user_input):
        """Extract settings values based on keywords"""
        try:
            print(f"[🔍 Keyword settings extraction] input: '{user_input}'")
            
            user_lower = user_input.lower()
            
            # Detect theme setting
            if any(keyword in user_lower for keyword in ['다크모드', '다크 모드', 'dark', '어두운']):
                return 'theme', 'dark'
            elif any(keyword in user_lower for keyword in ['라이트모드', '라이트 모드', 'light', '밝은', '기본']):
                return 'theme', 'light'
            elif any(keyword in user_lower for keyword in ['자동', 'auto', '시스템']):
                return 'theme', 'auto'
            
            # Detect font size setting
            if any(keyword in user_lower for keyword in ['폰트', '글자', '크기', 'font', 'size']):
                import re
                # Extract number
                numbers = re.findall(r'\d+', user_input)
                if numbers:
                    size = int(numbers[0])
                    if 10 <= size <= 22:  # valid font size range
                        return 'fontSize', f'{size}px'
            
            # Detect font family setting
            font_keywords = ['arial', 'helvetica', '나눔고딕', 'nanumgothic', '맑은고딕', 'malgun', 'times', '궁서']
            for font in font_keywords:
                if font in user_lower:
                    return 'fontFamily', font
            
            # Gmail fetch count setting
            if any(keyword in user_lower for keyword in ['gmail', '지메일', '가져오기', '개수']):
                import re
                numbers = re.findall(r'\d+', user_input)
                if numbers:
                    count = int(numbers[0])
                    if 10 <= count <= 100:  # valid range
                        return 'gmailFetchCount', str(count)
            
            # Items per page setting
            if any(keyword in user_lower for keyword in ['페이지', '목록', '아이템', '개수', '보여', '표시']):
                import re
                numbers = re.findall(r'\d+', user_input)
                if numbers:
                    count = int(numbers[0])
                    if 5 <= count <= 50:  # valid range
                        return 'itemsPerPage', str(count)
            
            # Sender name setting - more precise pattern matching
            sender_keywords = ['발신자', '발신장', '보낸사람', '보낸이', '발송자', '송신자', 'sender', '보내는사람', '보내는이']
            name_keywords = ['이름', '명', '성명']
            action_keywords = ['바꿔', '변경', '설정', '수정', '고쳐', '바꾸', '변경해', '설정해']
            
            # Check for sender-related keywords
            has_sender = any(keyword in user_lower for keyword in sender_keywords)
            has_name = any(keyword in user_lower for keyword in name_keywords)
            has_action = any(keyword in user_lower for keyword in action_keywords)
            
            # Set sender name for sender + name or sender + action combinations
            if has_sender and (has_name or has_action):
                print(f"[📧 Sender name setting detected] input: '{user_input}'")
                return 'senderName_request', 'need_input'
            
            print(f"[❌ Settings extraction failed] unrecognized command: '{user_input}'")
            return None, None
            
        except Exception as e:
            print(f"[❗ Keyword settings extraction error] {str(e)}")
            return None, None

    def _handle_settings_control(self, user_input, user_email, details):
        """Handle settings change (keyword-based)"""
        try:
            import requests
            
            print(f"[⚙️ Settings change] user input: '{user_input}'")
            print(f"[📋 Details] {details}")
            
            
            # 1. Extract settings values from keywords
            setting_type, setting_value = self._extract_settings_with_keywords(user_input)
            
            if not setting_type or not setting_value:
                return "❓ Could not understand the settings request. Please try again.\n\nExamples: '폰트 크기 18로', '다크모드로', 'Arial 폰트로'"
            
            # 2. Call API with the extracted settings values
            print(f"[🎯 Applying settings] {setting_type} → {setting_value}")
            
            # Theme setting
            if setting_type == "theme":
                response = requests.put(
                    f'http://localhost:5001/api/settings/GENERAL/THEME/appearance',
                    json={
                        'email': user_email,
                        'value': setting_value
                    }
                )
                
                if response.status_code == 200:
                    # Emit event when settings change completes
                    # Cannot send events since there is no socket server
                    print(f"[⚠️ No socket server] real-time update unavailable - UI refresh needed")
                    
                    theme_names = {"dark": "Dark mode", "light": "Light mode", "auto": "Auto mode"}
                    return f"✅ Theme changed to {theme_names.get(setting_value, setting_value)}! 🎨"
                else:
                    return "❌ Failed to change theme."
            
            # Font size setting
            elif setting_type == "fontSize":
                # Extract 18 from "18px"
                import re
                size_match = re.search(r'\d+', setting_value)
                if size_match:
                    size = int(size_match.group())
                    if 10 <= size <= 22:
                        response = requests.put(
                            f'http://localhost:5001/api/settings/GENERAL/WRITE/fontSize',
                            json={
                                'email': user_email,
                                'value': f'{size}px'
                            }
                        )
                        if response.status_code == 200:
                            # Emit event when settings change completes
                            try:
                                import socketio
                                sio = socketio.SimpleClient()
                                sio.connect('http://localhost:5001')
                                sio.emit('settingsUpdated', {'email': user_email})
                                sio.disconnect()
                            except Exception as e:
                                print(f"[⚠️ Socket event send failed] {e}")
                            
                            return f"✅ Font size set to {size}px! 🔤"
                        else:
                            return "❌ Failed to change font size."
                    else:
                        return "⚠️ Font size must be between 10 and 22."
                else:
                    return "❌ Invalid font size format."
            
            # Font family setting
            elif setting_type == "fontFamily":
                font_map = {
                    "Arial": "Arial",
                    "맑은고딕": "맑은 고딕", 
                    "돋움": "돋움",
                    "굴림": "굴림",
                    "바탕": "바탕",
                    "궁서": "궁서",
                    "Times": "Times New Roman",
                    "Helvetica": "Helvetica",
                    "Verdana": "Verdana", 
                    "Georgia": "Georgia",
                    "Courier": "Courier New",
                    "시스템기본": "system"
                }
                
                font_family = font_map.get(setting_value, setting_value)
                response = requests.put(
                    f'http://localhost:5001/api/settings/GENERAL/WRITE/fontFamily',
                    json={
                        'email': user_email,
                        'value': font_family
                    }
                )
                if response.status_code == 200:
                    # Emit event when settings change completes
                    # Cannot send events since there is no socket server
                    print(f"[⚠️ No socket server] real-time update unavailable - UI refresh needed")
                    
                    return f"✅ Font changed to {font_family}! 📝"
                else:
                    return "❌ Failed to change font."
            
            # Gmail fetch count
            elif setting_type == "gmailFetchCount":
                count = int(setting_value)
                if 3 <= count <= 100:
                    response = requests.put(
                        f'http://localhost:5001/api/settings/GENERAL/READ/gmailFetchCount',
                        json={
                            'email': user_email,
                            'value': count
                        }
                    )
                    if response.status_code == 200:
                        # Emit event when settings change completes
                        try:
                            import socketio
                            sio = socketio.SimpleClient()
                            sio.connect('http://localhost:5001')
                            sio.emit('settingsUpdated', {'email': user_email})
                            sio.disconnect()
                        except Exception as e:
                            print(f"[⚠️ Socket event send failed] {e}")
                        
                        return f"✅ Gmail fetch count set to {count}! 📧"
                    else:
                        return "❌ Failed to set Gmail count."
                else:
                    return "⚠️ Gmail count must be between 3 and 100."
            
            # Items per page
            elif setting_type == "itemsPerPage":
                size = int(setting_value)
                if 3 <= size <= 50:
                    response = requests.put(
                        f'http://localhost:5001/api/settings/GENERAL/READ/itemsPerPage',
                        json={
                            'email': user_email,
                            'value': size
                        }
                    )
                    if response.status_code == 200:
                        # Emit event when settings change completes
                        try:
                            import socketio
                            sio = socketio.SimpleClient()
                            sio.connect('http://localhost:5001')
                            sio.emit('settingsUpdated', {'email': user_email})
                            sio.disconnect()
                        except Exception as e:
                            print(f"[⚠️ Socket event send failed] {e}")
                        
                        return f"✅ Items per page set to {size}! 📄"
                    else:
                        return "❌ Failed to set page settings."
                else:
                    return "⚠️ Items per page must be between 3 and 50."
            
            # Request sender name input
            elif setting_type == "senderName_request":
                # Save request state to a temp file
                try:
                    import os
                    temp_dir = "user_sessions"
                    os.makedirs(temp_dir, exist_ok=True)
                    temp_file = os.path.join(temp_dir, f"{user_email}_awaiting_name.txt")
                    with open(temp_file, 'w', encoding='utf-8') as f:
                        f.write("waiting")
                    print(f"[💾 State saved] saved waiting-for-sender-name state")
                except Exception as e:
                    print(f"[⚠️ State save failed] {e}")
                
                return """📧 **Sender name setting**

Please enter the sender name you want.
e.g. Jane Doe, John Smith"""

            # Actually set sender name
            elif setting_type == "senderName":
                print(f"[🔧 API call] PUT /api/settings/GENERAL/WRITE/senderName")
                print(f"[📤 Request data] email: {user_email}, value: {setting_value}")
                
                response = requests.put(
                    f'http://localhost:5001/api/settings/GENERAL/WRITE/senderName',
                    json={
                        'email': user_email,
                        'value': setting_value
                    }
                )
                
                print(f"[📥 Response status] {response.status_code}")
                if response.status_code == 200:
                    response_data = response.json()
                    print(f"[📥 Response data] {response_data}")
                    # Cannot send events since there is no socket server
                    print(f"[⚠️ No socket server] Flask-SocketIO is not configured, so real-time updates are unavailable")
                    print(f"[💡 Fix] refresh the settings UI page to see the changes.")
                    
                    # Check DB value (for verification)
                    print(f"[🔍 DB verification started] checking that the setting was actually saved...")
                    try:
                        # Wait 1 second (for DB commit to complete)
                        import time
                        time.sleep(1)
                        
                        # Fetch the whole WRITE section
                        verify_response = requests.get(
                            f'http://localhost:5001/api/settings/GENERAL/WRITE',
                            params={'email': user_email}
                        )
                        print(f"[🔍 DB verification] GET response code: {verify_response.status_code}")
                        
                        if verify_response.status_code == 200:
                            verify_data = verify_response.json()
                            print(f"[🔍 DB verification] full response: {verify_data}")
                            
                            settings_data = verify_data.get('settings', {})
                            actual_value = settings_data.get('senderName', 'N/A')
                            
                            print(f"[📊 DB verification result]")
                            print(f"  - Requested value: '{setting_value}'")
                            print(f"  - Saved value: '{actual_value}'")
                            print(f"  - All WRITE settings: {settings_data}")
                            
                            if actual_value != setting_value:
                                print(f"[❌ DB error] setting value mismatch! It was not saved to DB correctly.")
                                print(f"[💡 Cause] possible DB commit failure or session mismatch")
                            else:
                                print(f"[✅ DB success] setting value saved correctly!")
                                print(f"[💡 UI issue] DB is fine, so a UI refresh is needed.")
                        else:
                            print(f"[❌ DB verification failed] API response error: {verify_response.text}")
                    except Exception as e:
                        print(f"[❌ DB verification failed] exception: {e}")
                    
                    return f"✅ Sender name set to '{setting_value}'! 👤"
                else:
                    response_data = response.json() if response.content else {}
                    error_msg = response_data.get('message', 'Unknown error')
                    return f"❌ Failed to set sender name. Error: {error_msg}"
                    
            else:
                return f"❓ Unsupported setting type: {setting_type}"
                
        except Exception as e:
            print(f"[❗Settings change error] {str(e)}")
            return f"❌ An error occurred while changing settings: {str(e)}"
    
    def _parse_mail_type_keywords(self, user_input):
        """Parse mail type keywords from user input"""
        try:
            user_input_lower = user_input.lower()
            
            # Inbox keywords
            if any(keyword in user_input_lower for keyword in ["받은 메일", "받은메일", "수신", "inbox", "받은"]):
                print(f"[📧 Type parsing] inbox only")
                return 'inbox'
            
            # Sent keywords
            elif any(keyword in user_input_lower for keyword in ["보낸 메일", "보낸메일", "발신", "sent", "보낸"]):
                print(f"[📧 Type parsing] sent only")
                return 'sent'
            
            print(f"[📧 Type parsing] all types")
            return None
            
        except Exception as e:
            print(f"[❗Type parsing error] {str(e)}")
            return None
    
    def _try_learned_pattern(self, user_email, user_input, app_password):
        """Try matching against learned patterns"""
        try:
            from models.tables import Chatbot
            
            # Fetch the user's learned commands from DB
            print(f"[🔍 DB query] searching learned commands for user '{user_email}'...")
            learned_commands = Chatbot.query.filter_by(user_email=user_email).all()
            
            print(f"[📊 DB result] {len(learned_commands)} learned commands found")
            if not learned_commands:
                print(f"[❌ No learning data] first-time command")
                return None
            
            # Print learned command list
            for i, cmd in enumerate(learned_commands, 1):
                print(f"[📝 Learned #{i}] '{cmd.command}' -> {cmd.intent} (use count: {cmd.use_count})")
            
            user_input_lower = user_input.lower()
            best_match = None
            best_similarity = 0.0
            
            print(f"[🔄 Similarity] comparing input command against each learned entry...")
            
            # Compare similarity with each learned command
            for i, learned in enumerate(learned_commands, 1):
                similarity = self._calculate_similarity_enhanced(user_input_lower, learned.command.lower())
                print(f"[📏 Similarity #{i}] '{learned.command}' vs '{user_input}' = {similarity:.3f} ({'✅ above threshold' if similarity > 0.75 else '❌ below threshold'})")
                
                if similarity > best_similarity and similarity > 0.75:  # 75% or higher
                    best_match = learned
                    best_similarity = similarity
            
            if best_match:
                print(f"[🎯 Best match] '{best_match.command}' (similarity: {best_similarity:.3f})")
                print(f"[📈 Usage stats] use count {best_match.use_count} -> {best_match.use_count + 1}")
                
                # Increment use count
                best_match.use_count += 1
                
                from models.db import db
                db.session.commit()
                
                # Execute with learned intent (including original input)
                print(f"[🚀 Running learned pattern] intent='{best_match.intent}', keywords={best_match.get_keywords_dict()}")
                return self._execute_learned_intent(best_match.intent, best_match.get_keywords_dict(), user_email, app_password, original_input=user_input)
            else:
                print(f"[❌ Match failed] no learned data with similarity >= 75% (best: {best_similarity:.3f})")
                
        except Exception as e:
            print(f"[❗ Learned pattern matching error] {str(e)}")
            
        return None
    
    def _calculate_similarity_enhanced(self, cmd1, cmd2):
        """Improved similarity calculation (keyword-based)"""
        
        # Define core keywords (based on 8 types)
        key_words = [
            # sender
            "교수님", "회사", "학과", "선생님", "교직원", "naver", "google", "microsoft",
            # date  
            "오늘", "어제", "이번주", "지난주", "이번달", "지난달", "최근",
            # tag
            "중요", "스팸", "보안", "대학교",
            # attachment
            "첨부파일", "이미지", "pdf", "문서", "파일", "사진",
            # action
            "검색", "보여줘", "찾아줘", "작성", "답장", "삭제", "요약", "써줘",
            # content
            "과제", "회의", "공지", "영수증", "비밀번호", "로그인", "알림", "메일", "이메일",
            # settings (newly added)
            "폰트", "글꼴", "크기", "설정", "바꿔", "바꿔줘", "변경", "수정", "조절", "적용",
            "테마", "다크모드", "라이트모드", "Gmail", "개수", "페이지"
        ]
        
        common_keywords = 0
        total_keywords = 0
        
        for keyword in key_words:
            in_cmd1 = keyword in cmd1
            in_cmd2 = keyword in cmd2
            
            if in_cmd1 or in_cmd2:
                total_keywords += 1
                if in_cmd1 and in_cmd2:
                    common_keywords += 1
        
        # Keyword-based similarity
        keyword_similarity = common_keywords / total_keywords if total_keywords > 0 else 0
        
        # Also consider existing word-based similarity
        word_similarity = self._calculate_word_similarity(cmd1, cmd2)
        
        # Average of the two similarities (keyword-based weighted higher)
        return keyword_similarity * 0.7 + word_similarity * 0.3
    
    def _calculate_word_similarity(self, cmd1, cmd2):
        """Word-based similarity calculation"""
        words1 = set(cmd1.split())
        words2 = set(cmd2.split())
        
        if not words1 and not words2:
            return 1.0
        
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        return len(intersection) / len(union) if union else 0.0
    
    def _execute_learned_intent(self, intent, keywords, user_email, app_password, original_input=None):
        """Execute learned intent"""
        
        print(f"[🎯 Running learned intent] intent='{intent}'")
        print(f"[🏷️ Keywords used] {keywords}")
        print(f"[📝 Original input] '{original_input}'")
        
        # Reuse existing handlers as-is
        if intent == "person_search":
            print(f"[👤 Running person search] extracting search target from keywords...")
            # Extract search target from keywords
            search_target = keywords.get('sender', '') or keywords.get('content', '')
            print(f"[🎯 Search target] '{search_target}'")
            if search_target:
                # Reuse existing function, passing the search target explicitly
                user_input_reconstructed = f"{search_target} 메일"
                print(f"[🔄 Reconstructed command] '{user_input_reconstructed}'")
                response = self._handle_person_search(user_input_reconstructed, user_email, app_password)
            else:
                print(f"[⚠️ No search target] running default person search")
                response = self._handle_person_search("", user_email, app_password)
                
        elif intent == "email_search":
            print(f"[🔍 Running general search] extracting search terms from keywords...")
            # General search
            search_keyword = keywords.get('content', '') or keywords.get('sender', '') or keywords.get('tag', '')
            print(f"[🎯 Search keyword] '{search_keyword}'")
            if search_keyword:
                user_input_reconstructed = f"{search_keyword} 검색"
                print(f"[🔄 Reconstructed command] '{user_input_reconstructed}'")
                response = self._handle_general_search(user_input_reconstructed, user_email, app_password)
            else:
                print(f"[⚠️ No search keyword] running default search")
                response = self._handle_general_search("", user_email, app_password)
                
        elif intent == "grammar_correction":
            print(f"[📝 Running grammar correction] providing default response")
            # Grammar correction - needs the original command, so give a default response
            response = self._handle_grammar_correction("")
            
        elif intent == "image_generation":
            print(f"[🎨 Running image generation] providing default response")
            response = self._handle_image_generation("")
            
        elif intent == "email_statistics":
            print(f"[📊 Running stats] generating stats from keywords")
            # Extract date info from keywords and generate stats
            date_keyword = keywords.get('date', '')
            if date_keyword:
                reconstructed_input = f"{date_keyword} 메일 몇 개"
                response = self._handle_email_statistics(reconstructed_input, user_email, app_password)
            else:
                response = self._handle_email_statistics("전체 통계", user_email, app_password)
            
        elif intent == "settings_control":
            print(f"[⚙️ Running settings change] using original command")
            # Use the original input as-is (no reconstruction)
            if original_input:
                response = self._handle_settings_control(original_input, user_email, "")
            else:
                # Default message if there is no original
                response = "Please enter the settings change command again."
            
        else:
            print(f"[❌ Unknown intent] cannot handle '{intent}'")
            response = "Unable to run the learned pattern."
        
        print(f"[✅ Learned pattern run complete] response generated")
        
        return {
            "response": response,
            "action": intent,
            "confidence": 1.0,  # learned patterns have high confidence
            "detected_intent": intent,
            "detection_method": "learned_pattern"
        }
    
    def _auto_save_learned_command(self, user_email, command, intent_result, response):
        """Automatically save Qwen analysis results as learning data"""
        try:
            from models.tables import Chatbot
            from models.db import db
            import json
            
            print(f"[💾 Auto-save] command: '{command}'")
            print(f"[💾 Auto-save] intent: {intent_result['action']} (confidence: {intent_result['confidence']:.3f})")
            
            # Check whether the same command already exists
            existing = Chatbot.query.filter_by(
                user_email=user_email,
                command=command
            ).first()
            
            if existing:
                print(f"[⚠️ Auto-save] command already exists - updating")
                existing.intent = intent_result['action']
                existing.use_count += 1
                existing.keywords = json.dumps(self._extract_keywords_from_command(command), ensure_ascii=False)
                # Removed because the Chatbot model has no response field
            else:
                print(f"[✅ Auto-save] new command - adding")
                new_command = Chatbot(
                    user_email=user_email,
                    command=command,
                    intent=intent_result['action'],
                    keywords=json.dumps(self._extract_keywords_from_command(command), ensure_ascii=False),
                    use_count=1
                )
                db.session.add(new_command)
            
            db.session.commit()
            print(f"[✅ Auto-save] DB save complete")
            
        except Exception as e:
            print(f"[❗ Auto-save error] {str(e)}")
            try:
                db.session.rollback()
            except:
                pass

    def _save_learned_command(self, user_email, command, intent, response):
        """Save AI-processed results as learning data"""
        try:
            from models.tables import Chatbot
            from models.db import db
            import json
            
            print(f"[🔍 Keyword extraction] extracting 6 keyword types from command...")
            # Extract keywords
            keywords = self._extract_keywords_from_command(command)
            print(f"[📝 Extracted keywords] {keywords}")
            
            print(f"[🔍 Duplicate check] checking existing learning data...")
            # Check whether the same command already exists (avoid duplicates)
            existing = Chatbot.query.filter_by(
                user_email=user_email,
                command=command
            ).first()
            
            if existing:
                # Only increment use count for the existing command
                print(f"[🔄 Duplicate found] updating existing data")
                print(f"[📊 Use count] {existing.use_count} → {existing.use_count + 1}")
                existing.use_count += 1
                print(f"[✅ Existing learning data updated]")
            else:
                # Save new learning data
                print(f"[💾 New learning data] saving as a new pattern")
                learned_cmd = Chatbot(
                    user_email=user_email,
                    command=command,
                    intent=intent
                )
                learned_cmd.set_keywords_dict(keywords)
                
                db.session.add(learned_cmd)
                print(f"[✨ New learned pattern saved] command: '{command}'")
                print(f"[🎯 Saved intent] {intent}")
                print(f"[🏷️ Saved keywords] {keywords}")
                print(f"[🚀 Faster from now on] identical/similar commands will be handled within 0.05s!")
            
            db.session.commit()
            print(f"[💾 DB save complete] the learning system just got smarter!")
            
        except Exception as e:
            print(f"[❗ Learning save error] {str(e)}")
    
    def _extract_keywords_from_command(self, command):
        """Extract 6 keyword types from a command"""
        keywords = {}
        command_lower = command.lower()
        
        # Check each of the 7 keyword types
        keyword_types = {
            'sender': ['교수님', '회사', '학과', 'naver', 'google', 'microsoft', '선생님', '교직원'],
            'date': ['오늘', '어제', '이번주', '지난주', '이번달', '지난달', '최근'],
            'tag': ['중요메일', '스팸', '보안경고', '회사', '대학교', '중요', '보안', '받은메일', '보낸메일', '받은', '보낸'],
            'attachment': ['첨부파일', '이미지', 'pdf', '문서', '파일', '사진', '동영상'],
            'action': ['검색', '보여줘', '찾아줘', '작성', '답장', '삭제', '요약', '써줘', '몇개', '개수', '통계', '개만', '개까지', '설정', '변경', '바꿔'],
            'content': ['과제', '회의', '공지', '영수증', '비밀번호', '로그인', '알림', '메일', '이메일', '프로젝트', '보고서'],
            'setting': ['다크모드', '라이트모드', '테마', '폰트', '크기', 'gmail', '페이지', '표시', '보내는', '이름']
        }
        
        for keyword_type, keyword_list in keyword_types.items():
            for keyword in keyword_list:
                if keyword in command_lower:
                    keywords[keyword_type] = keyword
                    break
        
        return keywords
    
