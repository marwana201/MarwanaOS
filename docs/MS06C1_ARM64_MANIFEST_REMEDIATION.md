# MS-06c.1 — ARM64 Manifest Remediation (owner decision D4)

**Decision:** repair at the next authorized manifest signing. Signed
manifest untouched; no ARM64-release claims meanwhile.

## The defect (MS06-AUDIT-02, still BLOCKING)

Signed `updater_manifest.json` maps the **arm64 asset to the x64 ZIP**.

## Exact future correction (documented, not executed)

1. **Build real arm64 artifact** — PyInstaller on ARM64 host produces
   native arm64 build (this dev machine CAN build arm64; or arm64 CI
   runner). Output: `MarwanaOS-<ver>-win-arm64.zip` (+ checksums).
2. **Keep x64 artifact** — `MarwanaOS-<ver>-win-x64.zip`.
3. **Regenerate manifest** via `tools/sign_manifest.py` (offline Ed25519)
   with per-arch assets:
   - `assets["arm64"]` → arm64 ZIP URL + sha256
   - `assets["x64"]` → x64 ZIP URL + sha256
   - Remove/repair the alias that pointed arm64→x64.
4. **Sign once** — owner-controlled signing event; old signed manifest
   remains valid for existing installs until superseded.
5. **Validate**: static check that each arch asset's filename/sha256
   matches its declared arch; updater dry-run selection per arch.

## Interim labeling (until fix lands)

- GitHub arm64 channel: label releases "x64 payload via emulation"
  honestly OR withhold arm64 asset claims.
- Store arm64 MSIX: separate pipeline; `ProcessorArchitecture="arm64"`
  spec already supported; needs real arm64 build anyway.

## Authorization needed (future)

- Owner approval for the signing event (production Ed25519 key use).
- Owner approval for publishing the corrected manifest (publication is
  owner-controlled per release gates).

## What this phase did

Nothing to the manifest. Documented remediation only.
