# MS-06c.5 — Executable Workstreams Classification

Every remaining work item classified with prerequisites + completion
evidence. No dates invented.

## READY NOW (no external dependency)

| Item | Prerequisites | Completion evidence |
|---|---|---|
| Documentation consolidation (this phase) | none | these docs |
| Synthetic migration edge-case tests | none | unit tests pass |
| Static CI expansion (msix-static already live) | none | workflow green |
| P1–P5 implementation | owner authorization (code phase) | tests + docs |
| Second-launch channel-ID UX | owner auth + `.channel` marker impl | message shows correct suffix |
| Dev-entrypoint packaged-exposure review | Tier-3 env | documented exposure decision |
| arm64 real-build preparation (PyInstaller arm64 on this host) | owner auth for build run | arm64 artifact + checksums |

## READY AFTER OWNER APPROVAL

| Item | Prerequisites | Completion evidence |
|---|---|---|
| P1 lockfile + P2 schema_version + P3b channel-marker implementation | owner authorizes code phase | tests pass, docs updated |
| StartupTask/Run-key opt-in implementation (D2) | owner authorizes | toggle works per channel |
| arm64 manifest re-signing (MS06-AUDIT-02 fix) | owner authorizes signing event | corrected signed manifest + validation |
| Website 17→16 correction | separate owner authorization | website updated |
| Pre-existing test-failure repair (UI/identity/.iss) | owner authorizes fix phase | suites green |
| Real-data migration authorization | owner approves + disposable dataset | migration report |
| D5-adjacent: any non-canonical app inclusion | owner decision + app_status change | gate re-verified |

## READY AFTER EXTERNAL REGISTRATION

| Item | Prerequisites | Completion evidence |
|---|---|---|
| `store.*` config values | G1 CN/family | spec renders without blockers |
| Manifest render + static validation | G2 | `validate-only` → validated |
| `.msix` pack (makeappx) | G1+G2+build auth | package + checksums |
| Test-signing in isolated env | G3+G4 | signed test package installs |
| `store` channel detection live | G1 family configured | channel=store verified in package |

## BLOCKED BY TEST ENVIRONMENT

| Item | Prerequisites | Completion evidence |
|---|---|---|
| ALL Tier-3 packaged tests (A1–A9, 16 apps, W1–W14, M-packaged, U-packaged, S-packaged, perf) | G3 env + G4 signing + G1/G2 package | MS06C2_TIER3_EXECUTION_PLAN results |
| Packaged file-access breadth proof (HR-3) | env | File Manager etc. access verified |
| WV2 profile behavior packaged | env | profile dir correct, no locks |

## BLOCKED BY LEGAL REVIEW

| Item | Prerequisites | Completion evidence |
|---|---|---|
| GeoGebra Studio Store inclusion | written license + owner+legal review | license doc + re-decision |
| Store listing legal review (privacy policy, terms) | legal entity + docs | approved texts |
| IARC questionnaire answers | owner + legal input | submitted questionnaire |

## DEFERRED HARDENING

| Item | Why deferred |
|---|---|
| P3 channel-namespaced runtime dirs | no current corruption path |
| P5 temp-file sweep | cosmetic |
| Classroom Mode as independent product | future product phase |
| Connected suite apps | product development, not Store-phase |
| ARM64 native Store package | after x64 proven + separate validation |

## NOT REQUIRED FOR INITIAL STORE RELEASE

| Item | Reason |
|---|---|
| Native x64 validation | x64-first but ARM64 host can't produce it; Store accepts arch-specific packages — x64 package can be validated via emulation-labelled evidence + later x64 env |
| Authenticode signing for GitHub artifacts | GitHub channel already has Ed25519 integrity; Authenticode is optional hardening |
| StartupTask enabled | opt-in policy = default OFF is correct for launch |
| Multi-arch AppxBundle | single-arch packages acceptable initially |
