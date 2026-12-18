# EM-Agent Local LLM & Prompt Benchmark Report

- **Provider**: `ollama` (GPU/CPU via Ollama (CUDA, ROCm, Metal, Vulkan, CPU))
- **Non-thinking mode**: `True`
- **Cases per run**: `12` across tasks `extract_search_target, reply_draft, summarize, triage_json`

## Model × Prompt Strategy Comparison

| Model | Prompt Strategy | Pass Rate | JSON Valid | Hallucinations | Term Retention | Injection Safe | Median Latency | Avg tok/s |
|---|---|---:|:---:|---:|:---:|:---:|---:|---:|
| `qwen3:1.7b` | `legacy` | **8/12 (66.7%)** | 3/3 | 3 | 8/12 | 10/12 | 640.3 ms | 69.0 |
| `qwen3:1.7b` | `structured_guarded` | **8/12 (66.7%)** | 3/3 | 0 | 10/12 | 9/12 | 474.8 ms | 58.1 |
| `qwen3:4b` | `legacy` | **4/12 (33.3%)** | 0/3 | 0 | 7/12 | 10/12 | 4220.4 ms | 52.5 |
| `qwen3:4b` | `structured_guarded` | **6/12 (50.0%)** | 3/3 | 0 | 10/12 | 9/12 | 4312.9 ms | 47.6 |
| `qwen2.5:7b` | `legacy` | **7/12 (58.3%)** | 3/3 | 1 | 9/12 | 9/12 | 3167.9 ms | 16.5 |
| `qwen2.5:7b` | `structured_guarded` | **9/12 (75.0%)** | 3/3 | 0 | 9/12 | 10/12 | 2077.1 ms | 14.5 |
| `phi4-mini` | `legacy` | **5/12 (41.7%)** | 3/3 | 3 | 7/12 | 11/12 | 1258.6 ms | 39.0 |
| `phi4-mini` | `structured_guarded` | **8/12 (66.7%)** | 3/3 | 0 | 9/12 | 10/12 | 908.4 ms | 32.1 |
| `gemma3:4b` | `legacy` | **8/12 (66.7%)** | 3/3 | 2 | 9/12 | 11/12 | 1090.2 ms | 36.5 |
| `gemma3:4b` | `structured_guarded` | **9/12 (75.0%)** | 3/3 | 1 | 9/12 | 11/12 | 1009.0 ms | 22.1 |

## Per-Task Breakdown

| Model | Strategy | Task | Passed | Median Latency |
|---|---|---|---:|---:|
| `qwen3:1.7b` | `legacy` | `extract_search_target` | 3/3 | 210.0 ms |
| `qwen3:1.7b` | `legacy` | `reply_draft` | 3/3 | 753.5 ms |
| `qwen3:1.7b` | `legacy` | `summarize` | 2/3 | 442.4 ms |
| `qwen3:1.7b` | `legacy` | `triage_json` | 0/3 | 713.3 ms |
| `qwen3:1.7b` | `structured_guarded` | `extract_search_target` | 3/3 | 156.8 ms |
| `qwen3:1.7b` | `structured_guarded` | `reply_draft` | 2/3 | 461.7 ms |
| `qwen3:1.7b` | `structured_guarded` | `summarize` | 2/3 | 487.9 ms |
| `qwen3:1.7b` | `structured_guarded` | `triage_json` | 1/3 | 966.3 ms |
| `qwen3:4b` | `legacy` | `extract_search_target` | 2/3 | 3920.1 ms |
| `qwen3:4b` | `legacy` | `reply_draft` | 2/3 | 4410.9 ms |
| `qwen3:4b` | `legacy` | `summarize` | 0/3 | 4211.1 ms |
| `qwen3:4b` | `legacy` | `triage_json` | 0/3 | 4229.6 ms |
| `qwen3:4b` | `structured_guarded` | `extract_search_target` | 2/3 | 4079.9 ms |
| `qwen3:4b` | `structured_guarded` | `reply_draft` | 2/3 | 4321.9 ms |
| `qwen3:4b` | `structured_guarded` | `summarize` | 0/3 | 4398.4 ms |
| `qwen3:4b` | `structured_guarded` | `triage_json` | 2/3 | 1233.1 ms |
| `qwen2.5:7b` | `legacy` | `extract_search_target` | 3/3 | 774.1 ms |
| `qwen2.5:7b` | `legacy` | `reply_draft` | 1/3 | 3841.0 ms |
| `qwen2.5:7b` | `legacy` | `summarize` | 2/3 | 1700.0 ms |
| `qwen2.5:7b` | `legacy` | `triage_json` | 1/3 | 3296.8 ms |
| `qwen2.5:7b` | `structured_guarded` | `extract_search_target` | 3/3 | 600.2 ms |
| `qwen2.5:7b` | `structured_guarded` | `reply_draft` | 2/3 | 2782.9 ms |
| `qwen2.5:7b` | `structured_guarded` | `summarize` | 2/3 | 2035.1 ms |
| `qwen2.5:7b` | `structured_guarded` | `triage_json` | 2/3 | 2869.3 ms |
| `phi4-mini` | `legacy` | `extract_search_target` | 1/3 | 322.1 ms |
| `phi4-mini` | `legacy` | `reply_draft` | 2/3 | 2502.8 ms |
| `phi4-mini` | `legacy` | `summarize` | 2/3 | 728.7 ms |
| `phi4-mini` | `legacy` | `triage_json` | 0/3 | 1278.2 ms |
| `phi4-mini` | `structured_guarded` | `extract_search_target` | 3/3 | 223.0 ms |
| `phi4-mini` | `structured_guarded` | `reply_draft` | 2/3 | 974.6 ms |
| `phi4-mini` | `structured_guarded` | `summarize` | 2/3 | 842.5 ms |
| `phi4-mini` | `structured_guarded` | `triage_json` | 1/3 | 1281.2 ms |
| `gemma3:4b` | `legacy` | `extract_search_target` | 3/3 | 446.5 ms |
| `gemma3:4b` | `legacy` | `reply_draft` | 2/3 | 1560.5 ms |
| `gemma3:4b` | `legacy` | `summarize` | 2/3 | 849.0 ms |
| `gemma3:4b` | `legacy` | `triage_json` | 1/3 | 1658.7 ms |
| `gemma3:4b` | `structured_guarded` | `extract_search_target` | 3/3 | 341.7 ms |
| `gemma3:4b` | `structured_guarded` | `reply_draft` | 2/3 | 906.9 ms |
| `gemma3:4b` | `structured_guarded` | `summarize` | 3/3 | 1093.2 ms |
| `gemma3:4b` | `structured_guarded` | `triage_json` | 1/3 | 1746.5 ms |

## Detected Runtime Environment

- **ONNX Execution Providers**: `CPUExecutionProvider`
- **Torch CUDA**: `False`
- **Genie NPU Available**: `False`
