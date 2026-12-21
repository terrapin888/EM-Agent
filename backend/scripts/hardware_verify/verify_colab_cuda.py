"""Hardware verification script #2: Google Colab (NVIDIA CUDA GPU).

Run inside a Google Colab cell (Runtime -> Change runtime type -> T4 GPU):
    !git clone https://github.com/terrapin888/EM-Agent.git
    %cd EM-Agent/backend
    !pip install -q onnxruntime-gpu torch requests
    !python scripts/hardware_verify/verify_colab_cuda.py
"""

import json
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))


def main():
    print("=== [2] Google Colab NVIDIA CUDA Verification ===")
    try:
        import torch
        print(f"PyTorch: {torch.__version__}, CUDA available: {torch.cuda.is_available()}")
        if torch.cuda.is_available():
            print(f"GPU Device: {torch.cuda.get_device_name(0)}")
    except ImportError:
        print("PyTorch not installed.")

    try:
        import onnxruntime as ort
        providers = ort.get_available_providers()
        print(f"ONNX Runtime {ort.__version__} providers: {providers}")
        assert "CUDAExecutionProvider" in providers, "CUDAExecutionProvider not detected!"
    except Exception as exc:
        print(f"[FAIL] ONNX CUDA check failed: {exc}")
        sys.exit(1)

    from ai.onnx_providers import describe_onnx_runtime, select_onnx_providers
    print(f"EM-Agent ONNX runtime: {describe_onnx_runtime()}")
    print(f"EM-Agent selected providers: {select_onnx_providers()}")

    # Quick synthetic matmul benchmark on CUDA via PyTorch if available
    try:
        import torch
        if torch.cuda.is_available():
            a = torch.randn(2048, 2048, device="cuda")
            b = torch.randn(2048, 2048, device="cuda")
            # Warm up cuBLAS once before timing steady-state matmul latency.
            _ = a @ b
            torch.cuda.synchronize()
            t0 = time.perf_counter()
            _ = a @ b
            torch.cuda.synchronize()
            elapsed_ms = (time.perf_counter() - t0) * 1000
            print(json.dumps({"cuda_matmul_2048_ms": round(elapsed_ms, 2)}, indent=2))
    except Exception as exc:
        print(f"PyTorch CUDA matmul skipped: {exc}")

    print("[PASS] NVIDIA CUDA verification succeeded.")


if __name__ == "__main__":
    main()
