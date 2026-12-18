"""Image, YOLO object detection, and OCR helpers for AttachmentService."""

import io
import numpy as np

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


class AttachmentVisionMixin:
    def _process_image(self, attachment_data, filename):
        """Process image (YOLO + OCR)"""
        try:
            if not PIL_AVAILABLE:
                return {'type': 'image', 'error': 'PIL not available', 'processing_method': 'disabled'}
            
            # YOLO object detection (ONNX first, PyTorch fallback)
            yolo_detections = []
            if self.features['yolo']:
                # Try ONNX YOLO
                if hasattr(self.ai_models, 'yolo_onnx_session') and self.ai_models.yolo_onnx_session:
                    print("[🚀 YOLO ONNX] starting object detection...")
                    yolo_detections = self._yolo_detect_objects_onnx(attachment_data)
                # PyTorch YOLO fallback
                elif self.ai_models.load_yolo_model():
                    print("[🚀 YOLO PyTorch] starting object detection (fallback)...")
                    yolo_detections = self._yolo_detect_objects(attachment_data)
            
            # OCR text extraction
            ocr_result = {'text': '', 'success': False}
            print(f"[🔍 OCR check] features['ocr']: {self.features['ocr']}")
            if self.features['ocr'] and self.ai_models.load_ocr_model():
                print(f"[🔍 OCR start] {filename}")
                ocr_result = self._extract_text_with_ocr(attachment_data, filename)
                print(f"[🔍 OCR result] success: {ocr_result.get('success')}, text length: {len(ocr_result.get('text', ''))}")
            else:
                print(f"[⚠️ OCR skipped] features['ocr']: {self.features['ocr']}")
            
            result = {
                'type': 'image',
                'yolo_detections': yolo_detections,
                'detected_objects': [det['class'] for det in yolo_detections],
                'object_count': len(yolo_detections),
                'extracted_text': ocr_result.get('text', ''),
                'ocr_success': ocr_result.get('success', False),
                'processing_method': f"YOLO({len(yolo_detections)}) + OCR({ocr_result.get('success', False)})"
            }
            
            # Generate text summary
            if ocr_result.get('success') and ocr_result.get('text'):
                result['text_summary'] = self._summarize_document(
                    ocr_result['text'], filename, 'image_with_text'
                )
            
            return result
            
        except Exception as e:
            print(f"[❗Image processing error] {str(e)}")
            return {'type': 'image', 'error': str(e), 'processing_method': 'failed'}
    
    def _yolo_detect_objects(self, image_data):
        """YOLO object detection"""
        try:
            if not PIL_AVAILABLE:
                return []
            
            # Load and preprocess image
            image = Image.open(io.BytesIO(image_data))
            
            # RGBA -> RGB conversion
            if image.mode in ['RGBA', 'LA']:
                rgb_image = Image.new('RGB', image.size, (255, 255, 255))
                rgb_image.paste(image, mask=image.split()[-1] if image.mode == 'RGBA' else None)
                image = rgb_image
            elif image.mode != 'RGB':
                image = image.convert('RGB')
            
            image_np = np.array(image)
            
            # YOLO inference
            results = self.ai_models.yolo_model(image_np, conf=0.5)
            
            detections = []
            if len(results) > 0 and results[0].boxes is not None:
                boxes = results[0].boxes
                for i in range(len(boxes)):
                    conf = float(boxes.conf[i].cpu().numpy())
                    cls = int(boxes.cls[i].cpu().numpy())
                    class_name = self.ai_models.yolo_model.names[cls]
                    
                    detections.append({
                        'class': class_name,
                        'confidence': conf,
                        'class_id': cls
                    })
            
            return detections
            
        except Exception as e:
            print(f"[❗YOLO processing error] {str(e)}")
            return []
    
    def _yolo_detect_objects_onnx(self, image_data):
        """YOLO ONNX object detection"""
        try:
            if not PIL_AVAILABLE:
                return []
            
            # Load and preprocess image
            image = Image.open(io.BytesIO(image_data))
            
            # RGBA -> RGB conversion
            if image.mode in ['RGBA', 'LA']:
                rgb_image = Image.new('RGB', image.size, (255, 255, 255))
                rgb_image.paste(image, mask=image.split()[-1] if image.mode == 'RGBA' else None)
                image = rgb_image
            elif image.mode != 'RGB':
                image = image.convert('RGB')
            
            image_np = np.array(image)
            
            # YOLO ONNX inference
            detections = self.ai_models.detect_objects_with_yolo_onnx(image_np)
            
            # Drop bbox info and convert to the format used by attachment_service
            simplified_detections = []
            for det in detections:
                simplified_detections.append({
                    'class': det['class'],
                    'confidence': det['confidence'],
                    'class_id': det['class_id']
                })
            
            return simplified_detections
            
        except Exception as e:
            print(f"[❗YOLO ONNX processing error] {str(e)}")
            return []
    
    def _extract_text_with_ocr(self, attachment_data, filename):
        """OCR text extraction"""
        try:
            if not PIL_AVAILABLE:
                print(f"[❗OCR] PIL unavailable")
                return {'text': '', 'success': False, 'error': 'PIL not available'}
            
            print(f"[🔍 OCR start] filename: {filename}, data size: {len(attachment_data)} bytes")
            
            image = Image.open(io.BytesIO(attachment_data))
            print(f"[🔍 OCR] original image mode: {image.mode}, size: {image.size}")
            
            # Image preprocessing
            if image.mode in ['RGBA', 'LA']:
                print(f"[🔍 OCR] image mode conversion: {image.mode} -> RGB")
                rgb_image = Image.new('RGB', image.size, (255, 255, 255))
                rgb_image.paste(image, mask=image.split()[-1] if image.mode == 'RGBA' else None)
                image = rgb_image
            elif image.mode != 'RGB':
                print(f"[🔍 OCR] image mode conversion: {image.mode} -> RGB")
                image = image.convert('RGB')
            
            print(f"[🔍 OCR] final image mode: {image.mode}, size: {image.size}")
            image_np = np.array(image)
            print(f"[🔍 OCR] numpy array shape: {image_np.shape}, dtype: {image_np.dtype}")
            
            # Run OCR (ONNX first, EasyOCR API fallback)
            result = None
            
            # NPU first, ONNX fallback (extract_text_from_image_onnx handles NPU-first internally)
            if ((hasattr(self.ai_models, 'npu_detector_session') and self.ai_models.npu_detector_session and
                 hasattr(self.ai_models, 'npu_recognizer_session') and self.ai_models.npu_recognizer_session) or
                (hasattr(self.ai_models, 'easyocr_detector_session') and self.ai_models.easyocr_detector_session and
                 hasattr(self.ai_models, 'easyocr_recognizer_session') and self.ai_models.easyocr_recognizer_session)):
                print(f"[🚀 OCR] starting NPU/ONNX text extraction...")
                result = self.ai_models.extract_text_from_image_onnx(image_np)
                if result:
                    print(f"[📋 Attachment] OCR result received - {len(result)} text regions")
                    if result:
                        print(f"[📊 Attachment] first result: {result[0]}")
                else:
                    print(f"[❌ Attachment] no OCR result")
                    result = []
            else:
                detector_loaded = hasattr(self.ai_models, 'easyocr_detector_session') and self.ai_models.easyocr_detector_session
                recognizer_loaded = hasattr(self.ai_models, 'easyocr_recognizer_session') and self.ai_models.easyocr_recognizer_session
                print(f"[❌ OCR] ONNX OCR model not loaded - Detector: {detector_loaded}, Recognizer: {recognizer_loaded}")
                result = []
            
            if result:
                print(f"[🔍 OCR] first result example: {result[0] if result else 'None'}")
            
            text = ""
            confident_detections = 0
            for i, detection in enumerate(result):
                print(f"[🔍 OCR] detection {i+1}: {detection}")
                if len(detection) >= 3:
                    text_content = detection[1]
                    confidence = detection[2]
                    print(f"[🔍 OCR] text: '{text_content}', confidence: {confidence:.3f}")
                    if confidence > 0.3:
                        text += text_content + " "
                        confident_detections += 1
                        print(f"[✅ OCR] added (confidence {confidence:.3f}): {text_content}")
                    else:
                        print(f"[❌ OCR] excluded due to low confidence: {text_content}")
            
            final_text = text.strip()
            success = bool(final_text)
            
            print(f"[🔍 OCR final result] success: {success}, confident detections: {confident_detections}, final text length: {len(final_text)}")
            print(f"[🔍 OCR final text] '{final_text[:100]}{'...' if len(final_text) > 100 else ''}'")
            
            return {
                'text': final_text,
                'success': success,
                'method': 'ocr',
                'total_detections': len(result),
                'confident_detections': confident_detections
            }
            
        except Exception as e:
            print(f"[❗OCR exception] {str(e)}")
            import traceback
            print(f"[❗OCR stack trace] {traceback.format_exc()}")
            return {'text': '', 'success': False, 'error': str(e)}
    
