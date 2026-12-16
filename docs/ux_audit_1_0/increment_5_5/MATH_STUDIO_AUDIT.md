# Increment 5.5 — Math Studio Audit

Target: `apps/math_studio.py` (modified WIP, B6-MS9; user
actively editing math_gen_*/whiteboard G0-D5 in parallel).

## Dialog found

`_wb_preview_send` (L2642-~2720): "Naar Whiteboard" transfer
preview — build_lesson_payload → preview_summary → modal
confirm before creating the Whiteboard document. Shows scope,
item/page counts, content kinds, include_answers warning
(DANGER-colored when answers visible), confirm/cancel buttons.

## Current contract behavior (inspected, not modified)

- CTkToplevel + transient + `resizable(False,False)` + grab_set.
- No Escape binding → inert; transfer only via explicit
  confirm button — fail-closed.
- Sits directly on `core.math_whiteboard_transfer` contract —
  payload/spec semantics are feature-critical.

## Classification: PROTECTED-WIP — DEFERRED

Why unsafe: file is modified active WIP; the dialog is the
user-facing gate for whiteboard document creation — a data-
creating operation where Escape-cancel must be proven not to
fire `mwt` delivery paths. The file also contains the user's
in-flight B6-MS9 generation work.

Future safe migration: `open_dialog(modal=True,
escape_closes=True, resizable=False)` — note original sets
resizable(False,False) which is the contract DEFAULT, so the
swap is nearly mechanical once WIP lands. Escape = cancel =
no transfer (fail-closed, safe).
Condition: B6-MS9 math_studio work commits.
