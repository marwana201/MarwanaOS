# Phase 5 Preparation — Teacher Workspace

Date: 2026-11-27 · Read-only prep; no Phase 5 implementation started.

## Architecture map

**Hub**: `apps/teacher_workspace.py` (261 ln) — `TOOLS` dict (7 tools),
`PRESETS` dict (4 workspace layouts w/ SnapPositions), deep links
(`_todays_lesson_index`, `_latest_math_document_id`), shortcuts dialog.
This hub pattern is the consistency model for the whole platform.

| Tool | File | Lines | Storage/format | Risk |
|---|---|---|---|---|
| Lesson Planner | apps/lesson_planner.py | ~175 | `lessons.json` | Low — Phase 4 fixes landed (hint-strip) |
| Teaching Library | apps/teaching_library.py | 210 | `library.json` (name/path/category/favorite/notes) | Low |
| Math Studio | apps/math_studio.py | 453 | `core.math_studio.load_documents()` doc store | Medium — document model |
| Whiteboard v2 | apps/whiteboard_shell_v2.py | 2654 | `.mwb` files + `WhiteboardDocument` model | **HIGH** — largest app, geometry engine, layers, selection, undo |
| Classroom Timer | apps/classroom_timer.py | 172 | none (session state) | Low — done in P4 |
| Classroom Mode | apps/classroom_mode.py | 84 | none (launcher) | Low — done in P4 |
| Display Guard | apps/display_guard.py | 1263 | Win32 monitor/window state | Medium — ctypes, privacy-critical |

Also relevant: `apps/whiteboard.py` (v1 shim imported by classroom_mode),
`core/whiteboard*` modules, `tools/test_whiteboard_*` (5 test files:
history, model, pages_viewport, persistence, renderer, viewport).

## Existing behavior to preserve

- `.mwb` file format + `WhiteboardDocument`/notebook model — do NOT
  change serialization.
- Geometry Engine, layers, multiselect, undo — core whiteboard features.
- Preset snap layouts in teacher_workspace + classroom_mode.
- Display Guard: monitor enumeration, privacy cover, power protection.
- Math Studio document store API (`load_documents`, document_id open).

## Known UX issues (from P0/P4 audit)

- Whiteboard: canvas/shape colors are document-semantic (keep); toolbars
  likely dense — contextual-controls pass needed; viewport zoom/pan
  redesign is a SEPARATELY planned enhancement — do not fold in.
- Display Guard: 1263 ln Win32 surface — verify UI vs logic split.
- Math Studio: mid-size; check document list UX vs library pattern.
- Cross-tool consistency: teacher_workspace cards are the gold standard;
  align tool headers (icon+title+section_label pattern) everywhere.

## Recommended implementation order

1. Lesson Planner + Teaching Library (already P4-polished — verify only).
2. Classroom Timer + Classroom Mode (done — verify only).
3. Math Studio (mid risk, document UX).
4. Display Guard (logic-heavy; UI polish only).
5. Whiteboard LAST (highest regression risk; `.mwb` + geometry + tests).

## Regression risks

- Whiteboard: `.mwb` compat, undo/history, renderer/viewport tests
  (6 test files exist — run before/after).
- Display Guard: Win32 calls must not break on non-Windows (guarded).
- Teacher Workspace: preset/snap contract, deep-link helpers.

## Testing strategy

- `tools/test_whiteboard_*.py` (6 files) before+after whiteboard work.
- `compileall` + import smoke per touched file.
- Compile-check only for Win32 paths (can't fully exercise headless).
- Visual verification deferred to Phase 11 screenshot pass.
