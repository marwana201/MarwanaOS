# Owner Control Center 2.0

Status: **Proposal.** Evolves the existing `ui/owner_console.py` +
`core/owner_auth.py` + `core/owner_recovery.py` — **extend, don't replace**.

---

## 1. What exists today (baseline to preserve)

- Local single-owner auth: scrypt hashing, provisioning token,
  tamper-evident lock file, 2 h in-memory sessions, 5-attempt lockout,
  transactional credential recovery (`core/owner_recovery.py`, WIP),
  plaintext-capped audit log (`owner_audit.json`, 200 entries).
- Console UI (`ui/owner_console.py`): auth gate + Dashboard (static),
  Broadcast Center, Update Manager (check only), Message History,
  Security & Audit (read-only).
- Broadcast transport: git-pushed `broadcasts.json` on GitHub raw,
  60 s client poll — forgeable digest, no targeting/scheduling/retraction.

## 2. Target structure

```
Owner Console 2.0
├── Dashboard            (new, live)
├── Security Center      (new)
├── Activity & Audit     (rebuilt on backend audit service + local log)
├── Broadcast Center 2.0 (rebuilt on backend broadcast service)
├── Update Manager       (extended, existing engine preserved)
└── Accounts             (new — user management, Phase C)
```

Two operational modes must coexist:

- **Local mode (always available):** everything that works today keeps
  working offline — local audit view, local broadcasts, update checks.
- **Connected mode (backend reachable + platform-admin session):**
  account stats, remote broadcasts, user management, security events.

The Owner Console window keeps its auth gate. When the backend exists, the
console offers **two sign-ins**: local owner (device admin) and platform
admin account (server-verified). They are independent; neither implies the
other.

## 3. Dashboard

Live cards/sections (local data where possible, backend when connected):

- MarwanaOS version + channel; update availability + last check.
- Broadcast status: local count, remote sync state, last poll result.
- Notification subsystem health (service enabled, queue depth).
- Account statistics (connected): total/active/suspended users, new this
  week — read-only aggregates.
- Recent activity feed (audit highlights).
- Security warnings: tamper state, lockouts, failed logins, unsigned-feed
  warnings.
- Backend status indicator (reachable/version/capabilities).

Implementation: reuse `design.py` card/panel factories; poll on the same
60 s cadence pattern as `_broadcast_sync_tick`, all off the GUI thread.

## 4. Security Center

| Feature | Source | Notes |
|---------|--------|-------|
| Change password | local owner + platform admin | re-auth required; scrypt local / Argon2id remote |
| Owner Recovery status | `core/owner_recovery.py` | surface journal status + link to recovery flow (currently CLI-only — add guarded UI entry in Phase A) |
| Login attempts | `login_events` (backend) + local `owner_audit.json` | counts, lockouts, top offending IPs (hashed) |
| Active sessions | backend `credentials` + local in-memory sessions | list device label/created/last-used; **revoke** button |
| Security alerts | audit service | tamper, recovery runs, privilege grants, anomalies |
| Account status | registry + lock | provisioned/locked/tampered states |
| Security history | audit export | filtered security-category view |

Hard rules: passwords/hashes never displayed; session tokens never
displayed; all admin actions audit-logged server-side **and** locally.

## 5. Activity & Audit

- Local: keep `owner_audit.json` but extend schema (seq, prev_hash chain —
  see `SECURITY_AND_PRIVACY.md` §5) and raise cap with rotation
  (`owner_audit.<yyyy-mm>.json`).
- Connected: backend `audit_events` table is the system of record for
  platform actions; console queries `GET /v1/admin/audit` with filters
  (actor, action, target, date range, severity) + CSV/JSON export.
- Required event coverage: owner login, account create/update/block/
  delete, role changes, broadcast publish/schedule/retract, notification
  publish, invitation create/accept/revoke, share grant/revoke, security
  events.
- Audit log integrity: append-only server-side; local log hash-chained;
  users cannot modify either.

## 6. Broadcast Center 2.0

Phases it in:

- **A (local):** keep publish + add **retraction** (mark broadcast
  revoked → clients filter), draft/preview before publish, category +
  audience preview count, publish history with status.
- **B (connected):** publish via backend broadcast service → real
  targeting (all users / role / group / version channel), scheduled
  publish (`scheduled_at`), delivery stats, signed payloads (Ed25519,
  reusing the updater's key infrastructure pattern — see
  `SECURITY_AND_PRIVACY.md` §6).
- Retire the git-feed transport once backend broadcast is live; keep
  `broadcast_sync.py` as fallback channel during transition.

## 7. Update Manager

Preserve `updater/` engine entirely. Extend console tab to show:

- current version/channel, latest manifest version + release notes,
- manifest signature status, download/install progress states,
- update history, backup/rollback status (read `%LOCALAPPDATA%\MarwanaOS\
  update-backups\` + boot-marker outcomes).
- Optional future: backend-driven rollout channels (% rollout) — decision
  deferred (`RISKS_AND_DECISIONS.md` D-7).

## 8. Accounts tab (platform admin, Phase C)

Account list/search, detail view (status, created, last login, workspace
count), block/unblock, role grants (admin/moderator — never auto),
security incidents view, delete with typed-confirmation. Every action →
audit event + notification to affected user where appropriate.

## 9. Acceptance criteria (Phase A scope)

- Dashboard shows live version/broadcast/update/notification status.
- Security Center lists login attempts + sessions (local scope) with
  revoke; no secrets displayed anywhere.
- Audit view supports search/filter/export; local log hash-chained.
- Broadcast Center supports draft → preview → publish → retract locally.
- Update Manager shows manifest/signature/download/rollback status.
- Owner Console still works 100% offline; connected features hide
  gracefully when backend absent.
- Existing owner auth/recovery behavior unchanged (regression tests pass:
  `tools/test_owner_recovery.py`, `tools/test_owner_broadcast.py`).
