# Increment 5.3 — Open Findings

## F-13 status: STILL OPEN — platform-limited (improved, not resolved)

This increment delivered the application-level layer:
meaningful names + tooltips + locale coverage + tests. It did
NOT and CANNOT deliver screen-reader announcements on the
current CustomTkinter/Tkinter stack. F-13 must not be marked
resolved.

## Open items

| Item | Owner | Notes |
|---|---|---|
| ~20 protected icon buttons | post-WIP pass | marwana_chat/math_studio/parts — names ready in inventory |
| `tutorial.guide.next/pause` missing locale keys | small fix | pre-existing; renders fallback text today |
| Tab-order / focus-ring audit | future increment | framework-limited; needs design decision |
| UIA bridge evaluation | future decision | only if screen-reader support becomes a 1.0 requirement — likely requires framework change |
| Tooltip GUI verification | PENDING-USER | ~5 min hover check |
| Classroom acceptance HW-03 | PENDING-USER | unchanged gate |

## Remaining icon-button surface

After this increment: 12 labeled, ~20 protected pending,
~3 already-adequate. The unlabeled remainder is almost
entirely protected WIP — the sweep is ~85% complete for
non-protected code.
