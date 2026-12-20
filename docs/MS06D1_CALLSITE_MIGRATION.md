# MS-06d.1 — Call-Site Migration (P2)

## Classification of all write-capable JSON sites under the data root

### MIGRATED — shared-writer risk (protected by `data_lock()`)

| Site | File(s) | Transaction protected |
|---|---|---|
| `config.save_config` | `core/config.py` | merge → compare → atomic write of `marwanaos.json` |
| `install_history.record_boot` | `core/install_history.py` | load → classify → counters → `_save_history` (full body moved to `_record_boot_locked`) |
| `install_history.clear_pending_release_range` | same | load → clear → save |
| `notification_service._save_history` | `core/notification_service.py` | serialize in-memory list → atomic write `notifications.json` |
| `notification_service._load_history` | same | read under lock; prune/merge outside (read-consistency) |
| `broadcast_service.publish_broadcast` | `core/broadcast_service.py` | read store → insert → cap 100 → atomic write |
| `broadcast_service.retract_broadcast` | same | read → mutate status → re-sign → write |
| `broadcast_service.save_draft` / `delete_draft` / `publish_draft` (consume) | same | draft list RMW on `broadcast_drafts.json` |
| `broadcast_service.fetch_and_apply_new_broadcasts` | same | read published + processed-ids → notify → write `client_processed.json` |
| `broadcast_sync.pull_remote_broadcasts` | `core/broadcast_sync.py` | remote merge → `_read_store`/write under `_lock` + `data_lock` |
| `broadcast_keys._resolve_public_key` (TOFU) | `core/broadcast_keys.py` | re-load trusted keys inside lock → pin → save (closes check-then-write race) |

Read-only paths (`list_drafts`, `get_published_broadcasts`,
`BroadcastService` getters, `load_history`, `get_history`,
`profile_class`) were deliberately left unlocked — they cannot lose
updates; worst case is a slightly stale read, same as before.

### NOT MIGRATED — application-private, single-writer under the mutex

| Site | Rationale |
|---|---|
| `core/owner_auth.py` (owner data, lock file, audit log, provisioning token) | Written only by the main process; owner session is in-process. Security dir is app-private. |
| `core/tutorials/progress.py` (`tutorial_progress.json`) | Single writer (main process). |
| `core/data_store.py` consumers (app content JSON) | Single writer per file; atomic writes already. |
| `core/ai_lab.py`, `core/math_studio.py`, `core/display_guard/*`, `core/connected/credentials.py` | App-private stores, single writer. |
| `core/audit_chain.py` | App-private chain state + append-only JSONL. |
| `core/backup.py` | Creates `.mbak` zip archives; no shared JSON RMW. |

### NOT MIGRATED — separate subsystem with own locking

| Site | Rationale |
|---|---|
| `core/release_*.py` (state, approvals, execution, pipeline, publication) | Operate on `release-work/` + approval files; `release_approval_consumption.py` already implements the proven `msvcrt.locking` pattern. Different trust domain (release tooling), not user-facing shared app data. Out of P2 scope. |

### External writers

Per MS06C4: the updater never writes inside the user-data dir; WebView2
keeps its own profile subdir; dev entrypoints write only their own
subdirs (`MarwanaCraft/`). No canonical external writer of the migrated
files exists today — the lock is defense-in-depth for the shared map
plus correctness for any future second writer (e.g. tooling).

## Invariants preserved

- JSON schemas unchanged — no field added/removed/renamed.
- `install_history` write-once fields, quarantine, future-schema
  refusal all unchanged (verified by 23/23 standalone tests).
- Atomic writes retained inside every locked transaction.
- Backward compatibility: files written before this change load
  identically; `.locks/data.lock` is a new empty sentinel file, never
  parsed.
- Exceptions inside a locked block propagate after lock release
  (`finally` in `data_lock`); no partial-state writes because every
  write is still a single atomic rename.
