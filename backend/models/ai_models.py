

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

from models.onnx_providers import (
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

class AIModels:
    def __init__(self, config):
        self.config = config
        
        # Model instances
        self.yolo_model = None
        self.qwen_model = None
        self.qwen_tokenizer = None
        self.ocr_reader = None
        self.summarizer = None
        
        # Initialize ONNX models
        self.onnx_session = None
        self.bert_tokenizer = None
        self.easyocr_detector_session = None
        self.easyocr_recognizer_session = None
        self.yolo_onnx_session = None
        
        # Add NPU sessions (full NPU pipeline)
        self.npu_detector_session = None
        self.npu_recognizer_session = None
        self.npu_yolo_session = None
        
        # Nomic ONNX model (GPU first, CPU fallback)
        if USE_ONNX and os.path.exists(ONNX_MODEL_PATH):
            self.onnx_session = self._load_onnx_model(ONNX_MODEL_PATH, "Nomic embedding")
            if self.onnx_session:
                try:
                    # (name kept as-is) switched to the nomic tokenizer for matching accuracy
                    self.bert_tokenizer = AutoTokenizer.from_pretrained("nomic-ai/nomic-embed-text-v1.5", use_fast=True)
                    self._reset_console_color()
                    print("[✅ ONNX] Nomic model loaded!")
                except Exception as e:
                    self._reset_console_color()
                    print(f"[❌ ONNX] Failed to load Nomic tokenizer: {e}")
                    self.onnx_session = None
        
        # EasyOCR ONNX models (GPU first, CPU fallback)
        if USE_EASYOCR_ONNX:
            if os.path.exists(EASYOCR_DETECTOR_PATH):
                self.easyocr_detector_session = self._load_onnx_model(EASYOCR_DETECTOR_PATH, "EasyOCR Detector")
                if self.easyocr_detector_session:
                    print("[✅ EasyOCR] Detector model loaded!")
                else:
                    print("[❌ EasyOCR] Failed to load Detector model!")
                self._reset_console_color()
            else:
                print(f"[❌ EasyOCR] Detector model file not found: {EASYOCR_DETECTOR_PATH}")
            
            if os.path.exists(EASYOCR_RECOGNIZER_PATH):
                self.easyocr_recognizer_session = self._load_onnx_model(EASYOCR_RECOGNIZER_PATH, "EasyOCR Recognizer")
                if self.easyocr_recognizer_session:
                    print("[✅ EasyOCR] Recognizer model loaded!")
                else:
                    print("[❌ EasyOCR] Failed to load Recognizer model!")
                self._reset_console_color()
            else:
                print(f"[❌ EasyOCR] Recognizer model file not found: {EASYOCR_RECOGNIZER_PATH}")
        
        # YOLO ONNX model (GPU first, CPU fallback)
        if USE_YOLO_ONNX and os.path.exists(YOLO_ONNX_PATH):
            try:
                self.yolo_onnx_session = self._load_onnx_model(YOLO_ONNX_PATH, "YOLOv11 object detection")
            except Exception as e:
                print(f"[⚠️ YOLO] GPU load failed, retrying on CPU: {e}")
                # Load on CPU only
                self.yolo_onnx_session = ort.InferenceSession(
                    YOLO_ONNX_PATH,
                    providers=['CPUExecutionProvider']
                )
                print("[✅ YOLO] Loaded on CPU!")
            self._reset_console_color()  # reset colors after YOLO loading too
        
        # Try loading NPU sessions (using QNN directly)
        if USE_EASYOCR_ONNX:
            if os.path.exists(EASYOCR_DETECTOR_PATH) and os.path.exists(EASYOCR_RECOGNIZER_PATH):
                self._try_load_npu_sessions()
        
        # Nomic API login (fallback)
        if NOMIC_API_AVAILABLE and not self.onnx_session:
            try:
                login(token=config.NOMIC_TOKEN)
                print("[✅ Nomic API login complete]")
            except:
                print("[⚠️ Nomic API login failed]")
    
    def _reset_console_color(self):
        """Reset console colors (restore colors after ONNX errors)"""
        import sys
        if sys.platform == "win32":
            import os
            os.system('')  # enable ANSI on Windows console
        print('\033[0m', end='')  # ANSI reset code
    
    def _load_onnx_model(self, model_path, model_name):
        """Load ONNX model across prioritized accelerators (NPU -> GPU -> CPU)."""
        # Set ONNX log level to WARNING (hide error messages)
        ort.set_default_logger_severity(3)  # 0=VERBOSE, 1=INFO, 2=WARNING, 3=ERROR, 4=FATAL

        providers_to_try = select_onnx_providers()

        for provider_name, provider_options in providers_to_try:
            device_type = provider_device_label(provider_name)
            try:
                print(f"[🚀 ONNX] attempting to load {model_name} model ({device_type}: {provider_name})...")

                session = ort.InferenceSession(
                    model_path,
                    providers=[provider_name],
                    provider_options=[provider_options],
                )

                # Check the provider actually in use
                actual_provider = session.get_providers()[0]
                actual_device = provider_device_label(actual_provider)

                self._reset_console_color()
                print(f"[✅ ONNX] {model_name} model loaded! ({actual_device}: {actual_provider})")

                return session

            except Exception as e:
                # Handle accelerator failures quietly, log CPU failures
                if device_type == "CPU":
                    print(f"[❌ ONNX] {model_name} {device_type} load failed: {e}")
                continue

        print(f"[❌ ONNX] {model_name} model load failed - tried all providers")
        return None
    
    def _try_load_npu_sessions(self):
        """Try loading NPU sessions (directly in the main process)"""
        try:
            print("[🚀 NPU] attempting to load NPU sessions in main process...")
            
            # QNN session options
            so = ort.SessionOptions()
            so.add_session_config_entry("session.disable_cpu_ep_fallback", "0")
            
            ep_opts = {
                "backend_path": "QnnHtp.dll",
                "htp_performance_mode": "high_performance",
            }
            
            # Create Detector session
            try:
                print("[🚀 NPU] creating Detector session...")
                self.npu_detector_session = ort.InferenceSession(
                    EASYOCR_DETECTOR_PATH,
                    sess_options=so,
                    providers=["QNNExecutionProvider"],
                    provider_options=[ep_opts]
                )
                print("[✅ NPU] Detector session created!")
            except Exception as e:
                print(f"[❌ NPU] Detector session failed: {e}")
                self.npu_detector_session = None
            
            # Create NPU Recognizer session
            try:
                print("[🚀 NPU] creating Recognizer session...")
                self.npu_recognizer_session = ort.InferenceSession(
                    EASYOCR_RECOGNIZER_PATH,
                    sess_options=so,
                    providers=["QNNExecutionProvider"],
                    provider_options=[ep_opts]
                )
                print("[✅ NPU] Recognizer session created!")
            except Exception as e:
                print(f"[❌ NPU] Recognizer session failed: {e}")
                self.npu_recognizer_session = None
            
            # Create YOLO NPU session (optional)
            if os.path.exists(YOLO_ONNX_PATH):
                try:
                    print("[🚀 NPU] creating YOLO session...")
                    self.npu_yolo_session = ort.InferenceSession(
                        YOLO_ONNX_PATH,
                        sess_options=so,
                        providers=["QNNExecutionProvider"],
                        provider_options=[ep_opts]
                    )
                    print("[✅ NPU] YOLO session created!")
                except Exception as e:
                    print(f"[❌ NPU] YOLO session failed: {e}")
                    self.npu_yolo_session = None
            
            if self.npu_detector_session and self.npu_recognizer_session:
                print("[🎉 NPU] full NPU pipeline sessions ready!")
            else:
                print("[⚠️ NPU] some NPU sessions failed to load")
                
        except Exception as e:
            print(f"[❌ NPU] main process NPU loading failed: {e}")
            # Set all NPU sessions to None
            self.npu_detector_session = None
            self.npu_recognizer_session = None
            self.npu_yolo_session = None
    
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
    
    def load_qwen_model(self):
        """Load Qwen model (GPU first, CPU fallback)"""
        if self.qwen_model is None:
            print("[🤖 Loading Qwen model]")
            
            # Load tokenizer
            try:
                self.qwen_tokenizer = AutoTokenizer.from_pretrained(
                    self.config.QWEN_MODEL, 
                    trust_remote_code=True
                )
                print("[✅ Qwen tokenizer loaded]")
            except Exception as e:
                print(f"[❌ Qwen tokenizer load failed] {str(e)}")
                return False
            
            # Load model (try GPU first)
            if torch.cuda.is_available():
                try:
                    print("[🚀 Qwen] attempting GPU load...")
                    self.qwen_model = AutoModelForCausalLM.from_pretrained(
                        self.config.QWEN_MODEL,
                        torch_dtype=torch.float16,
                        trust_remote_code=True,
                        device_map=None
                    )
                    self.qwen_model.to("cuda")
                    self.qwen_model.eval()
                    print("[✅ Qwen] Loaded on GPU!")
                    return True
                except Exception as e:
                    print(f"[⚠️ Qwen] GPU load failed, falling back to CPU: {str(e)}")
            
            # CPU fallback
            try:
                print("[🚀 Qwen] attempting CPU load...")
                self.qwen_model = AutoModelForCausalLM.from_pretrained(
                    self.config.QWEN_MODEL,
                    torch_dtype=torch.float32,
                    trust_remote_code=True,
                    low_cpu_mem_usage=True
                )
                self.qwen_model.to("cpu")
                self.qwen_model.eval()
                print("[✅ Qwen] Loaded on CPU!")
                return True
            except Exception as e:
                print(f"[❌ Qwen] CPU load also failed: {str(e)}")
                return False
        return True
    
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
    
    def load_summarizer(self):
        """Load summarization model (disabled - uses Qwen)"""
        print("[ℹ️ BART summarization model disabled - using Qwen]")
        return False  # always return False to force Qwen
    
    # ---------------- NPU first: generate embeddings in external QNN venv ----------------
    def _run_npu_embed_via_subprocess(self, texts):
        """
        After activating the QNN-only venv in PowerShell,
        runs a separate temporary Python script to generate embeddings on the NPU (HTP).
        Returns a list of float32 ndarrays on success, None on failure.
        """
        try:
            # Prepare temp files
            with tempfile.TemporaryDirectory() as td:
                td_path = Path(td)
                in_json = td_path / "input.json"
                out_npy = td_path / "embeddings.npy"
                script_py = td_path / "npu_embed_runner.py"

                # Save input data
                payload = {
                    "texts": texts,
                    "onnx_model_path": QNN_ONNX_MODEL_PATH
                }
                in_json.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

                # Write temp Python script (provided NPU code + I/O)
                script_code = textwrap.dedent(rf"""
                    import json, sys, numpy as np, onnxruntime as ort, time
                    from transformers import AutoTokenizer

                    in_json = r"{in_json}"
                    out_npy = r"{out_npy}"

                    data = json.loads(open(in_json, "r", encoding="utf-8").read())
                    texts = data["texts"]
                    onnx_model_path = data["onnx_model_path"]

                    so = ort.SessionOptions()
                    so.add_session_config_entry("session.disable_cpu_ep_fallback", "1")

                    ep_opts = {{
                        "backend_path": "QnnHtp.dll",
                        "htp_performance_mode": "high_performance",
                    }}

                    session = ort.InferenceSession(
                        onnx_model_path,
                        sess_options=so,
                        providers=["QNNExecutionProvider"],
                        provider_options=[ep_opts],
                    )

                    in_names = [i.name for i in session.get_inputs()]
                    out_name = session.get_outputs()[0].name

                    def pick(cands, target):
                        for nm in cands:
                            low = nm.lower()
                            if target=="tokens" and "token" in low: return nm
                            if target=="mask" and "mask" in low: return nm
                        return None

                    name_tokens = "input_tokens" if "input_tokens" in in_names else pick(in_names, "tokens")
                    name_mask   = "attention_masks" if "attention_masks" in in_names else pick(in_names, "mask")
                    assert name_tokens and name_mask, f"Failed to map input names: {{in_names}}"

                    tokenizer = AutoTokenizer.from_pretrained("nomic-ai/nomic-embed-text-v1.5", use_fast=True)
                    MAX_LEN = 128

                    def enc_one(t):
                        e = tokenizer(t, padding="max_length", truncation=True, max_length=MAX_LEN, return_tensors="np")
                        return {{
                            name_tokens: e["input_ids"].astype(np.int32),
                            name_mask:   e["attention_mask"].astype(np.float32),
                        }}

                    # Warm-up
                    if len(texts) > 0:
                        wf = enc_one(texts[0])
                        for _ in range(2): _ = session.run([out_name], wf)

                    embs = []
                    for t in texts:
                        out = session.run([out_name], enc_one(t))[0]  # (1, D)
                        embs.append(out[0].astype(np.float32))        # raw embedding (not normalized)

                    arr = np.stack(embs, axis=0)  # (N, D)
                    np.save(out_npy, arr)
                """).strip()
                script_py.write_text(script_code, encoding="utf-8")

                # Build PowerShell command: activate QNN venv -> change working dir -> run Python
                ps_cmd = (
                    f"& {{"
                    f"  cd '{QNN_DIR_PATH}'; "
                    f"  . '{QNN_SETUP_PS1}'; "
                    f"  Activate_ORT_QNN_VENV -rootDirPath '{QNN_DIR_PATH}'; "
                    f"  Set-Location '{os.getcwd()}'; "  # keep backend working directory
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

                # Log output (for reference)
                if result.stdout:
                    print("[ℹ️ NPU stdout]", result.stdout.strip())
                if result.stderr:
                    print("[ℹ️ NPU stderr]", result.stderr.strip())

                # Check result
                if result.returncode == 0 and out_npy.exists():
                    embs = np.load(out_npy).astype(np.float32)
                    # Convert to list[np.ndarray] (compatible with existing return format)
                    return [embs[i] for i in range(embs.shape[0])]
                else:
                    print(f"[⚠️ NPU] subprocess failed (returncode={result.returncode})")
                    return None

        except Exception as e:
            print(f"[⚠️ NPU] execution failed: {e}")
            return None

    def _get_embeddings(self, texts):
        """Generate text embeddings (ONNX first, API fallback)
        - First try external NPU (QNN) execution
        - On failure, fall back to the existing path (ONNX session in current venv -> Nomic API)
        """
        # 1) Try external NPU (QNN) execution first
        try:
            print("[🚀 NPU] attempting embeddings in external QNN venv...")
            npu_embs = self._run_npu_embed_via_subprocess(texts)
            if npu_embs and len(npu_embs) == len(texts):
                print("[✅ NPU] embeddings generated (QNN/HTP)")
                return {'embeddings': npu_embs}
            else:
                print("[ℹ️ NPU] embeddings not generated or count mismatch -> falling back")
        except Exception as e:
            print(f"[⚠️ NPU] exception occurred -> falling back: {e}")

        # 2) Use ONNX session in current venv (GPU -> CPU)
        if self.onnx_session and self.bert_tokenizer:
            # Use ONNX model
            try:
                print(f"[🚀 ONNX] starting embedding generation - {len(texts)} texts")
                embeddings = []
                for i, text in enumerate(texts):
                    inputs = self.bert_tokenizer(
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
                    embeddings.append(outputs[0][0])
                    print(f"[✅ ONNX] text {i+1}/{len(texts)} embedded (dim: {len(outputs[0][0])})")
                
                print(f"[🎉 ONNX] all embeddings generated!")
                return {'embeddings': embeddings}
            except Exception as e:
                print(f"[⚠️ ONNX] embedding generation failed: {e}")
        
        # 3) Use Nomic API (fallback)
        if NOMIC_API_AVAILABLE:
            return embed.text(texts, model='nomic-embed-text-v1', task_type='classification')
        else:
            raise Exception("No embedding model available.")
    
    def classify_email(self, text):
        """Classify email"""
        try:
            text_inputs = [text] + self.config.CANDIDATE_LABELS
            result = self._get_embeddings(text_inputs)
            
            embedding_list = result['embeddings']
            email_embedding = [embedding_list[0]]
            label_embeddings = embedding_list[1:]
            
            from sklearn.metrics.pairwise import cosine_similarity
            scores = cosine_similarity(email_embedding, label_embeddings)[0]
            best_index = scores.argmax()
            
            return {
                'classification': self.config.CANDIDATE_LABELS[best_index],
                'confidence': scores[best_index]
            }
            
        except Exception as e:
            print(f"[⚠️ Classification failed] {str(e)}")
            return {'classification': 'unknown', 'confidence': 0.0}
    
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
