# MS-06d.1 — Security Review

## Threat model recap (from MS06C4)

Shared user-data files under `%LOCALAPPDATA%\MarwanaOS` could suffer
lost updates from concurrent read-modify-write. The global mutex already
prevents two MarwanaOS instances; the residual risks were external/
future writers and intra-process thread races on shared files.

## What the lock closes

- **Cross-process lost updates** on config, install history,
  notifications, broadcast stores/drafts/processed-ids, trusted keys —
  proven by the 2-process × 25-increment test (exactly 50, no loss).
- **TOFU race** in `broadcast_keys`: check-then-pin is now re-load +
  pin + save inside one lock — two processes can no longer pin
  different first-keys concurrently.
- **Read-during-write inconsistency**: `_load_history` (notifications)
  reads under the same lock writers hold.

## Fail-closed properties

- Timeout → `DataLockTimeout`, never silent unlocked write.
- No `fcntl` on POSIX → `DataLockTimeout` (refuses rather than writes
  unlocked).
- `.channel` marker content whitelisted — cannot inject UX text.
- Lockfile path derives from `data_root()` — same canonical map; no
  path traversal surface (fixed `.locks/data.lock` name).

## New attack surface assessment

- `data.lock` is a 1-byte lockfile; an attacker who can write the user
  profile could hold the lock → DoS bounded at 3 s per operation, then
  `DataLockTimeout`. Same privilege level as deleting the profile —
  no privilege escalation. Deleting the lockfile does NOT break
  exclusion (lock is per-open-handle; a new file = new lock domain —
  see residual risk).
- `.channel` marker: cosmetic spoof only (wrong suffix text); sanitized;
  never used for security decisions.
- No secrets, paths, or PIDs in log/exception text.

## Residual risks (documented, not blockers)

1. **Lockfile deletion/replacement** by a same-user process creates a
   second lock domain — two processes could then hold "the lock" on
   different files. Requires same-user write access to the profile;
   impact limited to lost updates (atomic writes still prevent
   corruption). Mitigation would need a stable lock identity — noted
   for post-release hardening.
2. **3 s UI-thread stall** worst case under sustained contention —
   bounded, rare (mutex makes real contention near-impossible).
3. **Non-migrated app-private files** (owner_auth etc.) remain
   single-writer by the mutex contract — if that contract is ever
   weakened (dev entrypoints), revisit.
4. `fetch_and_apply_new_broadcasts` holds the lock across signature
   verification — longer hold, bounded; could be narrowed later.

## Verdict

P1+P2 implemented as specified; no new security regression identified;
residual items are hardening notes, not release blockers.
