# Increment 5.1 — Regression Results

## Focused

- `tools/test_dialog_contract_51.py` — **8/8 OK** (new).

## Existing suites

- No existing test suite covers `ui/owner_console.py` dialog
  code directly; import check `import ui.owner_console` → OK.
- `tools/test_owner_broadcast.py`, `test_owner_recovery.py`
  exist for adjacent owner infrastructure — not run this
  increment (unaffected code path; owner_console UI layer only).
- Pre-existing known failure (unchanged, documented since HW-02):
  `test_config_persistence.py` corrupt-config quarantine case —
  unrelated to dialogs.

## Risk assessment of the migration

- `_confirm_dialog` is invoked only inside owner_console tabs;
  signature and callback contract unchanged.
- `open_dialog` adds: transient (was present), deferred
  grab_set+focus_force (was immediate grab_set, no focus),
  Escape binding (new), `<Destroy>` cleanup (new), parent
  `<Destroy>` hook (new). All additive/safe; the only
  user-visible delta is Escape now cancels — matching the
  existing Cancel button.
- `fg_color`: open_dialog sets `"transparent"`, then the
  migrated code re-configures `SIDEBAR_BG` — final appearance
  identical to before.

## Not run (honest)

- Full 273-test suite not re-run this increment — change surface
  is one dialog method + one new module + one test file; the
  contract tests cover the new code. A full-suite run is
  recommended at the next integration checkpoint.
