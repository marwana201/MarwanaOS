# MS-06d.1A — Call-Site Coverage Audit (P2)

Independent reconstruction of the shared-file writer inventory.
READ-ONLY.

## Verdict: **PASS WITH LIMITATIONS**

## Migrated sites — verified lock spans the full RMW

| Site | Lock before read? | Held through atomic replace? | Release on all paths? | Schema preserved? |
|---|---|---|---|---|
| `config.save_config` (`config.py:356-…`) | `with _cache_lock, data_lock():` wraps merge+compare+write | yes — `write_json` inside | `with` semantics | yes — `_merge_config` unchanged |
| `install_history.record_boot` → `_record_boot_locked` (`install_history.py:460-568`) | `data_lock()` acquired before `load_history()` | `_save_history` inside locked body | exception → outer `try/except` + `finally` release | yes — all write-once/quarantine/future-schema logic verbatim-moved |
| `install_history.clear_pending_release_range` (`:415-426`) | yes | yes | yes | yes |
| `notification_service._save_history` (`:444-451`) | n/a — writes in-memory state; lock wraps serialize+atomic_write | yes | yes | yes |
| `notification_service._load_history` (`:453-478`) | read under `data_lock`; processing outside | n/a (read path) | yes | yes |
| `broadcast_service.publish_broadcast` (`:197-205`) | yes | `atomic_write` inside | yes | yes — 100-cap retained |
| `broadcast_service.retract_broadcast` (`:385-403`) | yes | yes | yes | yes — re-sign inside lock |
| `broadcast_service.save_draft`/`delete_draft`/`publish_draft`-consume (`:261,321,364`) | yes | yes | yes | yes |
| `broadcast_service.fetch_and_apply_new_broadcasts` (`:432-433`) | `data_lock` wraps `_fetch_and_apply_locked` (reads stores, verifies sigs, writes `client_processed.json`) | yes | yes | yes |
| `broadcast_sync.pull_remote_broadcasts` (`broadcast_sync.py:74-89`) | `_lock` then `data_lock` before `_read_store` | `_write_store` inside | yes | yes |
| `broadcast_keys` TOFU (`broadcast_keys.py:217-221`) | **re-loads trusted keys INSIDE the lock** — closes the original check-then-write race correctly | `_save_trusted_keys` inside | yes | yes |

## TOFU-key-pin — special attention (requested)

Original code: `trusted = _load_trusted_keys()` (outside) → check →
mutate → save. New code re-loads inside `data_lock()` before mutating —
the correct fix; a concurrent pin by another process now serializes and
the second writer re-reads fresh state. **PASS.**

## Read-only / non-RMW paths correctly left unlocked

`list_drafts`, `get_published_broadcasts`, `load_history`, `get_history`,
`profile_class`, `get_pending_release_range`, `read_channel_marker`,
`push_local_broadcasts`' `_read_store()` (line 123 — feeds a git push,
not a file RMW; a stale read only delays a feed update, pre-existing
behavior, no data loss). All verified read-only or non-file-mutating.

## Unmigrated sites — single-writer claim re-verified

| Claim | Audit result |
|---|---|
| `owner_auth.py` RMW sites (owner data, lock file, audit log, provisioning token) | All executed in the main process only; security dir is app-private. Single-writer under mutex. **Confirmed.** |
| `tutorials/progress.py` | Main-process only; sole writer of `tutorial_progress.json`. **Confirmed.** |
| `data_store` consumers, `ai_lab`, `math_studio`, `display_guard`, `connected/credentials`, `audit_chain`, `backup` | Per-file single writers in main process; atomic writes already. **Confirmed.** |
| `release_*.py` subsystem | Separate `release-work/` domain; `consumptions.json` has its own cross-process `msvcrt` lock (`release_approval_consumption.py:134-179`). Workflow-state files use per-workflow in-process locks + atomic writes — see limitation 3. |

## Child processes checked

- `apps.whiteboard_window` host (`python -m apps.whiteboard_window <port>`): separate process bypassing the mutex — writes only its own whiteboard document files; imports none of the migrated modules (verified by grep: no `notification_service`/`install_history`/`save_config`/`broadcast`). **Not a missed shared writer.**
- `apps.marwanai_web.host` workspace child: same — no migrated-module usage. Dev entrypoints (`--marwanacraft`) write only own subdir.
- Updater: never writes inside the user-data dir (MS06C4 confirmed, unchanged).

## Limitations / findings

1. **No missed shared writer found** among the six migrated file families.
2. **Lock-order inversion** (see LOCK_CORRECTNESS_AUDIT finding 1): bounded by timeout, no corruption — documented, not a coverage gap.
3. **`release_state.WorkflowStore` files**: per-workflow `threading.Lock` is in-process only; a separate CLI process (`tools/release_manager.py`) could theoretically interleave with the in-app release manager on the same `release-work/` files. This is the release subsystem's own domain (outside P2's approved scope of user-facing shared data), pre-existing, and flagged for the release workstream — **not a P2 failure**.
4. `atomic_write` returns `False` rather than raising; `_save_history`/`_save_drafts` don't check the return — a failed write is silent at the call site (pre-existing pattern, unchanged; lock still releases correctly).
