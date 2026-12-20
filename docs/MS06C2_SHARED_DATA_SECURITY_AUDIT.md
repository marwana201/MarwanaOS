# MS-06c.2 — Shared User Data Security Audit

Read-only audit of the shared `%LOCALAPPDATA%\MarwanaOS` architecture
for GitHub + Store coexistence (owner decision D1). No code changed.

## Verified implementation facts

| Area | Finding | Evidence |
|---|---|---|
| Canonical data root | `core.config.data_root()` → `%LOCALAPPDATA%\MarwanaOS`, env override honored at call time | `core/config.py:14-37` |
| Atomic writes | `storage.atomic_write`: sibling temp + fsync + `os.replace` — per-file atomic, crash-safe | `core/storage.py:24-61` |
| JSON writes | `write_json`/`safe_modify_json` build on atomic_write | `core/storage.py:81-97` |
| Schema versioning | config has defaults + tolerant reads; NO explicit schema-version field found in `marwanaos.json` handling | `core/config.py` |
| Single instance | GLOBAL mutex `MarwanaOS_SingleInstance` (`main.py:925`, `owner_recovery.py:40`) — session-wide, NOT per-install | verified |
| Cross-process file lock | NONE for app data. `msvcrt.locking`/`fcntl.flock` exists ONLY in `release_approval_consumption.py` (release approvals, not user data) | verified |
| Read-modify-write | `safe_modify_json` = read → modify → write, NO lock → **cross-process lost-update window** | `core/storage.py:93-97` |
| DPAPI | `secrets.py`/`credentials.py` — CryptProtectData, per-user scope (`LOCAL_MACHINE` explicitly NOT used) | verified |
| WebView2 profiles | whiteboard persistent user-data under `~/AppData/Local/MarwanaOS/...` — inside canonical dir | `apps/whiteboard_window.py:1404-1434` |
| Channel detection | `distribution_channel.py` fail-safe; unknown → updater denied | MS-06b |
| Migration executor | `store_migration.py` copy→verify→rollback; refuses real data dir by default | MS-06b |

## Prioritized risk register

| # | Risk | Severity | Likelihood | Status |
|---|---|---|---|---|
| R1 | **Cross-channel concurrent writes**: GitHub + Store instances both running → lost updates in shared JSON (no lock). MITIGATED today by the GLOBAL single-instance mutex — second instance exits. But: mutex is per-session and shared by BOTH channels → they cannot run simultaneously at all (see R3). | HIGH | MEDIUM | OPEN — needs decision |
| R2 | **Read-modify-write TOCTOU** even within allowed concurrency (e.g., updater + app, or two app windows) | MEDIUM | MEDIUM | OPEN |
| R3 | **Single-instance mutex is global**: Store install launch while GitHub instance runs → exits. Owner may expect coexistence (D1 implies shared data, possibly simultaneous use). Is mutual exclusion ACCEPTABLE or must both run? | MEDIUM | HIGH (if user tries) | **OWNER DECISION NEEDED** |
| R4 | **MSIX file-access breadth**: packaged process accessing `%LOCALAPPDATA%\MarwanaOS` — virtualized redirects possible for non-full-trust paths; `runFullTrust` declared but unproven | HIGH | MEDIUM | OPEN — Tier-3 verification |
| R5 | **WebView2 profile locks**: two channels' WV2 instances sharing user-data dir → lock contention/crash | MEDIUM | MEDIUM | OPEN — mitigated if R3 keeps single instance |
| R6 | **No schema version field**: future format changes have no explicit migration hook in config | LOW | LOW (future) | OPEN — recommend adding `schema_version` |
| R7 | **DPAPI same-user assumption**: blobs decrypt only for same user+machine — correct for coexistence; breaks if user profile differs (e.g., shared PC) | LOW | LOW | DOCUMENTED limitation |
| R8 | **Updater runtime dirs** inside data root could collide between channels | LOW | LOW | OPEN — recommend channel-namespaced updater subdir |

## Concrete implementation proposal (future phase, NOT implemented)

1. **Cross-process data lock**: lockfile `%LOCALAPPDATA%\MarwanaOS\.locks\data.lock`
   using the proven `msvcrt.locking` pattern from
   `release_approval_consumption.py` — wrap `safe_modify_json` call sites
   or add `safe_modify_json_locked`.
2. **Mutex decision (R3)**: EITHER keep global mutex (simplest, safest —
   channels alternate, never concurrent) OR namespace mutex per channel
   (`MarwanaOS_SingleInstance_GitHub` / `_Store`) + rely on data locks.
   Recommendation: keep global mutex initially (D1 says share data, not
   run simultaneously); revisit if owner wants concurrent use.
3. **Schema version**: add `"schema_version": 1` to `marwanaos.json`
   with tolerant upgrade path.
4. **Channel-namespaced runtime dirs**: updater caches/downloads under
   `data\_runtime\<channel>\` to prevent collisions.
5. **WV2**: if concurrent channels ever allowed, per-channel WV2
   user-data subdirs; otherwise shared is fine under single-instance.

## What was NOT done

No code changed; no locks added; no migration; no real-data access.
