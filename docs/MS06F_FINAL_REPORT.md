# MS-06f — Final Report

## Verdict: **IMPLEMENTED — AWAITING FIRST CI EXECUTION**

The authorized ephemeral CI validation pipeline is fully implemented,
locally pre-verified where possible, and ready to run. It has NOT yet
executed on GitHub Actions — that requires a push to `main` or a
`workflow_dispatch` trigger, which needs separate owner authorization
(no commits/pushes were made in this session).

## Delivered

| Deliverable | Status |
|---|---|
| `.github/workflows/msix-ci.yml` | NEW — trusted-branch-only, `contents: read`, no PR trigger, ephemeral cert lifecycle, `if: always()` verified cleanup |
| `tools/msix_tier3_smoke.py` | NEW — window/marker/RSS/crash/channel harness; locally verified end-to-end |
| `core/msix_manifest.py` | +env override `MARWANAOS_MSIX_PUBLISHER_DISPLAY_NAME` (test-identity seam; 30/30 unit tests pass) |
| 9 `MS06F_*.md` reports | delivered |

## Executed evidence this session

- PyInstaller onedir build (`MarwanaOS.spec`): SUCCESS locally
  (~3 min) — proves the CI build step is viable.
- Smoke harness vs local unpackaged exe, 3 runs: window P50 3.83s,
  RSS ~347MB, 0 crashes, `.channel=github`, full data isolation —
  harness mechanics verified (`smoke-local2.json`).
- `tools.test_msix_manifest` + `test_msix_package` +
  `test_distribution_channel`: 30/30 PASS after the env-override change.
- First-run bug found & fixed during pre-verification: relative
  `--workdir` broke marker lookup → `args.workdir.resolve()` added.

## NOT yet executed (honest)

- The workflow itself: zero CI runs. `makeappx`/`signtool` presence,
  `Add-AppxPackage` trust behavior, packaged channel=`unknown`
  assertion, packaged perf numbers — all pending first run.
- Tier-3 depth items (WebView2, IPC, Job Objects, StartupTask runtime,
  DPAPI, rollback): NOT TESTED — require instrumentation not authorized.
- ARM64 packaged: NOT TESTED — x64 runner only, per approved criteria.

## Hard-gate impact

| Gate | Status |
|---|---|
| G1 Publisher identity | OPEN — unchanged (Partner Center pending) |
| G2 Store configuration | OPEN — unchanged |
| G3 Test environment | **candidate evidence pending** — first successful CI run is the gate proof |
| G4 Test-signing | authorized scope implemented; lifecycle enforced; evidence pending |
| G5 Performance | harness ready + thresholds wired; packaged numbers pending |

No gate closed. No production identity configured. No commits/pushes.

## Next action (owner decision)

Authorize push of the workflow to `main` (or approve a one-off
`workflow_dispatch` after merge) to produce the first executed evidence.
Expected first-run risks are catalogued in `MS06F_RISK_REGISTER.md`
(R1 SDK tools, R2 sideload trust, R4 GUI session) — all have defined
fallbacks and none threaten the daily device.
