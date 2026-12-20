# MS-06f — Package Build Validation (Phase 3)

## What is validated by the pipeline (when executed)

| Check | Mechanism | Status |
|---|---|---|
| Manifest generation | `render_manifest` + `validate_manifest_file` (static gate) | implemented; executes in CI |
| Inventory gate | `evaluate_inventory` canonical 16-app check inside `msix_build.py` | implemented; executes in CI |
| Payload assembly | `assemble_package` staging + per-file SHA256 manifest | implemented; executes in CI |
| Required assets | `check_package_assets` (3 Store logos) | implemented; executes in CI |
| Appx packing | `makeappx pack` + blockmap existence assert | implemented; executes in CI |
| Signature verify-before-install | `Get-AuthenticodeSignature` recorded to `signature-evidence.txt` | implemented; executes in CI |
| Package identity | `Get-AppxPackage` name/family/install-location capture | implemented; executes in CI |

## Local pre-verification performed (this session)

- `tools/msix_tier3_smoke.py` — `py_compile` + import + `--help`: OK
- `core/msix_manifest.py` env override — `tools.test_msix_manifest`,
  `tools.test_msix_package`, `tools.test_distribution_channel`:
  **30/30 PASS**
- Workflow YAML authored to schema; not executable locally.

## NOT yet verified (requires CI run)

- PyInstaller onedir build inside the runner (deps: av/pygame wheels —
  expected to resolve on windows-latest; first run will confirm).
- `makeappx`/`signtool` presence on the current `windows-latest` image —
  resolution step fails closed with a clear error if absent.
- `Add-AppxPackage` acceptance of the test-signed package — the
  critical unknown; Microsoft documents TrustedPeople for sideload
  testing, but first run is authoritative.
- Blockmap/checksum cross-verification tooling beyond existence checks.

## Honest status

Package build validation is **IMPLEMENTED, NOT YET EXECUTED**. No MSIX
was built, signed or installed in this session — that requires the CI
run.
