# Increment 5.3 — Protected & Unchanged Areas

## Protected WIP — zero modifications (test-enforced)

- `apps/math_studio.py` (B6-MS9) — 4 icon buttons inventoried,
  NOT labeled.
- `apps/marwana_chat.py` (M6-6) — 11 icon buttons inventoried,
  NOT labeled.
- `apps/marwana_chat_parts/{attachments,reactions,sessions}.py`
  — 4 icon buttons, NOT labeled.
- `core/lesson_*`, `core/presentation_mode.py`, whiteboard —
  untouched.
- `ui/release_manager_window.py` + `locales` rm.* keys — active
  user workstream (Release Management), untouched; only
  appended a11y.* keys at file end.
- `ui/window_overview.py` drag-handler — user's concurrent WIP
  preserved; only header-button regions edited.

## Deliberately unchanged

- `ui/design.py::icon_button` factory — 1 call site (protected);
  helper approach covers the ad-hoc CTkButton norm instead.
- Calculator keypad, state badges, text-labeled buttons.
- `password_field._EyeToggle` — already keyboard-accessible
  (takefocus + Space/Return); exemplary existing pattern.
- No focus-order, shortcut, or visual changes anywhere.

## Post-WIP follow-up list (documented, not done)

~20 protected icon buttons in marwana_chat/math_studio/
parts — candidates for `a11y.label_icon_button` once user WIP
lands (names sketched in ICON_BUTTON_INVENTORY.md).
