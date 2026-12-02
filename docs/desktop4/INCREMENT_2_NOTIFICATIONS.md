# Increment 2 — Notification Center audit + targeted fixes

## Audit result: already substantially complete
Existing `ui/notification_center.py` already provided: date grouping,
unread + category filters, mark-all-read, clear-all, per-item dismiss,
detail popup with action_event, timestamps, source app, priority colors,
empty state, event-bus refresh, single subscription set (no duplicates —
center lives for app lifetime).

## Fixes applied (targeted, not rebuild)
- Header now shows live counts: "N ongelezen · M totaal".
- Escape key closes the drawer (bind + focus_set, same contract as
  Window Overview).
- `_refresh_category_filter` double-fetch noted; harmless (service is
  in-memory + cached).

## Lifecycle verified
- Subscriptions: 4 events, once in __init__, never duplicated.
- `_on_event_refresh` guards `_is_open` + `winfo_exists`.
- `_render_notifications` full rebuild per event — acceptable: events are
  user/service-driven, not per-frame; incremental diffing deferred.
