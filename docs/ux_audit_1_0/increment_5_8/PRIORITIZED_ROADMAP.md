# Prioritized Roadmap (evidence-based)

## Recommended next increment — **5.9: Small-Wins Consistency Pack**

Bundle of INDEPENDENT, small, high-certainty items:

1. **F-22** — `recent_apps` save_config per launch → defer/
   batch write. Tiny, testable.
2. **F-18** — "minimal motion" tier: config flag +
   AnimationEngine branch. Small, a11y-positive.
3. **Locale parity sweep** — static test asserting every
   `T("...")` literal has nl+en keys (catches future gaps
   incl. tutorial.guide class). ~1 test file.
4. **F-17** — FAINT contrast: measure token pairs, adjust if
   <4.5:1 for body text. Needs care (visual), testable via
   token assertions.

Why this pack: all independent, all verifiable without GUI,
combined effort ≈ one focused increment, zero WIP conflicts
(targets: app_registry/animation/config/locales — none in
protected dirs).

## Then (larger, still independent)

5. **F-16** — fullscreen_start lazy-load audit for prep-apps.
6. **F-20** — shared menu skin consolidation.
7. **test_config_persistence** quarantine investigation.

## Blocked / awaiting user

- HW-03: 8 classroom tests (~30–45 min, your session).
- Post-WIP dialog+icon sweep: after M6-6/B6-MS9 land.
- F-03 cold-start: after a reboot when convenient.
- F-03 boot duration + F-15: product decisions.

## Explicitly NOT recommended now

- F-19 magic-number sweep (low value/effort ratio).
- Any native-ARM64 build attempt (no ARM64 Python; would need
  toolchain decision from you).
