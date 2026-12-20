# MS-06c — Complete Packaged-Runtime Test Matrix

All cells start `NOT TESTED`. "Env" column: I = isolated VM/Sandbox,
D = daily machine (never for installs), S = synthetic data only.

## A. Installatie en package identity

| # | Scenario | Procedure | Evidence | Status |
|---|---|---|---|---|
| A1 | MSIX install (test-signed) | `Add-AppxPackage` in isolated env | install log, `Get-AppxPackage` identity match | NOT TESTED |
| A2 | Package identity detection | launch app; verify `detect_distribution_channel()` → `store`/`unknown` (pre-registration) | channel probe output inside package | NOT TESTED |
| A3 | First start | cold launch → desktop interactive | time-to-interactive, screenshot | NOT TESTED |
| A4 | Restart | close + relaunch ×3 | stable state, no duplicate processes | NOT TESTED |
| A5 | Shutdown | graceful exit, no orphan children (Job Object) | process list after exit | NOT TESTED |
| A6 | Uninstall | `Remove-AppxPackage`; verify removal + data preserved | package gone, `%LOCALAPPDATA%\MarwanaOS` intact | NOT TESTED |
| A7 | Reinstall | reinstall same version; data preserved | settings/files readable | NOT TESTED |
| A8 | Package update | install v(N+1) over vN; data preserved | in-place upgrade result | NOT TESTED |
| A9 | Coexistence | GitHub install + Store install side-by-side | both launch; separate data dirs or documented shared-data behavior | NOT TESTED |

## B. Applicaties — per-app cells in `MS06C_APP_BY_APP_VALIDATION.md`

16 canonical apps × (entry point, files, deps, runtime, file access,
WebView2, subprocesses, capabilities, scenario, acceptance, status).
All `NOT TESTED` pending package.

## C. Windows-integratie — detail in `MS06C_WINDOWS_INTEGRATION_TESTS.md`

Loopback IPC, child processes, Job Objects, WebView2, StartupTask,
file/dir rights, logging, DPI, multi-monitor, Win11 Home vs Pro,
ARM64-native vs x64-emulated — all `NOT TESTED` packaged.

## D. Migratie — detail in `MS06C_MIGRATION_TEST_PLAN.md`

GitHub→Store data migration on synthetic trees; DPAPI blobs;
WebView2 profiles; interrupted migration; rollback; failed-install
recovery. Executor implemented (`core/store_migration.py`), packaged
path `NOT TESTED`.

## E. Updatekanaal — detail in `MS06C_UPDATE_CHANNEL_TEST_PLAN.md`

GitHub→updater, Store→Store-updates, unknown→denied, foreign-package
exclusion, no competing updaters, fail-safe identity. Unit-tested at
logic level; packaged runtime `NOT TESTED`.

## F. Beveiliging — detail in `MS06C_SECURITY_TEST_PLAN.md`

Capabilities, least privilege, data isolation, DPAPI, secrets,
cert lifecycle, signature validation, tampering, evidence digest,
TOCTOU approval, publish-blocking. Static/unit level done; packaged
`NOT TESTED`.

## Summary counts

| Section | Cells | Tested | Blocked | Not tested |
|---|---|---|---|---|
| A Install/identity | 9 | 0 | 0 | 9 |
| B Apps | 16×10 | 0 | 0 | all |
| C Windows integration | ~15 | 0 | partial | rest |
| D Migration | ~12 | 0 packaged | 0 | rest |
| E Update channel | ~8 | logic-level only | 0 | packaged |
| F Security | ~12 | static/unit only | 0 | packaged |
