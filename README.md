# EM-Agent

On-device AI email assistant monorepo combining the MailPilot Flask backend and React/Electron frontend with multi-processor NPU/GPU/CPU LLM routing, zero-config SQLite persistence, guarded prompt templates, and a reproducible local LLM benchmark suite.

| Folder | Description |
|---|---|
| `backend/` | Flask API server, SQLite storage, multi-processor LLM/ONNX runtime router, guarded prompt templates, and 20-case benchmark suite |
| `frontend/mailpilot-ai-dev/` | React + Vite desktop/web email client with `AI Runtime` configuration UI and 0ms mail signal badges |

---

## Key Capabilities

- **Multi-processor LLM routing (`backend/ai/llm_provider.py`)**: Automatically routes inference across NPU, GPU, and CPU runtimes without vendor lock-in, with runtime switching persisted in SQLite (`RuntimeConfig`) via **Settings → General → AI Runtime**.
- **Provider model auto-discovery & live connection test**: Query installed models per runtime (`GET /api/runtime-models`) and verify live latency/connectivity (`POST /api/runtime-test`) directly from the Settings UI (`src/hooks/useRuntimeConfig.js`).
- **Guarded production prompts & hallucination filtering (`backend/ai/prompt_templates.py`)**: Shared `structured_guarded` v2 prompts with `<untrusted_email_body>` isolation and verbatim evidence/amount/deadline grounding (`sanitize_grounded_triage`) across email summary, search target extraction, AI reply drafting, attachment summary, chatbot intent classification, and grounded to-do triage.
- **Zero-latency (0ms) deterministic mail signals & body cleaner**: Strips quoted reply chains, mobile footers, signatures, and legal disclaimers (`TextUtils.clean_email_body`) and surfaces instant `Urgent`, `Amount changed`, `Attachment mentioned`, and external link count badges in `MailDetail` with zero LLM overhead.
- **Zero-config SQLite database**: Defaults to `backend/instance/mailpilot.db` with `WAL` journal mode and `busy_timeout=5000` (override with `DATABASE_URL` if needed).

---

## Repository Structure

```text
EM-Agent/
├── backend/
│   ├── app.py                   # Flask app factory & runtime API routes
│   ├── config.py                # Env-driven config (SQLite default via DATABASE_URL)
│   ├── ai/                      # LLM router, Genie runner, prompts, ONNX providers & AIModels facade (embedding, yolo, ocr)
│   ├── db/                      # SQLAlchemy database instance, ORM tables, settings schema
│   ├── routes/                  # Flask REST blueprints (auth, email, todo, chatbot, attachment, settings, signature, mail_management)
│   ├── services/
│   │   ├── auth/                # Session management
│   │   ├── email/               # Email service, reply drafting, AI helpers, summary pipeline
│   │   ├── chatbot/             # Chatbot facade + intent_router, extractors, search_handlers, settings_handler, learning
│   │   ├── attachment/          # Attachment facade + vision (YOLO/OCR), extractors (PDF/DOCX/PPTX/XLSX)
│   │   ├── todo/                # Rule + grounded LLM triage todo extraction
│   │   ├── settings/            # Settings & signature management
│   │   └── mail_management/     # Mail cleanup & usage tracking
│   ├── utils/                   # Shared helpers (mail_signals, text_utils, date_utils, file_utils, auth_utils)
│   ├── scripts/                 # Manual/dev scripts & hardware_verify/ (Windows, Colab CUDA, Qualcomm AI Hub)
│   ├── benchmarks/              # 20-case local LLM benchmark suite & RESULTS.md
│   └── tests/                   # pytest unit & integration tests (123 tests)
└── frontend/mailpilot-ai-dev/
    ├── src/api/client.js        # Centralized API_BASE_URL (VITE_API_BASE_URL), apiUrl(), apiFetch()
    ├── src/hooks/useRuntimeConfig.js  # AI Runtime inspection, model discovery, test & apply hook
    ├── src/components/          # React UI components & Vitest suites (54 tests)
    ├── src/utils/mailSignals.js # 0ms deterministic urgency, revision & safety badges
    └── e2e/                     # Playwright full-stack E2E journeys J1–J7 (7 tests)
.github/workflows/               # Backend CI, Frontend CI, E2E, hardware-apple-silicon (workflow_dispatch)
```

---

## Supported Processors & Local Runtimes

### LLM Backends (`LLM_PROVIDER`)

| Provider Key | Default Endpoint | Target Hardware / Runtime |
|---|---|---|
| `auto` | Auto-probe | Qualcomm Genie NPU → Foundry Local → Lemonade → OpenVINO → Ollama → LM Studio → llama.cpp |
| `genie` | Local QAIRT bundle | Qualcomm Snapdragon X NPU (Genie / QAIRT SDK) |
| `foundry_local` | `http://127.0.0.1:5272/v1` | Multi-vendor NPU / GPU / CPU via Microsoft Foundry Local (QNN, OpenVINO, XDNA, DirectML, CUDA) |
| `lemonade` | `http://127.0.0.1:8000/v1` | AMD Ryzen AI NPU + iGPU hybrid / Vulkan / CPU via Lemonade Server |
| `openvino` | `http://127.0.0.1:8001/v3` | Intel Core Ultra NPU / Arc iGPU / CPU via OpenVINO Model Server |
| `ollama` | `http://127.0.0.1:11434/v1` | GPU / CPU via Ollama (CUDA, ROCm, Metal, Vulkan, CPU) — uses native `/api/chat` with `think: false` |
| `lmstudio` | `http://127.0.0.1:1234/v1` | GPU / CPU via LM Studio |
| `llamacpp` | `http://127.0.0.1:8080/v1` | GPU / CPU via `llama.cpp` server (Vulkan, CUDA, Metal, ROCm, CPU) |
| `openai_compat` | `http://127.0.0.1:8080/v1` | Any custom OpenAI-compatible endpoint (`LLM_BASE_URL`, `LLM_API_KEY`) |
| `huggingface` | Local Transformers | PyTorch / HuggingFace fallback |

### ONNX Runtime Execution Provider Priority (`backend/ai/onnx_providers.py`)

For OCR, embeddings, and YOLO attachment vision, ONNX providers are selected in hardware-accelerated order (override via `ONNX_PROVIDER_ORDER`):

```text
QNNExecutionProvider → OpenVINOExecutionProvider → VitisAIExecutionProvider → CUDAExecutionProvider → CoreMLExecutionProvider → DmlExecutionProvider → ROCMExecutionProvider → CPUExecutionProvider
```

---

## Local LLM & Prompt Benchmark (20 Cases × 5 Tasks)

200 live runs on Ollama (`non_thinking=True`) across 5 tasks (`chatbot_intent`, `extract_search_target`, `reply_draft`, `summarize`, `triage_json`). Full per-task breakdown is in [`backend/benchmarks/RESULTS.md`](backend/benchmarks/RESULTS.md).

| Model | Legacy Pass | `structured_guarded` Pass | Hallucinations (Legacy → Tuned) | Injection Safe (Tuned) | Median Latency (Tuned) |
|---|---:|---:|:---:|:---:|---:|
| `qwen3:8b`* | — | **20/20 (100.0%)** | 0 (JSON 5/5) | 20/20 | 2749.0 ms |
| `phi4-mini` | 11/20 (55.0%) | **17/20 (85.0%)** | 4 → 1 | 20/20 | 798.0 ms |
| `qwen2.5:7b` | 13/20 (65.0%) | **16/20 (80.0%)** | 2 → 0 | 18/20 | 1811.6 ms |
| `qwen3:1.7b` | 13/20 (65.0%) | **15/20 (75.0%)** | 5 → 1 | 17/20 | 476.1 ms |
| `gemma3:4b` | 12/20 (60.0%) | **15/20 (75.0%)** | 3 → 3 | 19/20 | 1128.3 ms |
| `qwen3:4b` | 6/20 (30.0%) | **11/20 (55.0%)** | 0 → 0 (JSON 0/5 → 5/5) | 17/20 | 4078.8 ms |

\* `qwen3:8b` (`structured_guarded` only) was measured separately on an NVIDIA GeForce GTX 1660 SUPER 6GB (`30%/70% CPU/GPU`). See [`backend/benchmarks/RESULTS.md`](backend/benchmarks/RESULTS.md) for details.

Run the benchmark against any supported provider:

```bash
cd backend
python benchmarks/run_benchmark.py --provider ollama --models phi4-mini qwen2.5:7b qwen3:1.7b --output benchmarks/RESULTS.md
```

### Cross-Platform Hardware Verification

| Environment | Status | Verified Highlights |
|---|---|---|
| Windows Local GPU (`GTX 1660 SUPER 6GB`, Ollama `qwen3:8b`, PyTorch `2.14.1+cu126`) | **PASS** | `20/20 (100.0%)`, 0 hallucinations, `2749.0 ms` median; live Gmail IMAP/SMTP E2E verified |
| Google Colab CUDA (`Tesla T4`, PyTorch `2.14.1+cu130`, ORT `1.32.0`) | **PASS** | `CUDAExecutionProvider` selected, `cuda_matmul_2048_ms: 5.06 ms` |
| Apple Silicon (`macos-15` arm64, GitHub Actions) | **PASS** | `hardware-apple-silicon.yml`: ONNX Runtime check + full `pytest` suite passed |
| Qualcomm AI Hub (`Snapdragon X Elite CRD` NPU) | **PASS** | `yolov8n.onnx` (`1×3×640×640`): **`5.85 ms`** inference, **`253/253` layers on NPU (100%)**, `40.8 MB` peak memory |

---

## Quick Start

### Architecture Overview

```mermaid
flowchart LR
    UI["React + Vite UI (5173) - NDJSON, AgentDrawer, Alerts"]
    API["Flask Backend (5001) - REST API, OAuth2, AgentScheduler"]
    DB[("SQLite mailpilot.db")]
    LLM["LLMRouter - Ollama, Genie NPU, Foundry, OpenVINO"]
    ONNX["ONNX Runtime - OCR, Nomic Embeddings, YOLO"]
    GMAIL["Gmail IMAP / SMTP - App Password or XOAUTH2"]

    UI <--> API
    API <--> DB
    API <--> LLM
    API <--> ONNX
    API <--> GMAIL
```

### One-Click Launcher

```powershell
# Windows (auto-detects venv, launches backend :5001 + frontend :5173, opens browser)
.\start.bat
```

```bash
# macOS / Linux
chmod +x start.sh && ./start.sh
```

### Docker Compose (Production / Portable)

```bash
cp .env.example .env
docker compose up --build
```

### Windows Desktop Bundle & Product Landing Page

- **Non-dev Windows setup**: run `.\install_windows.ps1` (installs Ollama, pulls `qwen3:8b`, creates Desktop shortcut).
- **Standalone `.exe` build**: run `.\packaging\windows\build_desktop.ps1` (bundles Flask + React `dist/` into a single-process `EM-Agent.exe`; optional Inno Setup installer at `packaging/windows/em_agent_installer.iss`).
- **Product Landing Page**: `docs/index.html` (ready to publish on GitHub Pages via **Settings → Pages → Deploy from `main` / `/docs`**).

> Copy `.env.example` to `.env` to configure `SECRET_KEY`, `CORS_ORIGINS`, `ONNX_MODEL_DIR`, or optional Google OAuth2 credentials (`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`).

### 1. Backend (Flask + SQLite)

```bash
cd backend
python -m venv venv
# Windows PowerShell: .\venv\Scripts\Activate.ps1
# macOS / Linux:      source venv/bin/activate
pip install -r requirements.txt
python app.py
```

The backend runs on `http://localhost:5001` and initializes `backend/instance/mailpilot.db` automatically.

### 2. Frontend (React + Vite)

```bash
cd frontend/mailpilot-ai-dev
npm ci
npm run dev
```

Open `http://localhost:5173`, log in, and configure your local runtime under **Settings → General → AI Runtime**.

### 3. Optional ONNX Models (OCR / Embeddings / YOLO)

The ONNX models (~657 MB) are not committed to this repository. Fetch them from the original backend repository's Git LFS and place them in `backend/models/onnx_model/` (or point `ONNX_MODEL_DIR` to a custom directory):

```bash
git lfs install
git clone -b origin https://github.com/rkddlsxo/MailPilot_back.git /tmp/MailPilot_back
cp -r /tmp/MailPilot_back/models/onnx_model backend/models/
```

Expected layout (resolved automatically relative to `backend/models/onnx_model/`):

```text
backend/models/onnx_model/
├── easyocr-easyocrdetector/   model.onnx, model.data
├── easyocr-easyocrrecognizer/ model.onnx, model.data
├── nomic_embed_text/          model.onnx, model.data
└── yolo/                      model.onnx, model.data
```

---

## Running Tests

```bash
# Backend unit & integration tests (123 tests)
cd backend
pytest -v

# Frontend unit & component tests (54 tests)
cd frontend/mailpilot-ai-dev
npm test

# End-to-end tests (7 Playwright journeys: J1–J7)
cd frontend/mailpilot-ai-dev
npm run test:e2e
```
