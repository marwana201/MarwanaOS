# MS-06b — MSIX Packaging Architecture

## Pipeline stages

```
version.json + release-config.json
        │
        ▼
spec_from_config() ──► ManifestSpec (publisher REQUIRED)
        │                    │ identity_blockers? ──► identity_blocked
        ▼                    ▼
canonical_stable_inventory() ──► evaluate_inventory(store) ──► PASS/FAIL
        │
        ▼
assemble_package(bundle_dir, out_dir, spec)
   1. payload staging (copy bundle tree)
   2. asset copy (assets/msix → Assets/)
   3. SHA-256 checksum manifest over all staged files
   4. manifest render (only when identity complete)
   5. check_msix_manifest + check_package_assets static gates
        │
        ▼
msix-build-metadata.json (build record fragment)
```

## Key properties

- **Reproducible**: manifest is fully determined by `ManifestSpec`;
  payload copy is deterministic; checksums are SHA-256 over relative
  paths.
- **Identity-separated**: payload staging, assets, checksums and the
  inventory gate all run WITHOUT a publisher. Only manifest render/write
  requires the CN. Missing identity → `identity_blocked`, payload still
  staged for inspection.
- **No placeholders**: `ManifestSpec` never invents a CN. Blockers are
  `MSIX-PUBLISHER-MISSING` / `MSIX-PUBLISHER-DISPLAY-NAME-MISSING`.
- **Static-gate reuse**: manifest validation reuses
  `release_static_checks.check_msix_manifest` — no duplicated rules.
- **Version mapping**: `msix_version()` maps semver → Appx 4-part
  (`1.0.0-beta.5` → `1.0.0.5`). Documented, deterministic.
- **Manifest basis**: MS-04 packaged-test manifest (desktop bridge
  `windows.startupTask`, `runFullTrust`) — the variant proven
  installable on ARM64 in MS-04 via `-Register -ExternalLocation`.
  (`AllowExternalContent` was later removed in MS-06y: it is only
  required for external-location/sparse deployment and blocks standard
  `Add-AppxPackage` installs of the self-contained package.)

## Not implemented (requires identity or later authorization)

- `makeappx pack` / `.msix` container creation
- Signing (Store or test cert)
- `store.package_family` value (needs Partner Center reservation)
- AppxBundle for multi-arch (x64 primary; arm64 later)
