# services/attachment_service.py - attachment processing service

import os
import io
import tempfile
import hashlib
from pathlib import Path
import numpy as np

#0824 modified
from ai.llm import genie_summarize_document
from ai.llm_provider import LLMUnavailableError, get_llm_router
from ai.prompt_templates import build_document_summary_messages
#0824 end

# Optional imports - disable features for missing libraries
try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False
    print("[⚠️ PIL/Pillow not installed - image processing disabled]")

try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    PDFPLUMBER_AVAILABLE = False
    print("[⚠️ pdfplumber not installed - PDF processing disabled]")

try:
    import PyPDF2
    PYPDF2_AVAILABLE = True
except ImportError:
    PYPDF2_AVAILABLE = False
    print("[⚠️ PyPDF2 not installed - PDF fallback processing disabled]")

try:
    from docx import Document
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False
    print("[⚠️ python-docx not installed - Word document processing disabled]")

try:
    from pptx import Presentation
    PPTX_AVAILABLE = True
except ImportError:
    PPTX_AVAILABLE = False
    print("[⚠️ python-pptx not installed - PowerPoint processing disabled]")

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False
    print("[⚠️ pandas not installed - Excel processing disabled]")

try:
    from pdf2image import convert_from_bytes
    PDF2IMAGE_AVAILABLE = True
except ImportError:
    PDF2IMAGE_AVAILABLE = False
    print("[⚠️ pdf2image not installed - PDF OCR processing disabled]")

from services.attachment.vision import AttachmentVisionMixin
from services.attachment.extractors import DocumentExtractorMixin

class AttachmentService(AttachmentVisionMixin, DocumentExtractorMixin):
    def __init__(self, config, ai_models):
        self.config = config
        self.ai_models = ai_models
        self.attachment_cache = {}
        
        # Check available features
        self.features = {
            'image_processing': PIL_AVAILABLE,
            'pdf_processing': PDFPLUMBER_AVAILABLE or PYPDF2_AVAILABLE,
            'docx_processing': DOCX_AVAILABLE,
            'pptx_processing': PPTX_AVAILABLE,
            'xlsx_processing': PANDAS_AVAILABLE,
            'pdf_ocr': PDF2IMAGE_AVAILABLE,
            'yolo': hasattr(ai_models, 'load_yolo_model'),
            'ocr': hasattr(ai_models, 'load_ocr_model')
        }
        
        print(f"[📎 Attachment service initialized] available features: {sum(self.features.values())}/{len(self.features)}")
    
    def process_email_attachments(self, email_message, email_subject, email_id):
        """Extract and process attachments from an email (with caching)"""
        cache_key = f"email_{email_id}"
        
        # Check cache
        if cache_key in self.attachment_cache:
            print(f"[📎 Using cache] {email_subject[:30]}...")
            return self.attachment_cache[cache_key]
        
        attachments = []
        print(f"[📎 Processing new attachments] {email_subject[:30]}...")
        
        try:
            for part in email_message.walk():
                if part.get_content_disposition() == 'attachment':
                    attachment_info = self._process_single_attachment(part, email_subject)
                    if attachment_info:
                        attachments.append(attachment_info)
        except Exception as e:
            print(f"[❗Attachment walk error] {str(e)}")
        
        # Save to cache
        self.attachment_cache[cache_key] = attachments
        self._manage_cache_size()
        
        print(f"[✅ Attachment processing complete] {len(attachments)} processed")
        return attachments
    
    def _process_single_attachment(self, part, email_subject):
        """Process a single attachment"""
        try:
            filename = self._decode_filename(part.get_filename())
            if not filename:
                return None
            
            attachment_data = part.get_payload(decode=True)
            if not attachment_data:
                return None
            
            file_ext = Path(filename).suffix.lower()
            mime_type = part.get_content_type()
            
            attachment_info = {
                'filename': filename,
                'size': len(attachment_data),
                'mime_type': mime_type,
                'extension': file_ext
            }
            
            # Handle by file type
            if file_ext in {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp'}:
                attachment_info.update(self._process_image(attachment_data, filename))
            elif file_ext == '.pdf' or 'pdf' in mime_type:
                attachment_info.update(self._process_pdf(attachment_data, filename))
            elif file_ext == '.docx' or 'wordprocessingml' in mime_type:
                attachment_info.update(self._process_docx(attachment_data, filename))
            elif file_ext == '.pptx' or 'presentationml' in mime_type:
                attachment_info.update(self._process_pptx(attachment_data, filename))
            elif file_ext in ['.xlsx', '.xls'] or 'spreadsheetml' in mime_type:
                attachment_info.update(self._process_xlsx(attachment_data, filename))
            else:
                attachment_info.update({'type': 'other', 'processing_method': 'metadata_only'})
            
            return attachment_info
            
        except Exception as e:
            print(f"[❗Attachment processing error] {filename if 'filename' in locals() else 'Unknown'}: {str(e)}")
            return None
    
    def _decode_filename(self, filename):
        """Decode filename"""
        if not filename:
            return None
        
        try:
            from email.header import decode_header
            decoded_parts = decode_header(filename)
            if decoded_parts and decoded_parts[0]:
                decoded_filename = decoded_parts[0]
                if isinstance(decoded_filename[0], bytes):
                    return decoded_filename[0].decode(decoded_filename[1] or 'utf-8')
                else:
                    return decoded_filename[0]
        except:
            pass
        
        return filename
    

    def _summarize_document(self, text, filename, file_type):
        """Generate document summary via LLMRouter (Genie NPU / local runtimes), then HF fallback."""
        snippet = (text or "")[:1200].strip()
        if snippet:
            try:
                router = get_llm_router()
                resp = router.chat(
                    build_document_summary_messages(snippet, filename, file_type),
                    temperature=0.2,
                    max_tokens=150,
                )
                if resp.text:
                    print(f"[✅ {resp.provider}] Document summary generated ({resp.model})")
                    return resp.text
            except LLMUnavailableError:
                pass
            except Exception as re_exc:
                print(f"[⚠️ LLMRouter document summary failed] {re_exc}")

        try:
            # Legacy NPU (Genie) path
            print("Document summary via NPU succeeded ")
            return genie_summarize_document(text, filename, file_type, max_words=25, max_chars=800)
        except Exception as ge:
            print(f"[⚠️ Genie summary failed] {ge}")


        
        try:
            if len(text) > 600:
                text = text[:600]
            
            # Try summarizing with Qwen model
            if self.ai_models.load_qwen_model():
                try:
                    prompt = f"""<|im_start|>system
You are a document summarization expert.
<|im_end|>
<|im_start|>user
Below is the content of the file '{filename}'. Please summarize this document.

File type: {file_type}
Content:
{text}

Summary guidelines:
1. Summarize the main content in 3-5 points
2. Include key keywords and figures
3. Keep it concise, within 150 characters
4. Respond in English

Summary:
<|im_end|>
<|im_start|>assistant
"""
                    
                    inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt").to(self.ai_models.qwen_model.device)
                    
                    import torch
                    with torch.no_grad():
                        outputs = self.ai_models.qwen_model.generate(
                            **inputs,
                            max_new_tokens=150,
                            temperature=0.3,
                            do_sample=True,
                            top_p=0.9,
                            eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id,
                            pad_token_id=self.ai_models.qwen_tokenizer.pad_token_id
                        )
                    
                    generated_text = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
                    
                    # Take only the text after "assistant"
                    if "assistant" in generated_text:
                        summary = generated_text.split("assistant")[-1].strip()
                    else:
                        summary = generated_text[len(prompt):].strip()
                    
                    return summary if summary else text[:200] + "..."
                    
                except Exception as e:
                    print(f"[⚠️ Qwen document summary failed] {str(e)}")
            
            # Fall back to a simple summary if Qwen fails
            sentences = text.split('.')
            important_sentences = [s.strip() for s in sentences[:3] if len(s.strip()) > 10]
            return '. '.join(important_sentences) + '.' if important_sentences else text[:200] + "..."
                
        except Exception as e:
            print(f"[⚠️ Document summary error] {str(e)}")
            return text[:200] + "..." if len(text) > 200 else text
      
    
    def _manage_cache_size(self):
        """Manage cache size"""
        if len(self.attachment_cache) > self.config.MAX_CACHE_SIZE:
            oldest_key = next(iter(self.attachment_cache))
            del self.attachment_cache[oldest_key]
            print(f"[🗑️ Cache cleanup] removing oldest entry: {oldest_key}")
    
    def generate_attachment_summary(self, attachments):
        """Generate attachment summary"""
        if not attachments:
            return ""
        
        total_files = len(attachments)
        
        # Classify by file type
        images = [att for att in attachments if att.get('type') == 'image']
        documents = [att for att in attachments if att.get('type', '').startswith('document_')]
        others = [att for att in attachments if att.get('type') not in ['image'] and not att.get('type', '').startswith('document_')]
        
        summary_parts = []
        
        if images:
            total_objects = sum(att.get('object_count', 0) for att in images)
            ocr_texts = [att for att in images if att.get('ocr_success')]
            
            if total_objects > 0:
                summary_parts.append(f"{len(images)} images ({total_objects} objects)")
            else:
                summary_parts.append(f"{len(images)} images")
                
            if ocr_texts:
                summary_parts.append(f"{len(ocr_texts)} text extractions")
        
        if documents:
            doc_types = {}
            successful_extractions = 0
            
            for doc in documents:
                doc_type = doc.get('type', '').replace('document_', '')
                doc_types[doc_type] = doc_types.get(doc_type, 0) + 1
                
                if doc.get('extraction_success'):
                    successful_extractions += 1
            
            for doc_type, count in doc_types.items():
                type_names = {
                    'pdf': 'PDF', 
                    'word': 'Word', 
                    'presentation': 'PPT', 
                    'spreadsheet': 'Excel'
                }
                type_name = type_names.get(doc_type, doc_type.upper())
                summary_parts.append(f"{count} {type_name}")
            
            if successful_extractions > 0:
                summary_parts.append(f"{successful_extractions} summarizable")
        
        if others:
            summary_parts.append(f"{len(others)} other")
        
        if summary_parts:
            return f"📎 {total_files} files: " + ", ".join(summary_parts)
        else:
            return f"📎 {total_files} files"
    
    def clear_cache(self):
        """Clear cache"""
        cache_count = len(self.attachment_cache)
        self.attachment_cache.clear()
        return cache_count
    
    def get_available_features(self):
        """Return list of available features"""
        return self.features
