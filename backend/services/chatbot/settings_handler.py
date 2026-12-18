"""ChatbotSettingsMixin extracted from chatbot_service.py."""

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


class ChatbotSettingsMixin:
    def _extract_settings_with_keywords(self, user_input):
        """Extract settings values based on keywords"""
        try:
            print(f"[🔍 Keyword settings extraction] input: '{user_input}'")
            
            user_lower = user_input.lower()
            
            # Detect theme setting
            if any(keyword in user_lower for keyword in ['dark mode', 'dark', 'darker']):
                return 'theme', 'dark'
            elif any(keyword in user_lower for keyword in ['light mode', 'light', 'brighter', 'default']):
                return 'theme', 'light'
            elif any(keyword in user_lower for keyword in ['automatic', 'auto', 'system']):
                return 'theme', 'auto'
            
            # Detect font size setting
            if any(keyword in user_lower for keyword in ['font', 'text', 'size']):
                import re
                # Extract number
                numbers = re.findall(r'\d+', user_input)
                if numbers:
                    size = int(numbers[0])
                    if 10 <= size <= 22:  # valid font size range
                        return 'fontSize', f'{size}px'
            
            # Detect font family setting
            font_keywords = ['arial', 'helvetica', 'nanumgothic', 'malgun', 'times', 'gungsuh']
            for font in font_keywords:
                if font in user_lower:
                    return 'fontFamily', font
            
            # Gmail fetch count setting
            if any(keyword in user_lower for keyword in ['gmail', 'fetch', 'count']):
                import re
                numbers = re.findall(r'\d+', user_input)
                if numbers:
                    count = int(numbers[0])
                    if 10 <= count <= 100:  # valid range
                        return 'gmailFetchCount', str(count)
            
            # Items per page setting
            if any(keyword in user_lower for keyword in ['page', 'list', 'items', 'count', 'show', 'display']):
                import re
                numbers = re.findall(r'\d+', user_input)
                if numbers:
                    count = int(numbers[0])
                    if 5 <= count <= 50:  # valid range
                        return 'itemsPerPage', str(count)
            
            # Sender name setting - more precise pattern matching
            sender_keywords = ['sender', 'from name', 'display name', 'sender name']
            name_keywords = ['name']
            action_keywords = ['change', 'set', 'update', 'edit', 'switch', 'rename']
            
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
                return "❓ Could not understand the settings request. Please try again.\n\nExamples: 'Font size 18', 'Switch to dark mode', 'Use Arial font'"
            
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
                    "MalgunGothic": "Malgun Gothic",
                    "Dotum": "Dotum",
                    "Gulim": "Gulim",
                    "Batang": "Batang",
                    "Gungsuh": "Gungsuh",
                    "Times": "Times New Roman",
                    "Helvetica": "Helvetica",
                    "Verdana": "Verdana", 
                    "Georgia": "Georgia",
                    "Courier": "Courier New",
                    "SystemDefault": "system"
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
