# MS-06c.3 — Single-Instance Architecture (post-N7)

## Verified current implementation

| Fact | Evidence |
|---|---|
| Mutex name | `MarwanaOS_SingleInstance` — session-wide named object |
| Acquisition | `main.py:_acquire_single_instance()` → `CreateMutexW`, `ERROR_ALREADY_EXISTS`(183) → returns None |
| Second-launch UX | messagebox "MarwanaOS draait al." — generic, does NOT identify channel |
| Release | OS releases mutex on process exit/crash — **no stale mutex possible** |
| Fail-open | non-Windows or undetermined → `return True` (doesn't block startup) |
| Recovery use | `owner_recovery.py` acquires same mutex during recovery transactions; fail-closed there (undetermined = running) |
| Other entry points | `--marwanacraft`, `--marwanai-web` bypass the guard (early return before mutex) |

## N7-required behavior vs current

| Requirement | Current | Gap |
|---|---|---|
| Mutual exclusion across channels | ✅ global mutex already does this | none |
| Never bypass per channel | ✅ no channel logic in mutex path | none |
| Clear actionable 2nd-launch message | ⚠️ "MarwanaOS draait al." — no channel info, no action hint | message needs channel identification + guidance ("close the running instance or use it") |
| Identify owning channel where detectable | ❌ not implemented | proposal below |
| Stale mutex handling | ✅ OS auto-release; crash = clean | none |
| Crash recovery | ✅ mutex released; data atomic writes protect files | TOCTOU residual (see implications doc) |
| Process ownership | single instance = single owner | n/a |

## Channel-identification proposal (design only)

On second launch, determine the running instance's channel:

1. Read `%LOCALAPPDATA%\MarwanaOS\.channel` marker written at install/
   first-run by each channel (GitHub installer writes `github`; Store
   package writes `store` via packaged first-run).
2. Fallback: query the mutex-owning PID (via `GetProcessId` on mutex
   can't — mutexes don't expose owner; alternative: named shared-memory
   or lockfile with PID written by primary instance).
3. Message becomes e.g.: "MarwanaOS (Microsoft Store version) is
   already running. Close it first, or continue in that window."

**Residual uncertainty**: marker reflects LAST writer, not necessarily
the live instance — acceptable "where safely detectable" per N7; where
ambiguous, show generic-but-clearer message without channel claim.

## Consequences documented

- **WebView2 profiles**: shared user-data dir is SAFE under mutual
  exclusion — only one process family uses it at a time. No per-channel
  WV2 split needed.
- **User data**: single writer at a time → `safe_modify_json` TOCTOU
  window shrinks to non-app processes only (updater, external tools).
- **Update hand-off**: updater launches replacement AFTER main exits —
  mutex released before updater spawns new instance; verify ordering in
  Tier-3 (A8 update scenario).
- **Owner Console recovery**: recovery acquires same mutex → cannot run
  while app active (existing fail-closed design preserved).
