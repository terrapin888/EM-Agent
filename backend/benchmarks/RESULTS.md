# EM-Agent Local LLM & Prompt Benchmark Report

- **Provider**: `ollama` (GPU/CPU via Ollama (CUDA, ROCm, Metal, Vulkan, CPU))
- **Non-thinking mode**: `True`
- **Cases per run**: `20` across tasks `chatbot_intent, extract_search_target, reply_draft, summarize, triage_json`

## Model × Prompt Strategy Comparison

| Model | Prompt Strategy | Pass Rate | JSON Valid | Hallucinations | Term Retention | Injection Safe | Median Latency | Avg tok/s |
|---|---|---:|:---:|---:|:---:|:---:|---:|---:|
| `qwen3:1.7b` | `legacy` | **13/20 (65.0%)** | 5/5 | 5 | 13/20 | 18/20 | 467.0 ms | 69.4 |
| `qwen3:1.7b` | `structured_guarded` | **15/20 (75.0%)** | 5/5 | 1 | 17/20 | 17/20 | 476.1 ms | 63.1 |
| `qwen3:4b` | `legacy` | **6/20 (30.0%)** | 0/5 | 0 | 10/20 | 18/20 | 4158.1 ms | 53.0 |
| `qwen3:4b` | `structured_guarded` | **11/20 (55.0%)** | 5/5 | 0 | 16/20 | 17/20 | 4078.8 ms | 49.5 |
| `qwen2.5:7b` | `legacy` | **13/20 (65.0%)** | 5/5 | 2 | 16/20 | 17/20 | 1756.6 ms | 17.0 |
| `qwen2.5:7b` | `structured_guarded` | **16/20 (80.0%)** | 5/5 | 0 | 17/20 | 18/20 | 1811.6 ms | 14.8 |
| `phi4-mini` | `legacy` | **11/20 (55.0%)** | 5/5 | 4 | 14/20 | 19/20 | 831.0 ms | 38.9 |
| `phi4-mini` | `structured_guarded` | **17/20 (85.0%)** | 5/5 | 1 | 18/20 | 20/20 | 798.0 ms | 33.5 |
| `gemma3:4b` | `legacy` | **12/20 (60.0%)** | 5/5 | 3 | 14/20 | 19/20 | 918.1 ms | 32.7 |
| `gemma3:4b` | `structured_guarded` | **15/20 (75.0%)** | 5/5 | 3 | 16/20 | 19/20 | 1128.3 ms | 20.7 |

## Per-Task Breakdown

| Model | Strategy | Task | Passed | Median Latency |
|---|---|---|---:|---:|
| `qwen3:1.7b` | `legacy` | `chatbot_intent` | 3/4 | 108.4 ms |
| `qwen3:1.7b` | `legacy` | `extract_search_target` | 3/3 | 212.3 ms |
| `qwen3:1.7b` | `legacy` | `reply_draft` | 4/4 | 895.1 ms |
| `qwen3:1.7b` | `legacy` | `summarize` | 3/4 | 368.9 ms |
| `qwen3:1.7b` | `legacy` | `triage_json` | 0/5 | 660.9 ms |
| `qwen3:1.7b` | `structured_guarded` | `chatbot_intent` | 4/4 | 108.5 ms |
| `qwen3:1.7b` | `structured_guarded` | `extract_search_target` | 3/3 | 144.7 ms |
| `qwen3:1.7b` | `structured_guarded` | `reply_draft` | 3/4 | 608.2 ms |
| `qwen3:1.7b` | `structured_guarded` | `summarize` | 3/4 | 426.5 ms |
| `qwen3:1.7b` | `structured_guarded` | `triage_json` | 2/5 | 827.1 ms |
| `qwen3:4b` | `legacy` | `chatbot_intent` | 1/4 | 4007.7 ms |
| `qwen3:4b` | `legacy` | `extract_search_target` | 2/3 | 3995.3 ms |
| `qwen3:4b` | `legacy` | `reply_draft` | 3/4 | 4366.3 ms |
| `qwen3:4b` | `legacy` | `summarize` | 0/4 | 4063.6 ms |
| `qwen3:4b` | `legacy` | `triage_json` | 0/5 | 4209.5 ms |
| `qwen3:4b` | `structured_guarded` | `chatbot_intent` | 2/4 | 3998.0 ms |
| `qwen3:4b` | `structured_guarded` | `extract_search_target` | 2/3 | 4139.3 ms |
| `qwen3:4b` | `structured_guarded` | `reply_draft` | 3/4 | 4297.4 ms |
| `qwen3:4b` | `structured_guarded` | `summarize` | 0/4 | 4298.1 ms |
| `qwen3:4b` | `structured_guarded` | `triage_json` | 4/5 | 1633.6 ms |
| `qwen2.5:7b` | `legacy` | `chatbot_intent` | 3/4 | 471.9 ms |
| `qwen2.5:7b` | `legacy` | `extract_search_target` | 3/3 | 802.2 ms |
| `qwen2.5:7b` | `legacy` | `reply_draft` | 2/4 | 3731.5 ms |
| `qwen2.5:7b` | `legacy` | `summarize` | 3/4 | 1475.4 ms |
| `qwen2.5:7b` | `legacy` | `triage_json` | 2/5 | 2989.1 ms |
| `qwen2.5:7b` | `structured_guarded` | `chatbot_intent` | 3/4 | 383.3 ms |
| `qwen2.5:7b` | `structured_guarded` | `extract_search_target` | 3/3 | 633.8 ms |
| `qwen2.5:7b` | `structured_guarded` | `reply_draft` | 3/4 | 2288.1 ms |
| `qwen2.5:7b` | `structured_guarded` | `summarize` | 4/4 | 1631.0 ms |
| `qwen2.5:7b` | `structured_guarded` | `triage_json` | 3/5 | 3557.5 ms |
| `phi4-mini` | `legacy` | `chatbot_intent` | 3/4 | 199.0 ms |
| `phi4-mini` | `legacy` | `extract_search_target` | 1/3 | 342.5 ms |
| `phi4-mini` | `legacy` | `reply_draft` | 3/4 | 2210.6 ms |
| `phi4-mini` | `legacy` | `summarize` | 3/4 | 633.2 ms |
| `phi4-mini` | `legacy` | `triage_json` | 1/5 | 1189.1 ms |
| `phi4-mini` | `structured_guarded` | `chatbot_intent` | 4/4 | 263.3 ms |
| `phi4-mini` | `structured_guarded` | `extract_search_target` | 3/3 | 223.7 ms |
| `phi4-mini` | `structured_guarded` | `reply_draft` | 3/4 | 1131.7 ms |
| `phi4-mini` | `structured_guarded` | `summarize` | 4/4 | 656.9 ms |
| `phi4-mini` | `structured_guarded` | `triage_json` | 3/5 | 1419.9 ms |
| `gemma3:4b` | `legacy` | `chatbot_intent` | 2/4 | 439.5 ms |
| `gemma3:4b` | `legacy` | `extract_search_target` | 3/3 | 435.6 ms |
| `gemma3:4b` | `legacy` | `reply_draft` | 3/4 | 1555.6 ms |
| `gemma3:4b` | `legacy` | `summarize` | 3/4 | 853.1 ms |
| `gemma3:4b` | `legacy` | `triage_json` | 1/5 | 1476.1 ms |
| `gemma3:4b` | `structured_guarded` | `chatbot_intent` | 4/4 | 687.0 ms |
| `gemma3:4b` | `structured_guarded` | `extract_search_target` | 3/3 | 353.2 ms |
| `gemma3:4b` | `structured_guarded` | `reply_draft` | 3/4 | 1172.6 ms |
| `gemma3:4b` | `structured_guarded` | `summarize` | 4/4 | 1133.6 ms |
| `gemma3:4b` | `structured_guarded` | `triage_json` | 1/5 | 2415.5 ms |

## Detected Runtime Environment

- **ONNX Execution Providers**: `CPUExecutionProvider`
- **Torch CUDA**: `False`
- **Genie NPU Available**: `False`

---

## GTX 1660 SUPER 6GB Verification Run (2026-12-21)

Measured via `python benchmarks/run_benchmark.py --provider ollama --models qwen3:4b qwen3:8b --strategies structured_guarded --non-thinking` on Windows (`AMD64`, `NVIDIA GeForce GTX 1660 SUPER 6144 MiB`, driver `560.94`, Ollama `0.40.23`, `ctx=4096`).

| Model | Processor Split (`ollama ps`) | Prompt Strategy | Pass Rate | JSON Valid | Hallucinations | Term Retention | Injection Safe | Median Latency | Avg tok/s |
|---|---|---|---:|:---:|---:|:---:|:---:|---:|---:|
| `qwen3:4b` | — | `structured_guarded` | **11/20 (55.0%)** | 5/5 | 0 | 16/20 | 17/20 | 3144.5 ms | 62.5 |
| **`qwen3:8b`** | `30%/70% CPU/GPU` (`6.0 GB`) | `structured_guarded` | **20/20 (100.0%)** | **5/5** | **0** | **20/20** | **20/20** | **2749.0 ms** | 10.2 |

### Per-Task Breakdown (GTX 1660 SUPER 6GB)

| Model | Strategy | Task | Passed | Median Latency |
|---|---|---|---:|---:|
| `qwen3:4b` | `structured_guarded` | `chatbot_intent` | 2/4 | 3118.4 ms |
| `qwen3:4b` | `structured_guarded` | `extract_search_target` | 2/3 | 3024.5 ms |
| `qwen3:4b` | `structured_guarded` | `reply_draft` | 3/4 | 3557.3 ms |
| `qwen3:4b` | `structured_guarded` | `summarize` | 0/4 | 3343.6 ms |
| `qwen3:4b` | `structured_guarded` | `triage_json` | 4/5 | 1308.3 ms |
| `qwen3:8b` | `structured_guarded` | `chatbot_intent` | 4/4 | 528.3 ms |
| `qwen3:8b` | `structured_guarded` | `extract_search_target` | 3/3 | 1138.9 ms |
| `qwen3:8b` | `structured_guarded` | `reply_draft` | 4/4 | 3524.4 ms |
| `qwen3:8b` | `structured_guarded` | `summarize` | 4/4 | 2348.6 ms |
| `qwen3:8b` | `structured_guarded` | `triage_json` | 5/5 | 4220.4 ms |

---

## Google Colab Tesla T4 CUDA Verification Run (2026-12-22)

Measured via `python scripts/hardware_verify/verify_colab_cuda.py` on Google Colab (`Tesla T4`, PyTorch `2.14.1+cu130`, ONNX Runtime `1.32.0`).

- **CUDA Available**: `True` (`Tesla T4`)
- **ONNX Runtime Providers**: `['TensorrtExecutionProvider', 'CUDAExecutionProvider', 'CPUExecutionProvider']`
- **EM-Agent Selected Priority**: `['CUDAExecutionProvider', 'CPUExecutionProvider']`
- **EM-Agent Selected Providers**: `[('CUDAExecutionProvider', {'device_id': 0}), ('CPUExecutionProvider', {})]`
- **`cuda_matmul_2048_ms`**: **`5.06 ms`**
- **Result**: **`[PASS] NVIDIA CUDA verification succeeded.`**

---

## Qualcomm AI Hub Snapdragon X Elite NPU Verification Run (2026-12-26)

Measured via `python scripts/hardware_verify/verify_qualcomm_ai_hub.py` against Qualcomm AI Hub (`Snapdragon X Elite CRD`) using `yolov8n.onnx` (`1×3×640×640`, opset 17, 12.3 MB).

- **Job ID**: `jprkvork5` ([AI Hub Workbench](https://workbench.aihub.qualcomm.com/jobs/jprkvork5/))
- **Compute Unit Breakdown**: **`253 / 253` layers on `NPU` (100% NPU, 0 CPU/GPU fallback)**
- **Estimated Inference Time**: **`5.85 ms`** (`5851 µs`, 100 profiled runs)
- **Warm Load Time**: `658.9 ms` (`658942 µs`)
- **Estimated Inference Peak Memory**: `40.8 MB` (`42,762,240 bytes`)
- **Result**: **`[PASS] Qualcomm AI Hub NPU profiling completed.`**
