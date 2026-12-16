# Increment 5.5 — Open Issues

## F-07-rest: RESOLVED within safe scope

- Contract exists, tested, adopted on all safe surfaces.
- Remaining raw grab_set = contract + intentional palette +
  3 protected-WIP consent/confirm dialogs — all documented
  with migration conditions. **No confirmed defects remain.**
- Post-WIP backlog of 4 items ready (PROTECTED_WIP.md).

## Carried open findings

- HW-03: 8 classroom tests PENDING-USER (unchanged gate).
- F-03 startup: PENDING-MEASUREMENT.
- F-13: platform-limited; 5.3 naming layer in place.
- F-10 whiteboard memory: ACCEPTED-LIMITATION.
- tutorial.guide.* missing locale keys (5.3).
- Post-WIP icon-button sweep (~20 controls in same WIP dirs).
- test_config_persistence.py pre-existing failure.

## Dialog-consistency residual risk

Low. The only dialogs without Escape-cancel are the 3
protected consent/confirm dialogs — all fail-CLOSED today
(Escape inert ≠ grant/confirm), so the gap is consistency,
not safety.
