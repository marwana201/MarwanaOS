# Creates a self-contained Windows 11 release.
# Builds MarwanaOS, MarwanaOS-Updater, MarwanaOS-Whiteboard and
# MarwanaOS-Geogebra, merges the companion executables into
# dist\<name>\ and writes SHA256SUMS.txt.
#
# Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File tools\build_release.ps1
#   powershell -ExecutionPolicy Bypass -File tools\build_release.ps1 -DistPath dist_phase5
#
# -DistPath selects the PyInstaller output directory (default: dist, the
# real release location). Use a scratch dir (e.g. dist_phase5) for
# verification builds so an existing dist\ stays untouched.
param(
    [string]$DistPath = "dist",
    [string]$WorkPath = "",
    [switch]$ValidateOnly
)
$ErrorActionPreference = "Stop"

$DistRoot = (Resolve-Path ".").Path

# --- -DistPath validation -------------------------------------------------
# Normalise to an absolute path and reject ambiguous or dangerous targets
# BEFORE anything is built or deleted. Relative paths resolve against the
# repo root and may not escape it via '..'; absolute paths are used as
# given. The resolved path is what PyInstaller and the merge steps use,
# so no silent path transformations remain.
if ([string]::IsNullOrWhiteSpace($DistPath)) {
    throw "-DistPath may not be empty or whitespace."
}
$DistPath = $DistPath.Trim()

$DistPathIsRelative = -not [System.IO.Path]::IsPathRooted($DistPath)
if ($DistPathIsRelative) {
    $DistDir = [System.IO.Path]::GetFullPath((Join-Path $DistRoot $DistPath))
} else {
    $DistDir = [System.IO.Path]::GetFullPath($DistPath)
}

# A relative path must stay inside the repository.
if ($DistPathIsRelative) {
    $rootWithSep = $DistRoot.TrimEnd('\') + '\'
    if (-not $DistDir.StartsWith($rootWithSep, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "-DistPath '$DistPath' resolves outside the repository: $DistDir"
    }
}

# Reject the repo root itself and any filesystem/drive root as target.
$distTrim = $DistDir.TrimEnd('\')
$fsRoot = [System.IO.Path]::GetPathRoot($DistDir).TrimEnd('\')
if ($distTrim -ieq $DistRoot.TrimEnd('\') -or
    $distTrim -ieq $fsRoot -or [string]::IsNullOrEmpty($distTrim)) {
    throw "-DistPath '$DistPath' resolves to '$DistDir', which is not a valid build directory."
}

# The real release dir dist\ is only produced by the DEFAULT invocation
# (no -DistPath). An explicit -DistPath naming it is almost certainly a
# mistake that would wipe and rebuild the shipped release in place.
$defaultDist = (Join-Path $DistRoot "dist").TrimEnd('\')
if ($PSBoundParameters.ContainsKey("DistPath") -and
    $distTrim -ieq $defaultDist) {
    throw "-DistPath '$DistPath' targets the protected release dir 'dist'. Omit -DistPath for a real release, or choose a scratch dir (e.g. dist_phase5\RC11)."
}

$MainDir = Join-Path $DistDir "MarwanaOS"

if ($ValidateOnly) {
    Write-Host "VALIDATE-ONLY: DistDir=$DistDir"
    Write-Host "VALIDATE-ONLY: MainDir=$MainDir"
    exit 0
}

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3 is required to build MarwanaOS. Install it from python.org first."
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}

& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

$pyiArgs = @("-m", "PyInstaller", "--noconfirm", "--clean",
             "--distpath", $DistDir)
if ($WorkPath) { $pyiArgs += @("--workpath", $WorkPath) }

# PyInstaller wipes its work dir (build\<spec>) during COLLECT; OneDrive
# and AV scanners hold transient locks on synced folders, which surfaces
# as PermissionError mid-build. Clear attributes and remove it up front
# (with retries) so the build does not depend on lock timing.
if (Test-Path "build") {
    cmd /c "attrib -R `"build\*`" /S /D" | Out-Null
    for ($i = 0; $i -lt 5 -and (Test-Path "build"); $i++) {
        Remove-Item "build" -Recurse -Force -ErrorAction SilentlyContinue
        if (Test-Path "build") { Start-Sleep -Milliseconds 800 }
    }
}

# PyInstaller's COLLECT cannot remove output dirs whose entries carry the
# read-only attribute (OneDrive/AV set this on synced folders) and fails
# with PermissionError mid-build. Clear attributes and remove stale package
# dirs up front so repeated builds are reproducible.
if (Test-Path $DistDir) {
    cmd /c "attrib -R `"$DistDir\*`" /S /D" | Out-Null
    foreach ($pkg in "MarwanaOS", "MarwanaOS-Updater", "MarwanaOS-Whiteboard", "MarwanaOS-Geogebra") {
        $stale = Join-Path $DistDir $pkg
        if (Test-Path $stale) { Remove-Item $stale -Recurse -Force }
    }
}

# 1) Main application.
& .\.venv\Scripts\python.exe @pyiArgs MarwanaOS.spec
if ($LASTEXITCODE -ne 0) { throw "MarwanaOS.spec build failed (exit $LASTEXITCODE)" }

# 2) Updater — shares the main bundle's _internal directory.
& .\.venv\Scripts\python.exe @pyiArgs MarwanaOS-Updater.spec
if ($LASTEXITCODE -ne 0) { throw "MarwanaOS-Updater.spec build failed (exit $LASTEXITCODE)" }
Copy-Item (Join-Path $DistDir "MarwanaOS-Updater\MarwanaOS-Updater.exe") `
          (Join-Path $MainDir "MarwanaOS-Updater.exe") -Force

# 3) Whiteboard 3.0 host — pywebview requires its own process. Its exe is
# placed next to MarwanaOS.exe and its _internal is merged into the shared
# one (PYZ is embedded per-exe, so there is no archive collision; shared
# binaries come from the same interpreter and are identical).
& .\.venv\Scripts\python.exe @pyiArgs MarwanaOS-Whiteboard.spec
if ($LASTEXITCODE -ne 0) { throw "MarwanaOS-Whiteboard.spec build failed (exit $LASTEXITCODE)" }
Copy-Item (Join-Path $DistDir "MarwanaOS-Whiteboard\MarwanaOS-Whiteboard.exe") `
          (Join-Path $MainDir "MarwanaOS-Whiteboard.exe") -Force
robocopy (Join-Path $DistDir "MarwanaOS-Whiteboard\_internal") `
         (Join-Path $MainDir "_internal") /E /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -gt 7) { throw "Whiteboard _internal merge failed (robocopy exit $LASTEXITCODE)" }

# 4) GeoGebra Studio host — zelfde pywebview-eis als Whiteboard. De exe
# komt naast MarwanaOS.exe; de geogebra/-webappdatas mergen in de
# gedeelde _internal (de webapp laadt de engine runtime van
# geogebra.org — zie docs/geogebra/LICENSING.md).
& .\.venv\Scripts\python.exe @pyiArgs MarwanaOS-Geogebra.spec
if ($LASTEXITCODE -ne 0) { throw "MarwanaOS-Geogebra.spec build failed (exit $LASTEXITCODE)" }
Copy-Item (Join-Path $DistDir "MarwanaOS-Geogebra\MarwanaOS-Geogebra.exe") `
          (Join-Path $MainDir "MarwanaOS-Geogebra.exe") -Force
robocopy (Join-Path $DistDir "MarwanaOS-Geogebra\_internal") `
         (Join-Path $MainDir "_internal") /E /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -gt 7) { throw "GeoGebra _internal merge failed (robocopy exit $LASTEXITCODE)" }

# Ship user-facing documentation next to the executable (not bundled by the spec).
Copy-Item -Path ".\LICENSE", ".\INSTALL.md", ".\RELEASE_NOTES.md" `
          -Destination $MainDir -Force

# Required-file sanity check — fail loudly instead of shipping a partial bundle.
$required = @(
    "MarwanaOS.exe",
    "MarwanaOS-Updater.exe",
    "MarwanaOS-Whiteboard.exe",
    "MarwanaOS-Geogebra.exe",
    "_internal\base_library.zip",
    "_internal\customtkinter",
    "_internal\locales",
    "_internal\webview",
    "_internal\whiteboard",
    "_internal\geogebra"
)
foreach ($rel in $required) {
    if (-not (Test-Path (Join-Path $MainDir $rel))) {
        throw "Release incomplete: missing $rel in $MainDir"
    }
}

# SHA256 checksums for every shipped executable.
$sums = @()
Get-ChildItem $MainDir -Filter "*.exe" | ForEach-Object {
    $hash = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower()
    $sums += "$hash  $($_.Name)"
}
$sums | Set-Content (Join-Path $MainDir "SHA256SUMS.txt") -Encoding ascii
$sums | ForEach-Object { Write-Host $_ }

Write-Host "Release created: $MainDir"
Write-Host "Checksums:      $MainDir\SHA256SUMS.txt"
