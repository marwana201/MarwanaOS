# Wallpaper Root Cause — Desktop 3.0.2

Date: 2026-11-27 · Status: DIAGNOSED & FIXED

## Root cause
`DesktopSurface` created `self.layer = CTkFrame(self.frame,
fg_color="transparent")` placed over the whole desktop area. CTk's
"transparent" is NOT real transparency: the frame's internal canvas
cannot show a *sibling* widget (wallpaper_label) — Tk transparency
only reveals the parent's background color. The layer therefore
painted an opaque slab over the wallpaper.

## Why it worked before
Before the Desktop 3.0 geometry fix, `layer.place(height=h)` raised
the CTk ValueError during `DesktopSurface.__init__` → the surface
failed → `self.surface = None` → **no layer was ever mapped** →
wallpaper visible (and right-click dead, Bug B). The wallpaper bug
was masked by the geometry crash; fixing Bug A activated the layer
and exposed the layering defect.

## Affected components
- `ui/desktop_widgets.py`: layer creation, `_place_layer`, WidgetFrame
  parent.
- `ui/desktop_editor.py`: toolbar pack/place conflict, library panel
  parent/relheight, `_raise_layer_below` (would have lowered the whole
  desktop frame).

## Minimal repair
Removed the covering layer entirely: `self.layer = self.frame`
(logical alias). WidgetFrames and the editor panel are now placed
directly on the desktop frame — identical coordinates (layer and
frame share origin/size minus taskbar clamp), correct stacking
(wallpaper → widgets → toolbar/panel → taskbar), zero opacity
issues. Toolbar switched pack→place (Tk forbids mixing managers in
one master — latent crash in edit mode also fixed). Panel relheight
0.92→0.80 to respect the taskbar strip.

## Regression risks checked
- Right-click binds: frame/wallpaper binds cover empty areas; widget
  subtree binds unchanged → routing intact.
- Geometry: no `.place(width=/height=)` reintroduced.
- Stacking: creation order guarantees toolbar/panel above widgets.
