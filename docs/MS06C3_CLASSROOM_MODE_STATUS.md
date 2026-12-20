# MS-06c.3 — Classroom Mode Status Record (N9)

## Decision (approved)

**KEEP OUTSIDE THE CANONICAL 16.** Not reclassified; canonical stable
count remains exactly 16; product status unchanged; assessed as a
potential future independent product component.

## What it is (verified)

`apps/classroom_mode.py` — 86-line tkinter hub launching Classroom
Timer, Display Guard, Math Toolbox, Digital Whiteboard. No external
deps, no network, no own subprocess.

## Path to future reclassification (evidence + approval required)

For Classroom Mode to join canonical stable apps, ALL required:

1. **Product evidence**: owner documents it as a distinct product
   component (not just a launcher hub) — e.g., unique functionality,
   dedicated UX investment, or standalone value proposition.
2. **Technical evidence**: passes the same bar as canonical apps —
   MS-02 compatibility assessment, packaged-runtime validation.
3. **Explicit owner approval** recorded as a canonical-inventory
   change (would make it 17 stable apps — affects Store listing,
   inventory gate expectations, website counts).
4. **Inventory gate update**: `app_status.STABLE_APPS` change is a
   deliberate canonical edit, never a packaging workaround.

Until then: EXCLUDE from Store build; remains usable in-app via GitHub
channel and inside MarwanaOS generally (registry entry unchanged).
