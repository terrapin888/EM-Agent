# EM-Agent

A monorepo combining the MailPilot backend and frontend. The commit histories of both original repositories are preserved.

| Folder | Source | Contents |
|--------|--------|----------|
| `backend/` | [rkddlsxo/MailPilot_back](https://github.com/rkddlsxo/MailPilot_back) (`origin` branch) | Flask API server, AI model integration |
| `frontend/` | [jinsunghub/e.m.pilot](https://github.com/jinsunghub/e.m.pilot) (`main` branch) | Desktop app (`frontend/mailpilot-ai-dev/`) |

## Getting the AI models

The ONNX models (about 657MB) are not included in this repository. Fetch them from the original backend repository's Git LFS and place them in `backend/models/onnx_model/`.

```bash
git lfs install
git clone -b origin https://github.com/rkddlsxo/MailPilot_back.git /tmp/MailPilot_back
cp -r /tmp/MailPilot_back/models/onnx_model backend/models/
```

Expected layout:

```
backend/models/onnx_model/
├── easyocr-easyocrdetector/   model.onnx, model.data
├── easyocr-easyocrrecognizer/ model.onnx, model.data
├── nomic_embed_text/          model.onnx, model.data
└── yolo/                      model.onnx, model.data
```

> Note: `backend/models/ai_models.py` currently uses absolute model paths (`C:/EMpilot/MailPilot_back/models/onnx_model/...`). Either match that path or update the code.
