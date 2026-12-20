# MS-06c.1 — Definitive MS-06c Readiness Checklist

Legend: ✅ READY · 🟡 CONDITIONALLY READY · 🔴 BLOCKED ·
🟠 OWNER DECISION REQUIRED · 🔵 EXTERNAL REGISTRATION REQUIRED

## A. Foundations (done)

| # | Condition | Status | Evidence | Responsible | Freigavevoorwaarde |
|---|---|---|---|---|---|
| A1 | Canonical 16-app inventory gate | ✅ | `release_inventory_gate` + tests | code (done) | n/a |
| A2 | ReleaseRecord + evidence digest + fail-closed publish | ✅ | MS-06a modules + audit | code (done) | n/a |
| A3 | Static gates + inconsistency register | ✅ | `release_static_checks` | code (done) | n/a |
| A4 | Tier-2 probes (12/12 ARM64-native) | ✅ | `tier2_probes.py` + CI | code (done) | n/a |
| A5 | MSIX manifest spec/render + identity blocker | ✅ | `msix_manifest.py` | code (done) | needs CN to render real manifest |
| A6 | Package layout assembly + checksums + metadata | ✅ | `msix_package.py` | code (done) | needs bundle+identity for real package |
| A7 | Distribution-channel detection + updater gate | ✅ | `distribution_channel.py`, `auto_update.py` | code (done) | packaged verify pending |
| A8 | Migration executor (synthetic) | ✅ | `store_migration.py` + tests | code (done) | real-data use needs authorization |
| A9 | Shared-data architecture design (D1) | ✅ doc | MS06C1_SHARED_DATA_ARCHITECTURE | design done | implementation phase |
| A10 | StartupTask opt-in policy (D2) | ✅ doc | MS06C1_STARTUP_TASK_POLICY | design done | implementation phase |

## B. Environment & externals

| # | Condition | Status | Evidence needed | Responsible | Freigavevoorwaarde |
|---|---|---|---|---|---|
| B1 | Publisher CN + display name | 🔵 | Partner Center enrollment | owner | registration complete |
| B2 | Package family name | 🔵 | derived from B1 | owner/system | B1 done |
| B3 | Partner Center account + app name reservation | 🔵 | account + reservation | owner | B1 path started |
| B4 | Legal entity / support contact / privacy URL | 🟠 | owner-provided values | owner | decision + documents |
| B5 | Isolated test environment (ARM64) | 🔴/🟠 | Sandbox absent (verified); needs 2nd device or VM-software approval | owner | N1+N2 answered |
| B6 | x64 test environment | 🔴 | x64 machine/VM | owner | hardware or x64 VM path |
| B7 | Test-signing certificate (isolated env) | 🟡 | owner-authorized test cert in VM/Sandbox only | owner+agent | B5 resolved |

## C. Validation execution (all NOT TESTED until package exists)

| # | Condition | Status | Blocker |
|---|---|---|---|
| C1 | `.msix` build (test-signed) | 🔴 | B1+B2+B7 |
| C2 | Tier-3 install/lifecycle matrix (A1–A9) | 🔴 | C1+B5 |
| C3 | 16-app packaged validation | 🔴 | C1+B5 |
| C4 | Windows integration packaged tests | 🔴 | C1+B5 |
| C5 | Migration packaged path (synthetic→real) | 🟡 | executor ready; needs C1 + real-data auth |
| C6 | Update-channel packaged verification | 🟡 | logic done; needs C1+B2 |
| C7 | Security packaged tests (S6–S8 tamper/signature) | 🟡 | needs C1+B7 |
| C8 | Performance benchmarks | 🟡 | needs C1; thresholds pending N5 |
| C9 | Tier-4 Store-signed validation | 🔴 | B3 + first Store publication |

## D. Carried items

| # | Item | Status |
|---|---|---|
| D-a | MS06-AUDIT-02 arm64→x64 manifest asset | 🔴 BLOCKING until next authorized signing (D4 decided) |
| D-b | Website "17 stable" vs 16 | 🟠 awaiting separate website authorization |
| D-c | Pre-existing test failures (UI/identity/.iss) | 🟡 documented, unrelated |
| D-d | D5 non-canonical apps final call | 🟠 proposal delivered, owner confirms |

## Release gate for starting REAL MS-06c execution

ALL must be true:
1. B1+B2 complete (identity artifacts in config).
2. B5 resolved (isolated env authorized+available).
3. B7 authorized (test-signing in isolation OK).
4. N5 thresholds confirmed.
5. No weakening of existing gates.

Until then: **documentation READY; execution BLOCKED** — correctly and
intentionally.
