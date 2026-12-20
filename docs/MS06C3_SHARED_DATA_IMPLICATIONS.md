# MS-06c.3 — Shared Data Implications (post-N7 architecture)

## Resulting architecture (approved decisions applied)

```
%LOCALAPPDATA%\MarwanaOS\        ← ONE canonical user-data dir
├── marwanaos.json               ← shared config
├── data\                         ← shared user data
├── secrets\                      ← DPAPI blobs (same user+machine OK)
├── webview2\                     ← shared WV2 profiles — SAFE: one writer
├── logs\                         ← shared logs
├── .channel                      ← last-installed channel marker (new)
└── .locks\                       ← future lockfiles (proposal)

Process layer: ONE MarwanaOS process system-wide (global mutex).
Channel layer: GitHub updater XOR Store updates — never both.
```

## How each N7 requirement is satisfied

| Requirement | Mechanism |
|---|---|
| One canonical dir | `data_root()` unchanged — both channels resolve it |
| One active process | global `MarwanaOS_SingleInstance` mutex (verified) |
| No concurrent cross-channel writers | mutex prevents second app instance; updater only runs post-exit |
| Explicit channel identification | `distribution_channel.py` + proposed `.channel` marker + improved 2nd-launch message |
| Separate update mechanisms | GitHub updater gated to `github` channel; Store updates via Store |
| Safe WV2 data | single writer → no profile lock contention |
| Atomic writes | `atomic_write` temp+fsync+replace per file (verified) |
| Cross-process protection | mutex (app-level); lockfile proposal for non-app writers |
| Fail-closed unknown channel | `unknown` → updater denied (implemented) |

## Residual technical risk (explicitly NOT solved by mutex)

**`safe_modify_json` TOCTOU**: read→modify→write has no lock. Mutual
exclusion covers MarwanaOS instances, but NOT:
- the GitHub updater process (runs while app may restart)
- Owner Console recovery transactions (mitigated: recovery holds mutex)
- external tools/scripts touching the data dir
- crash mid-write leaving temp files (atomic_write handles: temp
  orphaned but target intact — verified pattern)

### Prioritized future implementation proposal

1. **P1 — data lockfile**: `%LOCALAPPDATA%\MarwanaOS\.locks\data.lock`
   via `msvcrt.locking` (proven pattern in
   `release_approval_consumption.py`); wrap write paths.
2. **P2 — schema_version**: add `"schema_version":1` to marwanaos.json
   + tolerant migration hook.
3. **P3 — channel-namespaced runtime dirs**: updater caches under
   `data\_runtime\<channel>\`.
4. **P4 — second-launch channel message**: `.channel` marker + PID
   lockfile for best-effort owner identification.
5. **P5 — orphan temp cleanup**: sweep `.*_*.tmp` in data dir on startup.

None implemented — proposals for a future authorized phase.
