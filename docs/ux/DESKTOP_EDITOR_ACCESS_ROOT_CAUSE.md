# Editor Access Root Cause — Desktop Widget Editor

Date: 2026-11-27 · Status: DIAGNOSED & FIXED

## Actual cause
The "Bureaublad aanpassen" menu entry IS in `_desktop_context_menu`,
but conditional on `self.surface is not None`. The shared try/except
in `Desktop.__init__` wrapped BOTH `DesktopSurface` and
`DesktopEditor`; `DesktopEditor.__init__` → `_build_toolbar` called
`self._restore_default` — **a method that was never defined** →
AttributeError → except set `self.surface = None` AND
`self.editor = None`.

Result: widget surface actually rendered (created before the crash)
but the menu item hid itself and all palette desktop actions returned
[] — exactly the reported symptom: 5 menu items, no customize entry.

## Secondary latent issues found
- Editor failure nuked a working surface (shared try/except).
- `enter_edit`/`exit_edit` used `hasattr(editor)` — True for None →
  would crash on `.show()`/`.hide()` in degraded mode.

## Fixes
1. `DesktopEditor._restore_default()` implemented →
   `surface.restore_default()`.
2. Split try/except: surface and editor fail independently; editor
   failure degrades to chrome-only edit mode.
3. `enter_edit`/`exit_edit` use `getattr(..., None)` + None-check.

## Access routes (all → same engine)
- Context menu "Bureaublad aanpassen" / "Bewerken stoppen".
- Palette: ⠿ aanpassen, ＋ widget toevoegen (opens library), ↺
  herstel, ◐ personalisatie, ▦ vensteroverzicht.
