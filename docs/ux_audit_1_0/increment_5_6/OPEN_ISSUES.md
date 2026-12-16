# Open Issues

## F-03 — status update

**MEASURED (warm, frozen beta.2.1 exe): median 14.16s,
min 12.04s, max 14.88s launch→desktop-ready.**

- Bottleneck identified: deliberate ~9.5s Signature Boot
  animation ≈ 65-79% of total; remainder = spawn+imports+init
  +desktop build (~2.5-5.4s).
- Prior "11.6s cold" claim: same magnitude, different build/
  conditions — now superseded by real measurements.
- Still open aspects: cold-start timing, current-source
  (post-beta.5) timing, per-milestone breakdown.
- Optimization NOT attempted (spec: measure first; the
  dominant cost is a design decision, not a defect).

## Carried findings (unchanged)

- HW-03: 8 classroom tests PENDING-USER — still the only true
  release gate.
- F-13 platform-limited; F-10 accepted-limitation;
  tutorial.guide.* locale gap; post-WIP dialog+icon backlog.

## New follow-ups from 5.6

- If faster perceived startup is desired: product decision on
  boot-animation length (AWAKENING/MOMENTUM/STATUS/IDENTITY/
  TRANSITION constants) or progressive desktop reveal — NOT a
  bugfix.
- Optional: env-gated startup-trace instrumentation for
  per-milestone data on next approved build.
- Re-benchmark after next frozen build to compare beta.2.1
  baseline vs current source.
