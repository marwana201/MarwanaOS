# MS-06c.2 — App Inclusion Matrix (Store build)

Combines MS-02/MS-05/MS-06c/MS-06c.1 findings. Canonical inventory
UNCHANGED (16 stable). "Store-fit" = realistic packaging/Store
compatibility assessment — NOT packaged-verified.

## Canonical 16 — proposed INCLUDE (all)

| App | Store-fit assessment | Residual risk |
|---|---|---|
| Digital Whiteboard | CONDITIONAL-GOOD — subprocess+WV2 pattern proven in MS-04 prototype; file export needs file-access check | WV2 user-data path, subprocess containment |
| Settings | GOOD — pure config UI | none significant |
| Calculator | GOOD — pure UI | none |
| Terminal | CONDITIONAL — spawns shell subprocesses; full-trust should permit but MUST verify packaged | subprocess + file-system breadth |
| File Manager | CONDITIONAL — broad FS access is THE packaged risk; needs `runFullTrust`+broadFileSystemAccess verification | file-access virtualization |
| System Monitor | GOOD — process enumeration, standard APIs | none significant |
| Task Manager | GOOD — same | none significant |
| Display Guard | CONDITIONAL — WV2 + fullscreen + power hooks | WV2, DPI |
| Calendar | GOOD — local data | none significant |
| Classroom Timer | GOOD — local + presentation display | multi-monitor |
| Teacher Workspace | GOOD — hub of stable apps | lazy-load under package |
| Notes | GOOD — local storage | none significant |
| Teaching Library | CONDITIONAL — file import/access breadth | file-access virtualization |
| Math Studio | CONDITIONAL — `math_input_server` subprocess + WV2 | subprocess, WV2 |
| Lesson Planner | GOOD — local storage | none significant |
| Math Toolbox | GOOD — calculations | none significant |

## Non-canonical — proposals (owner confirms)

| App | Verdict | Basis |
|---|---|---|
| GeoGebra Studio | **EXCLUDE (pending license)** | commercial-use license likely required; legal review needed |
| Classroom Mode | CONDITIONAL → include-eligible | thin hub of stable apps; needs status reclassification (owner) |
| Owner Console | EXCLUDE (public listing) | admin surface; stays in-app for owner |
| Invitations | EXCLUDE | depends on in-dev Connected suite |
| AHK Center | EXCLUDE | hidden; automation security surface |
| MarwanaCraft | EXCLUDE | hidden experimental |
| My Account, Notifications, Share, Connected, Chat, Workspaces | EXCLUDE | in_development (unchanged) |
| MarwanAI | EXCLUDE | beta (unchanged) |

## Inventory gate status

`evaluate_inventory(store)` PASSes for the canonical 16. Any addition
requires BOTH owner decision AND `app_status` reclassification —
never a packaging-side workaround.
