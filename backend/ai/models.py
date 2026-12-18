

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


from ai.embedding import EmbeddingMixin
from ai.yolo import YoloMixin
from ai.ocr import OcrMixin


class AIModels(EmbeddingMixin, YoloMixin, OcrMixin):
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

    def load_summarizer(self):
        """Load summarization model (disabled - uses Qwen)"""
        print("[ℹ️ BART summarization model disabled - using Qwen]")
        return False  # always return False to force Qwen
