# Increment 5.5 — Lesson Flow Audit

Target: `apps/marwana_chat_parts/lesson_flow.py`
(untracked WIP, M6-6).

## Dialog found

`_confirm_tool_request` (L342-~420): G4.6 compact
confirmation dialog for mutating tool actions — shows tool_id,
arguments, permission level; Bevestigen/Annuleren single-use
(broker also binds request_id). Returns bool via `result` dict.

## Current contract behavior (inspected, not modified)

- CTkToplevel + transient + grab_set — modal decision dialog.
- Custom `_raise()` hack: lift + temporary topmost + focus_force
  after 30ms — exists because a modal grab on an obscured
  window blocks all input ("kan niet typen"). This is a REAL
  workaround for a real problem the shared contract's deferred
  grab+focus partially addresses but does NOT fully replicate
  (the topmost-lift is chat-specific stacking behavior).
- No Escape binding → Escape currently does nothing; WM-close
  or Annuleren required. `result["ok"]` stays False on any
  non-confirm path → safe default.

## Classification: PROTECTED-WIP — DEFERRED

Why unsafe: file is untracked active feature work; the dialog
interlocks with the tool-broker request lifecycle
(request_id-bound single-use consent). Migrating now risks
diverging from in-flight M6-6 changes.

Future safe migration: `open_dialog(modal=True,
escape_closes=True, on_escape=lambda: result.update(ok=False)
or True)` — Escape = Annuleren semantics; must preserve the
`_raise()` stacking behavior or fold it into the contract.
Condition: M6-6 lesson_flow lands/commits.
