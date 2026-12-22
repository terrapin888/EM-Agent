"""Hardware verification script #1: Local Windows PC (CPU / DirectML / CUDA + local LLM runtimes).

Usage (from backend/):
    python scripts/hardware_verify/verify_local_windows.py
"""

import json
import platform
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from ai.onnx_providers import describe_onnx_runtime, select_onnx_providers  # noqa: E402
from ai.llm_provider import detect_runtime_capabilities  # noqa: E402


def main():
    print("=== [1] Local Windows Hardware & Runtime Verification ===")
    print(f"OS: {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"Python: {platform.python_version()}")

    onnx_info = describe_onnx_runtime()
    preferred = select_onnx_providers()
    print("\n--- ONNX Runtime Providers ---")
    print(json.dumps({"runtime": onnx_info, "selected": preferred}, indent=2, default=str))

    print("\n--- Local LLM Runtimes Probe ---")
    capabilities = detect_runtime_capabilities(probe_local_servers=True)
    print(json.dumps(capabilities, indent=2, default=str))


if __name__ == "__main__":
    main()
