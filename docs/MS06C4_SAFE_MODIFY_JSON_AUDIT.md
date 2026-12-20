# MS-06c.4 — safe_modify_json / Write-Path Audit

## Verified facts

| Fact | Evidence |
|---|---|
| `safe_modify_json` production usage | **ZERO call sites** — defined in `core/storage.py:93`, used only by `tools/test_storage.py`. All real writers call `read_json`/`write_json`/`data_store` directly. |
| Atomic primitive | `atomic_write`: sibling temp → fsync → `os.replace` — per-file atomic, crash-safe (temp orphan harmless). |
| TOCTOU window | Every read→modify→write sequence is unguarded ACROSS processes. Ad-hoc at ~30+ call sites (`config.save_config`, `install_history`, `notification_service`, `broadcast_*`, `release_*`, app saves). |
| Corruption risk | LOW for corruption (atomic replace prevents torn files); **lost-update risk MEDIUM** — last writer wins silently. |
| Updater file overlap | Updater writes install-dir + temp work roots + `%TEMP%\marwanaos-updater.log` — does NOT write `%LOCALAPPDATA%\MarwanaOS` user data. No overlap with app-data writers. |
| Locking today | `msvcrt.locking`/`fcntl.flock` exists ONLY in `release_approval_consumption.py` — scoped to release approvals, unrelated to user data. |

## Exact TOCTOU windows

1. `config.save_config` (config.py:351-368): read-modify-write of
   `marwanaos.json` — concurrent Settings save + app write = lost update.
2. `data_store.write_json` consumers: per-file atomic but no
   read-modify-write guard — each app owns its file mostly (low risk).
3. Shared files (`marwanaos.json`, install_history, notifications,
   broadcast state) = highest collision surface.
4. Release modules write under the same root — but release flows hold
   the app mutex or run in Owner Console context.

## Solution comparison

| Approach | Pros | Cons | Verdict |
|---|---|---|---|
| Named mutex per resource | kernel-enforced, auto-release on crash | mutex ≠ file lock; must be held during whole RMW | good for coarse locks |
| Exclusive lockfile (`msvcrt.locking`) | proven in codebase; byte-range lock auto-releases on process death | stale lockfile FILE remains (harmless — lock is on handle) | **RECOMMENDED** |
| Atomic replace only | already present | doesn't prevent lost updates | necessary, not sufficient |
| Optimistic concurrency (version/etag) | no locks; detect conflicts | requires schema changes + retry logic everywhere | overkill for single-user desktop |
| Per-file vs per-resource | per-resource (whole data dir) simplest; per-file finer | per-resource could serialize unrelated writes | per-resource lockfile acceptable at desktop scale |

## Canonical recommendation

**ONE lockfile**: `%LOCALAPPDATA%\MarwanaOS\.locks\data.lock` using the
existing `msvcrt.locking` non-blocking pattern, wrapped around
read-modify-write sequences on SHARED files (config, install_history,
notifications, broadcast). App-private data files (notes, lessons) keep
plain atomic writes — single writer by design under mutex.

Rationale: single-user desktop, mutex already prevents concurrent APP
instances; lockfile covers the residual non-app writers (updater edge
cases, dev entrypoints, tools). Avoid parallel locking systems — reuse
the proven pattern.

**Store-release blocker?** NO — mutual exclusion (N7) already prevents
the primary concurrent-writer scenario. Lockfile is hardening, P1
priority but not a submission gate.
