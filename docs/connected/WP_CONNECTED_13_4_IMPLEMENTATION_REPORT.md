# WP-Connected-13.4 · Conversation Search & Filtering — Implementation Report

**Status:** implemented, uncommitted · **HEAD at start:** `07d4e10`
**Branch:** `main` · `origin/main` `7eedca7` (unchanged)

## 1. Repository baseline

- HEAD `07d4e10` (WP-13.3 deep links). 6 unpushed local commits.
- ~550 working-tree entries of parallel WIP (MarwanAI web R4f, chat_window
  refactor, tr() i18n sweep, locale churn, etc.) — all preserved untouched.
- This package touches only `ui/connected_common.py`,
  `ui/connected_chat.py`, `locales/{en,nl}.json` (5 keys each),
  `test/test_connected_13_4.py` (new), this report.

## 2. Search-contract findings

- `core.connected.chat.ChatService.conversations()` → `GET /chat/conversations`
  returns the **full** membership list (no pagination) with fields:
  `id, type, title, other_user{display_name,username,...}, member_count,
  unread, pinned, muted, archived, last_message{preview,...}, ...`
  (`backend/services/chat_service.py::list_conversations`).
- `ChatService.search(q)` → `chat_search` is **message-content** search,
  not conversation search. There is **no server-side conversation-search
  endpoint** — none was invented.
- Conclusion: conversation-list search is **client-side over the full
  loaded list**, identical in scope to standalone `chat_window.py`'s
  `search_var` filter (title + counterpart username). Connected extends
  the haystack with `display_name` and `last_message.preview`.

## 3. Implemented

### Search (`ui/connected_chat.py` + `connected_common.py`)

- Search entry in the conversations sidebar (placeholder reuses
  `chat.search.placeholder` = "Filter conversations…"), `StringVar` trace
  → live `render_list()`, `✕` clear button, `<Escape>` clears,
  `text_limits.guard_paste(..., "search")` parity with standalone.
- Haystack (`_conv_search_text`): display title (explicit title or DM
  counterpart name via `_conv_display_title`), `other_user.display_name`,
  `other_user.username`, `last_message.preview` — all case-folded.
- Matching is substring + case-insensitive; query AND filter compose.

### Filters

- Four compact chips above the list: **All / Unread / Direct / Group**
  (`connected.conv_filter_*`), single-select, accent-highlighted active
  chip, `_set_conv_filter()` restyles + repaints.
- `_conv_filter_match`: `unread` → `_conv_unread(c) > 0` (tolerates both
  `unread` and `unread_count` spellings); `direct`/`group` → `type`.

### Preserved behavior

- Unread badges (`•n`) and active-conversation marker (`●`/accent row)
  unchanged — filtering only hides rows; `_open_conv`, selection,
  `conv_id`, message pane untouched. An open conversation stays open even
  if it no longer matches the filter.
- Empty states: no conversations → `connected.no_chats_yet`; conversations
  exist but none match → new `connected.conv_no_results`.
- Ordering preserved (backend pinned-first/activity order kept by
  `_filter_conversations` returning matches in input order).

## 4. Client-side vs server-side scope

Client-side only, over the complete `/chat/conversations` payload — not a
paginated window, so no conversations are silently unsearchable. Limitation:
**group member names are not searchable** — the list payload carries only
`member_count`; matching them would need a per-conversation members fetch
(rejected as too heavy). Documented in `_conv_search_text` docstring.

## 5. Files changed

| File | Change |
|---|---|
| `ui/connected_common.py` | +`CONV_FILTERS`, `_conv_unread`, `_conv_search_text`, `_conv_filter_match`, `_filter_conversations` (pure, Tk-free) |
| `ui/connected_chat.py` | search row + filter chips in `build()`; `_set_conv_filter`/`_clear_conv_search`; `render_list` filters; `_conv_filter`/`conv_search_var` init in `__set_conv_filter` state in `__init__` |
| `locales/en.json`, `locales/nl.json` | +5 keys each (`connected.conv_filter_{all,direct,group,unread}`, `connected.conv_no_results`) |
| `test/test_connected_13_4.py` | new — 22 tests |
| `docs/connected/WP_CONNECTED_13_4_IMPLEMENTATION_REPORT.md` | this file |

`ui/chat_window.py`, `ui/workspaces_window.py`, `ui/connected_window.py`,
backend: **zero changes**.

## 6. Tests

- New `test_connected_13_4.py`: **22/22** — search by name/username/
  preview, case-insensitivity, empty query, no-results, each filter,
  combined query+filter, unknown filter, unread-count spellings, 500-item
  list, non-dict/None inputs, pane state methods, i18n key presence +
  full `connected.*` en/nl parity.
- Focused regression: `test_connected_13_{1,2,3,4}` + navigation =
  **103/103**.
- Connected/chat/workspaces pytest selection: **172 passed, 2 failed** —
  the same two pre-existing `test_connected_notif_sse` failures caused by
  uncommitted parallel-WIP locale drift (working locales now 108
  `connected.*` keys; working `connected_window.py` references
  `connected.doc_fallback`, not yet defined). Verified unrelated to 13.4:
  committed state has neither issue.
- i18n tools tests (`test_i18n_foundation`, `test_desktop4_i18n`,
  `test_tutorial_i18n`): **30/30 OK**. Full `tools/run_tests.py` was
  attempted; it aborted mid-run on a transient `WinError 5` subprocess
  spawn failure at `test_chat_formatting.py` (OneDrive/AV flake — the
  file passes standalone). Unrelated to this change; no Connected code
  is covered by tools tests.

## 7. Localization parity

5 new `connected.*` keys in both locales; working-tree `connected.*`
parity verified equal (108/108). Reused `chat.search.placeholder` for the
entry placeholder — no duplicate key.

## 8. Security / permissions

No backend calls added; filtering is presentation-only over data the user
is already authorized to receive. No permission rules touched.

## 9. Limitations

- Client-side scope = loaded conversation list (which is the complete
  list — no pagination exists for conversations).
- Group member names not searchable (payload limitation, above).
- Message-content search remains the standalone Chat "Search" dialog's
  job (`chat.search.msgs`); not duplicated into Connected (D2 deferral
  of in-conversation search stands).
- Widget rendering not exercised headless (same documented constraint as
  13.1–13.3); filter logic is fully unit-tested via pure helpers.

## 10. Recommended next step

WP-Connected-13.5 (notification escape hatch) per blueprint, or a
selective commit authorization for 13.4.
