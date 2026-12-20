# MS-06c.3 — Updated Readiness Checklist

Post-N7/N8/N9. Five hard gates preserved verbatim.

## Hard gates (MS-06c release prerequisites — NONE complete)

| # | Gate | Status | Evidence needed | Responsible |
|---|---|---|---|---|
| G1 | Publisher identity (CN/display/family) | 🔴 EXTERNAL REGISTRATION | Partner Center enrollment | owner+Microsoft |
| G2 | Store configuration (`store.*` in release-config) | 🟠 READY-BUT-EMPTY | values after G1 | owner/Devin |
| G3 | Authorized isolated test environment | 🔴 BLOCKED | N1/N2 owner answers → env | owner |
| G4 | Test-signing authorization (env-only) | 🟠 PENDING G3 | owner approval | owner |
| G5 | Confirmed performance thresholds | 🟠 PENDING owner confirm | MS06C thresholds sign-off | owner |

## Readiness items (updated)

| # | Item | Status | Notes |
|---|---|---|---|
| R1 | Canonical 16 inventory + gate | ✅ DONE | unchanged by N9 |
| R2 | Store app inclusion proposal | ✅ DONE | MS06C3_STORE_APP_INCLUSION — GeoGebra EXCLUDE, Classroom EXCLUDE |
| R3 | Single-instance mutual exclusion | ✅ DECIDED+VERIFIED | global mutex exists; channel-ID message improvement proposed |
| R4 | Shared-data architecture | ✅ DESIGNED | implications doc; lockfile proposals pending |
| R5 | Channel detection + updater isolation | ✅ DONE (logic) | packaged verify pending Tier-3 |
| R6 | Migration executor | ✅ DONE (synthetic) | packaged path pending |
| R7 | StartupTask opt-in policy | 🟡 DESIGNED | implementation future phase |
| R8 | Tier-2 probes | ✅ DONE | 12/12 ARM64-native |
| R9 | Tier-3 execution plan | ✅ READY | MS06C2_TIER3_EXECUTION_PLAN staged |
| R10 | Packaging pipeline (manifest/layout/checksums) | ✅ DONE | identity-blocked by design until G1 |
| R11 | arm64 manifest remediation plan | ✅ DOCUMENTED | executes at next signing |
| R12 | GeoGebra decision | ✅ DECIDED | EXCLUDE Store; reopen criteria documented |
| R13 | Classroom Mode status | ✅ DECIDED | non-canonical; future-component path documented |
| R14 | Store listing copy/assets/privacy docs | ✅ DONE | owner sign-off pending |
| R15 | x64 native validation | 🔴 BLOCKED | needs x64 environment |
| R16 | Website 17→16 fix | 🟠 PENDING | separate authorization |
| R17 | Pre-existing test failures | 🟡 DOCUMENTED | repair phase needed |
| R18 | Shared-data lockfile/schema hardening | 🟡 PROPOSED | P1–P5 in implications doc |

## Execution gate (unchanged + N-decisions folded in)

Real MS-06c Tier-3 may start ONLY when G1–G5 all satisfied AND
N7/N8/N9 reflected in the test plan (they are — mutual exclusion is
tested as expected behavior, GeoGebra/Classroom absent from package
inventory assertions).
