# HW-03 Acceptance Reassessment

Package: `docs/ux_audit_1_0/classroom_manual_acceptance/`
(`MANUAL_ACCEPTANCE_CHECKLIST.md` etc.) — intact, unchanged.

## The 8 tests (structure verified)

1. CLASSROOM HOME — preset activeren, Lesstatus-widget
   idle/active states, restore layout.
2. LESSON LIFECYCLE — voorbereiden→starten→pauzeren→widget
   statusovergangen.
3. (per checklist structure) presentation/focus-mode
   gedrag in lescontext.
4. Math Studio → Whiteboard transfer in les-flow.
5. Classroom notification-gedrag (policy uit 3.6).
6. Config persistentie round-trip.
7. Keyboard/interrupt-scenario's.
8. Restore/cleanup — geen resttoestand na testles.

(Exact per-test detail in the checklist file — not duplicated
here; statuses remain PENDING-USER throughout.)

## Reassessment verdict

- **Still required**: physical GUI interaction — Devin cannot
  drive widgets, take screenshots of live state, or judge
  visual quality. Automated tests CANNOT substitute.
- **No revalidation triggered**: increments 5.1–5.7 touched
  dialogs/startup/a11y naming — none alter classroom
  lifecycle, widget, or notification behavior. The migrated
  dialogs in 5.4 were verified non-classroom-scope.
- **Simplification possible?** Marginal — could pre-stage a
  test lesson + preset, but the checks themselves are already
  minimal. ~30–45 min estimate stands.
- **Does NOT block engineering**: HW-03 is a parallel
  acceptance track, not a dependency for independent work.

## Status: PENDING-USER — unchanged, honestly.
