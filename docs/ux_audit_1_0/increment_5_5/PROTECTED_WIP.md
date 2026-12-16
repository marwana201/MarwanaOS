# Increment 5.5 — Protected WIP

## Status at audit time (git evidence)

- `apps/marwana_chat_parts/` — **untracked (??)**: entirely
  new, actively developed (M6-6). Contains lesson_flow,
  providers, dialogs, quality + more.
- `apps/math_studio.py` — **modified (M)**: B6-MS9 active.
- `ui/command_palette.py` — **modified (M)**: user-touched;
  grab intentional regardless.
- Parallel user work observed: core/math_gen_ai.py,
  core/math_gen_engine.py, tools/test_math_gen*,
  ui/chat_formatting.py, whiteboard/app/src/math/* (G0-D5).

## Actions taken

- Read-only inspection of the 3 grab dialogs (required by
  spec §5 audit).
- ZERO modifications to any protected file.
- Deferred sites + migration conditions documented in
  LESSON_FLOW_AUDIT / PROVIDER_DIALOG_AUDIT /
  MATH_STUDIO_AUDIT.

## Post-WIP backlog (ready to execute later)

1. lesson_flow `_confirm_tool_request` → open_dialog modal +
   Escape=Annuleren; preserve `_raise()` stacking or fold
   into contract.
2. providers `_ask_cloud_consent` → open_dialog modal +
   Escape=deny; preserve remember-checkbox path.
3. math_studio `_wb_preview_send` → open_dialog modal,
   resizable default already matches; Escape=cancel.
4. marwana_chat_parts dialogs.py picker/editor +
   quality.py window → classify then migrate.
