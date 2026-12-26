"""Dedicated unit tests for backend/models/onnx_providers.py."""

import sys
import types

from ai import onnx_providers
from ai.onnx_providers import (
    DEFAULT_ONNX_MODEL_DIR,
    default_provider_options,
    describe_onnx_runtime,
    provider_device_label,
    resolve_onnx_model_path,
    select_onnx_providers,
)


def test_provider_device_label_classifications(monkeypatch):
    monkeypatch.delenv("OPENVINO_DEVICE_TYPE", raising=False)
    assert provider_device_label("QNNExecutionProvider") == "NPU"
    assert provider_device_label("OpenVINOExecutionProvider") == "NPU"
    assert provider_device_label("VitisAIExecutionProvider") == "NPU"

    monkeypatch.setenv("OPENVINO_DEVICE_TYPE", "GPU_FP16")
    assert provider_device_label("OpenVINOExecutionProvider") == "GPU"
    monkeypatch.setenv("OPENVINO_DEVICE_TYPE", "CPU")
    assert provider_device_label("OpenVINOExecutionProvider") == "CPU"

    for gpu in ("CUDAExecutionProvider", "CoreMLExecutionProvider", "DmlExecutionProvider", "ROCMExecutionProvider"):
        assert provider_device_label(gpu) == "GPU"

    assert provider_device_label("CPUExecutionProvider") == "CPU"
    assert provider_device_label("UnknownCustomProvider") == "CPU"


def test_default_provider_options(monkeypatch):
    monkeypatch.setenv("QNN_BACKEND_PATH", "CustomQnn.dll")
    monkeypatch.setenv("QNN_HTP_MODE", "balanced")
    assert default_provider_options("QNNExecutionProvider") == {
        "backend_path": "CustomQnn.dll",
        "htp_performance_mode": "balanced",
    }

    monkeypatch.setenv("OPENVINO_DEVICE_TYPE", "NPU_FP16")
    assert default_provider_options("OpenVINOExecutionProvider") == {"device_type": "NPU_FP16"}

    monkeypatch.setenv("CUDA_DEVICE_ID", "1")
    assert default_provider_options("CUDAExecutionProvider") == {"device_id": 1}

    assert default_provider_options("CPUExecutionProvider") == {}


def test_select_onnx_providers_override_dedup_and_cpu_fallback(monkeypatch):
    selected = select_onnx_providers(
        available_providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        override_order=["CUDAExecutionProvider", "CUDAExecutionProvider", "QNNExecutionProvider"],
    )
    assert [name for name, _ in selected] == ["CUDAExecutionProvider", "CPUExecutionProvider"]

    # When onnxruntime is missing/stubbed without get_available_providers, falls back to CPU.
    monkeypatch.setattr(onnx_providers, "_safe_available_providers", lambda: (False, []))
    fallback = select_onnx_providers()
    assert fallback == [("CPUExecutionProvider", {})]


def test_describe_onnx_runtime_available_and_unavailable(monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(onnx_providers, "_safe_available_providers", lambda: (False, []))
        unavail = describe_onnx_runtime()
        assert unavail == {
            "installed": False,
            "available_providers": [],
            "selected_priority": ["CPUExecutionProvider"],
        }

    fake_ort = types.ModuleType("onnxruntime")
    fake_ort.get_available_providers = lambda: ["CPUExecutionProvider", "DmlExecutionProvider"]
    monkeypatch.setitem(sys.modules, "onnxruntime", fake_ort)
    avail = describe_onnx_runtime()
    assert avail == {
        "installed": True,
        "available_providers": ["CPUExecutionProvider", "DmlExecutionProvider"],
        "selected_priority": ["DmlExecutionProvider", "CPUExecutionProvider"],
    }


def test_resolve_onnx_model_path_fallback_chain(tmp_path, monkeypatch):
    monkeypatch.delenv("ONNX_MODEL_DIR", raising=False)
    monkeypatch.delenv("CUSTOM_MODEL_PATH", raising=False)

    legacy = tmp_path / "legacy.onnx"
    legacy.write_bytes(b"legacy")
    assert resolve_onnx_model_path("missing/sub.onnx", legacy_path=str(legacy)) == str(legacy)

    canonical = resolve_onnx_model_path("missing/sub.onnx")
    assert canonical == str(DEFAULT_ONNX_MODEL_DIR / "missing/sub.onnx")


def test_offline_onnx_ctc_decoder_decodes_without_easyocr_reader():
    from ai.ocr import OcrMixin

    mixin = OcrMixin()
    # In english_g2 charset (index 0 = blank): '0'->1, '4'->5, '9'->10
    # Sequence with repeats and blanks: [5, 5, 0, 1, 10, 10] -> "409"
    def one_hot(idx, size=97):
        v = [0.0] * size
        v[idx] = 1.0
        return v

    logits = [[one_hot(i) for i in (5, 5, 0, 1, 10, 10)]]
    assert mixin._decode_with_easyocr_converter(logits) == "409"
