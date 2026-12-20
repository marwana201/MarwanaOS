# MS-06c.1 — Owner Decisions (D1–D6 finalized)

## D1 — Shared user data: DECIDED

GitHub + Store installs share `%LOCALAPPDATA%\MarwanaOS`. Architecture
documented in `MS06C1_SHARED_DATA_ARCHITECTURE.md`. Implementation of
concurrency locks/writes still pending authorization. Key packaged risk:
MSIX file-access breadth to the shared dir — Tier-3 verification item.

## D2 — StartupTask: DECIDED (opt-in)

Never auto-enabled; single Settings toggle; channel-appropriate
mechanism (StartupTask API for Store, Run key for GitHub); no double
autostart per install. Policy in `MS06C1_STARTUP_TASK_POLICY.md`.
Implementation not yet authorized.

## D3 — Test environment: DECIDED (€0 route)

€0-only. Findings: Sandbox absent on Win11 Home; Hyper-V absent;
WSL2 useless for Windows apps. Remaining €0 candidates need owner input:
existing second device? acceptable to install free virtualization
software? Verdict documented in `MS06C1_ZERO_COST_TEST_ENVIRONMENT.md`.
**Tier-3 environment currently BLOCKED pending owner answer.**

## D4 — ARM64 manifest: DECIDED

Fix at next authorized signing; signed manifest untouched; no ARM64
claims meanwhile. Remediation steps documented in
`MS06C1_ARM64_MANIFEST_REMEDIATION.md`.

## D5 — Non-canonical apps: PROPOSED (owner confirms)

Assessment in `MS06C1_NONCANONICAL_APP_ASSESSMENT.md`:
INCLUDE none · CONDITIONAL GeoGebra Studio + Classroom Mode ·
EXCLUDE Owner Console, Invitations, AHK Center, MarwanaCraft, all
in-dev, MarwanAI. Canonical 16 unchanged.

## D6 — Budget: DECIDED (€0)

No purchases, subscriptions, paid cloud or hardware without separate
explicit authorization.

## Remaining owner inputs (new, from this phase)

| # | Question | Blocks |
|---|---|---|
| N1 | Is there a second Windows device available for isolated testing? | Tier-3 environment |
| N2 | Is installing free virtualization software on the daily machine acceptable, or must it stay untouched? | Tier-3 environment |
| N3 | Confirm D5 proposal (GeoGebra/Classroom Mode conditional; others excluded)? | Store inventory finalization |
| N4 | Legal entity choice for publisher enrollment (individual vs company)? | Partner Center CN |
| N5 | Approve performance thresholds in MS06C_ACCEPTANCE_CRITERIA? | acceptance sign-off |
| N6 | Authorize implementation of D1 concurrency locks + D2 autostart (future phase)? | shared-data hardening, autostart feature |
