# MS-06c.2 — Tier-3 Execution Plan (ready-to-run when env approved)

Pre-staged plan for the isolated environment. Every item NOT TESTED —
no evidence exists yet. Assumes: test-signed `.msix` built, isolated
ARM64 Windows env, synthetic data only.

## Phase T3-0: Environment bring-up

| Step | Action | Evidence |
|---|---|---|
| 0.1 | Verify env isolation (no daily-machine changes) | env spec record |
| 0.2 | Install test cert into env trust (env-only) | cert thumbprint log |
| 0.3 | Install `.msix` via `Add-AppxPackage` | `Get-AppxPackage` identity JSON |
| 0.4 | Record `detect_distribution_channel()` inside package | channel output |

## Phase T3-1: Install/lifecycle (matrix A)

A1–A9 from MS06C matrix: install, first start, restart×3, shutdown
(orphan check), uninstall (data preserved), reinstall, in-place update,
GitHub-coexistence. Evidence: logs + process lists + screenshots.

## Phase T3-2: 16-app sweep

Per `MS06C_APP_BY_APP_VALIDATION.md`: launch each app, exercise core
function, verify persistence, close cleanly. Special attention:
File Manager/Teaching Library (FS breadth), Terminal/Math Studio/
Whiteboard (subprocess+WV2), Display Guard (WV2+fullscreen).
Record per-app PASS/FAIL + evidence refs into a release-record gate.

## Phase T3-3: Windows integration

W1–W14 subset feasible on ARM64 native: loopback IPC, Job Objects,
child-process tree kill, WV2 user-data location, StartupTask state
(read-only check — enabling only if owner approves), file/dir rights,
logging path, DPI 100/150/200%, multi-monitor if available.
x64 cells: only if x64 env exists; else EMULATED-labelled or BLOCKED.

## Phase T3-4: Migration (synthetic)

Populate synthetic `%LOCALAPPDATA%\MarwanaOS`-equivalent tree in env;
run `store_migration` executor packaged-context; verify checksums,
DPAPI blob byte-preservation, interrupted-copy rollback, real-data-dir
guard. Then packaged first-run migration scenario if owner approves.

## Phase T3-5: Update channel

U1–U7 packaged verification: real family name → expected channel;
`store`/`unknown` → updater denied + Owner Console message; no
`MarwanaOS-Updater.exe` process under package; GitHub install control
case still updates normally.

## Phase T3-6: Security

S2–S8 packaged: no admin prompts, data isolation paths, DPAPI round-
trip inside package, tampered-package rejection, payload secret scan.
S6 cert lifecycle within env only.

## Phase T3-7: Performance

Cold start ×10 → P50/P95 TTI; input-to-first-feedback sample;
idle memory/CPU after 5 min; 4-hour soak; 10 install/uninstall cycles.
Compare against MS06C_ACCEPTANCE_CRITERIA thresholds.

## Phase T3-8: Evidence consolidation

All results → structured report + ReleaseRecord gate_results +
evidence digests → owner review. FAIL/BLOCKED never counted as PASS.

## Prerequisites checklist (all required before T3-0)

- [ ] Publisher CN + family configured
- [ ] Isolated env authorized
- [ ] Test-signing authorized (env-only)
- [ ] Performance thresholds confirmed
- [ ] Synthetic datasets prepared
- [ ] Owner present for approval gates
