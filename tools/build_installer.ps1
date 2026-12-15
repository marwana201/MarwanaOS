# Builds the MarwanaOS Windows installer with Inno Setup 7.
# Prerequisite: run tools\build_release.ps1 first (produces dist\MarwanaOS\)
#               FOR THE TARGET ARCHITECTURE — the PyInstaller onedir output
#               is arch-specific; rebuild on the matching Python/runtime.
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\build_installer.ps1            # x64 (default)
#   powershell -ExecutionPolicy Bypass -File tools\build_installer.ps1 -Arch arm64 # ARM64 native
param(
    [ValidateSet('x64','arm64')]
    [string]$Arch = 'x64'
)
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

if ($Arch -eq 'arm64' -and $Iscc -match 'Inno Setup 6\\') {
    throw "ARM64 installers require Inno Setup 6.3+ (arm64 architecture support)."
}

# WP-REL-04B: tracked .iss-bestanden zijn templates — hun AppVersion is
# die van de laatste handmatige build. De canonieke bron is version.json;
# we renderen een geinjecteerde script naar installer/*.rendered.iss
# (zelfde map ⇒ relatieve Source/OutputDir-paden blijven geldig).
$version = (Get-Content ".\version.json" -Raw | ConvertFrom-Json).version
$Template = if ($Arch -eq 'arm64') { ".\installer\MarwanaOS-arm64.iss" } else { ".\installer\MarwanaOS.iss" }
$Rendered = ".\installer\MarwanaOS-$Arch.rendered.iss"
$env:REL_VERSION = $version
$env:REL_TEMPLATE = $Template
$env:REL_OUT = $Rendered
python -c "import os,sys; from core.installer_script import render_installer_script, validate_rendered_script; v=os.environ['REL_VERSION']; out=render_installer_script(v, template_path=os.environ['REL_TEMPLATE'], output_path=os.environ['REL_OUT']); probs=validate_rendered_script(out, v); [print('ISSUE:',p) for p in probs]; sys.exit(1 if probs else 0)"
if ($LASTEXITCODE -ne 0) { throw "Installer version render/validate failed for $version" }
$Script = $Rendered

if (-not (Test-Path ".\dist\MarwanaOS\MarwanaOS.exe")) {
    throw "PyInstaller build missing. Run .\tools\build_release.ps1 first (for $Arch)."
}

& $Iscc $Script
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed (exit $LASTEXITCODE)" }

Write-Host "Installer created ($Arch): $(Resolve-Path '.\installer\output').Path"
