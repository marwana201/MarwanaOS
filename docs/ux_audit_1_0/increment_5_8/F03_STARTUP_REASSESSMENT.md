# F-03 Startup Reassessment

## Evidence matrix (all four dimensions now distinguished)

| Dimension | Status | Evidence |
|---|---|---|
| Stale-exe measurement | DONE | 5.6: beta.2.1, median 14.158s warm |
| Current-source warm | DONE | 5.7: dirty-tree beta.5+WIP exe, median 11.464s warm — NOT a clean release build |
| Cold-start | OPEN | needs post-reboot/controlled cache purge; not safely scriptable |
| First-visible-frame | PROXY | marker = first `<Map>` after desktop construct; not pixel-proof |
| Interaction readiness | PROXY | same marker contract |
| Native ARM64 | IMPOSSIBLE here | both exes PE x64 under Prism; no ARM64 Python on machine |

## Additional safe analysis possible without reboot/user?

- Per-milestone M1–M4 breakdown: would need opt-in trace
  instrumentation in source + a NEW build — possible but
  low value (animation dominates; remainder already ~1.5–4s).
- Reduced-motion effect on boot phases: code-check possible
  (boot_controller reads config? verify next increment if
  chosen) — cheap static check.
- Nothing else safe: no rebuilds/launches this audit.

## Verdict

F-03 = **MEASURED within achievable bounds**. Remaining gaps
(cold, native-ARM64, per-milestone) are environment/product
constraints, not engineering defects. Boot-animation duration
= ACCEPTED-PRODUCT-DECISION pending user choice.
