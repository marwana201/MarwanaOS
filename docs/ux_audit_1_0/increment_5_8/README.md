# Increment 5.8 — README

Open-findings reassessment & completion roadmap — **audit-only**,
zero product-code changes.

- All F-findings re-verified against CURRENT code/tests (not
  copied from old reports).
- Fresh test evidence this increment: 56/56 green across
  dialog/escape/a11y/startup suites.
- Key status changes found:
  - `tutorial.guide.*` locale gap → **RESOLVED** (7/7 keys,
    nl+en parity verified).
  - grab_set inventory unchanged: 5 files, all classified.
  - HW-03: 8 manual tests remain PENDING-USER — untouched,
    still the only true acceptance gate.
- F-03: warm current-source measured (median 11.46s); cold +
  native-ARM64 remain open; boot animation = product decision.
- Roadmap: independent engineering items identified that do
  NOT depend on HW-03.
