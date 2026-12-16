# Increment 5.5 — Dialog Inventory (final)

## Raw grab_set — complete current inventory (5 sites)

| File:line | Site | Classification |
|---|---|---|
| ui/dialogs.py | contract `_grab` | SHARED CONTRACT — correct |
| ui/command_palette.py:28 | `self.grab_set()` in palette class | INTENTIONAL — modal search palette needs global key capture; class-based, contract refactor unjustified. File is user-modified (M) anyway |
| apps/marwana_chat_parts/lesson_flow.py:354 | `_confirm_tool_request` | PROTECTED WIP (untracked ??) — deferred |
| apps/marwana_chat_parts/providers.py:237 | `_ask_cloud_consent` | PROTECTED WIP (untracked ??) — deferred |
| apps/math_studio.py:2657 | `_wb_preview_send` | PROTECTED WIP (modified M, B6-MS9) — deferred |

## Additional CTkToplevels inside protected WIP (no grab)

- `apps/marwana_chat_parts/dialogs.py:45` picker, `:347` editor
- `apps/marwana_chat_parts/quality.py:236` quality window
- All under untracked `marwana_chat_parts/` → deferred with
  the same WIP gate.

## Contract-adopted surface (from 5.4, re-verified)

14 dialogs across 9 files use `open_dialog` — stable, no
regression (test-enforced).

## App-shell / transient surfaces (correct as-is)

~30 app-window toplevels, toast, tutorials, glass popups,
classroom_timer screen — not dialogs or already correct.
