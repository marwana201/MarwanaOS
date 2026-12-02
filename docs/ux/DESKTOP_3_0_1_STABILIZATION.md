# Desktop 3.0.1 — Stabilization & Right-Click Repair

Date: 2026-11-27

## Milestone A — Root cause (confirmed by code path analysis)

**Root cause: event interception by the widget layer.**

`DesktopSurface.layer` is a `CTkFrame` placed over the entire desktop
(`relwidth=1`, height = frame − 58px taskbar). CustomTkinter's
`fg_color="transparent"` is *not* real transparency — the frame still
receives every mouse event in that area.

The Button-3 bindings added in Phase 4.5/3.0 were attached to
`desktop.frame` and `wallpaper_label`. Tk bindings do **not** propagate
to parents, so right-clicks landing on `layer` (≈95% of the desktop)
or on widget frames never reached the handler. Result: dead
right-click — defect class **A (event not received by bound widget)**.

Secondary gap: widget content children (labels/buttons) had no
Button-3 binding at all, and agenda/notification ticks recreate
children every 30–60s, which would have re-broken any naive fix.

## Repair implemented (smallest robust fix)

1. `DesktopSurface.__init__`: `layer.bind("<Button-3>")` →
   `desktop._desktop_context_menu(event, force=True)`.
2. `WidgetFrame._bind_context()`: recursive Button-3 bind on the
   widget frame + all descendants; re-run after agenda/notification
   content rebuilds. Normal mode → desktop menu; edit mode → widget
   menu (`_widget_menu`: config/remove/info).
3. `_desktop_context_menu(event, force=False)`: `force` bypasses the
   widget-identity guard for explicitly-bound surfaces; original
   frame/wallpaper guard preserved for direct binds.
4. Menu dedup/lifecycle unchanged (tk_popup + Deactivate-destroy).

## Milestone B — Alternative access routes

Command Palette `_actions()` gained `_desktop_actions()` (only when
the surface exists — graceful fallback):

- ⠿ Bureaublad aanpassen → `surface.enter_edit()`
- ＋ Desktop-widget toevoegen → edit mode + library panel open
- ↺ Standaard bureaubladherstel → `surface.restore_default()`
- ◐ Desktop-personalisatie → `_open_settings()`

All routes use the same `DesktopSurface`/`DesktopEditor` — no
duplicate editor.

## Engine audit (Part 2) — verified, no rebuild needed

- Registry/WidgetDef contract, duplicate-id protection: OK.
- Fraction coordinates + px clamping + edge clamp: OK.
- `validate_layout` on untrusted data: 9/9 headless tests PASS.
- Persistence via atomic `save_config`; cancel = snapshot restore;
  reset = `default_layout()`.
- Single shared 1s tick; per-widget intervals (1s/5s/30s/60s);
  debounce 150ms on Configure reflow; no per-widget timers.
- Edit-mode enter/exit idempotent; children disabled during edit.

## Tests

`tools/test_desktop_layout.py` — 9/9 PASS (unchanged, still green).
compileall clean on all touched files.
GUI mouse verification: **not possible here** — see
DESKTOP_3_FINAL_VISUAL_VERIFICATION checklist.
