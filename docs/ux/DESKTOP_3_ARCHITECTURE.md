# Desktop 3.0 — Architecture & Status

Date: 2026-11-27 · Verdict: **CORE ENGINE COMPLETE — phased rollout**

## What was built (Milestones 1–5 core)

### `core/desktop_layout.py` — customization engine (pure Python)
- `WidgetDef` contract: id, name, description, category, default/min/max
  size, resizable/removable/configurable/allow_multiple, config schema.
- Registry: `register_widget` (duplicate-id safe), `available_widgets`,
  `categories` — extensible for future apps.
- Layout model: instances = `{iid, wid, x, y, w, h, cfg, visible}` with
  **fraction coordinates (0..1)** → resolution/DPI independent.
- `default_layout()`: 6 real-data widgets in balanced positions.
- `validate_layout()`: untrusted-input sanitizer — unknown widgets,
  duplicate iids, single-instance violations, bad types, out-of-range
  coords all handled; **no code execution from layout data**.
- Persistence: `load_saved_layout()` / `persist_layout()` via existing
  `load_config`/`save_config` atomic JSON under key `desktop_layout`.
- Built-in library (all real data): clock, agenda (calendar.json),
  favorites + recents (config + registry), notifications
  (notification_service), system (psutil CPU/RAM).

### `ui/desktop_widgets.py` — surface & renderer
- `DesktopSurface`: widget layer between wallpaper and taskbar,
  fraction→pixel geometry with min/max clamping and edge clamping.
- `WidgetFrame`: glass-style frame (PANEL + BORDER + radius 14),
  per-widget content builders, tick-based updates (clock 1s, system 5s,
  agenda/notifications 30–60s) — **one shared timer**, no per-widget
  polling storms.
- Debounced re-render on Configure (150ms) — no rebuild storms during
  window drags.

### `ui/desktop_editor.py` — edit mode
- Toolbar: BUREAUBLAAD BEWERKEN, Widget toevoegen, Standaardherstel,
  Annuleren (snapshot restore), Klaar.
- Widget library panel: categorized, shows Toegevoegd state, add →
  instant persist.
- Drag via edit header (⠿), SE-corner resize for resizable widgets
  (min/max enforced), ✕ remove, right-click widget menu (Notatie
  12/24u for clock, verwijderen, info), children disabled in edit mode.

### `ui/desktop.py` integration
- Surface+editor created in `Desktop.__init__` (fail-safe try/except).
- Context menu gained "Bureaublad aanpassen" / "Bewerken stoppen".

## Tests
`tools/test_desktop_layout.py` — **9/9 PASS** (registry, model,
roundtrip, untrusted recovery, no-code-exec, single-instance).
`compileall` clean on all touched files.

## NOT yet implemented (honest scope)

- **Modern Glass depth**: simulated glass only (solid PANEL surfaces +
  borders); CustomTkinter has no real backdrop blur — documented.
- **Taskbar 2.0, Start Menu 5.0, Notification Center redesign, Quick
  Settings panel, Window Overview grid, Personalization 2.0 layouts
  (save/switch multiple), live preview** — not built this pass.
- Multi-instance widgets: framework supports `allow_multiple`, no
  shipped widget uses it yet.
- Widget config UI beyond clock 12/24u toggle.
- Pixel screenshots — GUI not launchable here; first-run checklist
  applies (see VISUAL_VERIFICATION).

## Architecture notes
- No second Window Manager / App Registry / config system.
- Layout file treated as untrusted; versioned (`LAYOUT_VERSION=1`).
- Editor never executes layout-supplied code; widget factories are
  fixed Python builders keyed by registered id.
