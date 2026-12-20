# MS-06c.3 — Authoritative Store App Inclusion Proposal

Post-N7/N8/N9 consolidation. This is a PROPOSAL — inclusion ≠ verified
packaged compatibility (that requires Tier-3).

## Proposed Store package inventory: exactly 16 apps

All from `app_status.STABLE_APPS`, verified by
`evaluate_inventory(distribution="store")` → PASS:

Digital Whiteboard, Settings, Calculator, Terminal, File Manager,
System Monitor, Task Manager, Display Guard, Calendar,
Classroom Timer, Teacher Workspace, Notes, Teaching Library,
Math Studio, Lesson Planner, Math Toolbox.

## Explicitly excluded (with reason)

| App/class | Reason |
|---|---|
| GeoGebra Studio | N8: EXCLUDE pending written license clarification |
| Classroom Mode | N9: stays non-canonical; future independent component candidate |
| MarwanAI | canonical beta — excluded |
| Connected, Chat, Workspaces, My Account, Notifications, MarwanaOS Share | canonical in-development — excluded |
| Owner Console | admin surface; owner-only, not for public listing |
| Invitations | depends on in-dev Connected suite |
| AHK Center | hidden; automation security surface |
| MarwanaCraft | hidden experimental |
| Release Manager | unregistered by design (Owner Console tab) |

## Rules going forward

- Canonical count remains **16** — no app joins without BOTH owner
  approval AND `app_status` reclassification.
- GeoGebra reconsideration requires: written GeoGebra license terms +
  owner + legal review of redistribution rights.
- Classroom Mode reclassification requires: product evidence + explicit
  owner approval as a future independent component.
- Proposed inclusion is a packaging INTENT; per-app packaged
  compatibility is proven only in Tier-3.
