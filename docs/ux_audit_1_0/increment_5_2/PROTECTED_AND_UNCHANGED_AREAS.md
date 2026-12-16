# Increment 5.2 — Protected & Unchanged Areas

## Protected WIP — inspected read-only, zero modifications

- `apps/math_studio.py` (B6-MS9 profile payload WIP) — its
  `screen.bind("<Escape>")` verified working-by-design
  (CTkToplevel bind); left untouched.
- `apps/marwana_chat.py` + `apps/marwana_chat_parts/*`
  (M6-6 WIP) — search-entry and stop-generation Escape binds
  verified working; left untouched.
- `core/lesson_controller/`, `core/lesson_context/`,
  `core/lesson_orchestrator.py`, `core/presentation_mode.py` —
  not in Escape-binding scope; untouched.
- Whiteboard JS/canvas key handling — outside Tk scope;
  untouched.
- `ui/glass.py`, `ui/design.py` — shared infra; untouched.

## Deliberately unchanged (working or intentional)

- `ui/dialogs.py` contract — `<KeyPress-Escape>` binding is
  correct (equivalent alias); 5.1 doc claim corrected in
  docs, code unchanged.
- `apps/classroom_timer.py`, `ui/boot_controller.py`,
  `ui/command_palette.py` — verified working binds.
- `apps/settings.py` shortcut-capture binds — functional via
  `<Key>` path; redundant `<Escape>` bind harmless, kept to
  avoid churn.
- `apps/terminal.py` — Escape explicitly non-closing by design.
- All `tkinter.messagebox`/`simpledialog` sites — native,
  consistent, out of scope.

## User changes preserved

Concurrent user edits observed during this increment
(`marwana_chat.py` Paste→Control-v, `release_approval_consumption.py`
locking) — not touched, not reverted.
