"""EmbeddingMixin extracted from ai/models.py."""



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


class EmbeddingMixin:
    def _run_npu_embed_via_subprocess(self, texts):
        """
        After activating the QNN-only venv in PowerShell,
        runs a separate temporary Python script to generate embeddings on the NPU (HTP).
        Returns a list of float32 ndarrays on success, None on failure.
        """
        if not (
            os.path.isdir(QNN_DIR_PATH)
            and os.path.isfile(QNN_SETUP_PS1)
            and os.path.isfile(QNN_ONNX_MODEL_PATH)
        ):
            return None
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
