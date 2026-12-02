# Phases 1–2 — Taskbar 2.0 architecture + visual system (partial)

## Implemented this session
- `reorder_pins()` pure function (ui/desktop.py) — testable ordering.
- `Desktop.move_pin(name, delta)` — persist + re-render via existing
  `_set_taskbar_pins`/`_render_taskbar_pins` (single authority: config key
  `taskbar_pins`, atomic save_config).
- Pin context menu upgraded: Openen / Losmaken / Verplaats ◀ ▶ (edge-aware
  disabled states) — dedup via `_pin_ctx`.
- Taskbar background Button-3 → `_taskbar_menu` (edit desktop,
  personalization, window overview, notifications) — only real actions,
  dedup via `_taskbar_ctx`.
- Window tab Button-3 → `core/window_manager._window_tab_menu`:
  Focus/Herstellen + Minimeren + Sluiten via existing lifecycle functions;
  refreshes via `update_taskbar()`; dedup via `_marwana_tab_ctx`.
- Quick Settings button (⚙) + battery glyph in tray (psutil, silent when
  no battery — no fake indicator).

## Deferred (documented, not faked)
- Drag-to-reorder pins: CTk packed buttons lack a reliable drag channel;
  menu-based reorder shipped instead. Drag remains open scope.
- Full visual redesign (glass material, overflow handling, density
  presets): current taskbar already uses design tokens; deeper reskin is
  a dedicated phase.
- Network/audio tray indicators: no reliable OS integration in-app —
  omitted rather than faked.
- Grouping multiple windows per app: window_manager is per-window
  authoritative; grouping deferred.
