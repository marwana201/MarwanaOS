# WP-Connected-12B — Connected Canonical Collaboration Surface: First Integration

**Status:** implemented (uncommitted) · **Date:** 2026-07-24 · **Branch:** `main` @ `a77191a`

## 1. Architectural baseline

- HEAD `a77191a`; the 11B commits remain local-only. ~537 WIP entries preserved; no commits/pushes.
- Owner decision applied: **Connected is the canonical collaboration environment**; standalone Chat/Workspaces/Share/Notifications/Invitations remain functional complementary entry points.
- Baseline audit: `docs/connected/WP_CONNECTED_12A_UX_WORKFLOW_AUDIT.md`.

## 2. Critical pre-existing defects found & fixed

While implementing the live-unread scope, the audit's suspicion was confirmed in code — **Connected's data parsing never matched the real backend envelopes**, meaning the Conversations, Teams and message panes could not display live data:

| Endpoint | Returns | Old code looked for | Result |
|---|---|---|---|
| `GET /chat/conversations` | `{"items": [...]}` | `"conversations"` | `_convs = None` → list/overview broken |
| `GET /chat/conversations/{id}/messages` | `{"items": [...], "next_cursor", "has_more"}` | `"messages"` | messages never rendered |
| `GET /workspaces` | `{"items": [...]}` | `"workspaces"` | Teams tab always empty |
| conversation item unread | field `"unread"` | `"unread_count"` | per-item badges never shown |
| nav badge | items list, no total | `(res.data).get("unread")` | tab badge always 0 |
| message sender | `sender: {id, username, display_name}` | `sender_name`/`sender_id` | sender label always blank |

All fixed via `_items_list()` normalization + `"unread"` field + `sender` brief. **This means Connected chat/teams were non-functional against the real backend before this WP** — the highest-impact fix in the package.

## 3. Implemented functionality

### A. Activity tab — now interactive
- Notifications render as selectable rows (unread = accent dot + bold).
- Selecting a notification opens an inline detail strip: title, category·time meta, body, and action buttons — **Open** (only when metadata yields a valid `Destination`), **Mark read/unread**, **Archive**.
- Actions run through `notification_center` facades on worker threads; success refetches inbox + badge; failure surfaces a status message. No competing store — inbox remains source of truth.
- "Open" calls the existing `_navigate_to` → destinations re-fetched through authenticated services (authorization re-checked; unavailable → `connected.nav_unavailable`/`no_destination` status).
- Opening/selecting marks read (same semantics as the standalone center); unread detection accepts `read`/`read_at`/`is_read`.
- Activity nav tab now shows an unread `•n` badge via `notification_center.unread_count`, refreshed on SSE pings and after actions.

### B. Team-chat entry point — fixed
- `_open_ws_chat` now calls `workspace_service.chat_link(wid)` — the same get-or-create endpoint the standalone Workspaces window uses (`POST /workspaces/{id}/chat` → authoritative `conversation_id`) — then `_open_conv(conv_id)`.
- No id guessing from names; missing id / failed link / absent `conversation_id` → honest status, never a wrong conversation. Viewers are rejected server-side (403) and surfaced as an error status.

### C. Live unread state — fixed
- `_refresh_badges` now performs **one** `chat_service.conversations` fetch that updates: nav badge (Σ `unread`), `self._convs` (per-item unread), and the visible conversation list — previously only the tab counter refreshed and the list went stale.
- Sequence guard (`_conv_seq`) drops stale async responses.
- SSE `chat` events still trigger the refresh; polling fallback untouched; subscriptions cleaned in `_cleanup` (verified by test).

### D. Message ownership — implemented
- `_my_id()` reads the authenticated session user id (`session_manager.get().user.id`); `_is_own_message` compares `sender.id` — **never display names** (tested: a message whose display_name equals yours but sender.id differs is NOT yours).
- Own messages: `OWN_BUBBLE` accent-tinted bubble + "Jij/You" label + lighter sender color. Others unchanged. Deleted tombstones render `connected.msg_deleted`; edited messages get a `· bewerkt/edited` suffix.

### E. Bonus correctness
- `_conv_display_title`: DM conversations (title=null) now show the counterpart's display name/username instead of generic "Gesprek".
- Conversation/workspace/message/doc parsing all normalized — see §2.

## 4. Reuse assessment (standalone capabilities)

| Capability | Reused in 12B? | Path |
|---|---|---|
| `workspace_service.chat_link` | ✅ | same facade as `workspaces_window._open_chat` |
| `notification_center` mark read/unread/archive/inbox/unread_count | ✅ | same facade as `notifications_window` |
| `connected_nav` destination contract | ✅ | 11B module, unchanged |
| `chat_service` conversations/messages/send | ✅ (already) | — |
| Group creation, message edit/delete/react, typing, presence, search, conversation prefs | ❌ deferred | facades exist (`chat_service.*`); porting is WP-12D/12E scope — needs owner decision on depth |
| Workspace create/invite/projects/resources UI | ❌ deferred | `workspace_service.*` + `workspaces_window.py` are the reference; 12D scope |
| `ui.notifications_window` detail/actions UI | partially | logic mirrored in compact inline detail (Connected is not "another full notification app" per scope) |

## 5. Security & permission verification

- No raw HTTP added; all calls via existing facades (shell test asserts no `httpx`/`requests` in module).
- Deep links remain hints → `_navigate_to` re-fetches via services; Share/workspace/conversation authorization enforced server-side. Metadata allowlist unchanged.
- Ownership uses account id only; no display-name trust.
- `chat_link` is get-or-create by design (same as standalone); viewer role rejected by backend.

## 6. Localization

9 new keys added to **working-tree** `locales/{en,nl}.json` (parity 36 `connected.*` keys each, JSON validated): `chat_fallback, you, msg_deleted, msg_edited, recent_notifications, notif_fallback, select_notification, no_destination, action_failed`. Action buttons reuse existing `notif.open_link`/`notif.action.*` keys. **Note:** locale files contain extensive unrelated WIP; these keys are uncommitted like the rest.

## 7. Test results

| Suite | Result |
|---|---|
| `test/test_connected_12b.py` (new, 24 tests) | **24/24** |
| `test_connected_shell.py` + `navigation` + `notif_sse` + `12b` | **70/70** |
| `tools/test_connected.py` | **72/72** |

New coverage: envelope parsing (`{"items"}`/named/bare/garbage), conv title fallback, sender-id extraction + own-message by id (not name), live-unread badge+list merge, stale-seq drop, SSE-event→refresh trigger, team-chat success/missing-id/failed/no-id, activity open-with/without destination, action refresh + failure status, unread variants, dual-stream cleanup. Parity-count assertion updated 27→36 (new keys — count maintenance).

## 8. Known limitations

- Activity detail is a compact inline strip, not the full Notifications window (filters/search/prefs remain there — intentional per scope).
- Message history still capped at last 80 client-side; pagination (`before`/`next_cursor`) is a 12C item.
- Own/other distinction is bubble tint + label; no right-alignment (CTk pack constraints) — deliberate calm choice.
- Group chats, typing, presence, message actions, workspace management remain standalone-only until 12D/12E.
- Toast click→deep-link still packaging-limited (11B).
- Live GUI verification pending (code+unit evidence only; second account still unavailable).

## 9. Files changed (all uncommitted)

- `ui/connected_window.py` — parsing fixes, live unread, activity interactivity, team-chat link, message ownership, `_my_id`, helpers
- `locales/en.json`, `locales/nl.json` — 9 new `connected.*` keys each (within existing WIP)
- `test/test_connected_12b.py` — new
- `test/test_connected_notif_sse.py` — key-count 27→36
- this report

## 10. Git status & WIP preservation

HEAD `a77191a` unchanged; `origin/main` = `7eedca7` (11B commits still local-only). ~537 porcelain entries — all unrelated WIP preserved (Math Studio, Whiteboard, MarwanAI, beta_gate, tr() sweep, open_dialog migration untouched). **No commits, pushes, tags, releases or deploys.**

## 11. Recommended next work package

**WP-Connected-12C — Conversation experience pass:** message pagination (`before`/`next_cursor` already returned), conversation-list empty state, colleague-picker for new chats, and the remaining hardcoded-Dutch i18n sweep in this file. Then **12D** for workspace depth and **12E** for the capability-parity owner decision (group chats, message actions, typing/presence).
