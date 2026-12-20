# MS-06b — Test Results

All tests run locally on the dev host (Windows on ARM64, Python 3.13,
host itself MSIX-packaged). No installs, certs, admin or user data.

## New unit tests — 36/36 PASS (`python -m unittest`)

| File | Tests | Coverage |
|---|---|---|
| `tools/test_distribution_channel.py` | 10 | github/store/unknown, foreign-package distinction, env/marker contradictions, updater_permitted matrix |
| `tools/test_msix_manifest.py` | 14 | version mapping, spec validation, identity blockers, render+static-gate, config wiring, asset presence |
| `tools/test_msix_package.py` | 6 | identity-blocked staging, full-identity READY, missing bundle/exe, validate-only x64+arm64 |
| `tools/test_store_migration.py` | 6 | copy/verify, preflight refusals, real-data-dir refusal, rollback, empty source |

## Regression

| Suite | Result |
|---|---|
| `tools.test_auto_update_runtime` | **23/23 PASS** after channel-gate fix (initial run exposed foreign-package false positive — fixed, see below) |
| `tools/tier2_probes.py` | **12/12 PASS** (ARM64-native runtime evidence) |
| MS-06a release tests | unchanged modules; `release_state.py` untouched this phase |

## CLI verification

```
python tools/msix_build.py --validate-only --arch x64
→ status: identity_blocked
→ identity_blockers: [MSIX-PUBLISHER-MISSING, MSIX-PUBLISHER-DISPLAY-NAME-MISSING]
→ inventory_gate: verdict PASS, canonical=16, proposed=16
→ exit code 0
```

`--arch arm64` produces the identical blocker state with `arch=arm64`
(static spec only — no ARM64 package claim).

## CI

`.github/workflows/msix-static.yml` runs the 4 test modules + both
validate-only checks on `windows-latest` (x64). Static validation only —
no packaged-runtime or Store claims.

## Defect found & fixed during validation

`install_update`/`_run_check` gate initially treated ANY packaged process
as potentially-MarwanaOS → on this dev machine (Store-Python hosting the
source checkout) the updater was denied and 2 tests failed. Fix:
`_is_marwanaos_package()` compares the family-name prefix; foreign
packages fall through to the normal unpackaged path. All tests green.

## Evidence classification (honest)

- Static MSIX validation: **DONE** (manifest render + static gates)
- ARM64-native runtime probes: **DONE** (Tier-2, 12/12)
- x64 under emulation: not claimed
- Packaged-runtime validation: **BLOCKED** (no package, no publisher)
- Native x64 validation: **BLOCKED** (no x64 environment)
- Store-signed package validation: **BLOCKED** (no Partner Center)
