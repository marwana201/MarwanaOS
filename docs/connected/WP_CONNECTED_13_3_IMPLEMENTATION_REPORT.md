# WP-Connected-13.3 · Implementation Report — Symmetric Deep Links

## 1. Baseline and integrity

- Branch `main`, HEAD `eef8b3f` (WP-13.2 commit), `origin/main`
  `7eedca7` — 5 local commits ahead, none pushed.
- 542 porcelain entries at start; all parallel WIP preserved. No
  staging, commits, pushes or deploys in this package.

## 2. Architecture

The typed navigation contract already existed and needed **no
changes**:

- `core/connected/navigation.py` — `Destination` (validated kind+id),
  `parse_destination`, `destination_from_metadata`,
  `find_connected_window` (controller back-reference, never title),
  `activate_connected(app, dest)`.
- `activate_connected` already implements the required lifecycle:
  reuse the live Connected window (lift + focus + `_navigate_to`), or
  open a new one via `open_connected_window(app, navigate_to=dest)`.
  Reuse was already unit-tested in `test_connected_navigation.py`.
- Connected's `_navigate_to` re-fetches every destination through the
  authenticated service layer — permissions are re-checked on arrival;
  deleted/inaccessible targets surface as `connected.nav_unavailable`.

This package only adds the two missing **entry points** — no second
routing system, no contract changes, no backend changes.

## 3. Implemented entry points

### Standalone Chat (`ui/chat_window.py`)

- New compact "Open in Connected" button in the conversation header
  (`conv_header`), rightmost position, visible whenever a conversation
  is open — contextually tied to `active_id`, not a global action.
- `_open_in_connected()`: `parse_destination("conversation", active_id)`
  → `activate_connected(app, dest)`; `app` falls back to
  `window.master`. Invalid ids are rejected before activation and show
  `connected.nav_unavailable`.
- All standalone Chat functionality untouched — the button is additive
  in the header row only.

### Standalone Workspaces (`ui/workspaces_window.py`)

- New "Open in Connected" button inside `_head()` — present on every
  workspace detail tab (overview/members/projects/resources/activity/
  settings), consistent rightmost position, shown only when a
  workspace is selected.
- `_open_in_connected()`: `parse_destination("workspace", current.id)`
  → `activate_connected(app, dest)`; invalid selection shows
  `connected.nav_unavailable` on the status label.
- Opens the WP-13.2 workspace home (Teams pane `select_workspace`).

## 4. Lifecycle findings (verified by tests)

- Existing Connected window is reused — `find_connected_window`
  matches on `_connected_controller`, lifts + focuses, calls
  `_navigate_to`; no duplicate window, no duplicate subscriptions
  (the reused controller's single SSE/polling subscriptions persist).
- New window receives `navigate_to=dest` → `_pending_nav` →
  `_navigate_to` after `_start()` — auth gate runs first, navigation
  after.
- Repeated activation navigates the same window each time (tested
  c1→c2→c3).
- Destroyed windows are skipped (`winfo_exists` guard) → a fresh
  window opens instead.
- Session expiry/authorization: Connected re-fetches via service
  facades on arrival; failures surface as status text, never bypass.

## 5. Files changed

- `ui/chat_window.py` — header button + `_open_in_connected` (+~30)
- `ui/workspaces_window.py` — `_head` button + `_open_in_connected`
  (+~25). **Note:** this file also carries pre-existing parallel WIP
  (destroy-safety `_on_widget_destroy`/`_deliver`, uncommitted) — the
  13.3 additions are separate hunks.
- `locales/en.json`, `locales/nl.json` — +1 key `connected.open_in`
  ("Open in Connected" / "Openen in Connected") → 75 `connected.*`
  keys, parity verified.
- `test/test_connected_13_3.py` — **new**, 13 tests.
- `test/test_connected_notif_sse.py` — count 74→75.

## 6. Tests and results

`test_connected_13_3.py` — **13/13**:

- Chat → Connected: destination kind/id, no-active no-call, invalid
  id rejected + status, app fallback to `window.master`.
- Workspaces → Connected: same matrix for `workspace` kind.
- Reuse/pending-nav: existing window reuse + navigate, new window
  `navigate_to` kwarg, repeated activation, destroyed-window skip.

Regression: `pytest test/` — **169 passed**; `tools/test_connected.py`
— **72/72** (one flaky realtime timing test failed once under load,
passed on re-run; unrelated to UI-only changes).

Navigation contract itself remains covered by
`test_connected_navigation.py` (22 tests, all passing).

## 7. Standalone regression

- `chat_window.py`: additive header button + one method; no existing
  code paths modified. Chat tool suites unaffected (no chat_window
  imports in tools tests; pytest suite green).
- `workspaces_window.py`: additive `_head` button + one method;
  pre-existing WIP hunks preserved untouched.

## 8. Localization parity

75 `connected.*` keys in both locales — verified equal by the
parity test. Both entry points use the shared `connected.open_in`
key through each window's existing `T()` helper.

## 9. Security

- No new endpoints, no raw HTTP — navigation is a UI hint only.
- Destination ids validated by `parse_destination` (`_ID_RE`) before
  activation.
- Connected re-authorizes on arrival through service facades; a
  deleted/inaccessible conversation or workspace surfaces
  `connected.nav_unavailable`, never silent wrong-navigation.
- No permission logic duplicated in the standalone windows.

## 10. Remaining limitations

- Live two-window verification not performed (headless constraint) —
  reuse/pending-nav verified via mocks against the real
  `OPEN_WINDOWS` registry and `open_connected_window` signature.
- "Open in Connected" for a *specific* document inside Chat message
  share_refs and for notification destinations from standalone windows
  is not wired (notifications already deep-link via 11B; document
  share cards could gain the same treatment in a future package).
- Colleague destination kind remains informational (no UI consumer).

## 11. Recommended next step

Roadmap 13.4 (conversation-list search/filter inside
`ConversationPane`) or 13.5 (notification-center escape hatch) —
both small. The Connected surface is now functionally complete for
1.0.0 messaging + workspace home; remaining blueprint items are
polish.
