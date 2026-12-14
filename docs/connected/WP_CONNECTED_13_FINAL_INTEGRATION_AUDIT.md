# WP-Connected-13 · Final Integration Audit

**Date:** 2026-12-11 · **Auditor:** Devin (autonomous, evidence-based)
**HEAD:** `1c6f1d5` · `origin/main` `7eedca7` (7 unpushed commits)
**Working tree:** ~561 entries of parallel WIP — all preserved, none modified by this audit.

## Acceptance verdict: **PASS WITH LIMITATIONS**

Every WP-13.1–13.5 requirement is implemented and verified at contract/unit
level. Limitations: (a) one committed-state test defect introduced by the
13.4 selective commit (count assertion not bumped — see Defects), (b) no
live multi-account verification anywhere in the program, (c) two
working-tree-only test failures caused by parallel WIP, (d) documented
feature scope limits (group member names unsearchable; D2 deferrals).

---

## 1. Implementation history verified

| WP | Report | Commit | Status vs repo |
|---|---|---|---|
| 13.1 Conversation depth | `WP_CONNECTED_13_1_*` | `06bb93e` | ✅ `connected_chat.py` (1156 ln) + `connected_common.py` present |
| 13.2 Teams workspace home | `WP_CONNECTED_13_2_*` | `eef8b3f` | ✅ `connected_teams.py` (844 ln) + delegation in window |
| 13.3 Symmetric deep links | `WP_CONNECTED_13_3_*` | `07d4e10` | ✅ buttons in `chat_window.py`/`workspaces_window.py` |
| 13.4 Search & filters | `WP_CONNECTED_13_4_*` | `1c6f1d5` | ✅ helpers + UI + 5 locale keys committed |
| 13.5 Escape hatch | `WP_CONNECTED_13_5_*` | **uncommitted** | ✅ implemented in working tree, tested |

All reports exist; all claims re-verified against code, not just docs.

## 2. Functional acceptance matrix

### Conversations — ✅ PASS

| Requirement | Evidence |
|---|---|
| List + navigation | `_open_conv` → `ConversationPane.open_conversation`; selection/deep-link/re-render paths all converge |
| Search + filters | `_filter_conversations` over full `chat_conversations` payload; chips All/Unread/Direct/Group; composed query+filter; no-results state |
| Pagination | cursor `next_cursor`/`has_more`, 50/page, seq-authoritative order, scroll restore, 2000-msg bound |
| Send/edit/delete | `chat_service.send/edit/delete`; edit/delete gated by `_is_own_message` (session id only) + `_message_actions`; server stays authoritative |
| Reply/reactions | reply bar + `reply_to_id` + quote render; chip toggles + quick emojis; live SSE update |
| Typing/presence | throttled send, `TYPING_TTL` prune, header indicators, presence fetch for DMs |
| Group conversations | create DM+group dialog, rename, info panel member management (add/remove/role/leave) mirroring `chat_window` permission rules |
| Unread state | `_conv_unread` (both spellings), badges in list + nav counter via `_refresh_badges` (`_conv_seq` stale guard) |

### Teams & Workspaces — ✅ PASS

| Requirement | Evidence |
|---|---|
| Teams overview | `TeamsPane` list + client search + role/status badges + auto-select |
| Workspace home | overview/members/resources/projects/activity sections, lazy-loaded via `WorkspaceService` |
| Management | create, invite (+revoke pending), rename, leave-with-confirm |
| Role gating | `MANAGE_ROLES={owner,admin}`, `_can_manage`/`_can_invite`, viewer restrictions, owner-only leave — mirrors server `require_role` |
| Destructive ops | archive/restore/delete/transfer/role-change/member-remove **intentionally absent** (D1) — remain in standalone Workspaces |
| Team chat | `chat_link` → `_open_conv` → ConversationPane (12B flow preserved) |
| Standalone nav | Workspaces → Connected deep link committed (`07d4e10`) |

### Notifications — ✅ PASS

| Requirement | Evidence |
|---|---|
| Activity tab | real inbox via `notification_center.inbox()`, select→mark-read, detail pane, deep links |
| Escape hatch | 13.5 `_open_notification_center` → `open_notifications_window` (uncommitted) |
| No duplicate inbox | verified — Connected has no archive-all/preferences; boundary in docstring + test |
| Toasts | `notification_center._maybe_toast`, dedup deque (`_TOAST_DEDUP_MAX`) |
| SSE + fallback | `ChatService` stream loop: bounded exponential backoff, `POLL_FALLBACK_SECONDS=30`, token refresh mid-stream |
| Typed destinations | `Destination` dataclass, `_KIND_MAP` allowlist, `_ID_RE` id validation, kind-less workspace hints |

### Cross-application navigation — ✅ PASS

- Chat → Connected conversation; Workspaces → Connected workspace home
  (both committed `07d4e10`, parse-validated, `nav_unavailable` fallback).
- `activate_connected`: `find_connected_window` reuse → lift/focus →
  `_navigate_to`; else `open_connected_window(app, navigate_to=dest)`
  pending-nav. No duplicate windows/subscriptions.
- Re-fetch on arrival: conversation → `chat_service.conversation`,
  workspace → `TeamsPane.select_workspace`, document → Share path —
  permissions re-checked server-side every time.

## 3. Security & reliability findings — ✅ PASS

- **Authorization:** UI hides affordances by role/sender-id but never
  relies on them; every service call goes through authenticated facades;
  no raw HTTP in UI modules (verified — all calls via `chat_service`,
  `workspace_service`, `notification_center`, `share_service`).
- **Navigation safety:** destinations are hints only; ids regex-validated;
  metadata allowlist mirrors backend `_SAFE_METADATA_KEYS`.
- **Lifecycle:** `_cleanup()` unsubscribes both SSE consumers on
  close/destroy, idempotent via `_closed`; `_on_destroy` guard.
- **Stale-response guards:** `_conv_seq` (badges), `_load_seq`
  (history), `_stream_gen` (SSE dispatch) — all verified.
- **Data bounds:** message store 2000, rendered 120, activity 15,
  `_toasted` deque bounded.
- **Error surfaces:** `_err`/`_set_status` patterns; offline →
  `connected.no_connection`; unavailable destination →
  `connected.nav_unavailable`.

## 4. Localization & design — ✅ PASS (with count caveat)

- Full-file en/nl parity verified on **working tree**: 2760/2760 keys,
  key sets identical; `connected.*` 109/109.
- Committed state: 80 `connected.*` keys per locale, parity verified at
  commit time.
- All new UI uses `T()`/`tr()`; placeholder reuses `chat.search.placeholder`.
- Empty/loading/error states present per surface; calm hierarchy kept;
  no dashboard clutter added (blueprint §5 respected — no metric widgets).

## 5. Test results (exact commands & counts)

| Command | Result |
|---|---|
| `pytest test/test_connected_{shell,navigation,notif_sse,12b,13_1,13_2,13_3,13_4,13_5}.py -q` | **176 passed, 2 failed** |
| `pytest test/ -q` (full) | **199 passed, 2 failed** |
| `pytest test/ -q -k "chat or workspace or connected or notif or share or activ"` | **178 passed, 2 failed, 21 deselected** |
| i18n tools tests (3 files) | 30/30 OK (from 13.4 verification) |

The only 2 failures are `test_connected_notif_sse.py::TestI18nConnectedKeys`:

### Failure analysis — evidence-based

1. **`test_en_nl_parity_and_count` — COMMITTED DEFECT (introduced by 13.4 commit `1c6f1d5`).**
   Asserts `len(en connected.*) == 75`; committed locales contain **80**
   (13.4 added 5 keys; the count bump 75→80 was missed during selective
   staging). Verified: `git show HEAD:test/...` says 75,
   `git show HEAD:locales/en.json` has 80 → **this test fails on a clean
   HEAD checkout**. Working tree reports 109≠75 (user WIP keys on top).
   *Remediation:* next Connected commit must bump the assertion to the
   then-current count (81 once 13.5's `open_notif_center` lands). Cannot
   amend `1c6f1d5` (prohibited) — fix-forward only.

2. **`test_all_used_keys_defined` — working-tree WIP only.**
   Verified against HEAD blobs: all 60 `connected.*` keys referenced by
   committed UI files exist in committed `en.json` (**clean**). The
   working-tree failure is solely `connected.doc_fallback` — referenced by
   the user's uncommitted tr() sweep in `connected_window.py` (~line 622)
   but not yet added to working locales. Owner WIP to resolve; not touched.

### Uncommitted WP-13.2 test fix — disposition

`test/test_connected_13_2.py::test_workspace_stats` was made
locale-agnostic (derives expected labels via `tr()`) after the active
locale became Dutch (`DEFAULT_LANGUAGE="nl"`). It is a correct fix but a
13.2-file change outside any single WP's commit scope — **recommend
including it in the WP-13.5 commit** (or a small `test(connected):` fix
commit) at next authorization. Until committed, the working-tree test is
green either way (verified: 24/24).

## 6. Live-verification limitations (honest)

- **No live multi-account testing exists anywhere in Connected-13.** All
  messaging/teams/notification flows are contract + mocked-service
  verified. Two-account round-trips (typing, presence, replies, invites)
  remain unverified — documented since WP-9; hosted pilot recommended
  before 1.0.0.
- Widget-level rendering is headless-unverified throughout (established
  constraint); logic is unit-tested via pure helpers and fake hosts.
- One flaky SSE realtime timing test observed once under load in 13.2
  (passed on re-run; unrelated).

## 7. Remaining defects & technical debt

| # | Item | Severity | Disposition |
|---|---|---|---|
| D-1 | `test_en_nl_parity_and_count` asserts 75, committed count is 80 | Medium (committed red test) | Bump in next Connected commit |
| D-2 | `connected.doc_fallback` used by WIP, undefined in locales | Low (WIP) | Owner's tr-sweep to complete |
| D-3 | ~561 uncommitted WIP entries incl. 13.5 implementation | Info | Awaiting commit authorizations |
| D-4 | Working locales carry ~29 non-committed `connected.*` keys | Info | Belong to parallel i18n WIP |
| D-5 | Group member names not searchable (payload has `member_count` only) | Info | Documented scope limit; would need members fetch per conv |
| D-6 | In-conversation message search not in Connected (D2 deferral) | Info | By design — standalone Chat keeps it |

## 8. Uncommitted changes relevant to Connected

- `ui/connected_window.py` — 13.5 escape hatch (+button, +handler)
- `locales/{en,nl}.json` — `connected.open_notif_center` (mine) +
  parallel WIP keys
- `test/test_connected_13_5.py`, `test/test_connected_13_2.py` (fix),
  `docs/connected/WP_CONNECTED_13_5_IMPLEMENTATION_REPORT.md`,
  `docs/MASTER_ROADMAP_STATUS.md` — new/uncommitted
- Everything else in the working tree is unrelated parallel WIP.

## 9. Recommended next steps

1. **Authorize WP-13.5 commit** including: 13.5 code+locales+test+report,
   the `notif_sse` count bump to 81, and the `test_connected_13_2.py`
   locale-agnostic fix (all Connected-scoped, crafted staging as usual).
2. After that commit, re-run `pytest test/test_connected_notif_sse.py`
   against a clean verification to confirm committed state is green.
3. Proceed to **Priority-2 Unified Experience inventory audit** —
   Connected is verified as the canonical collaboration nucleus.
4. Before 1.0.0: schedule the hosted two-account pilot (R4 risk item).
