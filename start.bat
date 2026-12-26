@echo off
setlocal enabledelayedexpansion

echo ============================================================
echo   EM-Agent One-Click Launcher (Windows)
echo ============================================================

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"

REM 1. Auto-detect Python virtual environment (full D: venv -> backend\venv -> system python)
set "PYTHON_EXE="
if exist "D:\venvs\em-agent\Scripts\python.exe" (
    set "PYTHON_EXE=D:\venvs\em-agent\Scripts\python.exe"
) else if exist "%ROOT_DIR%\backend\venv\Scripts\python.exe" (
    set "PYTHON_EXE=%ROOT_DIR%\backend\venv\Scripts\python.exe"
) else (
    for /f "delims=" %%i in ('where python 2^>nul') do (
        if not defined PYTHON_EXE set "PYTHON_EXE=%%i"
    )
)

if not defined PYTHON_EXE (
    echo [ERROR] Python executable not found. Create backend\venv first.
    pause
    exit /b 1
)

REM 2. Auto-detect Node / npm (system PATH or portable ~/.local/node)
where npm.cmd >nul 2>&1
if errorlevel 1 (
    for /d %%d in ("%USERPROFILE%\.local\node\node-*") do (
        if exist "%%d\npm.cmd" set "PATH=%%d;!PATH!"
    )
)

where npm.cmd >nul 2>&1
if errorlevel 1 (
    echo [ERROR] npm.cmd not found. Install Node.js 20+ and retry.
    pause
    exit /b 1
)

echo [INFO] Python : %PYTHON_EXE%
echo [INFO] Backend: http://127.0.0.1:5001
echo [INFO] Frontend: http://localhost:5173

set "PYTHONIOENCODING=utf-8"
set "PYTHONUNBUFFERED=1"
if exist "D:\hf-cache" set "HF_HOME=D:\hf-cache"
if exist "D:\torch-cache" set "TORCH_HOME=D:\torch-cache"
if exist "D:\easyocr-models" set "EASYOCR_MODULE_PATH=D:\easyocr-models"
if exist "D:\onnx_models" set "ONNX_MODEL_DIR=D:\onnx_models"

start "EM-Agent Backend (5001)" cmd /k "cd /d ""%ROOT_DIR%\backend"" && ""%PYTHON_EXE%"" -u -B -c ""import app; from db.database import db; from services.agent.agent_scheduler import AgentScheduler; a = app.create_app(); ctx = a.app_context(); ctx.push(); db.create_all(); AgentScheduler(a).start(); a.run(debug=False, use_reloader=False, host='127.0.0.1', port=5001)"""
start "EM-Agent Frontend (5173)" cmd /k "cd /d ""%ROOT_DIR%\frontend\mailpilot-ai-dev"" && npm.cmd run dev -- --port 5173 --strictPort"

timeout /t 4 /nobreak >nul
start "" "http://localhost:5173/"

echo [DONE] Opened http://localhost:5173/ — close the two console windows to stop.
endlocal
