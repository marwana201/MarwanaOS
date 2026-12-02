# Implementation Roadmap — MarwanaOS Connected

Status: **Proposal.** Phases are independently shippable, each with
acceptance criteria, tests and rollback. Order may be adjusted —
rationale in §3. **No phase starts without explicit approval.**

---

## 1. Phase overview

| Phase | Name | Depends on | Delivers |
|-------|------|-----------|----------|
| A | Owner Console 2.0 (local) | — | dashboard, security center, audit v2, broadcast drafts/retract, update status |
| B | Account & Auth Foundation | backend bootstrap | backend skeleton, register/login/refresh, desktop sign-in, DPAPI store |
| C | User Management | B | admin accounts UI, block/roles, security events, audit query/export |
| D | Notifications Platform | B | targeted notifications end-to-end, prefs sync, WS push |
| E | Share Foundation | B, D | blob store, share objects, account+link shares for `.mwb`/notes |
| F | Invitations | B, E | token lifecycle for account/workspace/share/chat |
| G | Chat | B, D, F | conversations, messages, WS realtime, moderation basics |
| H | Collaboration Workspaces | F, E, G | workspaces, roles, content, activity |
| I | Whiteboard/Notes integration | E, H | publish-to-workspace, comments, copy-to-library |
| J | Web surface & expansion | all | `/s/{token}` viewer, `/i/{token}` invites, account pages, mobile eval |

Backend bootstrap (infra: FastAPI+Postgres+MinIO+TLS) is a prerequisite
workstream inside Phase B, started only after design approval.

## 2. Phase details

### Phase A — Owner Console 2.0 (local only, no backend)

Scope: `ui/owner_console.py` rebuild of tabs; `core/owner_audit` v2;
broadcast draft/preview/retract locally; Security Center (local sessions,
login attempts, recovery status); Update Manager status view.
Backend-independent — ships value immediately and de-risks later phases.

Steps:
1. Audit-log v2: hash-chain + rotation (`core/` + tools). Tests.
2. Dashboard live cards (version, broadcasts, updates, notifications).
3. Security Center tab (attempts, sessions, recovery status, alerts).
4. Broadcast Center: drafts, preview, retract, history status.
5. Update Manager: manifest/signature/download/rollback status.
6. i18n keys `owner.*` completion.

Acceptance: all §9 criteria in `OWNER_CONTROL_CENTER.md`; offline-only;
existing `test_owner_recovery.py`/`test_owner_broadcast.py` pass;
manual QA checklist signed off.
Rollback: console is a leaf UI — revert commits; audit v2 keeps reading
v1 logs (migration is additive).

### Phase B — Account & Auth Foundation

Steps:
1. **Backend bootstrap** (separate repo/deploy): FastAPI skeleton,
   Postgres schema (accounts/credentials/tokens/login_events/profiles),
   Argon2id, JWT+refresh rotation, rate limits, audit_events writer,
   Docker Compose + Caddy TLS. *Infra decision gate — see RISKS D-1.*
2. `core/connected/` package: `http.py`, `auth/` (client, DPAPI session),
   `errors.py`, `config.py` flags.
3. Auth endpoints + contract tests; desktop Settings → Account sign-in UI.
4. `GET /v1/capabilities`; feature-flag plumbing.
5. DPAPI credential file + logger redaction patterns.

Acceptance: register→verify→login→refresh→logout on desktop; lockout;
reset; deletion anonymization; offline boot unaffected; no secrets in
logs/plain JSON. Tests: API contract suite + `tools/test_connected_auth.py`.
Rollback: feature-flagged (`connected.enabled=false` default until
stable); backend is new infra — no desktop regression possible.

### Phase C — User Management

Admin accounts API + console Accounts tab: search/list/detail, block/
unblock, role grants, security events, audit query+export, stats for
dashboard. Acceptance per `OWNER_CONTROL_CENTER.md` §8 + audit coverage.
Rollback: admin endpoints flag-gated; console tab hides without backend.

### Phase D — Notifications Platform

Backend notification service (create/target/store/fan-out) + WS channel +
desktop adapter into existing `NotificationService` + prefs sync +
notification center "remote" badge. Broadcast Center 2.0 moves publishing
to backend (signed). Acceptance per `NOTIFICATIONS.md` §9.
Rollback: adapter flag; local notifications unaffected; WS falls back to
60 s poll.

### Phase E — Share Foundation

Content service (blobs, chunked upload, sha256), shares + grants +
link tokens, `marwana://share/` deep link, share sheet in Whiteboard +
Notes, "Shared with me" inbox, PNG preview for `.mwb` (implement missing
export). Acceptance per `SHARE.md` §9.
Rollback: share UI flag-gated; blobs orphaned→GC job; no local format
changes.

### Phase F — Invitations

`/v1/invitations` full lifecycle + invite card UI + `marwana://invite/`
+ notification integration + closed-beta registration gating option.
Acceptance per `INVITATIONS.md` §9.

### Phase G — Chat

Conversations/messages/reactions/edit/delete, WS chat channel, desktop
chat app (working name `apps/connect_chat.py`), offline outbox with
`client_msg_id`, blocks/reports, notification deep links.
Acceptance per `CHAT.md` §9.
Rollback: app hidden via registry flag; mirrors are additive files.

### Phase H — Collaboration Workspaces

Workspaces CRUD/members/roles, workspace chat auto-membership, content
attachments, activity feed, member management UI.
Acceptance per `COLLABORATION.md` §8.

### Phase I — Whiteboard & Notes Integration

Publish-to-workspace flows, document revisions + "what's new" badges,
comments, copy-to-library (Teaching Library content refs), classroom
materials pack (lesson + whiteboard + notes as one share).
Acceptance: round-trip fidelity `.mwb` v5; conflict UX defined; offline
cache marked stale.

### Phase J — Web Surface & Expansion

`/s/{token}` share viewer (read-only whiteboard/notes renderer or static
preview), `/i/{token}` invite pages, account settings pages, public
privacy notice, status page. Evaluate mobile/web-chat later — separate
proposal.

## 3. Ordering rationale & flexibility

- **A before B:** Owner Console 2.0 is backend-independent, improves the
  product now, and its audit/security work is required by later phases.
- **B before everything connected:** no accounts → nothing else exists.
- **D before E/G:** notifications are the delivery fabric for invites,
  chat alerts, share notices — building content first would re-plumb.
- **E before F:** invitations need a scope to grant (share/workspace);
  share grants are the simplest scope to prove the token pipeline.
- **G before H:** workspace chat reuses the chat engine; workspaces then
  orchestrate chat+share+members.
- **I after H:** integration needs workspace content model to attach to.
- **J last:** web viewer depends on stable share format + auth flows.

Adjustments allowed if audit reveals blockers (e.g., if DPAPI approach
fails on target machines, Phase B step 5 reopens decision D-3).

## 4. Cross-cutting requirements (every phase)

- Contract tests (API) + unittest scripts (`tools/test_*.py`) for desktop
  logic; extend `tools/run_tests.py` harness.
- i18n: all new strings in `locales/en.json` + `nl.json`.
- Offline test: pull network (or flag off) → app boots, local apps work,
  Connected shows degraded states.
- Security review checklist per `SECURITY_AND_PRIVACY.md`.
- Docs updated in `docs/connected/` + CHANGELOG on release only.
- No weakening of existing controls; no new secrets in repo/logs.

## 5. Estimated complexity (relative, not time)

| Phase | Size | Risk | Notes |
|-------|------|------|-------|
| A | M | low | mostly UI + audit hardening on solid base |
| B | L | high | new infra, auth, DPAPI — foundation risk |
| C | M | med | straightforward admin CRUD on B |
| D | L | med | fan-out + WS + prefs complexity |
| E | L | med | blob pipeline + formats + UX |
| F | M | low-med | token lifecycle is well-understood |
| G | XL | high | realtime chat correctness, offline, moderation |
| H | L | med | orchestration of E/F/G |
| I | M | med | format fidelity, conflicts |
| J | L | med | web rendering of `.mwb` is non-trivial |

## 6. First concrete step (after approval)

**Phase A, Step 1:** implement audit-log v2 (hash-chained, rotating)
in `core/` with unittest coverage — smallest, self-contained,
immediately improves tamper-evidence, and unblocks Security Center.

Then Phase A steps 2–6 per `OWNER_CONTROL_CENTER.md`.

Backend bootstrap decision (hosting, domain, MinIO vs S3) is the gate
before Phase B step 1 — see `RISKS_AND_DECISIONS.md` D-1/D-2.
