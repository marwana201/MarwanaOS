# MS-06b — Implementation Map

Date: MS-06b session. Boundary: publisher CN, certificates, Partner
Center, signing and public submission are NOT authorized.

## Pre-implementation audit findings (verified against repo)

| Area | Finding | Disposition |
|---|---|---|
| Release engine | `core/release_*.py` + MS-06a additions (ReleaseRecord, static checks, inventory gate, ReleasePhase, `assert_publish_allowed`) | REUSED — no parallel engine created |
| App inventory | `core/app_status.py` canonical: 16 stable / 1 beta / 6 in-dev | REUSED via `release_inventory_gate` |
| MSIX prototypes | `ms03-prototype/` (uap:startupTask), `ms04-prototype/` (desktop:startupTask, packaged test passed on ARM64) | REUSED as proven manifest basis; MS-04 variant is canonical |
| Store assets | `ms04-prototype/layout/Assets/*.png` generated artwork | COPIED to canonical `assets/msix/` |
| Channel detection | Only existed as CI probe (`tools/tier2_probes.py`, `ms03-prototype/channel_probe.py`) | IMPLEMENTED as production module `core/distribution_channel.py` |
| Migration | MS-03 spike validated copy/verify on synthetic data; no production module | IMPLEMENTED as `core/store_migration.py` (synthetic-only guard) |
| Updater | `core/auto_update.py` GitHub/Ed25519 updater | EXTENDED with fail-safe channel gate |
| Publisher identity | NOT available (owner decision) | EXPLICIT BLOCKER — `identity_blocked` status, never placeholder |

## Files created

- `core/distribution_channel.py` — store/github/unknown detection
- `core/msix_manifest.py` — ManifestSpec, version mapping, manifest render + static validation
- `core/msix_package.py` — unpacked-layout assembly, checksums, build metadata
- `core/store_migration.py` — copy/verify/rollback executor (synthetic-safe)
- `tools/msix_build.py` — CLI: `--validate-only`, `--bundle/--out`
- `tools/test_distribution_channel.py`, `test_msix_manifest.py`, `test_msix_package.py`, `test_store_migration.py`
- `.github/workflows/msix-static.yml`
- `assets/msix/{StoreLogo,Square150x150Logo,Square44x44Logo}.png`

## Files modified

- `core/auto_update.py` — channel gate in `_run_check` and `install_update` (+54 lines, additive)

## What waits on the publisher registration

Manifest rendering, `makeappx pack`, signing, Store submission, real
package-family detection (`store` channel), packaged-runtime tests.
Everything else is implemented and tested.
