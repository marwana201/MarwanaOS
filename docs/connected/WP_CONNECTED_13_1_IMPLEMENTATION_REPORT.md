# WP-Connected-13.1 — Conversation Depth & Messaging Parity Core

**Date:** 2026-07-24 · **Branch:** `main` · **HEAD at start:** `b9e4199` · **origin/main:** `7eedca7` (3 unpushed commits)
**Status:** Implemented, uncommitted — awaiting separately authorized commit task.
**Boundaries honored:** no backend/API/schema changes, no commits/pushes/tags/deploys, all parallel WIP preserved, deferred D2 items (blocks, reports, settings, AI mention) NOT implemented.

---

## 1. Baseline and repository integrity

- Verified HEAD `b9e4199` (12B commit), `origin/main` `7eedca7`, ~539 porcelain entries of parallel WIP before work began.
- Read `WP_CONNECTED_13_CAPABILITY_AND_INTEGRATION_BLUEPRINT.md`; all three owner decisions applied: D1 (everyday workspace collaboration in Connected — not in this WP's scope), D2 (defer blocks/reports/settings/AI-mention), D3 (controlled shared-widget extraction — done as module extraction, see §3).
- Reference implementation studied in full: `ui/chat_window.py` (1 562 lines) — every ported behavior traces to it.
- Backend contracts verified against `backend/services/chat_messages.py:list_history` (`items` ascending by `seq`, explicit `next_cursor`/`has_more`) and `backend/api/v1/chat.py` route map. **Zero backend changes were needed.**

## 2. Implemented capabilities

All via existing `ChatService` methods — no raw HTTP, no contract changes:

| Capability | Implementation | Service calls |
|---|---|---|
| History pagination | Cursor pagination, 50/page, "Load earlier" button, scroll-position restore, bounded 2 000-msg store, seq-authoritative ordering | `messages(before, limit)` |
| Reply | Reply bar above composer, `reply_to_id` on send, `↩ who: text` quote in bubble (deleted-aware) | `send(reply_to_id=)` |
| Edit own messages | Owner-only affordance (sender.id), `edited` marker preserved | `edit()` |
| Delete own messages | Confirm dialog, owner-only affordance | `delete()` |
| Reactions | Existing chips toggle add/remove; 3 quick emojis per message; `mine` highlight by user_id | `react(remove=)` |
| Typing indicators | 2.5 s-throttled send on key release; SSE `typing` events → header "{who} is typing…", 6 s TTL expiry | `typing()`, SSE |
| Presence | DM conversations fetch `presence()` on open; "online" in header sub | `presence()` |
| Conversation info panel | Toggle button → member list (name·role), role-gated actions | `members()`, `conversation()` |
| Group management | Add member (owner/admin), remove + role change (owner rules mirroring chat_window), rename (owner), leave (all) | `member_add/remove/role`, `rename`, `leave` |
| Group creation | New-chat dialog now offers DM **and** group (title + comma-separated members) | `create_direct`, `create_group` |
| Read receipts | `✓✓`/`✓n` meta when backend provides `read_by_peer`/`read_count` | — |
| Idempotent send | Per-(conv,text) `client_key` reuse on failure — ported C2-2 semantics | `send(client_key=)` |

**Deliberately excluded (owner decision D2):** blocks, reports, chat settings, AI mention, transfer ownership, close conversation, conversation prefs (pin/mute/archive), in-conversation message search (blueprint listed it under 13.1 but the owner's Phase-1 list did not — deferred to a later WP; noted in §8).

## 3. Shared-widget extraction (D3)

Three new modules; `connected_window.py` shrank from ~1 360 → 1 199 lines:

- **`ui/connected_common.py`** (180 lines, new) — pure helpers + Connected palette: `_items_list`, `_members_list`, `_conv_display_title`, `_message_sender_id`, `_is_own_message`, `_sender_name`, `_message_actions`, `_reaction_is_mine`, `_member_permissions`, `_parse_member_refs`, `_typing_prune`, `_fmt_time/_fmt_day`, colors, `MAX_RENDERED`/`TYPING_TTL`/`PAGE_SIZE`/`REACTIONS`. No Tk — fully unit-testable. `connected_window` re-exports them so existing tests (`cw._items_list` etc.) keep working.
- **`ui/connected_chat.py`** (1 082 lines, new) — `ConversationPane`: the entire Conversations surface (list, history, bubbles, composer, reply, reactions, typing/presence, info panel, member/group ops, SSE routing). Bound to the shell via `host` (`_bg`, `_set_status`, `_err`, `_closed`, `_my_id`, `_active_conv`, `_convs`, `_refresh_badges`, share-doc dialog) — no duplicated services, no circular imports (`connected_window → connected_chat → connected_common`).
- **`ui/connected_window.py`** — now orchestration only: tabs, badges, SSE fan-out (`_on_chat_event` → `pane.handle_event` + conditional `_refresh_badges`), deep links, Overview/Teams/Activity, share-doc pipeline, colleague discovery, new-chat dialog (DM+group).

**Standalone Chat untouched** — `ui/chat_window.py` has zero diff from this WP (its pre-existing WIP preserved). The pane mirrors its proven interaction patterns rather than importing its 1 500-line controller (which is window-lifecycle-bound); shared *logic* lives in `connected_common`.

## 4. Files changed

| File | Change |
|---|---|
| `ui/connected_common.py` | **new** — helpers + palette |
| `ui/connected_chat.py` | **new** — ConversationPane |
| `ui/connected_window.py` | −~350 lines chat surface → delegation; +DM/group dialog; SSE routing; `_open_conv` now selects tab (fixes latent Overview→chat dead-end) |
| `locales/en.json`, `locales/nl.json` | +32 `connected.*` keys each (67 total, parity verified) |
| `test/test_connected_13_1.py` | **new** — 41 tests |
| `test/test_connected_notif_sse.py` | key count 36→67; used-key scan extended to all three Connected UI modules |

## 5. Tests and results

- **`test_connected_13_1.py`: 41/41** — store ordering/dedup/bound, cursor params, stale-seq + wrong-conversation response drops, reply_id + client_key reuse, edit/delete/react calls, action matrix, member-permission matrix, typing throttle/TTL/events, presence, SSE append/dedup/reload routing, group ops, shell delegation, locale parity.
- **Regression: 111/111** — `test_connected_shell` (12) + `navigation` (21) + `notif_sse` (13) + `12b` (24) + `13_1` (41).
- **`tools/test_connected.py`: 72/72.**
- One pre-existing flaky SSE timing test (`test_multiple_listeners_all_receive`) failed once under parallel load, passed on rerun — same flake noted in 11B/12B.

## 6. Standalone Chat regression evidence

`git diff ui/chat_window.py` contains **only the pre-existing parallel WIP** — zero lines from this WP. `ui/workspaces_window.py` untouched. Both keep full functionality; Connected adds no dependency on them.

## 7. Localization parity

67 `connected.*` keys in en **and** nl (verified programmatically + `test_connected_13_1.TestLocaleParity`). All new UI strings use `T()`/`tr()` — no new hardcoded user-facing strings introduced (the pane reuses existing keys where available).

## 8. Remaining limitations

- **No live two-account verification** — typing/presence/reply rendering verified by contract + unit tests only (same documented limitation as prior WPs).
- Info panel for **DMs** shows title only (no member management — correct per backend roles); presence covers the DM case.
- Member add accepts username-or-ID exactly like Chat; invalid refs surface backend errors via status line.
- In-conversation message search, conversation prefs (pin/mute/archive), transfer/close, blocks/reports/settings, AI mention — deferred per D2/blueprint.
- `connected_window.py` remains ~1 200 lines (Overview/Teams/Activity/Org) — further extraction only if WP-13.2 grows it again.

## 9. Recommended next work package

**WP-Connected-13.2 — Teams as workspace home** (per blueprint; gated on D1 interpretation already approved). Optionally first a small **WP-13.4** (conversation-list search/filter) since the list UI now lives in `ConversationPane.render_list` — a natural, low-risk insertion point.

---

## Git state

- HEAD `b9e4199`; **no commits, staging, pushes, fetches, tags or deploys** — all changes uncommitted in working tree.
- 544 porcelain entries; all parallel WIP (Math Studio, Whiteboard, MarwanAI, locale sweeps, beta_gate, `ui/toast.py`, etc.) untouched.
- Commit staging for these files will need crafted-patch handling for `connected_window.py`/locales (established 11B/12B procedure).
