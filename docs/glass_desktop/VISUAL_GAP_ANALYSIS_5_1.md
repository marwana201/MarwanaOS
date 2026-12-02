# VISUAL GAP ANALYSIS 5.1

Audit of `docs/glass_desktop/screenshots/` (pre-5.1 state) via
luminance maps, panel-color coverage maps and geometry probes.
Inspection is algorithmic — the reviewing model cannot render images;
PNGs are preserved for human review.

## What was actually visible (per component)

**Desktop / widgets**
- Six widgets rendered at correct HiDPI geometry (post Increment-6 fix)
  but as flat `PANEL` (#111B28) rectangles with a 1px BORDER hairline.
- No glass depth cues: no edge highlight, no surface layering, no
  per-type visual identity beyond the clock's large type.
- Greeting was still 30px bold — competed with the clock.

**Composition**
- Widgets spread across ~80% of width in a loose grid; no deliberate
  information hierarchy. Center was not intentionally open — it was
  just unused.

**Taskbar**
- Floating capsule existed (BG_ALT, radius 16, hairline top edge) but
  sections were pack-ordered, not zone-structured; radius below the
  18–20 spec target.

**Panels**
- Start Menu 840px wide (spec ~520–620), Quick Settings 300px (spec
  340–400). Structure existed but proportions were off-spec.

## Root cause of "just a glow"

The visible surface area was dominated by the wallpaper + ambient
composite; interface surfaces were flat single-color frames with no
material treatment, and widget placement had no compositional logic.
Glow ≠ glass — correct diagnosis by the user.

## What 5.1 changed (structural, not cosmetic)

1. **Zone composition** — `starter_layout()` rewritten to deliberate
   zones: left info column (clock+agenda, ~33%), right info column
   (favorites/notifications/recents/system, ~31%), open center.
   Verified: center panel-coverage 0%, left 26%, right 65%.
2. **Glass edge approximation** — `GLASS_HIGHLIGHT` top-edge strip on
   every widget frame (CTk has no real blur; documented approximation).
3. **Clock hierarchy** — centered 44px time + centered 11px date.
4. **Taskbar** — radius 16→18 (spec target).
5. Carried from Blueprint 5.0: Subtle Blue accent, restrained greeting,
   QS 360px, Start Menu 620px.

## Still missing vs reference

- True translucency/blur — impossible in CTk; approximation only.
- Per-widget structural art direction (agenda rows improved, others
  unchanged).
- Panel internal redesigns (QS/NC/Start Menu kept existing structure,
  only proportions changed).
- Window Overview card redesign — untouched.
