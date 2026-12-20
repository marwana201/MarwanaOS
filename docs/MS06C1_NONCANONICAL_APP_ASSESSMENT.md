# MS-06c.1 — Non-Canonical Registry App Assessment (owner decision D5)

Registry entries NOT in the canonical 16. Each assessed individually —
registry presence alone never implies inclusion. Proposal only; owner
decides.

| App | Status class | Product purpose | Key dependencies | Store-fit | License/security | Verdict |
|---|---|---|---|---|---|---|
| **Owner Console** | owner-only admin | release mgmt, system admin, diagnostics | full system access, release engine | POOR fit for public Store — admin surface; also intentionally unregistered for regular users (release manager is a tab inside it) | privileged operations | **EXCLUDE** from public Store listing; may remain accessible in-app for owner |
| **GeoGebra Studio** | unclassified (registry, not in STABLE_APPS) | embeds official GeoGebra Calculator Suite | external `MarwanaOS-Geogebra.exe` subprocess + bundled GeoGebra binaries | CONDITIONAL — third-party content licensing must be verified; adds large binary payload | GeoGebra license (free for non-commercial? verify) + subprocess surface | **CONDITIONAL** — exclude from initial Store build until license + packaged-subprocess validation done |
| **Invitations** | unclassified | invitation center (send/answer) | account backend (`requires_authentication`-adjacent) | tied to in-development Connected suite | depends on unfinished backend | **EXCLUDE** (follows Connected suite status) |
| **Classroom Mode** | unclassified | focused teaching workspace | local apps | likely stable-quality but never classified | unverified | **CONDITIONAL** — needs owner product decision + status classification before any inclusion |
| **AHK Center** | hidden=True | AutoHotkey automation management | AHK runtime dependency | POOR — automation tooling raises security review flags; hidden anyway | AHK license OK; security surface | **EXCLUDE** |
| **MarwanaCraft** | hidden=True | local 2D crafting game | game assets | hidden experimental | unverified | **EXCLUDE** |
| **My Account / Notifications / Share / Connected / Chat / Workspaces** | in_development | Connected suite | backend, auth | excluded by canonical rule | — | **EXCLUDE** (unchanged) |
| **MarwanAI** | beta | local AI chat | model/runtime deps | excluded by canonical rule | — | **EXCLUDE** (unchanged) |

## Summary proposal

- **INCLUDE**: none added — canonical 16 stands.
- **CONDITIONAL**: GeoGebra Studio (license + subprocess validation),
  Classroom Mode (needs status classification + owner product call).
- **EXCLUDE**: Owner Console (public listing), Invitations, AHK Center,
  MarwanaCraft, all in-dev, MarwanAI.

## Notes

- "Unclassified" registry apps currently fail the inventory gate closed —
  correct behavior; inclusion would require BOTH owner decision AND an
  `app_status` reclassification (a canonical-inventory change, not a
  packaging tweak).
- GeoGebra Studio is the only plausible near-term addition; its blocker
  is third-party licensing verification, not code.
