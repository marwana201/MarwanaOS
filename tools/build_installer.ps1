# Builds the MarwanaOS Windows installer with Inno Setup 7.
# Prerequisite: run tools\build_release.ps1 first (produces dist\MarwanaOS\).
# Usage: powershell -ExecutionPolicy Bypass -File tools\build_installer.ps1
$ErrorActionPreference = "Stop"

$Iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe",
    "C:\Program Files\Inno Setup 7\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 7\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $Iscc) {
    throw "Inno Setup (ISCC.exe) not found. Install Inno Setup 7 from https://jrsoftware.org/isdl.php"
}

if (-not (Test-Path ".\dist\MarwanaOS\MarwanaOS.exe")) {
    throw "PyInstaller build missing. Run .\tools\build_release.ps1 first."
}

& $Iscc ".\installer\MarwanaOS.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed (exit $LASTEXITCODE)" }

Write-Host "Installer created: $(Resolve-Path '.\installer\output').Path"
