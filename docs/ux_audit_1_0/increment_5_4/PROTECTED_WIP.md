# Increment 5.4 — Protected WIP

## Untouched (verified)

- `apps/math_studio.py` (B6-MS9) — its `grab_set` at L2640
  remains; excluded via ALLOWED_GRAB in tests.
- `apps/marwana_chat.py` + `apps/marwana_chat_parts/*`
  (M6-6) — lesson_flow.py:354, providers.py:237 grab_set
  remain; excluded via ALLOWED_GRAB.
- `ui/release_manager_window.py` + rm.* locale keys — active
  user workstream; not a dialog-migration target.
- `apps/display_guard.py` — Display Guard WIP; its internal
  toplevel untouched.
- Whiteboard (M6-5/G0-D5 active JS work observed in user
  actions) — untouched.
- `core/lesson_*`, `core/presentation_mode.py` — untouched.
- `ui/command_palette.py` — intentional modal palette grab;
  documented, not migrated (class-based, contract refactor
  unjustified).

## User concurrent edits observed & preserved

- `core/math_gen_ai.py`, `core/math_gen_engine.py`,
  `tools/test_math_gen3.py`, `tools/test_math_generator.py`,
  `ui/chat_formatting.py` (MARWANA_MATH_RENDER env),
  `whiteboard/app/src/math/*` (G0-D5 lineThrough/circle3pts) —
  all user WIP, zero interference.

## Test enforcement

`test_dialog_consistency_54.py::test_raw_grab_set_only_in_allowed_files`
scans ALL ui/+apps/ py files — any NEW raw grab_set outside
the allowlist fails the suite.
