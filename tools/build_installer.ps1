# Builds the MarwanaOS Windows installer with Inno Setup 7.
# Prerequisite: run tools\build_release.ps1 first (produces dist\MarwanaOS\)
#               FOR THE TARGET ARCHITECTURE — the PyInstaller onedir output
#               is arch-specific; rebuild on the matching Python/runtime.
# Usage:
#   powershell -ExecutionPolicy Bypass -File tools\build_installer.ps1            # x64 (default)
#   powershell -ExecutionPolicy Bypass -File tools\build_installer.ps1 -Arch arm64 # ARM64 native
#   powershell -ExecutionPolicy Bypass -File tools\build_installer.ps1 -DistPath dist_ownerprep
#
# -DistPath selects which PyInstaller output dir to package (default: dist,
# the real release location). Use a scratch dir for verification builds so an
# existing dist\ stays untouched. The rendered .iss Source path is rewritten
# to match; the tracked templates are never modified.
param(
    [ValidateSet('x64','arm64')]
    [string]$Arch = 'x64',
    [string]$DistPath = 'dist'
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

# --- -DistPath validation (mirrors build_release.ps1) -----------------------
$RepoRoot = (Resolve-Path ".").Path
if ([string]::IsNullOrWhiteSpace($DistPath)) { throw "-DistPath may not be empty." }
$DistPath = $DistPath.Trim()
if ([System.IO.Path]::IsPathRooted($DistPath)) {
    $DistDir = [System.IO.Path]::GetFullPath($DistPath)
} else {
    $DistDir = [System.IO.Path]::GetFullPath((Join-Path $RepoRoot $DistPath))
    $rootWithSep = $RepoRoot.TrimEnd('\') + '\'
    if (-not $DistDir.StartsWith($rootWithSep, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "-DistPath '$DistPath' resolves outside the repository: $DistDir"
    }
}
$PkgDir = Join-Path $DistDir "MarwanaOS"
if (-not (Test-Path (Join-Path $PkgDir "MarwanaOS.exe"))) {
    throw "PyInstaller build missing at '$PkgDir'. Run .\tools\build_release.ps1 -DistPath $DistPath first (for $Arch)."
}

# Rewrite the Source line in the RENDERED script only (templates stay
# untouched). Path is expressed relative to installer\ like the template
# (GetRelativePath is unavailable on .NET Framework / PS 5.1).
$installerDir = Join-Path $RepoRoot "installer"
if ($PkgDir.StartsWith($RepoRoot.TrimEnd('\') + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
    # path relative to repo root; installer\ sits one level deep → prefix '..\'
    $srcRel = "..\" + $PkgDir.Substring($RepoRoot.TrimEnd('\').Length + 1)
} else {
    $srcRel = $PkgDir  # absolute path fallback for out-of-repo dist dirs
}
$renderedText = Get-Content $Script -Raw
$renderedText = $renderedText -replace [regex]::Escape('Source: "..\dist\MarwanaOS\*"'), ('Source: "' + $srcRel + '\*"')
[System.IO.File]::WriteAllText((Resolve-Path $Script).Path, $renderedText, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Packaging: $PkgDir -> Source: $srcRel\*"

& $Iscc $Script
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed (exit $LASTEXITCODE)" }

Write-Host "Installer created ($Arch): $(Resolve-Path '.\installer\output').Path"
