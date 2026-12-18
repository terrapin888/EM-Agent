"""Document text extractors (PDF, DOCX, PPTX, XLSX) for AttachmentService."""

import io
import os
import tempfile

try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    PDFPLUMBER_AVAILABLE = False

try:
    import PyPDF2
    PYPDF2_AVAILABLE = True
except ImportError:
    PYPDF2_AVAILABLE = False

try:
    from docx import Document
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

try:
    from pptx import Presentation
    PPTX_AVAILABLE = True
except ImportError:
    PPTX_AVAILABLE = False

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False

try:
    from pdf2image import convert_from_bytes
    PDF2IMAGE_AVAILABLE = True
except ImportError:
    PDF2IMAGE_AVAILABLE = False


class DocumentExtractorMixin:
    def _process_pdf(self, attachment_data, filename):
        """Process PDF"""
        if not PDFPLUMBER_AVAILABLE and not PYPDF2_AVAILABLE:
            return {'type': 'document_pdf', 'error': 'PDF libraries not available', 'extraction_success': False}
        
        try:
            # Try extracting text with pdfplumber
            if PDFPLUMBER_AVAILABLE:
                with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as temp_file:
                    temp_file.write(attachment_data)
                    temp_file_path = temp_file.name
                
                try:
                    with pdfplumber.open(temp_file_path) as pdf:
                        text = ""
                        for page_num, page in enumerate(pdf.pages):
                            page_text = page.extract_text()
                            if page_text:
                                text += f"\n=== Page {page_num + 1} ===\n{page_text}\n"
                    
                    if text.strip():
                        result = {
                            'type': 'document_pdf',
                            'extracted_text': text.strip(),
                            'extraction_success': True,
                            'extraction_method': 'pdfplumber',
                            'pages': len(pdf.pages)
                        }
                        
                        # Generate document summary
                        result['document_summary'] = self._summarize_document(
                            text, filename, 'PDF report'
                        )
                        
                        return result
                        
                except Exception as e:
                    print(f"[⚠️ pdfplumber failed] {str(e)}")
                finally:
                    try:
                        os.unlink(temp_file_path)
                    except:
                        pass
            
            # Retry with PyPDF2
            if PYPDF2_AVAILABLE:
                return self._process_pdf_fallback(attachment_data, filename)
            
            return {'type': 'document_pdf', 'extraction_success': False, 'error': 'No PDF library available'}
            
        except Exception as e:
            print(f"[❗PDF processing error] {str(e)}")
            return {'type': 'document_pdf', 'error': str(e), 'extraction_success': False}
    
    def _process_pdf_fallback(self, attachment_data, filename):
        """PDF fallback processing (PyPDF2)"""
        try:
            with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as temp_file:
                temp_file.write(attachment_data)
                temp_file_path = temp_file.name
            
            with open(temp_file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                text = ""
                for page_num, page in enumerate(pdf_reader.pages):
                    page_text = page.extract_text()
                    if page_text:
                        text += f"\n=== Page {page_num + 1} ===\n{page_text}\n"
            
            if text.strip():
                result = {
                    'type': 'document_pdf',
                    'extracted_text': text.strip(),
                    'extraction_success': True,
                    'extraction_method': 'pypdf2',
                    'pages': len(pdf_reader.pages)
                }
                
                result['document_summary'] = self._summarize_document(
                    text, filename, 'PDF report'
                )
                
                return result
            
            return {'type': 'document_pdf', 'extraction_success': False}
            
        except Exception as e:
            return {'type': 'document_pdf', 'error': str(e), 'extraction_success': False}
        finally:
            try:
                os.unlink(temp_file_path)
            except:
                pass
    
    def _process_docx(self, attachment_data, filename):
        """Process Word document"""
        if not DOCX_AVAILABLE:
            return {'type': 'document_word', 'error': 'python-docx not available', 'extraction_success': False}
        
        try:
            with tempfile.NamedTemporaryFile(suffix='.docx', delete=False) as temp_file:
                temp_file.write(attachment_data)
                temp_file_path = temp_file.name
            
            doc = Document(temp_file_path)
            
            text = ""
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    text += paragraph.text + "\n"
            
            # Also extract table contents
            for table in doc.tables:
                text += "\n=== Table data ===\n"
                for row in table.rows:
                    row_text = []
                    for cell in row.cells:
                        if cell.text.strip():
                            row_text.append(cell.text.strip())
                    if row_text:
                        text += " | ".join(row_text) + "\n"
            
            if text.strip():
                result = {
                    'type': 'document_word',
                    'extracted_text': text.strip(),
                    'extraction_success': True,
                    'paragraphs': len(doc.paragraphs),
                    'tables': len(doc.tables)
                }
                
                result['document_summary'] = self._summarize_document(
                    text, filename, 'Word document'
                )
                
                return result
            
            return {'type': 'document_word', 'extraction_success': False}
            
        except Exception as e:
            return {'type': 'document_word', 'error': str(e), 'extraction_success': False}
        finally:
            try:
                os.unlink(temp_file_path)
            except:
                pass
    
    def _process_pptx(self, attachment_data, filename):
        """Process PowerPoint"""
        if not PPTX_AVAILABLE:
            return {'type': 'document_presentation', 'error': 'python-pptx not available', 'extraction_success': False}
        
        try:
            with tempfile.NamedTemporaryFile(suffix='.pptx', delete=False) as temp_file:
                temp_file.write(attachment_data)
                temp_file_path = temp_file.name
            
            prs = Presentation(temp_file_path)
            
            text = ""
            for slide_num, slide in enumerate(prs.slides):
                text += f"\n=== Slide {slide_num + 1} ===\n"
                
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        text += shape.text + "\n"
                    
                    if hasattr(shape, 'has_table') and shape.has_table:
                        text += "\n--- Table ---\n"
                        table = shape.table
                        for row in table.rows:
                            row_text = []
                            for cell in row.cells:
                                if cell.text.strip():
                                    row_text.append(cell.text.strip())
                            if row_text:
                                text += " | ".join(row_text) + "\n"
            
            if text.strip():
                result = {
                    'type': 'document_presentation',
                    'extracted_text': text.strip(),
                    'extraction_success': True,
                    'slides': len(prs.slides)
                }
                
                result['document_summary'] = self._summarize_document(
                    text, filename, 'PowerPoint presentation'
                )
                
                return result
            
            return {'type': 'document_presentation', 'extraction_success': False}
            
        except Exception as e:
            return {'type': 'document_presentation', 'error': str(e), 'extraction_success': False}
        finally:
            try:
                os.unlink(temp_file_path)
            except:
                pass
    
    def _process_xlsx(self, attachment_data, filename):
        """Process Excel"""
        if not PANDAS_AVAILABLE:
            return {'type': 'document_spreadsheet', 'error': 'pandas not available', 'extraction_success': False}
        
        try:
            with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as temp_file:
                temp_file.write(attachment_data)
                temp_file_path = temp_file.name
            
            xl_file = pd.ExcelFile(temp_file_path)
            
            text = ""
            total_rows = 0
            
            for sheet_name in xl_file.sheet_names:
                df = pd.read_excel(temp_file_path, sheet_name=sheet_name)
                
                if not df.empty:
                    text += f"\n=== Sheet: {sheet_name} ===\n"
                    text += "Columns: " + " | ".join(str(col) for col in df.columns) + "\n\n"
                    
                    for idx, row in df.head(20).iterrows():
                        row_text = []
                        for value in row:
                            if pd.notna(value):
                                row_text.append(str(value))
                            else:
                                row_text.append("")
                        text += " | ".join(row_text) + "\n"
                    
                    total_rows += len(df)
                    
                    if len(df) > 20:
                        text += f"... (showing first 20 of {len(df)} rows)\n"
            
            if text.strip():
                result = {
                    'type': 'document_spreadsheet',
                    'extracted_text': text.strip(),
                    'extraction_success': True,
                    'sheets': len(xl_file.sheet_names),
                    'total_rows': total_rows
                }
                
                result['document_summary'] = self._summarize_document(
                    text, filename, 'Excel spreadsheet'
                )
                
                return result
            
            return {'type': 'document_spreadsheet', 'extraction_success': False}
            
        except Exception as e:
            return {'type': 'document_spreadsheet', 'error': str(e), 'extraction_success': False}
        finally:
            try:
                os.unlink(temp_file_path)
            except:
                pass
    
#     def _summarize_document(self, text, filename, file_type):
#         """Generate document summary (uses Qwen 1.5-1.8B model)"""
#         try:
#             if len(text) > 600:
#                 text = text[:600]
            
#             # Try summarizing with Qwen model
#             if self.ai_models.load_qwen_model():
#                 try:
#                     prompt = f"""<|im_start|>system
# You are a document summarization expert.
# <|im_end|>
# <|im_start|>user
# Below is the content of the file '{filename}'. Please summarize this document.

# File type: {file_type}
# Content:
# {text}

# Summary guidelines:
# 1. Summarize the main content in 3-5 points
# 2. Include key keywords and figures
# 3. Keep it concise, within 150 characters
# 4. Respond in English

# Summary:
# <|im_end|>
# <|im_start|>assistant
# """
                    
#                     inputs = self.ai_models.qwen_tokenizer(prompt, return_tensors="pt").to(self.ai_models.qwen_model.device)
                    
#                     import torch
#                     with torch.no_grad():
#                         outputs = self.ai_models.qwen_model.generate(
#                             **inputs,
#                             max_new_tokens=150,
#                             temperature=0.3,
#                             do_sample=True,
#                             top_p=0.9,
#                             eos_token_id=self.ai_models.qwen_tokenizer.eos_token_id,
#                             pad_token_id=self.ai_models.qwen_tokenizer.pad_token_id
#                         )
                    
#                     generated_text = self.ai_models.qwen_tokenizer.decode(outputs[0], skip_special_tokens=True)
                    
#                     # Take only the text after "assistant"
#                     if "assistant" in generated_text:
#                         summary = generated_text.split("assistant")[-1].strip()
#                     else:
#                         summary = generated_text[len(prompt):].strip()
                    
#                     return summary if summary else text[:200] + "..."
                    
#                 except Exception as e:
#                     print(f"[⚠️ Qwen document summary failed] {str(e)}")
            
#             # Fall back to a simple summary if Qwen fails
#             sentences = text.split('.')
#             important_sentences = [s.strip() for s in sentences[:3] if len(s.strip()) > 10]
#             return '. '.join(important_sentences) + '.' if important_sentences else text[:200] + "..."
                
#         except Exception as e:
#             print(f"[⚠️ Document summary error] {str(e)}")
#             return text[:200] + "..." if len(text) > 200 else text

    #0824 modified
     
