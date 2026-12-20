# MS-06e — Performance Gate Plan (Workstream F)

READ-ONLY. No packaged performance claims made.

## Approved minimum criteria (to be owner-confirmed)

| Metric | Threshold | Status |
|---|---|---|
| Cold start | P50 < 5 s | Proposed, NOT confirmed, NOT measured packaged |
| Memory | < 1.5 GB | Proposed, NOT confirmed, NOT measured packaged |
| Crashes | 0 in acceptance tests | Proposed, NOT confirmed |
| P95 stability | measure + report | Proposed |
| ARM64 native vs x64 emulation | measure SEPARATELY | Required — do not conflate |

## Existing evidence (non-packaged)

- Dev-machine lock metrics: acquire+release P50 0.38 ms / P95 0.74 ms
  (MS06D1) — proves hardening overhead is negligible, NOT app startup.
- ARM64-native runtime measurements exist from earlier phases
  (E04R/ECLIPSE baselines on the Galaxy Book4 Edge) — these are
  UNPACKAGED dev-runtime numbers; they do NOT satisfy G5.
- No packaged `.msix` cold-start/memory measurement exists anywhere.

## Measurement plan (once G3+G4 unblocked)

1. **Environment**: CI-runner (x64) for x64 package; ARM64 requires
   separate decision (emulation on x64 runner is NOT native — measure
   and label honestly, or await ARM64-capable env).
2. **Cold start**: N≥30 launches of packaged app to desktop-ready
   (boot marker timestamp); report P50/P95/P99.
3. **Memory**: peak working set at steady state + after 16-app smoke;
   report P50/P95.
4. **Crashes**: count process exits without clean shutdown across the
   Tier-3 suite.
5. **Architecture split**: x64-native runner results vs ARM64
   (emulated or native) reported as SEPARATE rows — never averaged.
6. **Baseline comparison**: same metrics on GitHub-channel install for
   delta (packaged overhead should be ~neutral; WV2/package identity
   differences documented).

## What would satisfy G5

- Owner confirms thresholds (or adjusts them).
- Packaged measurements on the approved env meet thresholds on BOTH
  architectures tested (or owner accepts x64-only for initial release
  with ARM64 deferred — owner decision).

## Blocking findings: NONE — plan complete; execution gated on G3/G4.
