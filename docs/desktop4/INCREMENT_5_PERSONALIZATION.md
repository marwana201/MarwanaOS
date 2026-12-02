# Increment 5 — Personalization 2.0: Layout Presets

## Implementation
- `core/desktop_layout.py`: `PRESET_NAMES`, `PRESET_LABELS`,
  `preset_layout(name)` — builds real validated instance lists through
  `make_instance()` (same path as manual edits; single-instance rules
  enforced). Presets: clean (empty), minimal, starter, productivity,
  teacher. Unknown names → None.
- `ui/desktop_widgets.py`: `DesktopSurface.apply_preset(name)` →
  instances + render_all + persist (atomic).
- `ui/desktop_editor.py`: toolbar "Standaardherstel" button replaced by
  preset `CTkOptionMenu` (5 labeled presets) — one authority, no
  duplicate restore paths.

## Preserved
- default_layout() stays [] for fresh installs; starter remains the
  curated explicit set; all existing widget settings/config keys
  untouched — presets replace the *layout*, not user config.
- Live preview/Apply-Cancel: presets apply immediately inside edit mode;
  "Annuleren" (exit_edit commit=False) restores the pre-edit snapshot —
  that IS the cancel path, no new mechanism needed.
