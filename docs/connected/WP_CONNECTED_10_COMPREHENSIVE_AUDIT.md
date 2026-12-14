# WP-Connected-10 — Comprehensive Product, Technical & Functional Audit

**Date:** 2026-12-11 · **Mode:** audit only — zero mutations, zero commits.
**Builds on:** WP-7O, 8, 9A–9F evidence (all re-verified where cited).

---

## 1. Executive summary

MarwanaOS Connected is a **functional, hosted, single-account-verified**
collaboration client: FastAPI backend live on Render + Supabase Postgres/
Storage, desktop shell committed at `66e10c9`, first pilot account
created via controlled registration window (now closed), session
restoration verified live, directory/workspace read paths verified live
(empty-but-healthy).

**Overall verdict: PARTIAL — TARGETED WORK REQUIRED.**

The platform is architecturally sound and test-covered (backend 396/396,
client 84/84), but: (a) the Connected UI's 26 i18n keys live only in
**uncommitted** locale files — a clean build shows humanized key strings;
(b) notification live-update uses 60 s polling while a dedicated SSE
endpoint exists unused; (c) no Windows desktop notifications;
(d) several hardcoded Dutch strings bypass i18n; (e) all
multi-account behaviors remain unproven live.

## 2. Repository baseline

- Branch `main`, HEAD `9f3afe2` (owner whiteboard commits), in sync
  with `origin/main`.
- **531 porcelain entries** — unrelated WIP preserved throughout.
- Connected client committed `66e10c9`; reports WP-7O→9F committed or
  working-tree as noted.

## 3. Architecture overview

```
Desktop (customtkinter)                Hosted (Render)
ui/connected_window.py ──► core/connected/* facades ──► HttpClient ──► FastAPI /api/v1
  chat/share/workspaces/               (sync, worker-thread,           auth │ chat │ share │
  notifications/invitations/           ConnectedError taxonomy)        workspaces │ directory │
  directory/status/session                                        notifications │ admin_* │ public_*
                                                                    Postgres (Supabase) + Storage (Supabase private bucket)
```

Client correctly uses facades — no raw HTTP in UI layer. SSE used for
chat + collab streams; notifications poll.

## 4. Feature-by-feature audit matrix

| Area | Verdict | Evidence |
|---|---|---|
| Backend API structure | PASS | 25 routers, 396/396 tests |
| Auth & session restore | PASS | live `/auth/me` 200 via stored session (9E) |
| Token lifecycle | PASS | 15 min access / 30 d refresh, rotation, revocation per request (`api/deps.py`) |
| DB connectivity/migrations | PASS | `/ready`=ready live; alembic head tested |
| Supabase Storage | PARTIAL | impl audited clean; live roundtrip unverified |
| Share permissions | PASS (code+tests) | permission checks before storage; live cross-account NOT VERIFIED |
| Directory/org isolation | PARTIAL | live: 200/empty; isolation code+test-verified only |
| Workspace membership | PARTIAL | same as above |
| Notifications | PARTIAL | see §7 matrix |
| Health/readiness + diagnostics | PASS | live ok/ready; netprobe + startup classification shipped |
| Offline/error classification | PASS | `OfflineError`/`ConnectedError` taxonomy; cold-start timeout noted |
| Render compatibility | PASS | Dockerfile.render, env-driven config |
| Secret handling | PASS | service key server-side only; DPAPI credential store |

## 5. Test results (this audit)

| Suite | Result |
|---|---|
| `backend: pytest tests -q` | **396/396** (98.5 s) |
| `pytest test/test_connected_shell.py` | **12/12** |
| `tools/test_connected.py` | **72/72** |
| Focused share/storage/directory/chat (9B) | 69/69 |

No flakes observed; no assertions weakened.

## 6. Desktop client audit

- Registry integration: `AppDefinition("Connected", …)` committed in
  `app_registry.py` (partial-hunk staged correctly in 9A).
- Auth gate reuses shared Connected session (DPAPI) — verified live.
- Config precedence arg→env→`marwanaos.json connected.base_url`→localhost;
  live resolves hosted URL.
- Facade boundaries clean; UI never calls HTTP directly.
- Loading/empty/offline/error states present; SSE chat subscription with
  token-refresh-once reconnect.
- Window close cleanup via `register_window`/`clear_window_content`.
- **i18n: PARTIAL/FAIL-adjacent** — 25 `tr("connected.*")` calls, all 26
  keys defined **only in uncommitted** `locales/{en,nl}.json` WIP.
  Clean checkout → fallback humanizes keys ("Connected Title") —
  functional but untranslated; Dutch users get English-ish strings.
  **Confirmed defect (MEDIUM): locale keys must be committed.**
- Hardcoded Dutch strings bypass i18n in `connected_window.py`
  (e.g. "gedeeld document", "Deel document", "Opgeslagen:", status
  messages) — **LOW/MEDIUM i18n inconsistency**.
- Downloaded docs always suffixed `.json` (`name += ".json"`) —
  `document.mwb` saves as `…mwb.json`; whiteboard open path parses
  content (format_version) so function survives, but filename/UX is
  misleading — **LOW**.

## 7. Notification capability matrix

| Capability | Status | Evidence |
|---|---|---|
| Notification types/categories | PASS | 9 categories incl. MESSAGE; mandatory vs optional prefs (`models/notification.py`) |
| Backend events → notifications | PASS | chat msg (`chat.py:424`), invitations create/accept/decline/revoke, share grant/revoke, workspace events, admin broadcasts |
| New-message notifications | PASS | `_notify_recipients` honors `notify_pref` NONE opt-out |
| Share notifications | PASS | `share_service.notify_share_granted/revoked` |
| Workspace notifications | PASS | `workspace_service.py:115` |
| Persistence | PASS | Notification + Recipient tables, delivered/pending states |
| Unread tracking | PASS | `read_at`, `/unread-count`, mark read/unread/archive |
| Read/unread transitions | PASS | endpoints + tests |
| Ordering | PASS | inbox ordered newest-first (code) |
| Live update while open | **PARTIAL** | client polls every **60 s** (`POLL_INTERVAL_SECONDS`); dedicated `GET /notifications/stream` SSE exists backend-side but **client does not subscribe** |
| Reconnect state restore | PASS | inbox reload on open; poll resumes |
| Duplicate notifications | PASS (dedup by design) | recipient rows unique per notification; tests cover |
| Per-user privacy | PASS (code+tests) | `inbox_query` scoped to user_id; `_get_owned_recipient` 404-guard |
| Action navigation | PARTIAL | activity list shows title/body/time; no deep-link to conversation/document |
| Preferences/controls | PARTIAL | per-category opt-out via `PATCH /preferences`; UI exposure limited |
| **Windows desktop/toast notifications** | **NOT IMPLEMENTED** | no plyer/win10toast/toast code anywhere; in-app center only |

## 8. Security & privacy findings

| # | Severity | Finding |
|---|---|---|
| S1 | MEDIUM | Any authenticated user can create `platform` invitations → closed registration bypassable by any account (rate-limited 20/day, email-bound, single-use). By design per tests; recommend future restriction to admins. |
| S2 | MEDIUM | No production email service — `DevOutboxEmailService` only; verification/password-reset/invite emails never delivered. `email_verified` gates only invite-accept; pilot unaffected, production gap. |
| S3 | LOW | Download filename always `.json`-suffixed regardless of real type. |
| S4 | LOW | Mixed hardcoded Dutch + `tr()` strings → inconsistent EN/NL UX. |
| S5 | INFO | Registration confirmed closed live (403 `registration_disabled`); rate limits on auth/invite/share endpoints; Argon2id; JWT+session revocation; secrets server-side only; invite tokens hashed, single-use, non-oracle 404s. |
| S6 | INFO | Cross-account isolation (org boundary, workspace membership, share permissions, notification privacy) is code+test verified; **not live-provable with one account**. |

No CRITICAL/HIGH findings.

## 9. UX & product-quality assessment

- Structure matches intent: Overview / Conversations / Teams /
  Activity(inbox) in one window; chat central; share_ref document cards
  embedded in message bubbles (not a separate destination) — **PASS**
  vs product direction.
- Visual consistency: single design-token set (`ui.design`), accent
  unread markers, grouped activity by category — coherent.
- Empty states present throughout (no_colleagues/teams/docs/activity).
- Teacher value: real but early — share .mwb lesson docs into chat,
  org-scoped colleague discovery, teams. Math-specific collaboration
  (exercise discussion, WB co-editing) is future work, not present.
- Weaknesses: i18n gaps (§6), no toast notifications, no notification
  deep-links, `.json` download naming, cold-start timeout UX relies on
  generic offline state.

## 10. Second-account limitations (explicit)

Cannot be proven live with one account: cross-org directory isolation,
workspace membership boundaries, share permission enforcement
(owner vs viewer vs revoked), chat between two users, notification
delivery to a *recipient*, invite accept flow, concurrent edits.
All have automated-test coverage; treat as NOT VERIFIED live, not FAIL.

## 11. Confirmed defects

| Defect | Severity | Status |
|---|---|---|
| Connected i18n keys uncommitted (locales WIP) | MEDIUM | fix = commit the 26 keys (tiny scoped commit) |
| Notifications: 60 s poll, SSE unused | LOW | enhancement |
| Hardcoded Dutch strings in connected_window | LOW | i18n pass |
| Download filename `.json` suffix | LOW | naming fix |
| No Windows toast notifications | MISSING FEATURE | new WP |
| No real email service | MISSING FEATURE (infra) | blocks self-serve verify/reset |

## 12. Missing functionality

Real mailer; notification deep-links/actions; toast notifications;
notification preference UI completeness; desktop register
`invitation_token` support (web page covers it); admin platform-invite
creation endpoint; PNG preview of shared docs; `.mwbd` (Whiteboard 3.0)
share payload; math-specific collaboration features.

## 13. Recommended work packages

1. **WP-Connected-11 (tiny):** commit the 26 `connected.*` locale keys
   (en+nl) — unblocks clean-build i18n. *Owner approval needed.*
2. **WP-Connected-12:** i18n sweep of hardcoded strings + download
   filename fix + notification deep-links.
3. **WP-Connected-13:** wire client to `/notifications/stream` SSE +
   optional toast notifications.
4. **WP-Connected-14:** second-account live verification suite (needs
   owner-approved second pilot account).
5. **WP-Connected-15:** production email provider decision
   (verification/reset/invites) — infra WP.
6. **Future:** admin-issued platform invites; `.mwbd` payload; math
   collaboration features.

## 14. Owner decisions

- Approve WP-Connected-11 locale commit?
- Second pilot account for live multi-account verification?
- Email provider for production (blocks self-serve flows)?

## 15. Overall readiness verdict

**PARTIAL: TARGETED WORK REQUIRED** — not ready for 1.0.0 freeze;
backend solid, client functional, but i18n commit gap + notification
live-update gap + unverified multi-account paths must close first.

*Audit-only: no code/config/production changes; session intact;
531 WIP entries preserved; no commits/pushes/tags/releases/deploys.*
