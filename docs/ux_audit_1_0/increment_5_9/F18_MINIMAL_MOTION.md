# F-18 — Minimal Motion Tier

## Revalidation

Existing model: `motion.enabled` (bool, canonical authority,
F-01) + `motion.speed` ∈ {fast 120, normal 190, calm 300}ms.
Gap: binary on/off — no intermediate between full motion and
disabled.

## Decision: speed tier, not new toggle

A separate `motion.minimal` boolean would duplicate semantics
and create a third authority — rejected. The clean middle
ground is a fourth SPEED: **"minimal" = 60ms** — eased
feedback stays perceptible (functional feedback preserved)
while perceived motion drops to near-imperceptible. All
helpers (`fade_in`, `slide_*`, `animate_popup`,
`AnimationEngine`) consume `SPEEDS`/`_duration()` centrally →
consistent behavior everywhere with zero caller changes.

## Changes

- `ui/motion.py`: `SPEEDS["minimal"] = 60` + docstring.
- `core/config.py`: merge whitelist accepts "minimal";
  invalid values still normalize to "normal".
- `apps/settings.py`: segmented control gains 4th option.
- `locales/{nl,en}.json`: `settings.speed_minimal` =
  "Minimaal" / "Minimal".

## Compatibility

- Default unchanged ("normal") — no behavior change for
  existing users.
- `motion.enabled=false` still authoritative kill-switch
  (tested).
- Legacy `boot.reduced_motion` folding untouched.

## Tests

minimal in SPEEDS + faster than fast; merge accepts; bogus
speed → normal; transition_ms()==60; enabled=false wins.
