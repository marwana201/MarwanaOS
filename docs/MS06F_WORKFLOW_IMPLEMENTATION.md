# MS-06f — Workflow Implementation (Phase 2+3)

## Files added/changed

| File | Change |
|---|---|
| `.github/workflows/msix-ci.yml` | NEW — single-job ephemeral pipeline |
| `tools/msix_tier3_smoke.py` | NEW — packaged smoke/perf harness (stdlib+psutil+ctypes) |
| `core/msix_manifest.py` | +3 lines: `MARWANAOS_MSIX_PUBLISHER_DISPLAY_NAME` env override (test-identity seam, mirrors existing `MARWANAOS_MSIX_PUBLISHER`) |

## Pipeline steps (in order)

1. checkout → setup-python 3.13 x64 → `pip install -r requirements.txt`
2. `PyInstaller MarwanaOS.spec --noconfirm --distpath dist --workpath build`
   → onedir bundle `dist/MarwanaOS/MarwanaOS.exe`
3. `python tools/msix_build.py --bundle dist/MarwanaOS --out pkg-layout
   --arch x64` with `MARWANAOS_MSIX_PUBLISHER=CN=MarwanaOS Test Publisher`
   + display-name env → expects `status: ready`, manifest written,
   payload checksums recorded in `msix-build-metadata.json`
4. SDK tool resolution (`makeappx`, `signtool`) — fail closed if missing
5. `makeappx pack /d pkg-layout /p MarwanaOS-Test.msix` → asserts
   `.msix` + `.msixblockmap` exist; records SHA256
6. `New-SelfSignedCertificate -Type CodeSigningCert -Subject
   "CN=MarwanaOS Test Publisher" -NotAfter +1day` in
   `Cert:\CurrentUser\My` (RSA-2048/SHA256, ephemeral)
7. Public cert only → `Cert:\CurrentUser\TrustedPeople`
8. `signtool sign /fd SHA256 /sha1 <thumb>` → records
   `Get-AuthenticodeSignature` status as evidence
9. `Add-AppxPackage` → asserts package registered; captures
   `InstallLocation` + `PackageFamilyName`
10. `msix_tier3_smoke.py --runs 10` → window/boot-marker timing, peak
    RSS, crash count, `.channel` marker assertion
11. uninstall → verify gone → reinstall → verify present
12. `upload-artifact` evidence (JSON reports only)
13. `if: always()` cleanup: Remove-AppxPackage, cert removal from
    `My`+`TrustedPeople` by thumbprint AND by subject sweep, temp-data
    deletion, package-absence verification — any residue fails the job

## Test-vs-production identity separation

- Test publisher CN is a workflow env constant, never written to
  `release-config.json`; `store.*` remains empty → production config
  untouched.
- Packaged test family (`MarwanaOS_<testhash>`) ≠ expected Store family
  (unset) → `detect_distribution_channel()` must return `unknown`;
  smoke asserts the `.channel` marker content — proves the fail-closed
  path executes inside the real package.
- `MARWANAOS_DATA_DIR` isolates all runtime data to `$RUNNER_TEMP`;
  real profile paths are never touched (packaged LOCALAPPDATA
  virtualization is additionally overridden by the env var).

## Known limitations of this implementation

- Workflow has NOT yet executed — requires a push to `main` or
  `workflow_dispatch` (owner authorization needed for push).
- `msix-build-metadata.json` is written inside `pkg-layout/` by
  `msix_build.py`, so it is packed into the MSIX payload as a benign
  provenance file (checksummed? No — written after checksum pass;
  documented, harmless).
- ARM64 packaged validation NOT attempted — x64 runner only, per
  approved criteria (native ARM64 and x64-emulation reported separately;
  neither is claimed here).
