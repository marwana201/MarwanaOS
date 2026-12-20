# MS-06f — Tier-3 Packaged Runtime Test Results (Phase 4)

## Test matrix status

| # | Test | Mechanism | Status |
|---|---|---|---|
| 1 | Install + package identity | `Add-AppxPackage` + `Get-AppxPackage` name/family/location | IMPLEMENTED — pending CI run |
| 2 | Start | smoke harness launch, window detection via `EnumWindows`+pid | IMPLEMENTED — pending CI run |
| 3 | Stop | `taskkill /T /F` after dwell; exit recorded | IMPLEMENTED — pending CI run |
| 4 | Uninstall | `Remove-AppxPackage` + absence assert | IMPLEMENTED — pending CI run |
| 5 | Reinstall | second `Add-AppxPackage` + presence assert | IMPLEMENTED — pending CI run |
| 6 | WebView2 | not exercised by smoke (app WV2 paths are per-app, not startup) | NOT TESTED |
| 7 | Loopback IPC | not exercised (marwanai-web host not launched) | NOT TESTED |
| 8 | Subprocesses/Job Objects | not instrumented in packaged context | NOT TESTED |
| 9 | StartupTask | manifest declares it `Enabled="false"`; runtime opt-in not exercised | NOT TESTED |
| 10 | File access | indirect: data dir population asserted under synthetic `MARWANAOS_DATA_DIR` | PARTIAL — pending CI run |
| 11 | DPAPI | not observable externally in packaged context | NOT TESTED |
| 12 | Channel detection | `.channel` marker asserted == `unknown` (packaged, unregistered family) | IMPLEMENTED — pending CI run |
| 13 | Migration (synthetic) | `MARWANAOS_DATA_DIR` isolation guarantees no real-data touch; store_migration unit tests cover logic unpackaged | PARTIAL |
| 14 | Rollback | not exercised in packaged context | NOT TESTED |
| 15 | Shared-data locking | `data_lock` unit-tested unpackaged; packaged cross-process case needs two packaged instances (mutex prevents) | PARTIAL |
| 16 | Broadcast/notification | unit-tested unpackaged (20/20, 8/8); packaged runtime not exercised | PARTIAL |

## What the smoke harness DOES verify per run (x10)

- Process spawns and stays alive ≥12s dwell.
- A visible top-level window owned by the pid appears (cold-start proxy).
- `boot-ok-<pid>.json` marker written under the synthetic data dir.
- `.channel` marker content captured (expected `unknown`).
- Synthetic data dir populated; no real-profile access possible by
  construction (env override + packaged LOCALAPPDATA virtualization).
- Peak RSS sampled; crash = no window within 90s.

## Honest coverage statement

This phase delivers **install/lifecycle/channel/perf smoke**, not full
Tier-3 depth. Items 6–9, 11, 14 require either in-package instrumentation
(a `--msix-probe` entry point — production code change, not authorized
here) or manual interactive validation. They remain open and are
reported as NOT TESTED rather than assumed.

## Local harness pre-verification (executed)

Local unsigned PyInstaller build + `msix_tier3_smoke.py --runs 3`
against `dist-ci-test/MarwanaOS/MarwanaOS.exe` with isolated
`MARWANAOS_DATA_DIR` (evidence: `smoke-local2.json`):

- Window detection: PASS (P50 3.83s)
- Boot marker + `.channel` detection: PASS (`github` — correct
  unpackaged channel)
- Data isolation: PASS (all 3 runs populated own synthetic dir)
- Crash detection / kill-tree: PASS (0 crashes, clean kills)
- RSS sampling: PASS (~347MB peak)

This validates the harness mechanics only — packaged-context results
remain pending the CI run.
