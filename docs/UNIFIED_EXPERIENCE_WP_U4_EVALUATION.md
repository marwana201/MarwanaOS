# WP-U-4 — Pane Integration Evaluation & Architecture

**Date:** 2026-12-12 · **Status:** research/evaluation only — **no pane
container implemented, no app migrated**. Awaiting owner review.

Evidence base: direct inspection of every candidate's `open_*`
implementation, storage calls, window geometry, i18n coverage and test
files (line counts verified 2026-12-12).

## 1. Comparison table

| App | LoC | Storage | Window | i18n | Deep link | Tests | Verdict |
|---|---|---|---|---|---|---|---|
| Notes | 356 | `notes.json` (off-thread autosave) | 980×660 toplevel | ✓ | `note_id` ✓ | autosave + tutorial target | **Pane** |
| Lesson Planner | 188 | `lessons.json` | 960×660 toplevel | ✓ | `lesson_index` ✓ | lesson_* suite (20+ files) | **Pane** |
| Teaching Library | 227 | `library.json` | 1000×660 toplevel | ✓ | — | — | **Pane** |
| Math Toolbox | 122 | none (stateless) | 820×640 toplevel | ✓ | — | — | **Pane** (phase B) |
| Calculator | 137 | `calculator_history.json` | 470×660 numpad | partial | — | — | **Dedicated** |
| Classroom Timer | 178 | none (in-memory) | 620×520 toplevel | ✓ | — | classroom_* tests | **Hybrid** |
| Calendar | 1098 | `calendar.json`+`tasks.json` | 880×640 toplevel | ✓ | `event` kind ✓ | — | **Hybrid** (phase C) |
| Classroom Mode | 86 | none | 820×500 orchestrator | ✓ | — | — | **Dedicated** |
| Task Manager | 86 | none | 860×620 live grid | ✓ | — | — | **Dedicated** |
| Teacher Workspace | 326 | reads lessons.json | 1120×720 hub | ✓ | — | lesson_workspace_assistant | **Dedicated** |
| Marwana Chat | 1171 | sessions/providers | complex + R4H WIP | ✓ | — | extensive suite | **Defer** |
| Whiteboard / Math Studio / MarwanAI | — | — | dedicated workspaces | — | — | — | **Dedicated** (binding WP-0) |
| Connected suite | — | backend | own windows | ✓ | `Destination` ✓ | extensive | **Dedicated** (binding WP-0) |
| File Manager / Terminal / System Monitor / Display Guard | — | mixed | utilities | — | — | — | **Dedicated** (binding WP-0) |

## 2. Per-candidate evaluation

### Notes — **PANE** (primary candidate)
- Functionally self-contained: sidebar list + editor + autosave.
- Storage already off-UI-thread and crash-safe; `note_id` deep link and
  `activate_app` route (`kind="note"`) exist since WP-U-2.
- Pane fit: list+editor works at ~500 px width; standalone remains for
  focused writing.
- Required change: extract content builder to accept a parent frame
  (`open_notes(app, note_id=None, parent=None)` — when `parent` is a
  frame, skip `CTkToplevel`/`register_window`/window chrome).
- Risk: LOW — smallest refactor surface; autosave serializes state so
  pane↔window switching is safe. Concurrent pane+window editing of the
  same note is the only real risk → mitigate with "pane is view+edit,
  window is canonical" or single-instance rule.

### Lesson Planner — **PANE**
- 188 lines, form/list CRUD over `lessons.json`, `lesson_index` deep
  link already routed. Teacher value high (daily use beside teaching
  tools).
- Same parent-param refactor; lessons are index-addressed so pane and
  window stay consistent through the shared JSON store.
- Risk: LOW-MEDIUM — 20+ lesson tests exist; pane must not break the
  lesson-context/orchestrator integrations (`core.lesson_context`).

### Teaching Library — **PANE**
- 227 lines, `library.json` records + metadata edit dialog; files open
  via OS handler (unchanged in pane).
- Value: material lookup while teaching — exactly the pane use case.
- Risk: LOW — no in-pane file preview needed.

### Math Toolbox — **PANE** (phase B)
- 122 lines, stateless scientific calculator/tools (`SAFE` eval).
- No storage → zero consistency risk; quick-access pane next to
  Whiteboard/Math Studio fits "Create & Teach".
- Caveat: overlaps Calculator; pane version should be the toolbox
  (expression bar), Calculator window stays the numpad utility.

### Calculator — **DEDICATED**
- Numpad needs ~430 px width and keyboard-first flow; history JSON is
  trivial. Utility class per WP-U-1 — a pane adds chrome without value.

### Classroom Timer — **HYBRID**
- Compact countdown fits a pane, BUT state is in-memory only — closing
  the pane kills the timer. Full window (with alarm/presentation) must
  stay canonical. Proposal: pane = remote-control/view of the running
  timer window (not a second timer) — requires a small shared-state
  hook; alternatively keep dedicated until that exists. **Defer pane,
  keep hybrid option documented.**

### Calendar — **HYBRID** (phase C)
- 1098 lines, month grid + tasks; pane could show "today/agenda" but
  the month grid wants a window. `event` deep link exists. Revisit
after pane infrastructure proves itself.

### Classroom Mode — **DEDICATED**
- It is a window-tiling orchestrator (opens Display Guard/Timer/
  Toolbox/Whiteboard and snaps them). A pane cannot host "open 4
  windows" semantics; it complements the unified shell, not replaces it.

### Task Manager — **DEDICATED**
- Live psutil process grid; utility/system class, needs width and
  always-on semantics. WP-U-1 classification confirmed.

### Teacher Workspace — **DEDICATED**
- Preset launcher/hub overlapping the Unified Launcher role; pane adds
  nothing. Re-evaluate only if the launcher proves insufficient.

### Marwana Chat — **DEFER**
- 1171 lines, provider/session complexity, **active R4f/ANIMATION WIP**
  in `apps/marwana_chat.py` + `marwana_chat_parts/`. Explicit WP
  boundary: no changes until R4H is separately accepted.

## 3. Pane-container architecture (proposal only)

**"Focus Pane"** — one shared side panel in the desktop shell hosting a
single pane app at a time:

- **Host:** `ui/desktop.py` right-side pane (or bottom drawer), toggled
  from taskbar/launcher; width ~480–560 logical px, glass surface via
  `ui/glass.py`, theme via WP-DS-01 `resolve()`.
- **Activation:** `activate_app(app, app_id, surface="pane")` — new
  optional parameter; pane-capable apps get a registered
  `AppRoute(pane_builder=...)`. Window reuse semantics unchanged:
  untargeted window activation still reuses the toplevel; pane
  activation is explicit, never implicit.
- **App contract:** each pane candidate exposes
  `build_<app>_pane(parent) -> widget` (or `open_*(app, parent=frame)`)
  reusing the SAME storage/services/i18n — no duplicated logic. The
  standalone `open_*` window remains fully functional (binding rule).
- **State rule:** pane apps must be rebuild-safe (reload from JSON on
  open). Notes/Lesson Planner/Library already are; in-memory apps are
  excluded by classification.
- **Deep links:** existing kinds (`note`, `lesson`) can target
  `surface="pane"` when the caller wants glanceable context; window
  remains the canonical edit surface initially.
- **No second registry, no parallel storage, no hidden duplication:**
  the pane is a *view host*, apps remain registry-owned.

## 4. Phased migration roadmap (value-ordered)

| Phase | Apps | Rationale |
|---|---|---|
| **A — pilot** | Notes → Lesson Planner → Teaching Library | Highest daily teacher value, lowest risk, existing deep links |
| **B — quick tools** | Math Toolbox pane; Classroom Timer evaluation (shared-state hook first) | Stateless/cheap wins after container proven |
| **C — revisit** | Calendar agenda pane; Classroom Timer if state hook lands | Only if A/B acceptance criteria met |
| **— never/blocked** | Marwana Chat (R4H), all binding dedicated apps | WP-0 §0 conditions |

## 5. Risk analysis

| Risk | Likelihood | Mitigation |
|---|---|---|
| Concurrent pane+window writes to same JSON | Medium | pane=secondary surface; app-level write lock or "pane reloads on focus" rule |
| Pane steals focus/keyboard from fullscreen teaching apps | Medium | pane only opens on explicit user action; never auto-opens during lessons (`classroom_quiet` precedent) |
| Refactor breaks standalone window | Low-Med | parent-param is additive; standalone path byte-identical; per-app regression tests |
| State loss for in-memory apps | — | excluded by classification (Timer→Hybrid only) |
| Scope creep into reskin | Low | pane uses existing factories; no app reskin |

## 6. Acceptance criteria (per migrated app)

1. Standalone window opens, works and passes existing tests unchanged.
2. Pane opens via `activate_app(..., surface="pane")`, reuses focus,
   deep-links (`note`/`lesson`) work in both surfaces.
3. Create→edit→persist round-trip identical in pane and window.
4. Theme (dark/light) + i18n (nl/en) parity in pane.
5. No regression in `test/` + relevant `tools/` suites.
6. Pane close/reopen loses no persisted data.

## 7. Git status

HEAD `73a594d`, `origin/main` `7eedca7` — 14 unpushed commits, remote
untouched; **documentation only, no commit**. ~605 WIP entries preserved.
