# Starts StudyMate AI on http://localhost:8501
# Usage:  .\run_studymate.ps1            (normal start)
#         .\run_studymate.ps1 -Headless  (no browser auto-open)

param(
    [switch]$Headless,
    [int]$Port = 8501
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    Write-Host "Creating virtual environment (.venv)..." -ForegroundColor Cyan
    python -m venv .venv
    Write-Host "Installing dependencies (this can take a few minutes)..." -ForegroundColor Cyan
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install --prefer-binary -r requirements.txt
}

$argsList = @(
    "-m", "streamlit", "run", "app.py",
    "--server.address", "localhost",
    "--server.port", "$Port",
    "--browser.gatherUsageStats", "false"
)
if ($Headless) {
    $argsList += "--server.headless", "true"
}

Write-Host ""
Write-Host "StudyMate AI -> http://localhost:$Port" -ForegroundColor Green
Write-Host "OpenClaw settings & assistant -> http://localhost:$Port/OpenClaw" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop." -ForegroundColor DarkGray
Write-Host ""

& $venvPython @argsList
