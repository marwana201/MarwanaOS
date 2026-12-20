# MS-06c — Update Channel Test Plan

Code under test: `core/distribution_channel.py` + gates in
`core/auto_update.py`. Logic-level tests PASS (36/36 incl. 10 channel
tests); packaged-runtime cells NOT TESTED.

## Scenarios

| # | Setup | Expected | Status |
|---|---|---|---|
| U1 | GitHub/Inno install (unpackaged) | `github` → signed-manifest updater flow unchanged | unit PASS; packaged n/a (it IS unpackaged) |
| U2 | Store MSIX install, family configured | `store` → `_run_check` returns immediately, `is_available=False`, no network; `install_update` denied | logic PASS; packaged NOT TESTED |
| U3 | Store MSIX install, family NOT configured (pre-registration) | `unknown` → updater denied (fail-safe) | logic PASS; packaged NOT TESTED |
| U4 | Foreign packaged process (e.g. Store Python hosting source) | NOT treated as MarwanaOS package → `github` path | unit PASS (regression-fixed) |
| U5 | Contradictory signals (`MARWANAOS_CHANNEL=store` unpackaged, marker=store) | `unknown` → denied | unit PASS |
| U6 | No competing updaters | Store package never spawns updater exe; GitHub install never consults Store | logic verified; packaged NOT TESTED |
| U7 | Fail-safe on unreliable identity | `GetCurrentPackageFamilyName` failure → unpackaged path → `github` | unit PASS |
| U8 | Store auto-update | Store delivers update via Store mechanism | NOT TESTED — requires published Store app (Tier-4) |

## Verification points inside package (future)

- Launch packaged app; call `detect_distribution_channel()`; record
  actual family string → confirms `_is_marwanaos_package` prefix logic
  against the REAL family name (unit tests used synthetic families).
- Confirm `error_message` surfaces correctly in Owner Console update
  page for `store`/`unknown` channels.
- Confirm no `MarwanaOS-Updater.exe` process ever starts under package.

## Dependency

U2/U3 need `store.package_family` configured → needs publisher
registration (MS06C_PUBLISHER_AND_STORE_DEPENDENCIES.md).
