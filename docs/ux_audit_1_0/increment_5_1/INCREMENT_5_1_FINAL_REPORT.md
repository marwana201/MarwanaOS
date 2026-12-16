# Increment 5.1 — Final Report

## Objective

Address F-07-rest: establish a reliable reusable dialog
contract and begin per-app modal consistency — incrementally,
preserving WIP and app-specific behavior.

## Delivered

1. **Revalidated inventory**: 68 `CTkToplevel(` call sites /
   42 files (corrects the ~89/~50 baseline estimate).
2. **Shared contract** `ui/dialogs.py`: `open_dialog` +
   `confirm_dialog` — ownership/transient, explicit modality,
   guaranteed grab release on all destroy paths, Escape
   close-as-cancel with unsaved-work guard hook, idempotent
   cleanup, parent-destroy safety.
3. **Key defect discovered + fixed at contract level**:
   `<Escape>` bindings on CTkToplevel are silently dead;
   `<KeyPress-Escape>` is required. Contract binds correctly.
4. **Migration**: `ui/owner_console.py::_confirm_dialog` —
   the shared destructive-confirm pattern — now on the
   contract. Escape=cancel, grab/focus/cleanup guaranteed.
5. **Tests**: 8/8 contract tests green (headless Tk).
6. **Docs**: this package (11 docs) + register updates.

## Honest status of F-07-rest

**PARTIALLY RESOLVED.** The contract is real and tested; one
dialog migrated; the remaining ~67 sites are classified but
mostly correct-by-design (app shells, modeless surfaces,
native messageboxes) or protected WIP. The highest-value
remaining defect is the dead-`<Escape>`-binding class —
recommended as the next focused sweep.

## Not done (by design)

- No mass migration of 68 dialogs.
- No protected-WIP files touched (math_studio B6-MS9,
  marwana_chat M6-6, lesson/*).
- No release/freeze/RC. No GUI/visual claims.

## Next highest-value step

**Increment 5.2 candidate**: dead-Escape sweep — find all
`bind("<Escape>"` / `<Escape>` handlers on CTk widgets, convert
to `<KeyPress-Escape>` or migrate to `open_dialog`. Small,
mechanical, high-certainty UX fix.

## User action required

- HW-03 classroom acceptance (8 tests, PENDING-USER) — still
  the only acceptance gate.
- Optional: manual check of owner-console confirm Escape
  behavior (GUI_VERIFICATION.md).
