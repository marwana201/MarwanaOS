# Phase 5 — Baseline

Date: 2026-11-27 · Pre-implementation baseline for Teacher Workspace.

## Tool inventory (from teacher_workspace.py TOOLS/PRESETS — verified)

| Tool | Category | File | State after P4 |
|---|---|---|---|
| Lesson Planner | Preparation | lesson_planner.py ~175ln | hint-bug fixed, save-state ok |
| Teaching Library | Preparation | teaching_library.py 210ln | polished, no change needed |
| Math Studio | Lesgeven | math_studio.py 453ln | token-migrated, not yet UX-reviewed |
| Whiteboard v2 | Lesgeven | whiteboard_shell_v2.py 2654ln | token-migrated; canvas colors preserved |
| Classroom Timer | Presentatie | classroom_timer.py 172ln | polished (P4 verified) |
| Classroom Mode | Presentatie | classroom_mode.py 84ln | polished (P4 verified) |
| Display Guard | Presentatie | display_guard.py 1263ln | token-migrated; Win32-heavy |

Workspace presets: Preparation / Lesgeven / Presentatie / Focus — each
maps tools→SnapPositions; deep links for today's lesson + latest doc.

## Storage & compat contracts

- `lessons.json`, `library.json`, Math Studio doc store
  (`core.math_studio.load_documents`), `.mwb` whiteboard files.
- Whiteboard: `WhiteboardDocument` model, geometry engine, layers,
  selection/multiselect, undo — 6 dedicated test files exist.
- Display Guard: ctypes Win32 monitor/window enumeration — must not
  regress on detection logic.

## UX weaknesses identified (pre-change)

- Dashboard: flat tool list, no category grouping in main view (categories
  exist only as labels per card) — spec wants Planning/Math/Teaching/
  Classroom grouping.
- Whiteboard: dense chrome; header/tool organization needs contextual
  polish (canvas itself untouched).
- Math Studio: not yet UX-reviewed this program.
- Lesson Planner: functional but plain field stacking; grouping/labels
  can improve.
- Math Toolbox: adequate after P4 (Enter binding); minor polish only.

## Screenshots

None captured — GUI launch not exercised in this environment;
verification is code-level + deferred visual pass (documented honestly
in PHASE_5_VISUAL_VERIFICATION.md).
