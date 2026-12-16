<#
PriorAuth IQ - one command to set up, build, test and launch everything (Windows PowerShell).

  powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1              # everything
  powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1 -SkipInstall # skip pip
  powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1 -NoDashboard # CI-style, no browser
#>
param(
    [switch]$SkipInstall,
    [switch]$NoDashboard
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)   # always run from the repo root
$py = ".\.venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "==> Creating virtual environment (.venv)" -ForegroundColor Cyan
    py -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) { python -m venv .venv }
}

if (-not $SkipInstall) {
    Write-Host "==> Installing pinned dependencies" -ForegroundColor Cyan
    & $py -m pip install --upgrade pip
    & $py -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
    & $py -m pip install -e .
    if ($LASTEXITCODE -ne 0) { throw "pip install -e . failed" }
}

Write-Host "==> Running the end-to-end pipeline" -ForegroundColor Cyan
& $py -m priorauth.pipeline
if ($LASTEXITCODE -ne 0) { throw "Pipeline failed" }

Write-Host "==> Running tests" -ForegroundColor Cyan
& $py -m pytest
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }

if (-not $NoDashboard) {
    Write-Host "==> Launching dashboard at http://localhost:8501 (Ctrl+C to stop)" -ForegroundColor Green
    & $py -m streamlit run app/priorauth_dashboard.py
}
