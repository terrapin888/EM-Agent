"""OcrMixin extracted from ai/models.py."""



# #0824 modified
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, pipeline
from ultralytics import YOLO
import easyocr
import os
import onnxruntime as ort
import numpy as np

# ---- Additional imports (for subprocess/tempfile/serialization) ----
import subprocess
import tempfile
import json
import sys
import textwrap
from pathlib import Path

from ai.onnx_providers import (
    provider_device_label,
    resolve_onnx_model_path,
    select_onnx_providers,
)

# ONNX model settings (resolved via env vars, repo models/onnx_model, or legacy paths)
USE_ONNX = True  # True: use ONNX model, False: use Nomic API
ONNX_MODEL_PATH = resolve_onnx_model_path(
    "nomic_embed_text/model.onnx",
    env_var="NOMIC_ONNX_PATH",
    legacy_path="C:/EMpilot/MailPilot_back/models/onnx_model/nomic_embed_text/model.onnx",
)
EASYOCR_DETECTOR_PATH = resolve_onnx_model_path(
    "easyocr-easyocrdetector/model.onnx",
    env_var="EASYOCR_DETECTOR_ONNX_PATH",
    legacy_path="C:/EMpilot/MailPilot_back/models/onnx_model/easyocr-easyocrdetector/model.onnx",
)
EASYOCR_RECOGNIZER_PATH = resolve_onnx_model_path(
    "easyocr-easyocrrecognizer/model.onnx",
    env_var="EASYOCR_RECOGNIZER_ONNX_PATH",
    legacy_path="C:/EMpilot/MailPilot_back/models/onnx_model/easyocr-easyocrrecognizer/model.onnx",
)
YOLO_ONNX_PATH = resolve_onnx_model_path(
    "yolo/model.onnx",
    env_var="YOLO_ONNX_PATH",
    legacy_path="C:/EMpilot/MailPilot_back/models/onnx_model/yolo/model.onnx",
)
USE_EASYOCR_ONNX = True  # True: use EasyOCR ONNX, False: use EasyOCR API
USE_YOLO_ONNX = True  # True: use YOLO ONNX, False: use PyTorch YOLO

# ----- Paths needed for external NPU (QNN) execution (defaults set for your environment) -----
QNN_DIR_PATH = r"C:\WoS_AI"  # root where ORT_QNN_Setup was done
QNN_ONNX_MODEL_PATH = r"C:\WoS_AI\Models\nomic\model.onnx\model.onnx"  # nomic onnx used on NPU
QNN_SETUP_PS1 = r"C:\WoS_AI\Downloads\Setup_Scripts\ort_setup.ps1"     # script containing Activate_ORT_QNN_VENV

# Nomic API (fallback)
try:
    from nomic import embed, login
    NOMIC_API_AVAILABLE = True
except ImportError:
    NOMIC_API_AVAILABLE = False


class OcrMixin:
    def load_ocr_model(self):
        """Load OCR model (ONNX first, EasyOCR API fallback)"""
        # If ONNX models are already loaded
        if self.easyocr_detector_session and self.easyocr_recognizer_session:
            return True
            
        # EasyOCR API fallback
        if self.ocr_reader is None:
            try:
                print("[📖 Loading EasyOCR API model (fallback)]")
                self.ocr_reader = easyocr.Reader(['ko', 'en'])
                print("[✅ EasyOCR API model loaded]")
                return True
            except Exception as e:
                print(f"[❗EasyOCR API model load failed] {str(e)}")
                return False
        return True

    def _preprocess_image_for_onnx(self, image_np):
        """Preprocess image for ONNX OCR"""
        import cv2
        
        # Resize image (ONNX model requirement: 608x800)
        target_height, target_width = 608, 800
        
        # Resize image to the exact size
        resized = cv2.resize(image_np, (target_width, target_height))
        print(f"[🔧 ONNX OCR] image resize: {image_np.shape[:2]} → {resized.shape[:2]}")
        
        # Normalize (0-255 -> 0-1)
        normalized = resized.astype(np.float32) / 255.0
        
        # Convert to CHW format (Height, Width, Channel -> Channel, Height, Width)
        transposed = np.transpose(normalized, (2, 0, 1))
        
        # Add batch dimension (1, C, H, W)
        batched = np.expand_dims(transposed, axis=0)
        
        print(f"[🔧 ONNX OCR] final input shape: {batched.shape}")
        return batched

    def _postprocess_ocr_result(self, onnx_output, original_image_shape):
        """Post-process ONNX OCR results"""
        detections = []
        
        try:
            # ONNX outputs: results [1, 304, 400, 2], features [1, 32, 304, 400]
            results = onnx_output[0]  # [1, 304, 400, 2]
            features = onnx_output[1]  # [1, 32, 304, 400]
            
            print(f"[🔧 ONNX OCR] results shape: {results.shape}, features shape: {features.shape}")
            
            # Detect text regions (simple threshold-based)
            # The last dimension of results is likely [score, class] or [x, y] coordinates
            batch_results = results[0]  # [304, 400, 2]
            
            # Find regions above the threshold
            threshold = 0.5
            text_regions = []
            
            for i in range(batch_results.shape[0]):
                for j in range(batch_results.shape[1]):
                    score = batch_results[i, j, 0]  # assume first value is confidence
                    if score > threshold:
                        # Compute coordinates (scaled to original image size)
                        orig_h, orig_w = original_image_shape[:2]
                        x = j * orig_w / 400  # 400 is model output width
                        y = i * orig_h / 304  # 304 is model output height
                        
                        # Convert to EasyOCR format: [coords, text, confidence]
                        detection = [
                            [[x, y], [x+20, y], [x+20, y+10], [x, y+10]],  # bounding box
                            f"Text_{len(text_regions)}",  # dummy text (real OCR needed)
                            float(score)
                        ]
                        text_regions.append(detection)
            
            print(f"[✅ ONNX OCR] {len(text_regions)} text regions detected")
            return text_regions[:10]  # return at most 10
            
        except Exception as e:
            print(f"[❌ ONNX OCR] post-processing failed: {e}")
            return []

    def extract_text_from_image_onnx(self, image_np):
        """Extract text from image the EasyOCR way (NPU first, low threshold)"""
        print(f"[🔍 DEBUG] Detector session: {self.easyocr_detector_session is not None}")
        print(f"[🔍 DEBUG] Recognizer session: {self.easyocr_recognizer_session is not None}")
        
        # 1. Try the full NPU pipeline in the main process first
        if self.npu_detector_session and self.npu_recognizer_session:
            try:
                print("[🚀 NPU Direct] running full NPU pipeline...")
                result = self._process_with_npu_direct(image_np)
                if result is not None:  # treat empty list as success too
                    print("[✅ NPU Direct] succeeded")
                    return result
            except Exception as e:
                print(f"[⚠️ NPU Direct] failed, trying subprocess: {e}")
        
        # 2. Try NPU via subprocess (fallback)
        try:
            print("[🚀 NPU Subprocess] running NPU in subprocess...")
            result = self._run_npu_easyocr_via_subprocess(image_np)
            if result is not None:  # treat empty list as success too
                print("[✅ NPU Subprocess] succeeded")
                return result
        except Exception as e:
            print(f"[⚠️ NPU Subprocess] failed, falling back to ONNX: {e}")
        
        # 2. ONNX fallback
        if not self.easyocr_detector_session or not self.easyocr_recognizer_session:
            print("[❌ OCR DEBUG] ONNX model session is None")
            return None
        
        print("[🚀 EasyOCR ONNX] starting fallback processing...")
        try:
            return self._process_with_simple_pipeline(image_np)
        except Exception as e:
            print(f"[❌ EasyOCR ONNX] failed, falling back to legacy method: {e}")
            return self._process_with_manual_method(image_np)

    def _run_npu_easyocr_via_subprocess(self, image_np):
        """
        After activating the QNN venv in PowerShell,
        runs a separate temporary Python script to run EasyOCR on the NPU (HTP).
        Returns a list of text regions on success, None on failure.
        """
        try:
            import tempfile, json, os
            from pathlib import Path
            
            with tempfile.TemporaryDirectory() as td:
                td_path = Path(td)
                in_json = td_path / "easyocr_input.json"
                out_json = td_path / "easyocr_output.json"
                script_py = td_path / "npu_easyocr_runner.py"
                img_path = td_path / "input_image.npy"
                
                # Save image
                np.save(img_path, image_np)
                
                # Get EasyOCR Reader charset
                if not hasattr(self, '_easyocr_reader'):
                    import easyocr
                    self._easyocr_reader = easyocr.Reader(['en'], gpu=False)
                    print(f"[🔍 EasyOCR] Reader initialized - charset: {len(self._easyocr_reader.character)} chars")
                
                # Save input data (including charset)
                payload = {
                    "image_path": str(img_path),
                    "detector_path": EASYOCR_DETECTOR_PATH,
                    "recognizer_path": EASYOCR_RECOGNIZER_PATH,
                    "charset": list(self._easyocr_reader.character)  # pass the actual EasyOCR charset
                }
                in_json.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                
                # Write NPU EasyOCR script
                script_code = textwrap.dedent(rf"""
                    import json, sys, numpy as np, onnxruntime as ort, cv2
                    from pathlib import Path
                    
                    in_json = r"{in_json}"
                    out_json = r"{out_json}"
                    
                    try:
                        # Load input
                        data = json.loads(open(in_json, "r", encoding="utf-8").read())
                        image_np = np.load(data["image_path"])
                        detector_path = data["detector_path"]
                        recognizer_path = data["recognizer_path"]
                        
                        # QNN session options
                        so = ort.SessionOptions()
                        so.add_session_config_entry("session.disable_cpu_ep_fallback", "0")
                        
                        ep_opts = {{
                            "backend_path": "QnnHtp.dll",
                            "htp_performance_mode": "high_performance",
                        }}
                        
                        # Detector session
                        detector_session = ort.InferenceSession(
                            detector_path,
                            sess_options=so,
                            providers=["QNNExecutionProvider"],
                            provider_options=[ep_opts]
                        )
                        
                        # Recognizer session
                        recognizer_session = ort.InferenceSession(
                            recognizer_path,
                            sess_options=so,
                            providers=["QNNExecutionProvider"],
                            provider_options=[ep_opts]
                        )
                        
                        print("[NPU EasyOCR] models loaded")
                        
                        # EasyOCR preprocessing (copied from existing logic)
                        from easyocr.craft_utils import getDetBoxes, adjustResultCoordinates
                        from easyocr.imgproc import normalizeMeanVariance
                        
                        target_height, target_width = 608, 800
                        resized = cv2.resize(image_np, (target_width, target_height))
                        normalized = normalizeMeanVariance(resized)
                        transposed = np.transpose(normalized, (2, 0, 1))
                        batched = np.expand_dims(transposed, axis=0).astype(np.float32)
                        
                        # Run Detector
                        detector_output = detector_session.run(None, {{"image": batched}})
                        results = detector_output[0]
                        
                        # Detector post-processing
                        score_text = results[0][:, :, 0]
                        score_link = results[0][:, :, 1]
                        
                        print(f"[🔍 NPU DEBUG] score range: text={{score_text.min():.4f}}~{{score_text.max():.4f}}, link={{score_link.min():.4f}}~{{score_link.max():.4f}}")
                        print(f"[🔍 NPU DEBUG] score shape: text={{score_text.shape}}, link={{score_link.shape}}")
                        
                        # Count pixels >= 0.01
                        high_text_count = np.sum(score_text > 0.01)
                        high_link_count = np.sum(score_link > 0.01) 
                        print(f"[🔍 NPU DEBUG] pixels >= 0.01: text={{high_text_count}}, link={{high_link_count}}")
                        
                        boxes, polys, mapper = getDetBoxes(
                            score_text, score_link,
                            text_threshold=0.2, link_threshold=0.15, low_text=0.15, poly=False
                        )
                        
                        print(f"[🔍 NPU DEBUG] getDetBoxes result: {{len(boxes)}} boxes")
                        if len(boxes) > 0:
                            print(f"[🔍 NPU DEBUG] first box: {{boxes[0] if boxes[0] is not None else 'None'}}")
                        
                        if len(boxes) == 0:
                            with open(out_json, "w", encoding="utf-8") as f:
                                json.dump({{"success": True, "text_regions": []}}, f)
                            sys.exit(0)
                        
                        # Adjust coordinates (backup file approach)
                        orig_h, orig_w = image_np.shape[:2]
                        ratio_w = orig_w / target_width
                        ratio_h = orig_h / target_height
                        boxes = adjustResultCoordinates(boxes, ratio_w, ratio_h)
                        
                        # Recognize text in each box (using the actual Recognizer)
                        text_regions = []
                        for i, box in enumerate(boxes):  # process all boxes
                            if box is None or len(box) != 4:
                                continue
                                
                            # Extract box coordinates
                            xs = [p[0] for p in box]
                            ys = [p[1] for p in box]
                            x1, x2 = int(min(xs)), int(max(xs))
                            y1, y2 = int(min(ys)), int(max(ys))
                            
                            if (x2 - x1) < 5 or (y2 - y1) < 5:
                                continue
                            
                            # Crop image
                            cropped = image_np[y1:y2, x1:x2]
                            if cropped.size == 0:
                                continue
                            
                            # Recognize actual text with Recognizer
                            try:
                                # Convert to grayscale
                                if len(cropped.shape) == 3:
                                    gray_image = cv2.cvtColor(cropped, cv2.COLOR_BGR2GRAY)
                                else:
                                    gray_image = cropped
                                
                                # Convert to PIL Image
                                from PIL import Image
                                pil_image = Image.fromarray(gray_image).convert('L')
                                
                                # Recognizer input size (64x1000)
                                imgH, imgW = 64, 1000
                                
                                # Resize while keeping aspect ratio
                                h, w = pil_image.size[1], pil_image.size[0]  # PIL uses (w, h)
                                ratio = min(imgW / w, imgH / h)
                                new_w = int(w * ratio)
                                new_h = int(h * ratio)
                                
                                resized = pil_image.resize((new_w, new_h), Image.LANCZOS)
                                
                                # Add padding (center aligned)
                                padded = Image.new('L', (imgW, imgH), color=0)
                                paste_x = (imgW - new_w) // 2
                                paste_y = (imgH - new_h) // 2
                                padded.paste(resized, (paste_x, paste_y))
                                
                                # Convert to NumPy array and normalize
                                img_array = np.array(padded).astype(np.float32) / 255.0
                                
                                # Add batch and channel dimensions (1, 1, 64, 1000)
                                input_tensor = np.expand_dims(np.expand_dims(img_array, 0), 0)
                                
                                # Run Recognizer
                                recognizer_outputs = recognizer_session.run(None, {{"image": input_tensor}})
                                
                                # Decode the same way as the original ai_models.py
                                try:
                                    # Initialize EasyOCR Reader (to get the converter)
                                    import easyocr
                                    import torch
                                    import torch.nn.functional as F
                                    
                                    temp_reader = easyocr.Reader(['en'], gpu=False)
                                    
                                    # Convert output to a PyTorch Tensor
                                    output = recognizer_outputs[0]
                                    preds = torch.from_numpy(output).float()
                                    
                                    print(f"[🔍 NPU CTC] input shape: {{preds.shape}}")
                                    
                                    # Apply softmax (same as original)
                                    preds = F.softmax(preds, dim=2)
                                    
                                    # Greedy decoding (same as original)
                                    _, preds_index = preds.max(2)
                                    
                                    # Build length info
                                    batch_size = preds.size(0)
                                    preds_size = torch.IntTensor([preds.size(1)] * batch_size)
                                    
                                    # Decode with the actual EasyOCR converter (same as original)
                                    converter = temp_reader.converter
                                    preds_str = converter.decode_greedy(
                                        preds_index.view(-1).data.cpu().detach().numpy(), 
                                        preds_size.data
                                    )
                                    
                                    recognized_text = preds_str[0] if preds_str else ""
                                    print(f"[✅ NPU CTC] decoded the original way: '{{recognized_text}}'")
                                    
                                except Exception as converter_e:
                                    print(f"[⚠️ NPU CTC] EasyOCR converter failed, using simplified method: {{converter_e}}")
                                    # Fallback: simplified CTC decoding
                                    output_probs = recognizer_outputs[0][0]
                                    predicted_ids = np.argmax(output_probs, axis=1)
                                    charset = data.get("charset", [])
                                    if len(charset) > 1:
                                        decoded_chars = []
                                        prev_char = -1
                                        for char_id in predicted_ids:
                                            if char_id != prev_char and char_id > 0 and char_id < len(charset):
                                                decoded_chars.append(charset[char_id])
                                            prev_char = char_id
                                        recognized_text = ''.join(decoded_chars).strip()
                                    else:
                                        recognized_text = ""
                                
                                if recognized_text:
                                    text_regions.append([
                                        [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                                        recognized_text,
                                        0.8
                                    ])
                                    print(f"[✅ NPU OCR] Box {{i+1}}: '{{recognized_text}}'")
                                else:
                                    # Replace empty text with a dummy
                                    text_regions.append([
                                        [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                                        f"NPU_Text_{{i+1}}",
                                        0.5
                                    ])
                                    
                            except Exception as recog_e:
                                print(f"[⚠️ NPU OCR] Recognizer failed (Box {{i+1}}): {{recog_e}}")
                                # Dummy text on failure
                                text_regions.append([
                                    [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                                    f"NPU_Text_{{i+1}}",
                                    0.3
                                ])
                        
                        # Save results
                        with open(out_json, "w", encoding="utf-8") as f:
                            json.dump({{"success": True, "text_regions": text_regions}}, f)
                        
                    except Exception as e:
                        with open(out_json, "w", encoding="utf-8") as f:
                            json.dump({{"success": False, "error": str(e)}}, f)
                """).strip()
                
                script_py.write_text(script_code, encoding="utf-8")
                
                # PowerShell command (same structure as Nomic)
                ps_cmd = (
                    f"& {{"
                    f"  cd '{QNN_DIR_PATH}'; "
                    f"  . '{QNN_SETUP_PS1}'; "
                    f"  Activate_ORT_QNN_VENV -rootDirPath '{QNN_DIR_PATH}'; "
                    f"  Set-Location '{os.getcwd()}'; "
                    f"  $env:PYTHONUTF8='1'; "
                    f"  python '{script_py}'; "
                    f"}}"
                )
                
                # Run
                result = subprocess.run(
                    ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=300
                )
                
                # Check result
                if result.returncode == 0 and out_json.exists():
                    output_data = json.loads(out_json.read_text(encoding="utf-8"))
                    if output_data.get("success"):
                        print(f"[✅ NPU EasyOCR] {len(output_data['text_regions'])} regions detected")
                        return output_data["text_regions"]
                    else:
                        print(f"[❌ NPU EasyOCR] script error: {output_data.get('error')}")
                else:
                    print(f"[⚠️ NPU EasyOCR] process failed (returncode={result.returncode})")
                    if result.stderr:
                        print(f"[stderr] {result.stderr}")
                
                return None
                
        except Exception as e:
            print(f"[⚠️ NPU EasyOCR] execution failed: {e}")
            return None

    def _process_with_npu_direct(self, image_np):
        """Run NPU directly in the main process (no subprocess)"""
        import cv2
        from easyocr.craft_utils import getDetBoxes, adjustResultCoordinates
        from easyocr.imgproc import normalizeMeanVariance
        
        print("[🚀 NPU Direct] starting direct NPU processing...")
        
        try:
            # 1. Detector preprocessing
            target_height, target_width = 608, 800
            resized = cv2.resize(image_np, (target_width, target_height))
            normalized = normalizeMeanVariance(resized)
            transposed = np.transpose(normalized, (2, 0, 1))
            batched = np.expand_dims(transposed, axis=0).astype(np.float32)
            
            # 2. Run NPU Detector
            detector_output = self.npu_detector_session.run(None, {"image": batched})
            results = detector_output[0]
            
            # 3. Detector post-processing
            score_text = results[0][:, :, 0]
            score_link = results[0][:, :, 1]
            
            print(f"[🔧 NPU] score range: text={score_text.min():.4f}~{score_text.max():.4f}")
            
            boxes, polys, mapper = getDetBoxes(
                score_text, score_link,
                text_threshold=0.2, link_threshold=0.15, low_text=0.15, poly=False
            )
            
            print(f"[🔧 NPU] detected boxes: {len(boxes)}")
            
            if len(boxes) == 0:
                print("[❌ NPU] no text regions detected")
                return []
            
            # Adjust coordinates
            orig_h, orig_w = image_np.shape[:2]
            ratio_w = orig_w / target_width
            ratio_h = orig_h / target_height
            boxes = adjustResultCoordinates(boxes, ratio_w, ratio_h)
            
            # 4. Recognize text in each box
            text_regions = []
            for i, box in enumerate(boxes):
                if box is None or len(box) != 4:
                    continue
                    
                # Extract box coordinates
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                x1, x2 = int(min(xs)), int(max(xs))
                y1, y2 = int(min(ys)), int(max(ys))
                
                if (x2 - x1) < 5 or (y2 - y1) < 5:
                    continue
                
                # Crop image
                cropped = image_np[y1:y2, x1:x2]
                if cropped.size == 0:
                    continue
                
                # Recognize text with NPU Recognizer (full NPU pipeline)
                recognized_text = self._recognize_text_with_npu(cropped)
                
                if recognized_text and recognized_text != "???":
                    detection = [
                        [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                        recognized_text,
                        0.8
                    ]
                    text_regions.append(detection)
                    print(f"[✅ NPU] full NPU pipeline Box {i+1}: '{recognized_text}'")
            
            print(f"[✅ NPU Direct] full NPU pipeline - {len(text_regions)} text regions recognized")
            return text_regions
            
        except Exception as e:
            print(f"[❌ NPU Direct] failed: {e}")
            import traceback
            traceback.print_exc()
            return None

    def _recognize_text_with_npu(self, cropped_image):
        """Recognize text with NPU Recognizer (uses PyTorch converter)"""
        try:
            import cv2
            from easyocr.recognition import AlignCollate
            from torch.utils.data import DataLoader, Dataset
            import torch
            
            # ListDataset implementation
            class SimpleListDataset(Dataset):
                def __init__(self, img_list):
                    self.img_list = img_list
                def __len__(self):
                    return len(self.img_list)
                def __getitem__(self, idx):
                    return self.img_list[idx]
            
            # Convert to grayscale
            if len(cropped_image.shape) == 3:
                gray_image = cv2.cvtColor(cropped_image, cv2.COLOR_BGR2GRAY)
            else:
                gray_image = cropped_image
            
            # Convert to PIL Image
            from PIL import Image
            pil_image = Image.fromarray(gray_image).convert('L')
            
            # Preprocessing (EasyOCR approach)
            imgH, imgW = 64, 1000
            AlignCollate_normal = AlignCollate(imgH=imgH, imgW=imgW, keep_ratio_with_pad=True)
            
            img_list = [pil_image]
            test_data = SimpleListDataset(img_list)
            test_loader = DataLoader(test_data, batch_size=1, shuffle=False, num_workers=0, 
                                   collate_fn=AlignCollate_normal, pin_memory=False)
            
            # Get preprocessed image
            for batch in test_loader:
                if isinstance(batch, torch.Tensor):
                    normalized = batch.numpy()
                else:
                    normalized = batch[0].numpy() if isinstance(batch[0], torch.Tensor) else batch[0]
                
                # Run NPU Recognizer
                outputs = self.npu_recognizer_session.run(None, {"image": normalized})
                
                # Decode the PyTorch EasyOCR way (accuracy first)
                print(f"[🔥 NPU] Recognizer run complete")
                return self._decode_with_easyocr_converter(outputs[0])
            
            return ""
            
        except Exception as e:
            print(f"[⚠️ NPU Recognizer] failed: {e}")
            return "???"

    def _recognize_text_with_onnx(self, cropped_image):
        """Recognize text with ONNX CPU Recognizer (hybrid approach)"""
        try:
            import cv2
            from easyocr.recognition import AlignCollate
            from torch.utils.data import DataLoader, Dataset
            import torch
            
            # ListDataset implementation
            class SimpleListDataset(Dataset):
                def __init__(self, img_list):
                    self.img_list = img_list
                def __len__(self):
                    return len(self.img_list)
                def __getitem__(self, idx):
                    return self.img_list[idx]
            
            # Convert to grayscale
            if len(cropped_image.shape) == 3:
                gray_image = cv2.cvtColor(cropped_image, cv2.COLOR_BGR2GRAY)
            else:
                gray_image = cropped_image
            
            # Convert to PIL Image
            from PIL import Image
            pil_image = Image.fromarray(gray_image).convert('L')
            
            # Preprocessing (EasyOCR approach)
            imgH, imgW = 64, 1000
            AlignCollate_normal = AlignCollate(imgH=imgH, imgW=imgW, keep_ratio_with_pad=True)
            
            img_list = [pil_image]
            test_data = SimpleListDataset(img_list)
            test_loader = DataLoader(test_data, batch_size=1, shuffle=False, num_workers=0, 
                                   collate_fn=AlignCollate_normal, pin_memory=False)
            
            # Get preprocessed image
            for batch in test_loader:
                if isinstance(batch, torch.Tensor):
                    normalized = batch.numpy()
                else:
                    normalized = batch[0].numpy() if isinstance(batch[0], torch.Tensor) else batch[0]
                
                # Run ONNX CPU Recognizer
                outputs = self.easyocr_recognizer_session.run(None, {"image": normalized})
                
                # Decode the PyTorch EasyOCR way (accuracy first)
                print(f"[🔥 ONNX CPU] Recognizer run complete")
                return self._decode_with_easyocr_converter(outputs[0])
            
            return ""
            
        except Exception as e:
            print(f"[⚠️ ONNX Recognizer] failed: {e}")
            return "???"

    def _process_with_simple_pipeline(self, image_np):
        """Simple pipeline verified in desktop testing"""
        import cv2
        from easyocr.craft_utils import getDetBoxes, adjustResultCoordinates
        from easyocr.imgproc import normalizeMeanVariance
        
        print("[🚀 Simple Pipeline] starting simple OCR pipeline...")
        
        try:
            # 1. Detector preprocessing
            print("[🔧] Detector preprocessing...")
            target_height, target_width = 608, 800
            resized = cv2.resize(image_np, (target_width, target_height))
            normalized = normalizeMeanVariance(resized)
            transposed = np.transpose(normalized, (2, 0, 1))
            batched = np.expand_dims(transposed, axis=0).astype(np.float32)
            
            # 2. Run Detector
            print("[🔧] Running Detector...")
            detector_output = self.easyocr_detector_session.run(None, {"image": batched})
            results = detector_output[0]  # [1, 304, 400, 2]
            
            # 3. Detector post-processing
            print("[🔧] Detector post-processing...")
            score_text = results[0][:, :, 0]
            score_link = results[0][:, :, 1]
            
            print(f"[🔧] score range: text={score_text.min():.4f}~{score_text.max():.4f}")
            
            # Use a low threshold (verified in testing)
            boxes, polys, mapper = getDetBoxes(
                score_text, score_link,
                text_threshold=0.2, link_threshold=0.15, low_text=0.15, poly=False
            )
            
            print(f"[🔧] detected boxes: {len(boxes)}")
            
            if len(boxes) == 0:
                print("[❌] no text regions detected")
                return []
            
            # Adjust coordinates
            orig_h, orig_w = image_np.shape[:2]
            ratio_w = orig_w / target_width
            ratio_h = orig_h / target_height
            
            boxes = adjustResultCoordinates(boxes, ratio_w, ratio_h)
            
            # 4. Recognize text in each box
            text_regions = []
            for i, box in enumerate(boxes):
                if box is None or len(box) != 4:
                    continue
                    
                # Extract box coordinates
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                x1, x2 = int(min(xs)), int(max(xs))
                y1, y2 = int(min(ys)), int(max(ys))
                
                # Check for valid size
                if (x2 - x1) < 5 or (y2 - y1) < 5:
                    continue
                
                # Crop image
                cropped = image_np[y1:y2, x1:x2]
                
                # Recognize text with Recognizer
                recognized_text = self._recognize_text_from_crop(cropped)
                
                if recognized_text and recognized_text != "???":
                    detection = [
                        [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                        recognized_text,
                        0.8
                    ]
                    text_regions.append(detection)
                    print(f"[✅] Box {i+1}: '{recognized_text}'")
            
            print(f"[✅ Simple Pipeline] {len(text_regions)} text regions recognized")
            return text_regions
            
        except Exception as e:
            print(f"[❌ Simple Pipeline] failed: {e}")
            import traceback
            traceback.print_exc()
            return []

    def _process_with_manual_method(self, image_np):
        """Manual OCR processing"""
        try:
            import cv2
            
            print("[🚀 ONNX OCR] preprocessing image...")
            preprocessed = self._preprocess_image_for_onnx(image_np)
            
            print("[🚀 ONNX OCR] running text detection...")
            # Run Detector
            detector_outputs = self.easyocr_detector_session.run(None, {"image": preprocessed})
            
            print("[🚀 ONNX OCR] extracting text regions...")
            # Extract detected regions
            text_regions = self._postprocess_ocr_result(detector_outputs, image_np.shape)
            
            print(f"[🚀 ONNX OCR] recognizing text in {len(text_regions)} regions...")
            # Recognize text in each region with Recognizer
            recognized_results = []
            
            for i, region in enumerate(text_regions):
                bbox, dummy_text, confidence = region
                
                # Extract coordinates from bbox (4 points)
                points = np.array(bbox, dtype=np.int32)
                
                # Add padding to extract a larger region (including margin around text)
                padding = 10  # 10px padding in each direction
                x_min = max(0, np.min(points[:, 0]) - padding)
                y_min = max(0, np.min(points[:, 1]) - padding)
                x_max = min(image_np.shape[1], np.max(points[:, 0]) + padding)
                y_max = min(image_np.shape[0], np.max(points[:, 1]) + padding)
                
                print(f"[🔧 OCR] region {i+1} crop: ({x_min},{y_min}) - ({x_max},{y_max}) = {x_max-x_min}x{y_max-y_min}")
                
                # Crop text region
                cropped = image_np[y_min:y_max, x_min:x_max]
                
                if cropped.size == 0:
                    continue
                
                # Preprocess for Recognizer
                recognized_text = self._recognize_text_from_crop(cropped)
                
                if recognized_text:
                    # Replace with actual text
                    recognized_results.append([bbox, recognized_text, confidence])
                    print(f"[✅ OCR] region {i+1}: {recognized_text}")
            
            return recognized_results
            
        except Exception as e:
            print(f"[❌ ONNX OCR] processing failed: {e}")
            return None

    def _recognize_text_from_crop(self, cropped_image):
        """Recognize text in a cropped image the actual EasyOCR way"""
        try:
            import cv2
            from easyocr.recognition import AlignCollate
            from torch.utils.data import DataLoader, Dataset
            import torch
            import torch.nn.functional as F
            
            # Implement ListDataset directly
            class SimpleListDataset(Dataset):
                def __init__(self, img_list):
                    self.img_list = img_list
                
                def __len__(self):
                    return len(self.img_list)
                
                def __getitem__(self, idx):
                    return self.img_list[idx]
            
            # Initialize EasyOCR Reader (get charset and converter)
            if not hasattr(self, '_easyocr_reader'):
                import easyocr
                self._easyocr_reader = easyocr.Reader(['en'], gpu=False)
                print(f"[🔍 EasyOCR] Reader initialized - charset: {len(self._easyocr_reader.character)} chars")
            
            # Convert image to grayscale
            if len(cropped_image.shape) == 3:
                gray_image = cv2.cvtColor(cropped_image, cv2.COLOR_BGR2GRAY)
            else:
                gray_image = cropped_image
            
            # Convert to PIL Image (format expected by AlignCollate)
            from PIL import Image
            pil_image = Image.fromarray(gray_image).convert('L')  # grayscale
            
            # ONNX model fixed size (1000x64)
            imgH = 64
            imgW = 1000  # fixed width expected by the ONNX model
            h, w = gray_image.shape
            
            print(f"[🔍 EasyOCR] fixed size: {imgW}x{imgH} (original: {w}x{h})")
            
            # Preprocess with AlignCollate
            AlignCollate_normal = AlignCollate(
                imgH=imgH, 
                imgW=imgW, 
                keep_ratio_with_pad=True
            )
            
            # Prepare a list of PIL Images
            img_list = [pil_image]
            test_data = SimpleListDataset(img_list)
            test_loader = DataLoader(
                test_data,
                batch_size=1,
                shuffle=False,
                num_workers=0,
                collate_fn=AlignCollate_normal,
                pin_memory=False,
            )
            
            # Get preprocessed image
            for batch in test_loader:
                # Convert PyTorch Tensor to NumPy
                if isinstance(batch, torch.Tensor):
                    normalized = batch.numpy()
                else:
                    # If batch is a tuple/list, use the first element
                    normalized = batch[0].numpy() if isinstance(batch[0], torch.Tensor) else batch[0]
                
                print(f"[🔍 Actual input] shape: {normalized.shape}, dtype: {normalized.dtype}")
                
                # Run Recognizer
                outputs = self.easyocr_recognizer_session.run(None, {"image": normalized})
                
                # Decode the actual EasyOCR way
                recognized_text = self._decode_with_easyocr_converter(outputs[0])
                
                return recognized_text
            
            return ""
            
        except Exception as e:
            print(f"[⚠️ Recognizer] EasyOCR-style recognition failed: {e}")
            import traceback
            traceback.print_exc()
            return ""

    def _decode_with_easyocr_converter(self, output):
        """Decode with the actual EasyOCR converter (method verified in testing)"""
        try:
            import torch
            import torch.nn.functional as F
            
            # Get converter from EasyOCR Reader
            if not hasattr(self, '_easyocr_reader'):
                import easyocr
                self._easyocr_reader = easyocr.Reader(['en'], gpu=False)
                print(f"[🔍 EasyOCR] Reader initialized - charset: {len(self._easyocr_reader.character)} chars")
            
            # Convert output to a PyTorch Tensor
            if isinstance(output, np.ndarray):
                preds = torch.from_numpy(output).float()
            else:
                preds = output
            
            print(f"[🔍 CTC decoding] input shape: {preds.shape}")
            
            # Apply softmax
            preds = F.softmax(preds, dim=2)
            
            # Greedy decoding (method verified in testing)
            _, preds_index = preds.max(2)
            
            print(f"[🔍 CTC decoding] index shape: {preds_index.shape}")
            
            # Build length info
            batch_size = preds.size(0)
            preds_size = torch.IntTensor([preds.size(1)] * batch_size)
            
            # Decode with the actual EasyOCR converter
            converter = self._easyocr_reader.converter
            preds_str = converter.decode_greedy(
                preds_index.view(-1).data.cpu().detach().numpy(), 
                preds_size.data
            )
            
            decoded_text = preds_str[0] if preds_str else ""
            
            print(f"[✅ CTC decoding] result: '{decoded_text}'")
            return decoded_text
            
        except Exception as e:
            print(f"[⚠️ EasyOCR Converter] decoding failed: {e}")
            import traceback
            traceback.print_exc()
            return "???"
