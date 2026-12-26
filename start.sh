#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -x "${ROOT_DIR}/backend/venv/bin/python" ]]; then
  PYTHON_EXE="${ROOT_DIR}/backend/venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_EXE="$(command -v python3)"
else
  echo "[ERROR] python3 not found. Create backend/venv first." >&2
  exit 1
fi

if ! command -v npm >/dev/null 2>&1; then
  echo "[ERROR] npm not found. Install Node.js 20+ and retry." >&2
  exit 1
fi

echo "============================================================"
echo "  EM-Agent One-Click Launcher"
echo "  Python  : ${PYTHON_EXE}"
echo "  Backend : http://127.0.0.1:5001"
echo "  Frontend: http://localhost:5173"
echo "============================================================"

export PYTHONIOENCODING="utf-8"
export PYTHONUNBUFFERED="1"

cleanup() {
  echo ""
  echo "[INFO] Stopping EM-Agent servers..."
  [[ -n "${BACK_PID:-}" ]] && kill "${BACK_PID}" 2>/dev/null || true
  [[ -n "${FRONT_PID:-}" ]] && kill "${FRONT_PID}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(
  cd "${ROOT_DIR}/backend"
  "${PYTHON_EXE}" -u -B -c "import app; from db.database import db; from services.agent.agent_scheduler import AgentScheduler; a = app.create_app(); ctx = a.app_context(); ctx.push(); db.create_all(); AgentScheduler(a).start(); a.run(debug=False, use_reloader=False, host='127.0.0.1', port=5001)"
) &
BACK_PID=$!

(
  cd "${ROOT_DIR}/frontend/mailpilot-ai-dev"
  npm run dev -- --port 5173 --strictPort
) &
FRONT_PID=$!

wait "${BACK_PID}" "${FRONT_PID}"
