# MS-06c.4 — Security Remediation Plan

Every finding classified: severity / exploitability / data-loss
potential / affected process / required fix / regression tests /
Store-release-blocker?

| ID | Finding | Severity | Exploit | Data-loss | Affected | Required fix | Regression test | Store blocker? |
|---|---|---|---|---|---|---|---|---|
| F1 | `safe_modify_json`/ad-hoc RMW TOCTOU on shared files | MEDIUM | LOW (local user only) | MEDIUM (lost updates, not corruption) | config/install_history/notifications/broadcast | P1: single `data.lock` lockfile around shared-file RMW | T5, T10, T11 | NO — mutex covers main scenario |
| F2 | `--marwanacraft` bypasses mutex, writes data dir | LOW | LOW | LOW (own subdir only) | craft save only | optional: acquire mutex or document exemption; verify packaged exposure | T7 | NO |
| F3 | `--marwanai-web` standalone orphan WV2 host | LOW-MED | LOW | LOW | WV2 profile dir | verify parent-spawned invariant; add parent-watchdog check | T8 | NO — verify in Tier-3 |
| F4 | Second-launch message lacks channel ID | LOW (UX) | none | none | user clarity | UX proposal implemented (marker + sanitized suffix) | T12 | NO |
| F5 | No schema_version in marwanaos.json | LOW | none | future migration ambiguity | config | add field + tolerant upgrade | unit test | NO |
| F6 | Updater writes outside data dir only | INFO | none | none | install dir | none — already correct | T6 | NO |
| F7 | WV2 shared profile under mutual exclusion | INFO | none | none | WV2 dirs | none needed post-N7 | T2/T3 | NO |
| F8 | Dev entrypoints reachable in release build | LOW | LOW | LOW | hidden apps | consider gating behind debug flag in Store build config | build-config check | NO — document |

## P1 implementation proposal (single canonical approach)

**One lockfile, one pattern** — reuse `msvcrt.locking` from
`release_approval_consumption.py`:

```
%LOCALAPPDATA%\MarwanaOS\.locks\data.lock
```

- Non-blocking acquire; on failure → brief retry (3×100ms) → report.
- Wrap ONLY shared-file read-modify-write paths (config save,
  install_history append, notification writes, broadcast state).
- App-private files unchanged (atomic write suffices).
- Lock auto-releases on process death — no stale-lock risk.
- NOT a per-file lock matrix — one resource lock, simple, sufficient
  for single-user desktop.

## Explicitly NOT recommended

- Named mutex per file (over-engineering, kernel objects proliferate).
- Full optimistic-concurrency versioning (schema churn for marginal gain).
- Removing dev entrypoints (they serve real functions; document instead).

## Sequencing

P1 lockfile → P2 schema_version → P4 channel-marker+UX → P5 temp sweep.
All in a future authorized implementation phase; none are Store gates.
