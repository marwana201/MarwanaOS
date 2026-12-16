# Comparison with Increment 5.6

| Aspect | 5.6 | 5.7 |
|---|---|---|
| Exe | dist/MarwanaOS (Dec 2) | dist-diag57/MarwanaOS (today) |
| Version | 1.0.0-beta.2.1 | 1.0.0-beta.5 + dirty WIP |
| Arch | x64 (Prism) | x64 (Prism) — same |
| Python/PI | 3.13.14 / (unknown, ≤6.x) | 3.13.14 / 6.22.3 |
| Cache | warm | warm |
| n | 3 | 3 |
| Median | 14.158s | 11.464s |

## Interpretation

- Same harness, same marker contract, same machine, same
  cache class → directly comparable.
- ~2.7s median improvement is larger than within-set
  variance (5.6 spread 2.84s; 5.7 spread 2.13s) but small-n
  caveat applies; treat as "likely real, magnitude uncertain".
- Candidate contributors (NOT proven): beta.3→beta.5 changes,
  lazy whiteboard host (B1, pre-dates both?), dialog/a11y
  additions are post-boot-path mostly, OneDrive/fs cache
  state differences, AV reputation of new vs old binary.
- The dominant term — ~9.5s planned boot animation — is
  IDENTICAL in both builds, so the delta lives entirely in
  the ~2.5–5.4s non-animation overhead, where a ~2.7s cut is
  proportionally large. Plausible (import graph changes,
  build hygiene) but unproven per-commit.
