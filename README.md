# EM-Agent

MailPilot 백엔드와 프론트엔드를 하나로 합친 모노레포입니다. 두 원본 레포의 커밋 히스토리는 그대로 보존되어 있습니다.

| 폴더 | 원본 | 내용 |
|------|------|------|
| `backend/` | [rkddlsxo/MailPilot_back](https://github.com/rkddlsxo/MailPilot_back) (`origin` 브랜치) | Flask API 서버, AI 모델 연동 |
| `frontend/` | [jinsunghub/e.m.pilot](https://github.com/jinsunghub/e.m.pilot) (`main` 브랜치) | 데스크톱 앱 (`frontend/mailpilot-ai-dev/`) |

## AI 모델 받기

ONNX 모델(약 657MB)은 이 레포에 포함되어 있지 않습니다. 원본 백엔드 레포의 Git LFS에서 받아 `backend/models/onnx_model/`에 넣어 주세요.

```bash
git lfs install
git clone -b origin https://github.com/rkddlsxo/MailPilot_back.git /tmp/MailPilot_back
cp -r /tmp/MailPilot_back/models/onnx_model backend/models/
```

필요한 파일 구성:

```
backend/models/onnx_model/
├── easyocr-easyocrdetector/   model.onnx, model.data
├── easyocr-easyocrrecognizer/ model.onnx, model.data
├── nomic_embed_text/          model.onnx, model.data
└── yolo/                      model.onnx, model.data
```

> 참고: 현재 `backend/models/ai_models.py`는 모델 경로를 `C:/EMpilot/MailPilot_back/models/onnx_model/...` 절대경로로 사용합니다. 경로를 맞추거나 코드를 수정해야 합니다.
