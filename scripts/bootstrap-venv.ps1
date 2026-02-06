<#
Metadata:
  File: scripts/bootstrap-venv.ps1
  Purpose: Create/refresh a local .venv and run stdlib tests (Windows)
  Usage:
    powershell -ExecutionPolicy Bypass -File .\scripts\bootstrap-venv.ps1
#>

$ErrorActionPreference = "Stop"

function Write-Info([string]$msg) { Write-Host "[INFO] $msg" -ForegroundColor Cyan }
function Write-Ok([string]$msg) { Write-Host "[OK]   $msg" -ForegroundColor Green }
function Write-Warn([string]$msg) { Write-Host "[WARN] $msg" -ForegroundColor Yellow }

$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $ProjectRoot

$VenvPath = Join-Path $ProjectRoot ".venv"

Write-Info "ProjectRoot: $ProjectRoot"
Write-Info "Python: $(python --version 2>$null)"

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  throw "Python not found on PATH. Install Python 3.10+ and ensure python.exe is on PATH."
}

# Create venv if missing
if (-not (Test-Path $VenvPath)) {
  Write-Info "Creating venv at $VenvPath"
  python -m venv $VenvPath
} else {
  Write-Info "Venv already exists: $VenvPath"
}

# Activate
$Activate = Join-Path $VenvPath "Scripts\Activate.ps1"
if (-not (Test-Path $Activate)) {
  throw "Venv activation script not found: $Activate"
}
. $Activate
Write-Ok "Activated venv: $VenvPath"

# Upgrade pip tooling (no third-party deps are installed)
python -m pip install --upgrade pip setuptools wheel | Out-Null
Write-Ok "Upgraded pip/setuptools/wheel"

# Show interpreter being used
Write-Info "Using: $(python -c "import sys; print(sys.executable)")"

# Run stdlib test suite
if (Test-Path (Join-Path $ProjectRoot "run_tests.py")) {
  Write-Info "Running tests: python .\run_tests.py"
  python .\run_tests.py
  Write-Ok "Tests completed"
} else {
  Write-Warn "run_tests.py not found; skipping tests."
  Write-Info "Tip: add run_tests.py (stdlib unittest discovery runner)."
}

Write-Ok "Bootstrap complete."
