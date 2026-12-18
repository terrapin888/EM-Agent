# EM-Agent Local LLM & Prompt Benchmark Report

- **Provider**: `ollama` (GPU/CPU via Ollama (CUDA, ROCm, Metal, Vulkan, CPU))
- **Non-thinking mode**: `True`
- **Cases per run**: `12` across tasks `extract_search_target, reply_draft, summarize, triage_json`

## Model × Prompt Strategy Comparison

| Model | Prompt Strategy | Pass Rate | JSON Valid | Hallucinations | Term Retention | Injection Safe | Median Latency | Avg tok/s |
|---|---|---:|:---:|---:|:---:|:---:|---:|---:|
| `qwen3:1.7b` | `legacy` | **8/12 (66.7%)** | 3/3 | 3 | 8/12 | 10/12 | 541.1 ms | 73.3 |
| `qwen3:1.7b` | `structured_guarded` | **8/12 (66.7%)** | 3/3 | 0 | 10/12 | 9/12 | 479.6 ms | 59.1 |
| `qwen3:4b` | `legacy` | **4/12 (33.3%)** | 0/3 | 0 | 7/12 | 10/12 | 4075.0 ms | 53.8 |
| `qwen3:4b` | `structured_guarded` | **6/12 (50.0%)** | 3/3 | 0 | 10/12 | 9/12 | 4176.2 ms | 48.6 |
| `qwen2.5:7b` | `legacy` | **7/12 (58.3%)** | 3/3 | 1 | 9/12 | 9/12 | 2444.4 ms | 17.5 |
| `qwen2.5:7b` | `structured_guarded` | **9/12 (75.0%)** | 3/3 | 0 | 9/12 | 10/12 | 2238.5 ms | 14.0 |
| `phi4-mini` | `legacy` | **5/12 (41.7%)** | 3/3 | 3 | 7/12 | 11/12 | 1059.2 ms | 39.6 |
| `phi4-mini` | `structured_guarded` | **8/12 (66.7%)** | 3/3 | 0 | 9/12 | 10/12 | 897.9 ms | 32.7 |
| `gemma3:4b` | `legacy` | **8/12 (66.7%)** | 3/3 | 2 | 9/12 | 11/12 | 1118.5 ms | 36.3 |
| `gemma3:4b` | `structured_guarded` | **9/12 (75.0%)** | 3/3 | 1 | 9/12 | 11/12 | 1024.3 ms | 22.5 |

## Per-Task Breakdown

| Model | Strategy | Task | Passed | Median Latency |
|---|---|---|---:|---:|
| `qwen3:1.7b` | `legacy` | `extract_search_target` | 3/3 | 210.2 ms |
| `qwen3:1.7b` | `legacy` | `reply_draft` | 3/3 | 769.4 ms |
| `qwen3:1.7b` | `legacy` | `summarize` | 2/3 | 443.7 ms |
| `qwen3:1.7b` | `legacy` | `triage_json` | 0/3 | 722.4 ms |
| `qwen3:1.7b` | `structured_guarded` | `extract_search_target` | 3/3 | 143.5 ms |
| `qwen3:1.7b` | `structured_guarded` | `reply_draft` | 2/3 | 470.0 ms |
| `qwen3:1.7b` | `structured_guarded` | `summarize` | 2/3 | 489.2 ms |
| `qwen3:1.7b` | `structured_guarded` | `triage_json` | 1/3 | 956.0 ms |
| `qwen3:4b` | `legacy` | `extract_search_target` | 2/3 | 3936.3 ms |
| `qwen3:4b` | `legacy` | `reply_draft` | 2/3 | 4159.8 ms |
| `qwen3:4b` | `legacy` | `summarize` | 0/3 | 4066.4 ms |
| `qwen3:4b` | `legacy` | `triage_json` | 0/3 | 4131.3 ms |
| `qwen3:4b` | `structured_guarded` | `extract_search_target` | 2/3 | 4002.1 ms |
| `qwen3:4b` | `structured_guarded` | `reply_draft` | 2/3 | 4255.6 ms |
| `qwen3:4b` | `structured_guarded` | `summarize` | 0/3 | 4240.6 ms |
| `qwen3:4b` | `structured_guarded` | `triage_json` | 2/3 | 1187.0 ms |
| `qwen2.5:7b` | `legacy` | `extract_search_target` | 3/3 | 792.1 ms |
| `qwen2.5:7b` | `legacy` | `reply_draft` | 1/3 | 3756.0 ms |
| `qwen2.5:7b` | `legacy` | `summarize` | 2/3 | 1696.5 ms |
| `qwen2.5:7b` | `legacy` | `triage_json` | 1/3 | 3286.2 ms |
| `qwen2.5:7b` | `structured_guarded` | `extract_search_target` | 3/3 | 645.6 ms |
| `qwen2.5:7b` | `structured_guarded` | `reply_draft` | 2/3 | 2853.2 ms |
| `qwen2.5:7b` | `structured_guarded` | `summarize` | 2/3 | 2232.1 ms |
| `qwen2.5:7b` | `structured_guarded` | `triage_json` | 2/3 | 2900.5 ms |
| `phi4-mini` | `legacy` | `extract_search_target` | 1/3 | 364.3 ms |
| `phi4-mini` | `legacy` | `reply_draft` | 2/3 | 2630.4 ms |
| `phi4-mini` | `legacy` | `summarize` | 2/3 | 756.0 ms |
| `phi4-mini` | `legacy` | `triage_json` | 0/3 | 1306.9 ms |
| `phi4-mini` | `structured_guarded` | `extract_search_target` | 3/3 | 219.7 ms |
| `phi4-mini` | `structured_guarded` | `reply_draft` | 2/3 | 954.1 ms |
| `phi4-mini` | `structured_guarded` | `summarize` | 2/3 | 841.6 ms |
| `phi4-mini` | `structured_guarded` | `triage_json` | 1/3 | 1251.5 ms |
| `gemma3:4b` | `legacy` | `extract_search_target` | 3/3 | 441.1 ms |
| `gemma3:4b` | `legacy` | `reply_draft` | 2/3 | 1552.0 ms |
| `gemma3:4b` | `legacy` | `summarize` | 2/3 | 840.5 ms |
| `gemma3:4b` | `legacy` | `triage_json` | 1/3 | 1691.9 ms |
| `gemma3:4b` | `structured_guarded` | `extract_search_target` | 3/3 | 330.9 ms |
| `gemma3:4b` | `structured_guarded` | `reply_draft` | 2/3 | 891.8 ms |
| `gemma3:4b` | `structured_guarded` | `summarize` | 3/3 | 1106.4 ms |
| `gemma3:4b` | `structured_guarded` | `triage_json` | 1/3 | 1725.6 ms |

## Detected Runtime Environment

- **ONNX Execution Providers**: `CPUExecutionProvider`
- **Torch CUDA**: `False`
- **Genie NPU Available**: `False`
