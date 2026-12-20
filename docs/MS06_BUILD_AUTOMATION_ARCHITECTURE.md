# MS-06 — Build Automation Architecture

Design only — nothing built or executed.

## Pipeline shape

```
source (tag/dispatch)
  → checkout + version validation (version.json ↔ tag ↔ release record)
  → dependency install (requirements.txt, pinned)
  → Tier-1 static checks (compileall, app-inventory audit)
  → PyInstaller matrix build (4 specs → merged bundle)
  → variant assembly:
       GitHub Stable | GitHub Beta | Store Stable
  → MSIX packaging (Store variant only)
  → manifest + package validation (static tier)
  → artifact generation (ZIP/installer/MSIX) + SHA256 + SBOM-lite
  → checksums + build metadata + provenance record
  → upload to staging (workflow artifact / release draft — NEVER publish)
```

## Stage details

### 1. Source & version validation
- Single source of truth problem (audit finding #3): introduce a
  **release record** (e.g. `release-record.json` or extension of
  `release-config.json`) holding: version, channel ∈
  {github-stable, github-beta, store-stable}, git commit SHA, arch
  matrix, build timestamp, builder identity.
- Validation gates: semver parse; tag `v*` matches version; channel
  matches manifest channel rules; `source_commit` recorded.

### 2. Architecture selection
- x64 only for all v1 pipelines (owner decision).
- Runner: `windows-latest` (x64) — existing release.yml proves this.
- ARM64 deferred; future runner = `windows-11-arm` (GitHub-hosted ARM
  runners exist in public preview — verify availability at that phase).

### 3. App-inventory validation (Store variant gate)
- Static audit step: enumerate apps present in bundle vs canonical
  16-stable list (`core/app_status.py` as machine-readable input).
- **Store build MUST fail** if MarwanAI, Connected, or in-development
  apps are compiled into the Store variant. Mechanism options (decide
  in implementation): build-time exclusion flags per spec, or a
  post-build binary/module audit that fails on forbidden modules.
- GitHub Beta variant may include beta apps (channel-labelled).

### 4. MSIX packaging (Store variant)
- Reuse `ms04-prototype` learnings: makeappx + AppxManifest.xml.
- Production manifest requirements:
  - `Identity Name`, `Publisher` = **Partner Center publisher identity
    CN** (critical — must match Store account; placeholder until owner
    provides it).
  - `uap10:AllowExternalContent` placement per MS-04 findings.
  - Dependencies: Windows 11 x64 min version; WebView2 framework
    dependency declaration.
  - Capabilities: minimal set (runFullTrust needed for PyInstaller
    onedir child processes — verify against prototype findings).
- Tools: NuGet `Microsoft.Windows.SDK.BuildTools` (proven in MS-04:
  makeappx/signtool 10.0.26100 work under Prism on ARM64; on x64
  runner they run natively).

### 5. Package validation (Tier-1 static)
- Manifest XML schema validation; blockmap presence; file inventory vs
  payload; architecture declarations; dependency declarations.
- Reuse `ms04-prototype/static_check.py` logic, promoted to `tools/`.

### 6. Artifacts & metadata
- GitHub variant: existing ZIP + Inno installer + SHA256SUMS.txt.
- Store variant: `.msix` + `.msixbundle`? (single-arch → plain .msix)
  + SHA256 + build manifest JSON.
- Build metadata: version, channel, commit, runner arch, timestamps,
  tool versions → embedded in artifact manifest, not secrets.

### 7. Provenance
- GitHub Actions already provides run ID/commit attestation context.
- Record: workflow run URL, commit SHA, actor, artifact hashes →
  release-audit log (see MS06_MONITORING_AND_RECOVERY).
- Optional future: SLSA/in-toto provenance — mark as enhancement, not
  required for v1.

## Variant matrix

| Variant | Contents | Package | Updates via |
|---|---|---|---|
| GitHub Stable | 16 stable apps | ZIP + Inno installer | signed Ed25519 manifest + updater |
| GitHub Beta | stable + beta-labelled apps | ZIP (+installer optional) | signed manifest channel=beta |
| Store Stable | 16 stable apps only | MSIX | Microsoft Store only |

**Invariant:** Store variant never contains beta/dev modules; GitHub
updater must be inert inside Store package (channel detection, MS-04
probes — packaged proof pending).

## Reproducibility notes
- PyInstaller builds are not bit-reproducible; record tool versions +
  commit; verify via checksums per artifact, not cross-build equality.
- Pin Python 3.13.x, PyInstaller version, Inno Setup version in workflow.
