"""ChatbotLearningMixin extracted from chatbot_service.py."""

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


class ChatbotLearningMixin:
    def _try_learned_pattern(self, user_email, user_input, app_password):
        """Try matching against learned patterns"""
        try:
            from db.tables import Chatbot
            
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
                
                from db.database import db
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
            "professor", "company", "department", "teacher", "staff", "naver", "google", "microsoft",
            # date  
            "today", "yesterday", "this week", "last week", "this month", "last month", "recent",
            # tag
            "important", "spam", "security", "university",
            # attachment
            "attachment", "image", "pdf", "document", "file", "photo",
            # action
            "search", "show", "find", "write", "reply", "delete", "summary", "compose",
            # content
            "assignment", "meeting", "notice", "receipt", "password", "login", "alert", "mail", "email",
            # settings (newly added)
            "font", "typeface", "size", "setting", "change", "switch", "update", "edit", "adjust", "apply",
            "theme", "dark mode", "light mode", "Gmail", "count", "page"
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
                user_input_reconstructed = f"mail from {search_target}"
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
                user_input_reconstructed = f"search {search_keyword}"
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
                reconstructed_input = f"how many mails {date_keyword}"
                response = self._handle_email_statistics(reconstructed_input, user_email, app_password)
            else:
                response = self._handle_email_statistics("overall statistics", user_email, app_password)
            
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
            from db.tables import Chatbot
            from db.database import db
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
            from db.tables import Chatbot
            from db.database import db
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
            'sender': ['professor', 'company', 'department', 'naver', 'google', 'microsoft', 'teacher', 'staff'],
            'date': ['today', 'yesterday', 'this week', 'last week', 'this month', 'last month', 'recent'],
            'tag': ['important mail', 'spam', 'security alert', 'company', 'university', 'important', 'security', 'inbox', 'sent mail', 'received', 'sent'],
            'attachment': ['attachment', 'image', 'pdf', 'document', 'file', 'photo', 'video'],
            'action': ['search', 'show', 'find', 'write', 'reply', 'delete', 'summary', 'compose', 'how many', 'count', 'statistics', 'only', 'up to', 'setting', 'change', 'switch'],
            'content': ['assignment', 'meeting', 'notice', 'receipt', 'password', 'login', 'alert', 'mail', 'email', 'project', 'report'],
            'setting': ['dark mode', 'light mode', 'theme', 'font', 'size', 'gmail', 'page', 'display', 'sender', 'name']
        }
        
        for keyword_type, keyword_list in keyword_types.items():
            for keyword in keyword_list:
                if keyword in command_lower:
                    keywords[keyword_type] = keyword
                    break
        
        return keywords
