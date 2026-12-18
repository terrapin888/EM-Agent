"""YoloMixin extracted from ai/models.py."""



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


class YoloMixin:
    def load_yolo_model(self):
        """Load YOLO model"""
        if self.yolo_model is None:
            try:
                print("[🤖 Loading YOLOv8 model]")
                self.yolo_model = YOLO(self.config.YOLO_MODEL)
                print("[✅ YOLOv8 model loaded]")
                return True
            except Exception as e:
                print(f"[❗YOLO model load failed] {str(e)}")
                return False
        return True

    def _run_npu_yolo_via_subprocess(self, image_np):
        """
        After activating the QNN venv in PowerShell,
        runs a separate temporary Python script to run YOLO on the NPU (HTP).
        Returns a list of detections on success, None on failure.
        """
        try:
            import tempfile, json, os
            from pathlib import Path
            
            with tempfile.TemporaryDirectory() as td:
                td_path = Path(td)
                in_json = td_path / "yolo_input.json"
                out_json = td_path / "yolo_output.json"
                script_py = td_path / "npu_yolo_runner.py"
                img_path = td_path / "input_image.npy"
                
                # Save image
                np.save(img_path, image_np)
                
                # Save input data
                payload = {
                    "image_path": str(img_path),
                    "yolo_path": YOLO_ONNX_PATH
                }
                in_json.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                
                # Write NPU YOLO script
                script_code = textwrap.dedent(rf"""
                    import json, sys, numpy as np, onnxruntime as ort, cv2
                    from pathlib import Path
                    
                    in_json = r"{in_json}"
                    out_json = r"{out_json}"
                    
                    try:
                        # Load input
                        data = json.loads(open(in_json, "r", encoding="utf-8").read())
                        image_np = np.load(data["image_path"])
                        yolo_path = data["yolo_path"]
                        
                        # QNN session options
                        so = ort.SessionOptions()
                        so.add_session_config_entry("session.disable_cpu_ep_fallback", "0")
                        
                        ep_opts = {{
                            "backend_path": "QnnHtp.dll",
                            "htp_performance_mode": "high_performance",
                        }}
                        
                        # YOLO session
                        yolo_session = ort.InferenceSession(
                            yolo_path,
                            sess_options=so,
                            providers=["QNNExecutionProvider"],
                            provider_options=[ep_opts]
                        )
                        
                        print("[NPU YOLO] model loaded")
                        
                        # YOLO preprocessing (copied from existing logic)
                        input_size = 640
                        original_height, original_width = image_np.shape[:2]
                        
                        # Resize while keeping aspect ratio
                        scale = min(input_size / original_width, input_size / original_height)
                        new_width = int(original_width * scale)
                        new_height = int(original_height * scale)
                        
                        # Resize
                        resized = cv2.resize(image_np, (new_width, new_height))
                        
                        # Add padding (center aligned)
                        pad_x = (input_size - new_width) // 2
                        pad_y = (input_size - new_height) // 2
                        
                        padded = np.full((input_size, input_size, 3), 114, dtype=np.uint8)
                        padded[pad_y:pad_y+new_height, pad_x:pad_x+new_width] = resized
                        
                        # Change dimensions (HWC -> CHW) - keep uint8
                        transposed = np.transpose(padded, (2, 0, 1))
                        batched = np.expand_dims(transposed, axis=0)
                        
                        # Run YOLO
                        input_name = yolo_session.get_inputs()[0].name
                        outputs = yolo_session.run(None, {{input_name: batched}})
                        
                        # YOLO post-processing (exactly the same as ONNX)
                        predictions = outputs[0][0]  # (1, 84, 8400) -> (84, 8400)
                        
                        # Split coordinates and confidences
                        boxes = predictions[:4]  # x, y, w, h
                        scores = predictions[4:]  # per-class confidence (80, 8400)
                        
                        # Max confidence and class ID
                        class_scores = np.max(scores, axis=0)  # (8400,)
                        class_ids = np.argmax(scores, axis=0)  # (8400,)
                        
                        # Apply confidence threshold
                        conf_threshold = 0.5
                        valid_indices = class_scores > conf_threshold
                        
                        if not np.any(valid_indices):
                            with open(out_json, "w", encoding="utf-8") as f:
                                json.dump({{"success": True, "detections": []}}, f)
                            sys.exit(0)
                        
                        valid_boxes = boxes[:, valid_indices]  # (4, N)
                        valid_scores = class_scores[valid_indices]  # (N,)
                        valid_class_ids = class_ids[valid_indices]  # (N,)
                        
                        # Convert coordinates (center, width, height -> x1, y1, x2, y2)
                        x_center = valid_boxes[0]
                        y_center = valid_boxes[1]
                        width = valid_boxes[2]
                        height = valid_boxes[3]
                        
                        x1 = x_center - width / 2
                        y1 = y_center - height / 2
                        x2 = x_center + width / 2
                        y2 = y_center + height / 2
                        
                        # Map back to original image coordinates
                        x1 = (x1 - pad_x) / scale
                        y1 = (y1 - pad_y) / scale
                        x2 = (x2 - pad_x) / scale
                        y2 = (y2 - pad_y) / scale
                        
                        # Clip coordinates
                        x1 = np.clip(x1, 0, original_width)
                        y1 = np.clip(y1, 0, original_height)
                        x2 = np.clip(x2, 0, original_width)
                        y2 = np.clip(y2, 0, original_height)
                        
                        # Simple NMS (without OpenCV)
                        keep_indices = []
                        order = valid_scores.argsort()[::-1]
                        
                        while len(order) > 0:
                            i = order[0]
                            keep_indices.append(i)
                            
                            if len(order) == 1:
                                break
                            
                            # Compute IoU
                            box1 = [x1[i], y1[i], x2[i], y2[i]]
                            remaining_boxes = np.column_stack([x1[order[1:]], y1[order[1:]], x2[order[1:]], y2[order[1:]]])
                            
                            # Simple IoU
                            x1_max = np.maximum(box1[0], remaining_boxes[:, 0])
                            y1_max = np.maximum(box1[1], remaining_boxes[:, 1])
                            x2_min = np.minimum(box1[2], remaining_boxes[:, 2])
                            y2_min = np.minimum(box1[3], remaining_boxes[:, 3])
                            
                            intersection_area = np.maximum(0, x2_min - x1_max) * np.maximum(0, y2_min - y1_max)
                            
                            box1_area = (box1[2] - box1[0]) * (box1[3] - box1[1])
                            boxes_area = (remaining_boxes[:, 2] - remaining_boxes[:, 0]) * (remaining_boxes[:, 3] - remaining_boxes[:, 1])
                            
                            union_area = box1_area + boxes_area - intersection_area
                            ious = intersection_area / (union_area + 1e-6)
                            
                            keep = np.where(ious <= 0.45)[0]
                            order = order[keep + 1]
                        
                        # COCO class names
                        class_names = [
                            'person', 'bicycle', 'car', 'motorcycle', 'airplane', 'bus', 'train', 'truck', 'boat',
                            'traffic light', 'fire hydrant', 'stop sign', 'parking meter', 'bench', 'bird', 'cat',
                            'dog', 'horse', 'sheep', 'cow', 'elephant', 'bear', 'zebra', 'giraffe', 'backpack',
                            'umbrella', 'handbag', 'tie', 'suitcase', 'frisbee', 'skis', 'snowboard', 'sports ball',
                            'kite', 'baseball bat', 'baseball glove', 'skateboard', 'surfboard', 'tennis racket',
                            'bottle', 'wine glass', 'cup', 'fork', 'knife', 'spoon', 'bowl', 'banana', 'apple',
                            'sandwich', 'orange', 'broccoli', 'carrot', 'hot dog', 'pizza', 'donut', 'cake',
                            'chair', 'couch', 'potted plant', 'bed', 'dining table', 'toilet', 'tv', 'laptop',
                            'mouse', 'remote', 'keyboard', 'cell phone', 'microwave', 'oven', 'toaster', 'sink',
                            'refrigerator', 'book', 'clock', 'vase', 'scissors', 'teddy bear', 'hair drier', 'toothbrush'
                        ]
                        
                        # Build results
                        detections = []
                        for i in keep_indices[:10]:  # process at most 10
                            class_id = int(valid_class_ids[i])
                            confidence = float(valid_scores[i])
                            class_name = class_names[class_id] if class_id < len(class_names) else f"class_{{class_id}}"
                            
                            detections.append({{
                                'class': class_name,
                                'confidence': confidence,
                                'class_id': class_id,
                                'bbox': [float(x1[i]), float(y1[i]), float(x2[i]), float(y2[i])]
                            }})
                        
                        # Save results
                        with open(out_json, "w", encoding="utf-8") as f:
                            json.dump({{"success": True, "detections": detections}}, f)
                        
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
                        detections = output_data["detections"]
                        print(f"[✅ NPU YOLO] {len(detections)} objects detected")
                        # Print individual detections
                        for detection in detections:
                            class_name = detection.get('class', 'unknown')
                            confidence = detection.get('confidence', 0.0)
                            print(f"[✅ NPU YOLO] detected: {class_name} ({confidence:.3f})")
                        return detections
                    else:
                        print(f"[❌ NPU YOLO] script error: {output_data.get('error')}")
                else:
                    print(f"[⚠️ NPU YOLO] process failed (returncode={result.returncode})")
                    if result.stderr:
                        print(f"[stderr] {result.stderr}")
                
                return None
                
        except Exception as e:
            print(f"[⚠️ NPU YOLO] execution failed: {e}")
            return None

    def detect_objects_with_yolo_onnx(self, image_np):
        """Object detection with YOLO ONNX model (NPU first)"""
        # 1. Try NPU first (Nomic approach)
        try:
            print("[🚀 NPU YOLO] attempting NPU execution...")
            result = self._run_npu_yolo_via_subprocess(image_np)
            if result:
                print("[✅ NPU YOLO] succeeded")
                return result
        except Exception as e:
            print(f"[⚠️ NPU YOLO] failed, falling back to ONNX: {e}")
        
        # 2. ONNX session fallback
        if not self.yolo_onnx_session:
            print("[❌ YOLO ONNX] session is None")
            return []
            
        try:
            import cv2
            
            print("[🚀 YOLO ONNX] starting object detection...")
            
            # YOLOv11 input size (640x640)
            input_size = 640
            
            # Image preprocessing
            original_height, original_width = image_np.shape[:2]
            
            # Resize while keeping aspect ratio
            scale = min(input_size / original_width, input_size / original_height)
            new_width = int(original_width * scale)
            new_height = int(original_height * scale)
            
            # Resize
            resized = cv2.resize(image_np, (new_width, new_height))
            
            # Add padding (center aligned)
            pad_x = (input_size - new_width) // 2
            pad_y = (input_size - new_height) // 2
            
            padded = np.full((input_size, input_size, 3), 114, dtype=np.uint8)  # Gray padding
            padded[pad_y:pad_y+new_height, pad_x:pad_x+new_width] = resized
            
            # Change dimensions (HWC -> CHW) - keep uint8
            transposed = np.transpose(padded, (2, 0, 1))
            batched = np.expand_dims(transposed, axis=0)
            
            print(f"[🔧 YOLO] preprocessing done: {image_np.shape} -> {batched.shape}")
            
            # ONNX inference
            input_name = self.yolo_onnx_session.get_inputs()[0].name
            outputs = self.yolo_onnx_session.run(None, {input_name: batched})
            
            # YOLOv11 output post-processing
            predictions = outputs[0][0]  # (1, 84, 8400) -> (84, 8400)
            
            print(f"[🔧 YOLO] output shape: {predictions.shape}")
            
            # Split coordinates and confidences
            boxes = predictions[:4]  # x, y, w, h
            scores = predictions[4:]  # per-class confidence
            
            # Max confidence and class ID
            class_scores = np.max(scores, axis=0)
            class_ids = np.argmax(scores, axis=0)
            
            # Apply confidence threshold
            conf_threshold = 0.5
            valid_indices = class_scores > conf_threshold
            
            if not np.any(valid_indices):
                print("[❌ YOLO] no objects above confidence threshold")
                return []
            
            valid_boxes = boxes[:, valid_indices]
            valid_scores = class_scores[valid_indices]
            valid_class_ids = class_ids[valid_indices]
            
            # Convert coordinates (center, width, height -> x1, y1, x2, y2)
            x_center = valid_boxes[0]
            y_center = valid_boxes[1]
            width = valid_boxes[2]
            height = valid_boxes[3]
            
            x1 = x_center - width / 2
            y1 = y_center - height / 2
            x2 = x_center + width / 2
            y2 = y_center + height / 2
            
            # Map back to original image coordinates
            x1 = (x1 - pad_x) / scale
            y1 = (y1 - pad_y) / scale
            x2 = (x2 - pad_x) / scale
            y2 = (y2 - pad_y) / scale
            
            # Clip coordinates
            x1 = np.clip(x1, 0, original_width)
            y1 = np.clip(y1, 0, original_height)
            x2 = np.clip(x2, 0, original_width)
            y2 = np.clip(y2, 0, original_height)
            
            # Apply NMS
            boxes_for_nms = np.column_stack([x1, y1, x2, y2])
            keep_indices = self._apply_nms(boxes_for_nms, valid_scores, iou_threshold=0.45)
            
            # Define COCO class names (YOLOv11 default)
            class_names = [
                'person', 'bicycle', 'car', 'motorcycle', 'airplane', 'bus', 'train', 'truck', 'boat',
                'traffic light', 'fire hydrant', 'stop sign', 'parking meter', 'bench', 'bird', 'cat',
                'dog', 'horse', 'sheep', 'cow', 'elephant', 'bear', 'zebra', 'giraffe', 'backpack',
                'umbrella', 'handbag', 'tie', 'suitcase', 'frisbee', 'skis', 'snowboard', 'sports ball',
                'kite', 'baseball bat', 'baseball glove', 'skateboard', 'surfboard', 'tennis racket',
                'bottle', 'wine glass', 'cup', 'fork', 'knife', 'spoon', 'bowl', 'banana', 'apple',
                'sandwich', 'orange', 'broccoli', 'carrot', 'hot dog', 'pizza', 'donut', 'cake',
                'chair', 'couch', 'potted plant', 'bed', 'dining table', 'toilet', 'tv', 'laptop',
                'mouse', 'remote', 'keyboard', 'cell phone', 'microwave', 'oven', 'toaster', 'sink',
                'refrigerator', 'book', 'clock', 'vase', 'scissors', 'teddy bear', 'hair drier', 'toothbrush'
            ]
            
            # Build results
            detections = []
            for i in keep_indices:
                class_id = int(valid_class_ids[i])
                confidence = float(valid_scores[i])
                class_name = class_names[class_id] if class_id < len(class_names) else f"class_{class_id}"
                
                detections.append({
                    'class': class_name,
                    'confidence': confidence,
                    'class_id': class_id,
                    'bbox': [float(x1[i]), float(y1[i]), float(x2[i]), float(y2[i])]
                })
                
                print(f"[✅ YOLO] detected: {class_name} ({confidence:.3f})")
            
            print(f"[✅ YOLO ONNX] {len(detections)} objects detected")
            return detections
            
        except Exception as e:
            print(f"[❌ YOLO ONNX] inference failed: {e}")
            import traceback
            traceback.print_exc()
            return []

    def _apply_nms(self, boxes, scores, iou_threshold=0.45):
        """Apply Non-Maximum Suppression"""
        try:
            import cv2
            
            # Use OpenCV NMS
            indices = cv2.dnn.NMSBoxes(
                boxes.tolist(), 
                scores.tolist(), 
                score_threshold=0.1, 
                nms_threshold=iou_threshold
            )
            
            if len(indices) > 0:
                return indices.flatten()
            else:
                return []
                
        except Exception as e:
            print(f"[⚠️ NMS] OpenCV NMS failed, using manual implementation: {e}")
            
            # Manual NMS implementation
            indices = []
            order = scores.argsort()[::-1]  # sort by confidence descending
            
            while len(order) > 0:
                i = order[0]
                indices.append(i)
                
                if len(order) == 1:
                    break
                
                # Compute IoU
                ious = self._calculate_iou(boxes[i], boxes[order[1:]])
                
                # Keep only boxes at or below the IoU threshold
                keep = np.where(ious <= iou_threshold)[0]
                order = order[keep + 1]
            
            return indices

    def _calculate_iou(self, box1, boxes):
        """Compute IoU (Intersection over Union)"""
        x1_max = np.maximum(box1[0], boxes[:, 0])
        y1_max = np.maximum(box1[1], boxes[:, 1])
        x2_min = np.minimum(box1[2], boxes[:, 2])
        y2_min = np.minimum(box1[3], boxes[:, 3])
        
        intersection_area = np.maximum(0, x2_min - x1_max) * np.maximum(0, y2_min - y1_max)
        
        box1_area = (box1[2] - box1[0]) * (box1[3] - box1[1])
        boxes_area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
        
        union_area = box1_area + boxes_area - intersection_area
        
        return intersection_area / (union_area + 1e-6)
