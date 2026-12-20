# MS-06 — Owner Decisions & Blockers

Date: MS-06 read-only phase.

## Owner decisions required

| # | Decision | Why | Blocking |
|---|---|---|---|
| 1 | Canonical GitHub owner slug: `marwana201` (release-config) vs `marwana20` (manifest URLs) | All automation URLs depend on it | YES for MS-06a |
| 2 | Authorize MS-06a implementation (foundations only, no publication) | Start of work | YES |
| 3 | Authorize x64 test environment (MS-04.2 laptop) for Tier-3 + optional self-hosted runner | Only path to packaged validation | YES for MS-06c / Store submission |
| 4 | Legal entity + Partner Center account type (individual/company) | Publisher identity, IARC, listing | YES for MS-06b/d |
| 5 | Publisher display name + support contact + privacy URL | Store listing fields | YES for submission |
| 6 | Authenticode: accept SmartScreen warnings vs buy cert vs Azure Trusted Signing | GitHub-channel UX | before GitHub v1.0 |
| 7 | Store-channel gate strictness: hard-block publish when Tier-3 SKIPPED? (recommended yes) | Safety vs speed | before MS-06d |
| 8 | ARM64 timing reconfirmation | later phase | no |
| 9 | Fix `updater_manifest.json` arm64 asset (points to x64 zip) at next signing | correctness | before next GitHub release |
| 10 | Website "17 stable" → 16 correction (carried from MS-05) | listing consistency | before submission |

## Blockers (external)

- **MS-04 packaged validation** — Tier-3 all BLOCKED; Store submission
  cannot be responsibly attempted without it (certification would test
  the real package).
- **Partner Center account** — manual, owner-only.
- **First Store submission** — manual by design (CLI can't do it).
- **Publisher identity CN** — needed in AppxManifest before any real
  MSIX build.

## Not blocked

- MS-06a foundations: release record, static checks, Tier-2 CI probes,
  state-machine extension — all repo-local, no accounts.
- All documentation/design in this phase.

## Risks flagged

- Store build must provably exclude beta/dev apps — needs the
  app-inventory audit gate (MS-06a item 2) BEFORE first Store build.
- arm64 manifest asset bug could push x64 zip to ARM64 devices via
  updater — fix before next release.
- version.json/manifest drift could produce mismatched update offers.

## Status

**CONDITIONAL GO** for MS-06a after owner picks GitHub slug + approves
implementation scope. Everything beyond needs the listed owner actions.
