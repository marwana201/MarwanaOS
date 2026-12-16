# Increment 5.2 — Verified Defects & Classification

## VERIFIED-BROKEN → FIXED (6 sites)

All were `CTkFrame.bind("<Escape>")` on the glass `panel`
returned by `popup_window()` — the bind lands on a focusless
canvas, so Escape-dismiss never fired in real usage.

| File | Site | Fix |
|---|---|---|
| ui/desktop.py | clock/agenda panel | `panel.bind` → `win.bind` |
| ui/quick_settings.py | quick settings drawer | `panel.bind` → `self._win.bind` |
| ui/notification_center.py | notification drawer | `self.panel.bind` → `self._win.bind` |
| ui/recommendation_panel.py | recommendation card | `panel.bind` → `win.bind` |
| ui/start_menu.py | start menu | `self.menu.bind` → `self._win.bind` (search-entry bind kept) |
| ui/window_overview.py | window overview | Escape **+ `<Up>/<Down>/<Return>` nav** — all dead → all moved to `self._win.bind` |

Window Overview bonus fix: arrow-key/Return window switching
was equally dead — now restored via the same toplevel binds.

## WORKING-CORRECTLY (unchanged)

| Site | Why correct |
|---|---|
| classroom_timer.py:172 `screen.bind("<Escape>")` | `screen` IS a CTkToplevel → toplevel bind works |
| math_studio.py:2160 `screen.bind` | same — toplevel bind (also PROTECTED-WIP) |
| boot_controller.py:105 `app.bind("<Escape>", skip, add="+")` | root window = toplevel of all → works |
| command_palette.py:60 `query.bind` | CTkEntry → inner tk.Entry, focused → works |
| start_menu.py:103 `search.bind` | same entry-level pattern |
| marwana_chat.py:299 `search_entry.bind` | entry-level (PROTECTED-WIP) |
| marwana_chat.py:459 `window.bind(shortcuts["stop"])` | CTkToplevel bind → works (PROTECTED-WIP) |
| settings.py:116/163 | `<Key>` capture handles `keysym=="Escape"`; the extra `<Escape>` toplevel bind is redundant but functional |

## INTENTIONAL-APPLICATION-SPECIFIC (unchanged)

- settings.py shortcut capture: Escape = cancel capture —
  distinct meaning, preserved.
- marwana_chat "stop" shortcut: Escape = stop generation —
  application-specific, preserved (protected WIP).
- terminal.py: Escape explicitly documented as NOT closing —
  intentional.

## PROTECTED-WIP (inspected, not modified)

- apps/math_studio.py, apps/marwana_chat.py,
  apps/marwana_chat_parts/* — user WIP (B6-MS9 / M6-6).
- Their Escape bindings verified working-by-design anyway.

## REQUIRES-GUI-VERIFICATION

- Real-device feel of popup Escape-dismiss (6 fixed sites) —
  headless tests prove binding placement, not physical keys.
- Window Overview arrow-key nav restoration — needs one manual
  pass (Win+Tab-style flow).
