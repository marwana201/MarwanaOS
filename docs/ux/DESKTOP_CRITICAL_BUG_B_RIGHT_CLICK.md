# Critical Bug B — Right-click still dead

Date: 2026-11-27 · Status: FIXED (two compounding causes)

## Root causes (both had to be fixed)

1. **Bug A cascade**: the layer's `place(height=)` raised before
   `layer.bind("<Button-3>")` executed → the surface never installed
   its binds, and per-widget `_bind_context` never ran either.
2. **Wrong identity guard**: `_desktop_context_menu` checked
   `event.widget is self.frame / wallpaper_label`. On CustomTkinter
   widgets `event.widget` is the *internal* tk widget — never the CTk
   Python object — so the guard always rejected → menu could never
   open even where bindings existed.

## Fix
- Removed the widget-identity guard entirely. Bindings are already
  widget-scoped: `frame`, `wallpaper_label`, `surface.layer`, and
  every `WidgetFrame` subtree bind `<Button-3>` explicitly — that IS
  the isolation mechanism (taskbar children and app Toplevels have
  no such binds → cannot trigger the menu).
- Added menu dedup: previous `_ctx_menu` destroyed before a new
  `tk_popup`; `_destroy_ctx` clears the ref on Deactivate.
- `force` parameter retained for explicit routed binds (harmless).

## Isolation proof (by construction)
- Taskbar: no Button-3 bind added → right-click taskbar does nothing
  new (spec: must not open desktop menu).
- App windows: separate Toplevels, no binds → unaffected.
- Widget normal-mode right-click → desktop menu; edit-mode → widget
  menu via `_on_widget_rc` routing.

## Remaining risk
If the user still sees failure, the next suspect is a *higher*
surface (toast/notification panel) intercepting — documented in the
visual-verification checklist.
