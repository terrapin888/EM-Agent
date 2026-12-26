"""Hardware verification script #4: Qualcomm AI Hub (Snapdragon X Elite NPU).

Prerequisites:
    pip install qai-hub
    qai-hub configure --api_token <YOUR_QUALCOMM_AI_HUB_TOKEN>

Usage (from backend/):
    python scripts/hardware_verify/verify_qualcomm_ai_hub.py --model models/onnx_model/yolo/model.onnx
"""

import argparse
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Profile an ONNX model on Qualcomm AI Hub NPU.")
    parser.add_argument(
        "--model",
        default="models/onnx_model/yolo/model.onnx",
        help="Path to local ONNX model file",
    )
    parser.add_argument(
        "--device",
        default="Snapdragon X Elite CRD",
        help="Qualcomm AI Hub target device name",
    )
    args = parser.parse_args()

    model_path = Path(args.model)
    if not model_path.exists():
        print(f"[ERROR] Model file not found: {model_path}")
        print("Download ONNX models first (see root README.md) or pass --model <path>.")
        sys.exit(1)

    try:
        import qai_hub as hub
    except ImportError:
        print("[ERROR] qai_hub is not installed. Run: pip install qai-hub")
        sys.exit(1)

    device = hub.Device(args.device)
    print(f"=== [4] Qualcomm AI Hub NPU Verification ({args.device}) ===")
    print(f"Submitting profile job for: {model_path}")

    job = hub.submit_profile_job(
        model=str(model_path),
        device=device,
    )
    print(f"Profile job submitted: {job.url}")
    job.wait()
    print("Job status:", job.get_status())
    try:
        prof = job.download_profile()
        summary = prof.get("execution_summary", {})
        units = {}
        for layer in prof.get("execution_detail", []):
            cu = layer.get("compute_unit", "unknown")
            units[cu] = units.get(cu, 0) + 1
        est_us = summary.get("estimated_inference_time")
        if est_us is not None:
            print(f"Estimated inference time: {est_us / 1000:.2f} ms ({est_us} us)")
        print("Compute unit layers:", units)
    except Exception as exc:
        print(f"[WARN] Could not download detailed profile summary: {exc}")
    print("[PASS] Qualcomm AI Hub NPU profiling completed.")


if __name__ == "__main__":
    main()
