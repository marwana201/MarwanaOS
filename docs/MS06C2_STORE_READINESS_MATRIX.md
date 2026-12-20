# MS-06c.2 — Store Readiness Consolidation Matrix

Traceable roll-up of MS-01→MS-06c.1. The five MS-06c release
prerequisites remain HARD GATES (see bottom).

| # | Requirement | Status | Evidence available | Missing evidence | Responsible | Continue w/o MSIX? | Completion condition |
|---|---|---|---|---|---|---|---|
| 1 | Canonical app inventory (16) | ✅ DONE | app_status.py, inventory gate tests | — | Devin (done) | yes | n/a |
| 2 | Beta/dev exclusion | ✅ DONE | gate fails closed; tests | — | Devin (done) | yes | n/a |
| 3 | Store listing copy (NL/EN) | ✅ DONE | MS05_STORE_LISTING_* | owner review sign-off | owner | yes | owner approves text |
| 4 | Visual asset spec | ✅ DONE | MS05_VISUAL_ASSET_SPECIFICATION | actual rendered assets | Devin/owner | yes | assets produced |
| 5 | Privacy/legal readiness docs | ✅ DONE | MS05_PRIVACY_LEGAL_READINESS | privacy URL, legal entity | owner/legal | yes | values provided |
| 6 | Release architecture audit | ✅ DONE | MS06_* 12 docs | — | Devin (done) | yes | n/a |
| 7 | Release foundations (record/gates/state) | ✅ DONE | MS-06a modules+tests | — | Devin (done) | yes | n/a |
| 8 | MSIX packaging architecture | ✅ DONE | MS-06b modules | real manifest (needs CN) | Devin (done) | partially | publisher CN |
| 9 | Distribution-channel detection | ✅ DONE (logic) | distribution_channel.py+tests | packaged verification | Devin→Tier-3 | yes (logic) | Tier-3 run |
| 10 | Updater isolation (no competition) | ✅ DONE (logic) | auto_update gate | packaged verify | Devin→Tier-3 | yes | Tier-3 run |
| 11 | Migration executor | ✅ DONE (synthetic) | store_migration.py+tests | packaged path, real-data auth | Devin→Tier-3/owner | yes | Tier-3 + auth |
| 12 | Shared-data security | 🟡 AUDITED | MS06C2 audit | implementation of locks; R3 owner decision | owner+Devin | design yes | locks implemented+tested |
| 13 | StartupTask opt-in | 🟡 DESIGNED | MS06C1 policy | implementation (future phase) | Devin (needs auth) | design yes | code+packaged verify |
| 14 | Tier-2 probes | ✅ DONE | 12/12 ARM64-native | — | Devin (done) | yes | n/a |
| 15 | Publisher identity (CN/family) | 🔴 BLOCKED | dependency map | Partner Center registration | owner+Microsoft | NO | registration complete |
| 16 | Isolated test environment | 🔴 BLOCKED | options analyzed; Sandbox absent | owner answer N1/N2 | owner | NO | env authorized+available |
| 17 | `.msix` build + test-sign | 🔴 BLOCKED | pipeline ready | CN + env + signing auth | Devin+owner | NO | package built |
| 18 | Tier-3 packaged validation | 🔴 BLOCKED | full test plan ready | items 15–17 | Devin | NO | matrix executed |
| 19 | Tier-4 Store validation | 🔴 BLOCKED | — | Store publication | Microsoft+owner | NO | Store live |
| 20 | arm64 manifest asset fix | 🔴 BLOCKING | remediation documented | next signing auth | owner | NO | corrected signed manifest |
| 21 | GeoGebra licensing | 🟠 LEGAL REVIEW | facts documented | license terms/decision | owner+legal | yes | written clarification or exclusion |
| 22 | Classroom Mode classification | 🟠 DECISION | assessment done | owner product call | owner | yes | status decision |
| 23 | x64 native validation | 🔴 BLOCKED | — | x64 environment | owner | NO | x64 machine/VM |
| 24 | Website 17→16 correction | 🟠 PENDING | flagged since MS-05 | separate authorization | owner | yes | authorized change |
| 25 | Pre-existing test failures | 🟡 DOCUMENTED | MS06A audit | repair phase | Devin (needs auth) | yes | fixes landed |

## Hard gates (MS-06c release prerequisites — unchanged)

1. Publisher CN + display name + package family in config.
2. Isolated test environment authorized & available.
3. Test-signing authorized in isolation.
4. Performance thresholds confirmed.
5. No gate weakening.

## Summary counts

DONE: 8 · DESIGNED/AUDITED: 4 · OWNER DECISION: 4 ·
EXTERNAL REGISTRATION: 1 · BLOCKED: 8 ·
LEGAL REVIEW: 1 · carried items: 3
