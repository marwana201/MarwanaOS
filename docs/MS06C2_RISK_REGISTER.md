# MS-06c.2 — Consolidated Risk Register

Prioritized across all MS phases. L = likelihood, I = impact.

## CRITICAL / HIGH

| ID | Risk | L | I | Owner | Mitigation | Status |
|---|---|---|---|---|---|---|
| HR-1 | No isolated test env on Win11 Home → Tier-3 may be indefinitely blocked | H | H | owner | N1/N2 answers; second device or VM-software decision | OPEN |
| HR-2 | Publisher CN unavailable → entire MSIX pipeline stalled | H | H | owner+Microsoft | Partner Center enrollment (external, days) | OPEN |
| HR-3 | MSIX file-access to shared `%LOCALAPPDATA%\MarwanaOS` unproven — packaged apps may not read/write user data | M | H | Devin (Tier-3) | verify in T3-4; fallback: declare needed capabilities | OPEN |
| HR-4 | Cross-channel concurrent writes if global mutex relaxed without data locks | M | H | owner decision + Devin | keep mutex OR implement lockfile first | OPEN (R3 decision) |
| HR-5 | GeoGebra Studio in Store build without license → legal exposure | M | H | owner+legal | EXCLUDE pending written license | OPEN |

## MEDIUM

| ID | Risk | L | I | Owner | Mitigation | Status |
|---|---|---|---|---|---|---|
| MR-1 | arm64 updater-manifest→x64 asset (MS06-AUDIT-02) serves mislabeled payload | M | M | owner | fix at next signing (D4) | BLOCKING-open |
| MR-2 | WV2 profile lock contention if channels ever concurrent | M | M | Devin | per-channel WV2 dirs if mutex relaxed | OPEN |
| MR-3 | StartupTask/Run-key autostart unimplemented → D2 policy has no code | M | L | Devin (needs auth) | future implementation phase | OPEN |
| MR-4 | No schema_version in config → future migration ambiguity | L | M | Devin | add field + tolerant upgrade | OPEN |
| MR-5 | x64 native validation impossible on ARM64-only hardware | H | M | owner | x64 machine/VM or accept emulation-label | OPEN |
| MR-6 | Pre-existing test failures mask regressions | M | M | Devin | repair phase (documented) | OPEN |
| MR-7 | Website "17 stable" inconsistency persists publicly | M | L | owner | authorized website fix | OPEN |

## LOW

| ID | Risk | L | I | Mitigation | Status |
|---|---|---|---|---|---|
| LR-1 | DPAPI cross-machine restore impossible | L | L | documented limitation | ACCEPTED |
| LR-2 | Env override `MARWANAOS_MSIX_PUBLISHER` could inject wrong CN into unsigned manifest | L | L | manifests unsigned until Store; static gate+review | ACCEPTED |
| LR-3 | Non-canonical apps accidentally included | L | M | inventory gate fails closed | MITIGATED |
| LR-4 | Store name "MarwanaOS" already reserved by someone else | L | M | check availability at Partner Center | UNKNOWN |

## Roll-up

- 5 HIGH · 7 MEDIUM · 4 LOW
- Hard gates unchanged: publisher identity, isolated env,
  test-signing auth, thresholds, no gate weakening.
- Biggest single unblock: **owner answers N1/N2** (environment) +
  **Partner Center enrollment** (identity) — both external/owner-side.
