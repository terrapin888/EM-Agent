<#
.SYNOPSIS
  Non-developer Windows setup script for EM-Agent.
.DESCRIPTION
  Installs Ollama (via winget if missing), pulls qwen3:8b, prepares Python venv,
  builds the frontend, and creates a Desktop shortcut to launch EM-Agent.
#>
param(
    [string]$Model = "qwen3:8b",
    [switch]$SkipOllamaPull
)

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot

Write-Host "============================================================"
Write-Host "  EM-Agent Windows Setup"
Write-Host "============================================================"

# 1. Check / Install Ollama
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "[1/4] Ollama not found. Installing via winget..."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
    } else {
        Write-Warning "winget not available. Download Ollama manually from https://ollama.com/download"
    }
} else {
    Write-Host "[1/4] Ollama already installed."
}

if (-not $SkipOllamaPull -and (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "[2/4] Pulling local LLM model ($Model)..."
    ollama pull $Model
} else {
    Write-Host "[2/4] Skipping Ollama model pull."
}

# 2. Setup Backend venv
$venvDir = Join-Path $RepoRoot "backend\venv"
if (-not (Test-Path "$venvDir\Scripts\python.exe")) {
    Write-Host "[3/4] Creating Python virtual environment..."
    python -m venv $venvDir
}
& "$venvDir\Scripts\pip.exe" install --upgrade pip
& "$venvDir\Scripts\pip.exe" install -r (Join-Path $RepoRoot "backend\requirements.txt")

# 3. Create Desktop shortcut to start.bat
Write-Host "[4/4] Creating Desktop shortcut..."
$shell = New-Object -ComObject WScript.Shell
$shortcutPath = Join-Path ([Environment]::GetFolderPath("Desktop")) "EM-Agent.lnk"
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = Join-Path $RepoRoot "start.bat"
$shortcut.WorkingDirectory = $RepoRoot
$shortcut.Description = "Launch EM-Agent On-Premises AI Mail Copilot"
$shortcut.Save()

Write-Host "[DONE] Setup complete! Double-click 'EM-Agent' on your Desktop or run .\start.bat."
