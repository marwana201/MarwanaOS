# Increment 5.4 — Open Issues

## F-07-rest status: SUBSTANTIALLY RESOLVED (verification pending)

- ✅ Shared contract exists, tested, adopted.
- ✅ owner_accounts: all 5 dialogs migrated.
- ✅ All non-protected dialog surfaces migrated (14 total).
- ✅ Raw grab_set confined to contract + intentional palette +
  protected WIP.
- ⏳ GUI verification of migrated flows — PENDING-USER.
- ⏳ Protected-WIP dialogs (lesson_flow, providers, math_studio)
  — migrate after user work lands.

## Remaining dialog surface (classified, intentionally left)

| Item | Disposition |
|---|---|
| command_palette grab | intentional modal; contract refactor unjustified |
| classroom_timer screen | already correct (toplevel Escape) |
| toast/tutorial toplevels | transient by design |
| ~30 app-shell toplevels | windows, not dialogs |
| display_guard internal win | protected WIP |

## Other open findings (carried)

- HW-03: 8 classroom tests PENDING-USER — unchanged; no
  classroom component touched this increment.
- F-13: platform-limited; 5.3 naming layer in place.
- F-03 startup: PENDING-MEASUREMENT (frozen exe).
- tutorial.guide.* missing locale keys (5.3 finding).
- Post-WIP icon-button sweep (~20 controls).
- `test_config_persistence.py` pre-existing failure.

## Dialog contract possible future hardening

- Dedup/singleton policy for repeated dialog opens (currently
  caller-owned).
- Explicit focus-restore assertion test.
