# MS-06d.2 — Risk Register Update

Delta against `MS06D1A_SECURITY_FINDINGS.md` / MS06C5 backlog.

| ID | Finding | Before | After | Status |
|---|---|---|---|---|
| F1 (MS06D1A) | Lock-order inversion `data_lock`↔service locks → bounded `DataLockTimeout` | OPEN | **CLOSED** — phased fetch eliminates the only `data_lock→service` blocking edge; canonical order `broadcast._lock > notif._lock > data_lock` documented | RESOLVED |
| F4 (MS06D1A) | Atomic-write failure path untested | OPEN | **CLOSED** — 7 fault-injection tests + real mkdir defect fixed | RESOLVED |
| — (new) | `atomic_write` mkdir outside try → contract violation | latent | **CLOSED** — fixed in `core/storage.py` | RESOLVED |
| Test-iso | install_history combined-run collision (16F+1E) | OPEN | **CLOSED** — setUpModule/tearDownModule; 98/98 combined | RESOLVED |
| 4D.9 quota | error path ONVERIFIED (env-dependent) | OPEN | **CLOSED for error-handling** — deterministic injection 3/3 PASS incl. recovery; real IndexedDB-quota exhaustion remains env-bound | RESOLVED (scoped) |
| F2 (MS06D1A) | Lockfile-deletion lock-domain split | OPEN | unchanged — post-release hardening | OPEN (accepted) |
| — | Real disk-quota / ENOSPC fault injection | n/a | untested — same `OSError` path as injected faults; acceptable | ACCEPTED |
| — | `release_state` cross-process interleave (CLI vs app) | flagged | unchanged — separate workstream | OPEN (out of scope) |

## Hard gates

All five MS-06c gates remain OPEN and untouched: publisher identity,
store config, isolated test environment, test-signing authorization,
performance thresholds. Nothing in MS-06d.2 claims otherwise.
