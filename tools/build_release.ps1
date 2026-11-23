# Creates a self-contained Windows 11 release in dist\MarwanaOS.
# Run from the repository root: powershell -ExecutionPolicy Bypass -File tools\build_release.ps1
$ErrorActionPreference = "Stop"

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3 is required to build MarwanaOS. Install it from python.org first."
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}

& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean MarwanaOS.spec

Write-Host "Release created: $((Resolve-Path '.\dist\MarwanaOS').Path)"
