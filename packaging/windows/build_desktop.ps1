<#
.SYNOPSIS
  Build a standalone Windows desktop bundle (dist\EM-Agent\EM-Agent.exe) for non-developers.
.DESCRIPTION
  1. Builds the React frontend with VITE_API_BASE_URL=same-origin so Flask serves UI + API on :5001.
  2. Installs PyInstaller into the target Python venv if missing.
  3. Bundles backend + frontend_dist into dist\EM-Agent\EM-Agent.exe.
#>
param(
    [string]$PythonExe = "",
    [string]$WorkRoot = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$FrontendDir = Join-Path $RepoRoot "frontend\mailpilot-ai-dev"

if (-not $PythonExe) {
    if (Test-Path "D:\venvs\em-agent\Scripts\python.exe") {
        $PythonExe = "D:\venvs\em-agent\Scripts\python.exe"
    } elseif (Test-Path (Join-Path $RepoRoot "backend\venv\Scripts\python.exe")) {
        $PythonExe = Join-Path $RepoRoot "backend\venv\Scripts\python.exe"
    } else {
        $PythonExe = (Get-Command python).Source
    }
}

if (-not $WorkRoot) {
    $WorkRoot = if (Test-Path "D:\") { "D:\em-agent-build" } else { Join-Path $RepoRoot "build_desktop" }
}
New-Item -ItemType Directory -Force -Path $WorkRoot | Out-Null

# Locate npm.cmd (including portable ~/.local/node)
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    $portable = Get-ChildItem "$env:USERPROFILE\.local\node\node-*" -Directory -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($portable) { $env:PATH = "$($portable.FullName);$env:PATH" }
}

Write-Host "[1/3] Building React production bundle (same-origin desktop mode)..."
Push-Location $FrontendDir
$env:VITE_API_BASE_URL = "same-origin"
npm.cmd run build
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Pop-Location

Write-Host "[2/3] Ensuring PyInstaller is installed in $PythonExe..."
& $PythonExe -m pip install --quiet pyinstaller
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[3/3] Bundling EM-Agent.exe into $WorkRoot\dist\EM-Agent..."
$distDir = Join-Path $WorkRoot "dist"
$buildDir = Join-Path $WorkRoot "work"
$specDir = Join-Path $WorkRoot "spec"

& $PythonExe -m PyInstaller `
    --noconfirm `
    --onedir `
    --name "EM-Agent" `
    --distpath $distDir `
    --workpath $buildDir `
    --specpath $specDir `
    --add-data "$RepoRoot\backend;backend" `
    --add-data "$FrontendDir\dist;frontend_dist" `
    --paths "$RepoRoot\backend" `
    "$PSScriptRoot\em_agent_launcher.py"

if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "[DONE] Standalone bundle ready: $distDir\EM-Agent\EM-Agent.exe"
Write-Host "Optional: Compile packaging\windows\em_agent_installer.iss with Inno Setup to generate EM-Agent-Setup.exe."
