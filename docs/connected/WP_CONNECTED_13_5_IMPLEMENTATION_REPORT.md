# WP-Connected-13.5 · Notification Center Escape Hatch — Implementation Report

**Status:** implemented, uncommitted · **HEAD:** `1c6f1d5` (WP-13.4)
**Branch:** `main` · `origin/main` `7eedca7` (unchanged)

## Baseline

Blueprint §6 WP-13.5 (size S): Activity stays a triage surface; the full
Notifications window keeps archive-all/preferences. No second inbox
paradigm (§5 item 5).

## Implemented

- `ui/connected_window.py::_render_activity` — compact "Open
  notification center" button at the bottom-right of the Activity card
  (accent outline, consistent with the calm Connected language).
- `ui/connected_window.py::_open_notification_center` — lazy-imports
  `ui.notifications_window.open_notifications_window` and opens it with
  `self.app or self.window.master` (same fallback pattern as 13.3 deep
  links). Failure → `connected.action_failed` status, never a crash.
- Boundary documented in the method docstring and inline comment.
- +1 locale key `connected.open_notif_center` ("Open notification
  center" / "Meldingenoverzicht openen") — en/nl parity maintained.

## Explicitly NOT implemented (per blueprint)

Archive-all, mark-all-read, preferences, filtering — all remain
exclusively in the standalone Notifications window. Connected's Activity
tab keeps only triage: list, select→mark-read, deep links.

## Files changed

| File | Change |
|---|---|
| `ui/connected_window.py` | +button in `_render_activity`, +`_open_notification_center` |
| `locales/en.json`, `locales/nl.json` | +1 key each |
| `test/test_connected_13_5.py` | new — 5 tests |
| this report | new |

Zero backend changes; `chat_window.py`/`workspaces_window.py` untouched.

## Tests

- `test_connected_13_5.py`: **5/5** — opens with `app`, falls back to
  `window.master`, failure→status, boundary assertion (delegates to the
  standalone window), locale key presence.
- Regression: `test_connected_12b` + `test_connected_navigation` +
  13.5 = **50/50**; focused connected selection previously 172 passed
  with only the two known parallel-WIP `notif_sse` failures.

## Limitations

- Widget-level button placement verified by code review only (headless
  constraint, same as prior WPs); the handler itself is unit-tested.
- The standalone Notifications window opens as a separate top-level
  window — intentional per blueprint (escape hatch, not embedding).

## Next

WP-Connected-13 program complete after this WP (13.1–13.5 all
implemented). Remaining: Connected 13 integration audit, then Priority-2
Unified Experience inventory per the master roadmap update.
