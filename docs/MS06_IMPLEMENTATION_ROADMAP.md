# MS-06 — Implementation Roadmap

Ordered, dependency-aware. Nothing here is authorized for execution —
this is the plan for a future approved implementation phase.

## Phase MS-06a — Foundations (no external accounts needed)

1. **Release record authority** — extend `release-config.json`/new
   `release-record.json`: version, channel ∈ {github-stable,
   github-beta, store-stable}, commit SHA, arch, timestamps. Resolve
   audit inconsistencies #1–#3 (owner slug, arm64 asset, version drift).
2. **Tier-1 static pipeline promotion** — move
   `ms04-prototype/static_check.py` → `tools/msix_static_check.py`;
   add app-inventory audit (16-stable vs bundle contents; Store
   variant fails on beta/dev modules).
3. **Tier-2 probe CI job** — port `tier1_tests.py` probes into
   `tools/` for `windows-latest` (user-level, no admin, no cert).
4. **State machine extension** — add CI-build + publication substates
   to `core/release_state.py`; channel-aware gate matrix.

Deliverable: CI produces validated GitHub Stable/Beta candidates +
Store MSIX candidate (unsigned-by-Store, self-contained) with full
gate evidence — still zero publication capability.

## Phase MS-06b — Store packaging (needs publisher identity)

5. **Production AppxManifest** — real publisher CN, identity, deps,
   capabilities (runFullTrust etc. per MS-04 findings).
6. **MSIX build job** — makeappx via NuGet SDK.BuildTools on
   windows-latest; manifest validation; `.msix` artifact + checksums.
7. **Channel detection packaged-proof prep** — test plan ready for
   isolated env.

Blocked on: [OWNER] publisher identity + Partner Center account.

## Phase MS-06c — Isolated packaged validation (MS-04 closure)

8. Execute Tier-3 suite on authorized x64 environment (MS-04.2 laptop
   or equivalent) — install/uninstall/start/stop/WebView2/StartupTask/
   file access/identity/channel/migration.
9. Optionally register it as self-hosted GitHub runner for Tier-3 CI.

Blocked on: owner authorization of test environment.

## Phase MS-06d — Distribution automation (needs accounts)

10. Partner Center account, app reservation, first manual submission
    (IARC, listings NL/EN from MS-05, screenshots from real product).
11. Entra app registration for msstore CLI; secrets in GitHub
    environment with required reviewers.
12. Store submission automation for subsequent updates (CLI update/
    poll/publish), owner-gated.
13. GitHub Release automation (draft release + assets on approval);
    offline signing stays manual; signed manifest commit owner-gated.
14. Tier-4 distribution validation checklist execution.

## Phase MS-07 — Release readiness

15. Full dress rehearsal: one GitHub Stable + one Store submission
    end-to-end with all gates.
16. Support docs, rollback runbook, monitoring dashboards.
17. ARM64 phase planning (separate validation).

## Dependency graph (critical path)

```
MS-06a (foundations)
   ├─→ MS-06b (Store pkg) ──needs──→ publisher identity [OWNER]
   ├─→ MS-06c (packaged tests) ──needs──→ x64 test env auth [OWNER]
   └─→ MS-06d (distribution) ──needs──→ Partner Center + Entra [OWNER]
                                              └─→ MS-07
```

MS-06a can start immediately after owner approval — it needs no
accounts, no keys, no installs beyond standard CI.
