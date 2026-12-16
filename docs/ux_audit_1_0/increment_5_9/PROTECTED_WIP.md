# Protected WIP

## Untouched (verified)

- `apps/math_studio.py` (B6-MS9) — user actively editing.
- `apps/marwana_chat.py`, `apps/marwana_chat_parts/` (M6-6,
  untracked) — active.
- `core/math_gen*.py`, `core/math_generator.py` — user WIP
  (MS14 patterns observed in diffs).
- `apps/display_guard.py` — modified WIP; its 3 FAINT text
  sites explicitly deferred.
- `lesson/*`, whiteboard — untouched.
- `ui/command_palette.py` — user-modified; untouched.

## Touched files — WIP-safety rationale

- `apps/settings.py` (M in git): diff reviewed — changes are
  OUR earlier increment work (design tokens, tutorial tags),
  not conflicting user WIP. Edits were mechanical
  (FAINT→FAINT_TEXT ×10, one tuple element, one import name).
- `core/config.py`, `ui/motion.py`, `ui/design.py`,
  `locales/*` — shared infra, no conflicting user edits seen.

## Locale test exclusion

`marwana_chat_parts/` excluded from T()-resolution scan —
protected; its keys get audited when the WIP lands.
