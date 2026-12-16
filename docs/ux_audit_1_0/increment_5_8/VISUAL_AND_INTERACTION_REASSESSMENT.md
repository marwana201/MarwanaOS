# Visual & Interaction Reassessment

## Increment 2.0 claims — spot-verified

- Shared tokens (F-05/F-06): resolved per register; dialog
  migrations in 5.4 preserved fg_color/theme faithfully —
  no visual regression introduced by contract adoption.
- F-08 empty/loading/error contract: exists per 2.0.

## Later increments' visual impact

- 5.2 escape fixes: zero visual change (binding placement).
- 5.3 a11y: zero visual change (metadata + tooltip only).
- 5.4 dialogs: contract preserves geometry/colors/resizable;
  verified per-migration.
- 5.6/5.7: benchmark-only, zero UI change.

## Concrete remaining items (from register, still open)

- F-17 FAINT contrast ~4:1 — needs measured contrast check +
  possible token tweak; INDEPENDENT, small.
- F-18 minimal-motion intermediate — INDEPENDENT, small.
- F-19 spacing/radii magic numbers — INDEPENDENT, mechanical,
  large surface, low urgency.
- F-20 per-app menu shared skin — INDEPENDENT, medium.
- F-21 pywebview vs glass chrome — WIP-adjacent (whiteboard).
- F-22 recent_apps save_config per launch — INDEPENDENT,
  tiny perf fix.
- F-15 "Classroom Mode" expectation gap — product decision.
- F-16 fullscreen_start heavy prep-apps — INDEPENDENT,
  engineering (lazy-load audit).

No generic redesign proposed; each item is scoped above.
