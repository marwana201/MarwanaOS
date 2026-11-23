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
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean MarwanaOS-Updater.spec

# The updater exe shares the main bundle's _internal directory.
Copy-Item ".\dist\MarwanaOS-Updater\MarwanaOS-Updater.exe" ".\dist\MarwanaOS\MarwanaOS-Updater.exe" -Force

# Ship user-facing documentation next to the executable (not bundled by the spec).
Copy-Item ".\LICENSE", ".\INSTALL.md", ".\RELEASE_NOTES.md" ".\dist\MarwanaOS\" -Force

Write-Host "Release created: $((Resolve-Path '.\dist\MarwanaOS').Path)"
