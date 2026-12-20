# MS-06e — Execution Roadmap

READ-ONLY plan. No dates promised; dependency-ordered only.

## Phase R0 — Owner decisions (UNBLOCKS EVERYTHING)

Owner must decide/act:

1. **D-A**: Start Partner Center enrollment (G1) — external, longest
   lead time; €0 individual account.
2. **D-B**: Approve GitHub Actions runner as the Tier-3 test
   environment (G3 path) — public repo, €0, isolated.
3. **D-C**: Authorize test-signing in the isolated env (G4) per
   MS06E_SIGNING_SECURITY_PLAN.
4. **D-D**: Confirm performance thresholds (G5) — accept proposed
   P50<5s / <1.5GB / 0 crashes, or adjust.
5. **D-E**: ARM64 strategy — accept x64-only initial validation, or
   provide/approve an ARM64-capable env later.
6. **D-F**: Answer legacy N1/N2 (second device? VM software?) — now
   optional given the CI-runner path, but still relevant for ARM64.

## Phase R1 — Parallel preparatory work (no gate dependency)

- L8 docstring/rename (next code phase).
- L9 concurrent-fetcher test.
- L10 status index doc.
- Store-config template: pre-fill all NON-identity `store.*` values
  (package_name, capabilities, SDK targets) so post-G1 only 3 fields
  remain.
- CI workflow scaffold for MSIX build+test-sign+Tier-3 (draft, not
  activated — needs owner approval to add workflow).

## Phase R2 — Post-G1 (identity known)

- Fill `store.publisher_cn`, `publisher_display_name`,
  `package_family` in release-config.
- `msix_build.py` full build (test-signed first).
- `detect_distribution_channel` store-detection becomes live.

## Phase R3 — Tier-3 validation (G3+G4)

- CI-runner: install/uninstall/upgrade, 16-app smoke, WebView2,
  file-access, DPAPI, channel detection, shared-data concurrency,
  migration/rollback, performance capture.
- ARM64: separate track per D-E.

## Phase R4 — Performance gate (G5)

- Packaged cold-start/memory/crash measurement per
  MS06E_PERFORMANCE_GATE_PLAN; owner sign-off.

## Phase R5 — Store submission readiness

- Store listing metadata, screenshots, privacy policy URL, submission
  questionnaire — all future authorized phases.
- Actual Store submission + Microsoft certification — owner action,
  no guarantees claimed.

## Critical path

```
D-A (Partner Center) ──► R2 ──► R3 ──► R4 ──► R5
D-B+D-C (CI env+signing) ──► R3 (can start BEFORE G1 with test identity)
D-D (thresholds) ──► R4
```

**Key insight**: R3 Tier-3 mechanics can begin on the CI runner with a
TEST identity before Partner Center completes — decoupling the longest
external dependency from validation work.
