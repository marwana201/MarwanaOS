# WP-Connected-12B — Selective Local Commit Report

**Date:** 2026-07-24 · **Branch:** `main` · **Result:** 1 local commit, no push

## Commit

| Hash | Message | Files | Diff |
|---|---|---|---|
| `b9e4199` | `feat(connected): actionable activity, team chat and live unread` | 6 | +845/−91 |

`main` history: `b9e4199` → `a77191a` → `dbeab6f` → `7eedca7` (= `origin/main`).

## Files & hunks included

- **`ui/connected_window.py`** (+340/−88 staged) — crafted per-hunk patch; 15 of 31 working-tree hunks staged. Included: `connected_nav` import, `OWN_BUBBLE`, `_items_list`/`_conv_display_title`/`_message_sender_id`/`_is_own_message` helpers, `_activity_selected_id`/`_conv_seq` attrs, `_on_notif_event`→`_load_activity`, `_convs_done`/`_docs_done`/`_ws_done` envelope fixes, `_refresh_badges`+`_refresh_activity_badge` live-unread rewrite, overview+list unread/title fixes, `_conv_title`, `_reload_messages` parsing, `_my_id`+own/other `_render_message`, `_open_ws_chat` chat_link, full Activity interactive rewrite.
- **`locales/en.json` / `nl.json`** — crafted tail patch: exactly the 9 new `connected.*` keys each (chat_fallback, you, msg_deleted, msg_edited, recent_notifications, notif_fallback, select_notification, no_destination, action_failed). Staged JSON validated; 36 `connected.*` keys per locale, en/nl parity.
- **`test/test_connected_12b.py`** — new, 24 tests.
- **`test/test_connected_notif_sse.py`** — parity count 27→36 (new keys).
- **`docs/connected/WP_CONNECTED_12B_IMPLEMENTATION_REPORT.md`** — new.

## Excluded (verified absent from staged diff)

- `beta_gate` import/call in `open_connected_window` — remains uncommitted (confirmed: still in `git diff`).
- Entire `tr()` i18n sweep hunks (~16 hunks: header labels, quick actions, dialogs, teams, org, colleague search) — remain uncommitted.
- `ui/toast.py`, `tools/test_toast_shutdown.py`, `ui/dialogs.py` open_dialog migration — untouched.
- Math Studio, Whiteboard, Math Animations, MarwanAI and all other WIP — untouched.

Staged `connected_window.py` blob compile-verified; `git diff --cached` reviewed — zero `beta_gate`/`open_dialog`/`_later`/unrelated `tr()` hunks.

## Tests

Run against the working tree (identical to staged content for all committed files):
- `test_connected_12b.py` **24/24** · shell+navigation+notif_sse+12b **70/70** · `tools/test_connected.py` **72/72**.

## Final state

- HEAD = `b9e4199` on `main`; `origin/main` = `7eedca7` — **nothing pushed or fetched**.
- 537 porcelain entries remain — all unrelated WIP preserved (locale files still carry their large uncommitted WIP; `connected_window.py` still carries beta_gate + tr() sweep).
- **No push, fetch, deploy, tag, release, amend, reset, clean, stash or revert performed.**
