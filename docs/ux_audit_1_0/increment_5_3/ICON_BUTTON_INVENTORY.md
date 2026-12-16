# Increment 5.3 — Icon-Button Inventory (revalidated)

Search: `CTkButton` with ≤3-char `text=` (glyph-only) across
`ui/`, `apps/`. Exact count this increment: **~35 sites in
~20 files**. Calculator `=`/`C` keys excluded (labeled by
position/context, not icon metaphors). Decorative imagery
excluded.

## Classification

| Class | Count | Files |
|---|---|---|
| PROTECTED-WIP | ~20 | marwana_chat (⚙ ☑ ✕ ⌨ ⋯ ☆ ↑ ↓ fx ☁ — 11 sites), math_studio (⋯ → ↻ ✕ — 4), marwana_chat_parts (‹ › ✕ ★ — 4) |
| ALREADY-ACCESSIBLE | ~3 | buttons with text labels adjacent ("OPENEN","WIJZIG" rows) |
| MISSING-NAME → FIXED | 12 | see IMPLEMENTATION_LOG |
| TOOLTIP-ONLY / PLATFORM-LIMITED | remainder | no UIA mechanism exists (see PLATFORM_CAPABILITY) |

## Fixed sites (12)

| File | Glyph | Action | Name key |
|---|---|---|---|
| ui/desktop.py | ✕ | close agenda/clock panel | a11y.close |
| ui/desktop_editor.py | ✕ | close widget library | a11y.close |
| ui/desktop_widgets.py | ✕ | remove widget from desktop | a11y.remove_widget |
| ui/quick_settings.py | ✕ | close quick settings | a11y.close |
| ui/window_overview.py ×2 | ✕ | close window overview | a11y.close |
| ui/notification_center.py | ✕ | close drawer | a11y.close |
| ui/notification_center.py | ✕ | dismiss notification card | a11y.dismiss_notification |
| ui/tutorials/guide_panel.py | ◀ | previous tutorial step | a11y.prev_step |
| apps/teacher_workspace.py | ? | show keyboard shortcuts | a11y.shortcuts |
| apps/teaching_library.py | ★/☆ | toggle favorite | a11y.favorite |
| apps/teaching_library.py | × | remove record | a11y.remove_item |

## Not migrated (documented)

- `ui/desktop.py` lesson badge `◈` — state badge on a labeled
  button, not icon-only control.
- All protected-WIP glyphs — listed for a post-WIP pass.
- `apps/calculator.py` — calculator keypad semantics.
