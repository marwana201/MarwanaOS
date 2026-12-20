# MS-06c.5 — Final App Inclusion (authoritative, post N7/N8/N9)

## Store package proposal: exactly 16 apps

Canonical stable inventory (`app_status.STABLE_APPS`), verified by
`evaluate_inventory(distribution="store")` → PASS:

Digital Whiteboard · Settings · Calculator · Terminal · File Manager ·
System Monitor · Task Manager · Display Guard · Calendar ·
Classroom Timer · Teacher Workspace · Notes · Teaching Library ·
Math Studio · Lesson Planner · Math Toolbox.

## Excluded — with binding reasons

| App/class | Reason | Reopen path |
|---|---|---|
| GeoGebra Studio | N8 EXCLUDE — commercial redistribution license unresolved | written license + owner+legal review |
| Classroom Mode | N9 — outside canonical 16 | product evidence + explicit owner approval → would make 17 |
| MarwanAI | canonical beta | product decision (not Store-phase) |
| Connected, Chat, Workspaces, My Account, Notifications, MarwanaOS Share | canonical in-development | completion + reclassification |
| Owner Console | admin surface, owner-only | never for public listing (design) |
| Invitations | depends on in-dev suite | follows Connected suite |
| AHK Center | hidden; automation security surface | unlikely |
| MarwanaCraft | hidden experimental | unlikely |

## Rules

- No app joins without owner approval AND `app_status` reclassification.
- Proposed inclusion ≠ verified packaged compatibility — per-app
  Tier-3 validation still required for all 16.
- Per-app Store-fit risks (from MS06C2 matrix): File Manager,
  Teaching Library, Terminal, Math Studio, Digital Whiteboard,
  Display Guard carry file-access/subprocess/WV2 verification items.
