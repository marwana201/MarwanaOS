# MS-06d.1 — Implementation Map

**Scope:** P1 (canonical cross-process data lock), P2 (shared-file write
inventory + selective migration), P3b (second-instance channel UX).
**Mode:** bounded implementation + regression testing. No commits.

## Authoritative scope resolution

| Item | Source | Definition |
|---|---|---|
| P1 | `docs/MS06C5_SECURITY_HARDENING_BACKLOG.md` | One canonical lockfile `.locks/data.lock` via `msvcrt.locking`, bounded timeout, fail-closed, OS-released on process death. Recommended before release. |
| P2 | same | Inventory all shared read-modify-write call sites; migrate ONLY demonstrated shared-writer risk; preserve schemas, atomic writes, backward compat. |
| P3b | `docs/MS06C4_SINGLE_INSTANCE_UX_PROPOSAL.md` + MS06C5 backlog | Second-launch message identifies running channel only when reliably known (`.channel` marker), no internal identifiers/paths, mutex untouched. |

P3b ambiguity check: MS06C5 lists P3b under "recommended before release"
together with the second-instance UX proposal — the `.channel` marker +
channel-suffixed message is the confirmed scope. No conflict with N7
(mutual exclusion preserved; marker is advisory only).

## Changed files

| File | Change |
|---|---|
| `core/data_lock.py` | NEW — canonical lock module (context manager, timeout, re-entrant, Windows `msvcrt.locking` + POSIX `fcntl.flock` fallback, fail-closed) |
| `core/config.py` | `save_config` RMW wrapped in `data_lock()` (inside `_cache_lock`) |
| `core/install_history.py` | `record_boot` → wrapper + `_record_boot_locked`; `clear_pending_release_range` locked |
| `core/notification_service.py` | `_save_history` locked; `_load_history` reads under lock, processes outside |
| `core/broadcast_service.py` | `with self._lock, data_lock():` on publish / retract / save_draft / delete_draft / publish_draft-consume; `fetch_and_apply_new_broadcasts` locked |
| `core/broadcast_sync.py` | `pull_remote_broadcasts` locked |
| `core/broadcast_keys.py` | TOFU trusted-key write re-loads + saves under `data_lock()` |
| `core/distribution_channel.py` | `CHANNEL_MARKER_NAME=".channel"`, `write_channel_marker()`, `read_channel_marker()` (sanitized) |
| `main.py` | Second-instance message with optional channel suffix; primary instance writes `.channel` marker after mutex acquisition |
| `tools/test_data_lock.py` | NEW — 10 synthetic-data regression tests |

## Explicitly NOT changed

- Global mutex `MarwanaOS_SingleInstance` — untouched.
- `core.storage.atomic_write` — untouched (temp + fsync + `os.replace`).
- App-private single-writer files (owner_auth, tutorial progress, ai_lab,
  math_studio, display_guard, audit_chain, data_store consumers).
- `release_*` subsystem — separate release-work domain with its own
  lockfile pattern (`release_approval_consumption.py`).
- Canonical 16-app inventory, GeoGebra, Classroom Mode, 1.0.0 Stable.

## Test commands

```
python -m unittest tools.test_data_lock -v          # 10/10 PASS
python tools/test_install_history.py                # 23/23 PASS (standalone)
python tools/test_config_persistence.py              # see CONCURRENCY_TEST_RESULTS
python tools/test_broadcast_drafts.py / test_broadcast_sync.py /
       test_broadcasts_clean.py / test_notification_system.py /
       test_owner_broadcast.py / test_distribution_channel.py
python tools/test_4d9_storage_safety.py              # PRE-EXISTING env failure (see results doc)
```
