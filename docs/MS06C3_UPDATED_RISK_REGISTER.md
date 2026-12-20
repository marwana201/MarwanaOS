# MS-06c.3 — Updated Risk Register (post N7/N8/N9)

Supersedes MS06C2_RISK_REGISTER where decisions changed items.
Historical register preserved.

## HIGH

| ID | Risk | Change vs MS06C2 | Owner | Status |
|---|---|---|---|---|
| HR-1 | No isolated test env (Win11 Home, Sandbox absent) | unchanged | owner (N1/N2) | OPEN |
| HR-2 | Publisher CN unavailable | unchanged | owner+Microsoft | OPEN |
| HR-3 | MSIX file-access to shared data dir unproven | unchanged | Devin (Tier-3) | OPEN |
| HR-4 | ~~Cross-channel concurrent writes~~ | **RESOLVED BY N7** — mutual exclusion via global mutex; residual = non-app writers only (TOCTOU, see MR-new) | — | CLOSED→MR-8 |
| HR-5 | ~~GeoGebra license~~ | **RESOLVED BY N8** — EXCLUDE from Store; GitHub unchanged; license pursuit optional | owner | CLOSED (Store) / GitHub note remains |

## MEDIUM

| ID | Risk | Status |
|---|---|---|
| MR-1 | arm64 manifest→x64 asset (MS06-AUDIT-02) | OPEN-BLOCKING until next signing |
| MR-2 | WV2 profile contention | CLOSED by N7 (single writer) — residual only if mutex ever relaxed |
| MR-3 | StartupTask/Run-key unimplemented | OPEN (future phase) |
| MR-4 | No schema_version in config | OPEN (P2 proposal) |
| MR-5 | x64 native validation impossible on ARM64 host | OPEN (owner hardware) |
| MR-6 | Pre-existing test failures | OPEN (documented) |
| MR-7 | Website "17 stable" inconsistency | OPEN (needs authorization) |
| MR-8 | `safe_modify_json` TOCTOU vs non-app writers (updater, tools) | OPEN — mutex does NOT cover these; P1 lockfile proposal |
| MR-9 | 2nd-launch message lacks channel identification | OPEN — improvement proposed, not implemented |
| MR-10 | Classroom Mode future reclassification could silently change inventory | MITIGATED — N9 requires explicit approval + gate update |

## LOW

| ID | Risk | Status |
|---|---|---|
| LR-1 | DPAPI cross-machine restore impossible | ACCEPTED (documented) |
| LR-2 | Env publisher override on unsigned manifests | ACCEPTED |
| LR-3 | Non-canonical app inclusion | MITIGATED (gate fails closed + N8/N9) |
| LR-4 | Store name availability | UNKNOWN (check at Partner Center) |
| LR-5 | `--marwanacraft`/`--marwanai-web` bypass single-instance guard | NOTE — hidden/dev entry points; verify they don't write shared data concurrently in packaged build (Tier-3 check) |

## Roll-up

HIGH: 3 open (was 5) · MEDIUM: 9 · LOW: 5
Net risk reduced by N7/N8/N9 ratification. Hard gates unchanged.
