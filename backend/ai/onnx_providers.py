"""Multi-processor ONNX Runtime Execution Provider selection and model path resolution."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_ONNX_MODEL_DIR = BACKEND_DIR / "models" / "onnx_model"

# Ordered from dedicated NPU accelerators -> discrete/integrated GPUs -> universal CPU fallback.
DEFAULT_PROVIDER_PRIORITY: tuple[str, ...] = (
    "QNNExecutionProvider",       # Qualcomm Snapdragon NPU
    "OpenVINOExecutionProvider",  # Intel Core Ultra NPU / iGPU / CPU
    "VitisAIExecutionProvider",   # AMD Ryzen AI NPU
    "CUDAExecutionProvider",      # NVIDIA CUDA GPU
    "CoreMLExecutionProvider",    # Apple Silicon ANE / GPU
    "DmlExecutionProvider",       # Windows DirectML (Intel/AMD/NVIDIA GPU)
    "ROCMExecutionProvider",      # AMD ROCm GPU
    "CPUExecutionProvider",       # Universal CPU fallback
)

_NPU_PROVIDERS = {
    "QNNExecutionProvider",
    "OpenVINOExecutionProvider",
    "VitisAIExecutionProvider",
}

_GPU_PROVIDERS = {
    "CUDAExecutionProvider",
    "CoreMLExecutionProvider",
    "DmlExecutionProvider",
    "ROCMExecutionProvider",
}


def provider_device_label(provider_name: str) -> str:
    """Classify an ONNX Execution Provider into NPU, GPU, or CPU."""
    if provider_name in _NPU_PROVIDERS:
        if provider_name == "OpenVINOExecutionProvider":
            dev = os.getenv("OPENVINO_DEVICE_TYPE", "").strip().upper()
            if dev.startswith("GPU"):
                return "GPU"
            if dev == "CPU":
                return "CPU"
        return "NPU"
    if provider_name in _GPU_PROVIDERS:
        return "GPU"
    return "CPU"


def default_provider_options(provider_name: str) -> dict[str, str | int]:
    """Return sensible default options for a given ONNX Execution Provider."""
    if provider_name == "QNNExecutionProvider":
        return {
            "backend_path": os.getenv("QNN_BACKEND_PATH", "QnnHtp.dll"),
            "htp_performance_mode": os.getenv("QNN_HTP_MODE", "high_performance"),
        }
    if provider_name == "OpenVINOExecutionProvider":
        device_type = os.getenv("OPENVINO_DEVICE_TYPE", "NPU_FP16").strip()
        return {"device_type": device_type} if device_type else {}
    if provider_name == "CUDAExecutionProvider":
        return {"device_id": int(os.getenv("CUDA_DEVICE_ID", "0"))}
    return {}


def _safe_available_providers() -> tuple[bool, list[str]]:
    """Query onnxruntime.get_available_providers() safely, ignoring mock stubs."""
    try:
        import onnxruntime as ort

        getter = getattr(ort, "get_available_providers", None)
        if not callable(getter):
            return False, []
        providers = getter()
        if isinstance(providers, (list, tuple)) and all(isinstance(p, str) for p in providers):
            return True, list(providers)
    except Exception:
        pass
    return False, []


def select_onnx_providers(
    available_providers: Iterable[str] | None = None,
    override_order: Iterable[str] | None = None,
) -> list[tuple[str, dict[str, str | int]]]:
    """Build an ordered list of (provider_name, provider_options) for available hardware."""
    if override_order is not None:
        priority = [p.strip() for p in override_order if p and p.strip()]
    else:
        env_order = os.getenv("ONNX_PROVIDER_ORDER", "").strip()
        if env_order:
            priority = [p.strip() for p in env_order.split(",") if p.strip()]
        else:
            priority = list(DEFAULT_PROVIDER_PRIORITY)

    if available_providers is None:
        installed, detected = _safe_available_providers()
        avail_set = set(detected) if installed else {"CPUExecutionProvider"}
    else:
        avail_set = {p for p in available_providers if isinstance(p, str)}

    selected: list[tuple[str, dict[str, str | int]]] = []
    seen: set[str] = set()
    for name in priority:
        if name in avail_set and name not in seen:
            selected.append((name, default_provider_options(name)))
            seen.add(name)

    if "CPUExecutionProvider" not in seen:
        selected.append(("CPUExecutionProvider", {}))

    return selected


def describe_onnx_runtime() -> dict[str, object]:
    """Return a JSON-serializable summary of available and prioritized ONNX providers."""
    installed, avail = _safe_available_providers()
    selected = select_onnx_providers(available_providers=avail if installed else None)
    return {
        "installed": installed,
        "available_providers": avail,
        "selected_priority": [name for name, _ in selected],
    }


def resolve_onnx_model_path(
    relative_subpath: str,
    env_var: str | None = None,
    legacy_path: str | None = None,
) -> str:
    """Resolve an ONNX model path via env var, ONNX_MODEL_DIR, repo default, or legacy path."""
    if env_var:
        explicit = os.getenv(env_var, "").strip()
        if explicit:
            return explicit

    base_dir_env = os.getenv("ONNX_MODEL_DIR", "").strip()
    if base_dir_env:
        candidate = Path(base_dir_env) / relative_subpath
        if candidate.exists():
            return str(candidate)

    repo_candidate = DEFAULT_ONNX_MODEL_DIR / relative_subpath
    if repo_candidate.exists():
        return str(repo_candidate)

    if legacy_path and os.path.exists(legacy_path):
        return legacy_path

    # Return repo-relative path as canonical default when no file exists yet.
    return str(repo_candidate)
