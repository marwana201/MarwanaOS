# MS-06c.4 — Final Report

**Phase:** MS-06c.4 Security Boundary & Concurrency Audit — READ-ONLY.
Nothing changed in code, data, tests or releases.

## Deliverables (8/8)

1. `MS06C4_SAFE_MODIFY_JSON_AUDIT.md` — key correction: production
   `safe_modify_json` has ZERO call sites; real TOCTOU surface is
   ad-hoc RMW on shared files at ~30 sites. Atomic-write primitive is
   sound; lost-update (not corruption) is the risk. One-lockfile
   recommendation.
2. `MS06C4_PROCESS_WRITER_INVENTORY.md` — 12 writer classes mapped;
   updater confirmed NOT to touch user data dir; gaps isolated to two
   dev entrypoints.
3. `MS06C4_DEV_ENTRYPOINT_AUDIT.md` — `--marwanacraft` bypasses mutex
   but writes only own subdir (LOW); `--marwanai-web` is a legitimate
   child-host path (LOW; orphan risk if standalone — verify Tier-3).
4. `MS06C4_SINGLE_INSTANCE_UX_PROPOSAL.md` — NL/EN message design with
   channel suffix only when reliably known; `.channel` marker mechanism;
   no sensitive internals exposed.
5. `MS06C4_CONCURRENCY_TEST_PLAN.md` — 12 synthetic-data test scenarios
   covering launches, crashes, locks, channels, entrypoints.
6. `MS06C4_SECURITY_REMEDIATION_PLAN.md` — 8 findings classified;
   P1 single-lockfile canonical approach; explicit non-recommendations.
7. `MS06C4_UPDATED_RISK_REGISTER.md` — refined register; NO new
   Store-release blockers.
8. This report.

## Headline findings

- The feared `safe_modify_json` TOCTOU is real but NARROW: only shared
  files, only vs non-app writers (mutex already excludes app instances).
  One lockfile closes it — hardening, not a gate.
- Dev entrypoints are lower-risk than feared: isolated subdirs, atomic
  writes, child-process pattern for marwanai-web.
- Updater is clean: never writes user data dir.
- Second-instance UX gap is cosmetic-but-real: message exists but
  doesn't identify channel or next step — proposal ready.

## Store-release impact

**Zero new blockers.** All five hard gates unchanged. MS-06c.4 findings
are P1–P3 hardening items for a future implementation phase.

**Stop condition honored — awaiting owner review.**
