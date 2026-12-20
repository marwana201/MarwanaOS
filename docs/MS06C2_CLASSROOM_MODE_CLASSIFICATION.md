# MS-06c.2 — Classroom Mode Classification

## What it is (verified in code)

`apps/classroom_mode.py` — 86-line CustomTkinter hub window titled
"MarwanaOS // LES MODUS" that launches four existing stable apps:
Classroom Timer, Display Guard, Math Toolbox, Digital Whiteboard.
No external dependencies, no network, no subprocess of its own —
it composes already-stable components.

## Assessment

| Criterion | Finding |
|---|---|
| Product status | Working hub; never classified in `app_status` (registry-only, unclassified) |
| User purpose | One-click "lesson mode" entry point — legitimate teacher feature |
| Technical deps | Only stable canonical apps; no new risk surface |
| Store compatibility | Pure tkinter UI — same risk profile as its components (all stable) |
| License/security | None — first-party code |
| Maintenance | Minimal (86 LOC) |

## Classification proposal

**CONDITIONAL → recommend INCLUDE-eligible after owner product call.**

Rationale: technically it is a thin composition of already-stable apps
with zero added dependency risk. The ONLY blocker is canonical status:
it was never classified stable. Options:

- Owner confirms product intent → reclassify to `STABLE_APPS` (a
  canonical-inventory change requiring explicit owner authorization,
  same as any app-status change) → then it joins the 17-app Store set.
- Or keep excluded — costs nothing; it's reachable indirectly via its
  component apps anyway.

## NOT done

No status change, no code change. This is a recommendation only.
