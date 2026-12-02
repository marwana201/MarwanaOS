# Phase 5 — Whiteboard

Date: 2026-11-27 · Verdict: PASSED WITH LIMITATIONS (no code changes — deliberate)

## Inspection result

`apps/whiteboard_shell_v2.py` (2654 ln) reviewed: PALETTE, top bar,
left pill toolbar, context ribbon, slider/algebra panels.

## Key findings

- **Light theme is intentional**: `PALETTE` uses white/slate surfaces
  (`#FFFFFF` top bar/toolbar, `#F8F9FB` bg) — this is a canvas
  projection app for classroom screens; document/canvas colors
  (`#0E7490` accent, shape colors) are semantic and preserved.
  Forcing the dark OS theme onto the canvas would hurt readability
  on projectors — decision documented, not a defect.
- **Top bar already well-structured**: menu ☰, document title,
  undo/redo ↩↪, zoom (−/100%/+/⛶ Passend), canvas-settings ⚙ with
  tooltip, Pagina's toggle, Opslaan. Matches spec's header requirements.
- **Zoom/pan already exists**: `_zoom_step`, `_on_zoom_fit`,
  `lbl_zoom` percent — the "postponed zoom/pan overhaul" is about a
  deeper viewport rework; current controls verified functional.
  No coordinate-system changes made.
- Context ribbon (contextual controls beside active tool), slider
  panel, algebra panel — contextual UI pattern already in place.

## Changes made

None. The chrome already implements the Balanced Futuristic
requirements within its light-canvas paradigm; risky restructuring of
a 2654-line canvas app was not justified without visual evidence of
defects. `.mwb` format, geometry engine, layers, selection,
multiselect, undo — untouched.

## Remaining

- Full `.mwb` round-trip test in Phase 11 regression.
- Deeper viewport zoom/pan remains the separately-scoped enhancement.
