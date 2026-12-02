# MarwanaOS Release Pipeline

How a MarwanaOS release goes from source code to a signed, updatable public
beta. Everything in this document is reproducible; the only non-reproducible,
secret-bearing step is the **offline manifest signing**, which is intentionally
kept outside automation.

## Version and naming conventions

| Item | Convention | Example |
|---|---|---|
| Version source | `version.json` (single source of truth) | `1.0.0-beta.1` |
| Git tag | `v` + SemVer | `v1.0.0-beta.1` |
| Installer | `MarwanaOS-Setup-<version>-win-x64.exe` | `MarwanaOS-Setup-1.0.0-beta.1-win-x64.exe` |
| Portable ZIP | `MarwanaOS-<version>-win-x64.zip` | `MarwanaOS-1.0.0-beta.1-win-x64.zip` |
| Checksum | `<artifact>.sha256` (SHA-256, lowercase hex) | `….zip.sha256` |
| Update manifest | `updater_manifest.json` on the default branch | signed, committed to `main` |
| Channels | `beta`, `stable` (manifest `channel` field) | `1.0.0-beta.x` → `beta` |

Windows **x64** is the only release architecture. Windows ARM64 devices run
the x64 build through Windows emulation; there is no native ARM64 build and
none is claimed. The updater selects assets by detected architecture and
will not offer an update when no matching asset exists.

## Pipeline overview

```
source ──► build (CI or local) ──► artifacts ──► GitHub Release (assets)
                                              │
                                              ▼
                              tools/release_manifest.py  (unsigned manifest)
                                              │
                                              ▼
                        OFFLINE: tools/sign_manifest.py  (Ed25519, private key
                                              │           never leaves the owner)
                                              ▼
                              commit signed updater_manifest.json to main
                                              │
                                              ▼
                        running apps fetch + verify manifest → download asset
                        → verify SHA-256 → safe install → rollback on failure
```

**Building a release and officially signing it are separate steps.** CI can
produce artifacts but must never hold the private key.

## Step 1 — Build artifacts

### Option A: GitHub Actions (recommended)

Workflow: `.github/workflows/release.yml`

- Trigger: `workflow_dispatch` (manual) or push of a `v*` tag.
- Runner: `windows-latest`, Python 3.13.
- Steps: install `requirements.txt` → `compileall` → run every
  `tools/test_*.py` → PyInstaller `MarwanaOS.spec` +
  `MarwanaOS-Updater.spec` + `MarwanaOS-Whiteboard.spec` → merge the
  companion exes into `dist\MarwanaOS\` → write exe-level
  `SHA256SUMS.txt` → assemble `release/MarwanaOS/` → portable ZIP →
  locate/install Inno Setup → compile `installer/MarwanaOS.iss` →
  SHA-256 for every artifact → upload all files as a workflow artifact
  (30-day retention).

The workflow contains **no secrets** and cannot sign manifests.

### Option B: Local build

```powershell
.\tools\build_release.ps1      # builds dist\MarwanaOS (all three exes)
.\tools\build_installer.ps1    # compiles installer\output\MarwanaOS-Setup-*.exe
```

`build_release.ps1` builds **three** executables and merges them into one
self-contained folder:

| Spec | Output | Role |
|---|---|---|
| `MarwanaOS.spec` | `MarwanaOS.exe` + `_internal\` | main application |
| `MarwanaOS-Updater.spec` | `MarwanaOS-Updater.exe` | copied next to the main exe, shares `_internal` |
| `MarwanaOS-Whiteboard.spec` | `MarwanaOS-Whiteboard.exe` | pywebview host; exe copied next to main exe, its `_internal` merged into the shared one |

The script finishes with a required-file sanity check and writes
`SHA256SUMS.txt` for every shipped `.exe`.

Parameters:

- `-DistPath <dir>` — PyInstaller output root (default `dist`). Use a
  scratch dir such as `dist_phase5` for verification builds so an
  existing `dist\` release stays untouched. The value is validated
  before any build work: relative paths must stay inside the repo,
  absolute paths are accepted, `..` escaping the repo root, the repo
  root itself, filesystem roots and an explicit `dist` target are
  rejected. `-ValidateOnly` runs just this validation and prints the
  resolved paths.
- `-WorkPath <dir>` — optional PyInstaller work dir (default `build\`).

> **`tools/build_arm64_release.py` is NOT a release pipeline.** It only
> builds `MarwanaOS.spec` — no Updater/Whiteboard exes, no `_internal`
> merge, no docs, no checksums — and its output must never be shipped
> or mistaken for a release candidate. Use `build_release.ps1` for all
> release builds, including RC candidates.
>
> **`tools/packaged_smoke.py` requires an explicit `--exe`.** Its
> default points at a stale `dist_phase4` path; always pass
> `--exe <path-to-MarwanaOS.exe>` for the build under test.

**Whiteboard deployment:** `MarwanaOS-Whiteboard.exe` is a hard runtime
dependency of Whiteboard 3.0 — without it the app silently falls back to
the system browser. It must ship inside `dist\MarwanaOS\` (exe + merged
`_internal`); do not distribute `dist\MarwanaOS-Whiteboard\` separately.
The same merge is performed by `.github/workflows/release.yml`.

Then zip `dist\MarwanaOS` as `MarwanaOS-<version>-win-x64.zip` and generate
`.sha256` files (see `tools/build_installer.ps1` / release folder layout).

## Step 2 — Publish GitHub Release assets

1. Create the tag `v<version>` (locally or via the GitHub UI on the release
   commit) and push it together with `main`.
2. Create a **GitHub Release** for that tag (draft first is fine).
3. Upload:
   - `MarwanaOS-Setup-<version>-win-x64.exe` (+ `.sha256`)
   - `MarwanaOS-<version>-win-x64.zip` (+ `.sha256`) — **this is the update asset**
4. The asset URL will be:
   `https://github.com/marwana20/MarwanaOS/releases/download/v<version>/<filename>`

The updater only ever downloads the **ZIP** (it is a full application tree).
The installer is for first-time installs and is not referenced by the
manifest.

## Step 3 — Generate the unsigned manifest

```powershell
python tools/release_manifest.py `
  --asset release/MarwanaOS-1.0.0-beta.1-win-x64.zip `
  --architecture x64 `
  --download-base-url https://github.com/marwana20/MarwanaOS/releases/download/v1.0.0-beta.1/ `
  --channel beta `
  --release-notes-file RELEASE_NOTES.md `
  --output updater_manifest.json
```

The script computes the SHA-256 of the asset, enforces HTTPS URLs, and emits
`version`, `channel`, `release_notes`, and `assets[]`. Repeat `--asset` /
`--architecture` pairs for additional architectures (none exist today).

## Step 4 — Sign OFFLINE (owner only)

```powershell
python tools/sign_manifest.py --key <offline-key>.pem --manifest updater_manifest.json
```

- The Ed25519 **private key lives only on the owner's offline machine** —
  never in the repo, a build, CI secrets, or any cloud storage.
- The script prints nothing secret; it writes `ed25519_signature` into the
  manifest.
- The embedded verifier key is `OFFICIAL_RELEASE_PUBLIC_KEY` in
  `updater/integrity.py`. If the keypair is ever rotated, that constant must
  be updated and a new build shipped **before** manifests signed with the new
  key are published.

## Step 5 — Commit the signed manifest

Commit `updater_manifest.json` to `main` and push. The updater fetches it from
`https://raw.githubusercontent.com/marwana20/MarwanaOS/main/updater_manifest.json`.

Ordering matters: the asset URLs inside the manifest must already resolve
(Step 2 before Step 5), otherwise users get a verified manifest pointing at a
404 — the updater fails safely, but the update cannot install.

## Step 6 — Verify

1. In a test install: Settings → Check for Updates should show the new
   version and release notes.
2. INSTALL UPDATE → `MarwanaOS-Updater.exe` downloads, verifies signature +
   SHA-256, backs up, swaps, relaunches; `%LOCALAPPDATA%\MarwanaOS` untouched.
3. Negative checks: corrupt the asset or manifest → update is refused, the
   installed version keeps running.

## Security invariants (do not weaken)

- HTTPS only — enforced in provider, manifest validation, and download manager.
- Ed25519 signature required — unsigned manifests are rejected.
- SHA-256 verified before extraction; safe-zip extraction blocks traversal.
- No downgrades — SemVer `newer_than` check.
- `version.json` is notification-only; it can never authorize an install.
- The private key never appears in repo, dist, installer, or CI.
- User data in `%LOCALAPPDATA%\MarwanaOS` is never touched by updates or
  uninstall.

## Pre-release checklist

Run before tagging a release:

- [ ] `python tools/run_tests.py` — full sweep green (known-unrelated WIP
      failures must be documented, not silently ignored).
- [ ] `powershell -ExecutionPolicy Bypass -File tools\build_release.ps1`
      — produces `dist\MarwanaOS\` with `MarwanaOS.exe`,
      `MarwanaOS-Updater.exe`, `MarwanaOS-Whiteboard.exe`, merged
      `_internal\`, docs, and `SHA256SUMS.txt`.
- [ ] Verify `SHA256SUMS.txt` hashes match the shipped executables.
- [ ] Packaged smoke: `python tools/packaged_smoke.py --scenario all
      --exe dist\MarwanaOS\MarwanaOS.exe` on a machine with no other
      MarwanaOS instance running (single-instance mutex must be free).
- [ ] Whiteboard 3.0 opens in the pywebview host (not the system
      browser) and no `MarwanaOS-Whiteboard.exe` process survives app
      exit.
- [ ] Account Experience: login persists across a full app restart;
      greeting shows the display name; logout clears the DPAPI session.
- [ ] `dist\` was only rebuilt via the approved release step — never
      overwrite a restored/user-owned build directory.
- [ ] CI workflow (`release.yml`) and local script produce equivalent
      bundles (same three specs, same `_internal` merge).
