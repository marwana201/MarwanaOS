# MS-06c — Owner Decisions and Blockers

## Hard external blockers (cannot be solved in-repo)

| # | Blocker | Needed from | Unblocks |
|---|---|---|---|
| B1 | Publisher CN + display name | Partner Center registration (owner) | manifest render → pack → ALL packaged tests |
| B2 | Package family name | same registration | `store` channel detection live |
| B3 | Partner Center account + app reservation | owner | first Store submission (manual by policy) |
| B4 | Legal entity, support contact, privacy URL | owner | Store listing |
| B5 | Isolated test environment | owner decision: Sandbox check / second PC / cloud | ALL Tier-3 execution |
| B6 | x64 test machine | owner hardware | native x64 validation |

## Owner decisions needed

| # | Decision | Options | Recommendation |
|---|---|---|---|
| D1 | Shared vs per-channel data dir | shared `%LOCALAPPDATA%\MarwanaOS` / per-channel subdir | shared (simpler; migration already designed) — but owner confirms |
| D2 | StartupTask enabled for Store build | keep disabled / enable | keep disabled until packaged startup behavior proven |
| D3 | Test environment path | Sandbox (if available) / second PC / cloud / defer | check Sandbox first (read-only), then decide |
| D4 | arm64 updater-manifest fix timing | next signing event / dedicated fix release | next signing event (MS06-AUDIT-02) |
| D5 | Non-canonical registry apps in Store build (Owner Console, Invitations, Classroom Mode, GeoGebra Studio, hidden apps) | include/exclude per app | EXCLUDE all non-canonical for initial Store build (consistent with 16-app rule) — owner confirms |
| D6 | Spending authorization | €0 only / budget for VM/cloud | €0 constraint stands; document if changed |

## Status summary per report section

| Section | Status |
|---|---|
| Validation architecture | READY |
| Test matrix | READY (all cells honestly NOT TESTED) |
| App-by-app plan | READY (16 apps mapped) |
| Windows integration plan | CONDITIONALLY READY (env-dependent) |
| Migration plan | READY (executor exists; packaged path pending) |
| Update channel plan | READY (logic done; packaged pending) |
| Security plan | READY |
| Test environments | CONDITIONALLY READY (Sandbox availability unverified; alternatives need owner) |
| Publisher dependencies | READY |
| ARM64/x64 blockers | READY (documented; fix needs signing authorization) |
| Acceptance criteria | READY (thresholds proposed for owner adjustment) |
| This decisions doc | READY |

## Exact conditions for real MS-06c execution

ALL of the following must hold:

1. Owner provides publisher CN + display name + package family.
2. `store.*` set in release-config.json (or env).
3. An isolated environment is authorized and available (Sandbox, VM,
   or second device) — daily machine stays untouched.
4. Owner authorizes building the `.msix` payload + test-signing in the
   isolated env (still NOT Store signing/submission).
5. Synthetic migration data prepared; real-data migration still needs
   separate authorization.
6. Performance thresholds (D-table) confirmed or adjusted by owner.
