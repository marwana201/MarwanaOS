# Unified Experience — WP-U-1 Preparation (proposal, NOT implemented)

**Date:** 2026-12-12 · **Status:** research + proposal for owner review.
WP-0 approved with binding conditions (§0 of WP-0 doc): dedicated
windows are first-class; no standalone removal before a tested
replacement; WP-DS-01 precedes all module integration. **No code was
written for this WP.**

---

## Part 1 — Navigation contract proposal: `activate_app`

### 1.1 What exists today (verified)

- `core/app_registry.py` — `AppDefinition(name, icon, description,
  category, command, hidden, fullscreen_start, requires_authentication)`;
  lazy `command` resolves `open_*(app)` on first launch;
  `launch()` adds recent-apps config, fullscreen flag, loading card;
  `by_name()/by_names()/search()` lookups. **No deep-link or reuse
  contract** — each `open_*` creates a fresh `CTkToplevel`; duplicates
  are possible today.
- `core/connected/navigation.py` — `Destination(kind, id)` validated
  hint (kinds: conversation, workspace, document, colleague,
  notification); `destination_from_metadata()` for notification
  payloads; `find_connected_window()` scans `window_manager.OPEN_WINDOWS`
  for `_connected_controller`; `activate_connected(app, dest)` reuses
  the live window (lift/focus + `ctrl._navigate_to(dest)`) or opens via
  `open_connected_window(app, navigate_to=dest)`; controller holds
  `_pending_nav` until services are ready, then re-fetches +
  re-authorizes the target through the authenticated service layer.
- `core/window_manager.py` — `OPEN_WINDOWS` dict keyed by window
  object (not title); `register_window()` tracks geometry/focus;
  `clamp_geometry_to_work_area`, `snap_window`, `request_fullscreen`.
- Symmetric deep links already live: Chat → Connected
  (`chat_window.py:983`), Workspaces → Connected
  (`workspaces_window.py:922`), Notifications → Connected
  (`notifications_window.py:473`), Connected → standalone escape
  hatches (13.5).
- `ui/auth_gate.py` — `requires_authentication` flag on AppDefinition;
  sign-in return navigation via `consume_pending`.

### 1.2 Proposed contract

```python
activate_app(app, app_id: str, kind: str | None = None,
             target_id: str | None = None) -> window | None
```

Lives in `core/app_registry.py` (or a thin `core/navigation.py` that
re-exports Connected's `Destination` for Connected targets).

**Behavior spec:**

| Aspect | Proposal |
|---|---|
| App validation | `app_id` must resolve via `registry.by_name()`; unknown/hidden → return None + optional status callback. `requires_authentication` routes through existing `auth_gate` first. |
| Destination kinds | Two namespaces: **Connected kinds** reuse `navigation.KINDS` verbatim (conversation, workspace, document, colleague, notification); **app-local kinds** registered per module (e.g. `note`, `lesson`, `event`, `session`, `board`). Single `Destination` type extended with an `app` qualifier, or a parallel `AppDestination(app_id, kind, id)`. |
| Target validation | Same `_ID_RE` (`^[A-Za-z0-9_\-]{1,64}$`) hygiene; **authorization is never in the hint** — each module re-fetches/re-authorizes on arrival (Connected already does this; app-local targets are local data → integrity check only). |
| Window reuse | Scan `OPEN_WINDOWS` for a window tagged with the app (new `_app_id` attribute set at `register_window` time, mirroring `_connected_controller`); lift+focus if alive, else launch via `registry.launch()`. Singleton-per-app is the default; multi-instance apps opt out explicitly. |
| Pending navigation | Module windows accept `pending_target` (Connected's `_pending_nav` pattern generalized): queue the destination, resolve after init/services ready, drop safely on failure. |
| Fallback | Unknown app/kind/target → activate the app without target (best effort) + surface honest status (`connected.nav_unavailable` pattern); never crash, never bypass auth. |
| Symmetric links | `activate_app` is direction-agnostic: any module can link into any other; existing Connected `activate_connected` becomes a thin wrapper (`activate_app("Connected", kind=…)`). |
| Compatibility | `Destination`/`destination_from_metadata`/notification flow unchanged — Connected internals keep their type; the generic layer maps `app_id="Connected"` onto it. No changes to notification payload schema. |

**Migration risks (documented, not implemented):**
- `open_*` signatures differ (`open_notes(app, note_id=None)`,
  `open_lesson_planner(app, lesson_index=None)`,
  `open_connected_window(app, navigate_to=…)`) — contract needs a
  per-app adapter table, not signature changes.
- Multi-window apps (MarwanAI sessions, Whiteboard docs) need
  instance-keyed reuse (`kind+id` → window), not singleton reuse.
- `fullscreen_start`/`hidden`/loader behavior must be preserved —
  `activate_app` should delegate launch to `registry.launch()`.
- Auth-gated apps: pending-nav must survive the sign-in round-trip
  (`auth_gate.consume_pending` already supports this for Connected).

## Part 2 — Pane-able module classification

Method: each candidate inspected for window type, storage, deps,
tests, and pane suitability. **All are `CTkToplevel` +
`register_window`, no singleton guards** (duplicates possible today).

| Module | Function | Window/lifecycle | Storage/state | Deps | Tests | Pane-suitable? | Risk | Recommendation |
|---|---|---|---|---|---|---|---|---|
| **Notes** (356 ln) | Local notes, search, autosave | Toplevel "NOTES" | `notes.json` via read/write_json, bg autosave | — | `test_notes_autosave`, tutorial target | **Yes** — list+editor fits a pane | Low | **Pane candidate** — verify autosave + open-note deep link |
| **Calculator** (137 ln) | Scientific calculator + history | Toplevel "REKENMACHINE" | `calculator_history.json` (50 entries) | — | none dedicated | Marginal — tiny utility; pane adds little | Low | **Keep dedicated** (utility class) or optional pane; low value either way |
| **Classroom Timer** (178 ln) | Timers + presentation display screen | Toplevel "TIJDENS" + second display Toplevel | in-memory timer state | — | none dedicated | Partial — main UI pane-able, **display screen must stay a window** | Medium (dual-window) | **Hybrid**: controls pane-able later; display stays dedicated |
| **Lesson Planner** (188 ln) | CRUD lesson plans | Toplevel "LESPLANNER", `lesson_index` param | `lessons.json` | — | lesson lifecycle/context tests (indirect) | **Yes** — form/list fits pane; `lesson_index` maps to `kind="lesson"` | Low-Med | **Pane candidate** |
| **Teaching Library** (227 ln) | Organize materials, open files | Toplevel "LES MATERIAAL" + file dialog | `library.json` records | file dialogs | none dedicated | Yes — list pane-able; file open stays OS dialog | Low | **Pane candidate** |
| **Task Manager** (85 ln) | Live process list/memory | Toplevel "TASK MANAGER", 1s refresh | none (live psutil) | `psutil`, `core.system` | none dedicated | Marginal — monitoring utility | Low | **Keep dedicated** (utility class) |
| **MARWANA CHAT** (1171 ln + `marwana_chat_parts/`) | Local AI chat, streaming, lesson flow, providers | Toplevel "MARWANA CHAT", mixin architecture | `core.chat_sessions`, config, provider state | Ollama/cloud providers, `core.ai_lab`, lesson_flow | `test_marwana_chat`, provider/qa suites | **No** — streaming conversation surface ≈ Connected conversations; pane would duplicate chat UX | High (provider/session complexity, active R4f migration WIP) | **Keep dedicated**; revisit only if unified chat strategy decided |
| **Calendar** (1098 ln) | Month view + events/tasks | Toplevel "AGENDA" | `calendar.json`, `tasks.json` | — | none dedicated | Possible but large; month grid wants space | Medium | **Defer** — dedicated until pane container proven |
| **Math Toolbox** (122 ln) | Calculations/teaching tools hub | Toplevel "MATH-TOOLS" | minimal | — | none dedicated | It's already a hub of small tools | Low | **Evaluate as pane container** for calculator-class tools |
| **Classroom Mode** (86 ln) | Focused teaching workspace, snap | Toplevel "LES MODUS" | minimal | window_manager snap | none dedicated | No — presentation mode semantics | Low | **Keep dedicated** |
| **Teacher Workspace** (326 ln) | Hub linking lessons/library/classroom | Toplevel "TEACHER WORKSPACE" | reads lessons.json/library.json | — | none dedicated | It's a launcher/hub — overlaps unified nav | Med (functional overlap) | **Keep dedicated for now**; unified nav may absorb its role later |
| **File Manager** (391 ln) | Browse files/folders, previews | Toplevel "FILE MANAGER" | FS state | — | `test_file_manager_nav` | No — spatial browser | Low | **Keep dedicated** |
| **Terminal** (186 ln) | Embedded terminal | Toplevel "TERMINAL" | session state | — | none dedicated | No | Low | **Keep dedicated** |
| **System Monitor** (120 ln) | CPU/mem stats | Toplevel "SYSTEM MONITOR" | none | `core.system` | none dedicated | Marginal | Low | **Keep dedicated** (utility class) |
| **Display Guard** (2459 ln) | Privacy/power protection, fullscreen | Toplevel, always-on semantics | config | — | `test_display_guard_fase3` | **No** — system-level guard | High | **Keep dedicated** (protected utility) |

**Matrix conclusion:** genuine pane candidates are **Notes,
Lesson Planner, Teaching Library** (CRUD-on-JSON, form/list UIs,
existing `*_index`/`note_id` params map cleanly to deep-link kinds).
Everything else stays dedicated — either utility class, spatial/
presentation semantics, provider complexity, or active WIP
(MarwanAI migration, teacher workspace overlap).

## Part 3 — Navigation & launcher structure (Deel C, pre-DS-01)

Target shape under **Elegant Floating Glass + Scientific Minimalism**
(no final UI before WP-DS-01):

```
MarwanaOS shell (existing)
├── Launcher / Overview home          ← NEW (WP-U-2)
│     app grid + recents (recent_apps already tracked) + search
│     (registry.search() exists)
├── Connected                        ← hub (exists, unchanged internals)
├── Create & Teach group
│     ├── Whiteboard      (dedicated window, deep-link board/document)
│     ├── Math Studio     (dedicated window, deep-link document)
│     ├── MarwanAI        (dedicated WebView2 window, deep-link session)
│     └── pane-able trio  (Notes / Lesson Planner / Teaching Library)
│           → later: tabs inside a "Workspace" pane window (WP-U-4)
├── Classroom group
│     ├── Classroom Timer (controls; display stays window)
│     ├── Classroom Mode  (dedicated)
│     └── Teacher Workspace (dedicated; nav may absorb hub role)
├── System group
│     ├── File Manager, Terminal, System Monitor, Task Manager,
│     │   Display Guard, Settings, My Account, Notifications,
│     │   Share, Invitations, Owner Console (owner-only)
└── Settings — central surface (WP-U-3): account, Connected prefs,
      notifications, appearance theme, language; per-app settings
      remain in-app but discoverable from nav.
```

- Launcher reuses `AppRegistry.apps` categories (System /
  Productivity / Mathematics / Classroom / Tools / Settings) — no
  second app list.
- Deep-link kinds needed at launch: `conversation`, `workspace`,
  `document`, `notification` (Connected — exist), plus proposed
  app-local `note`, `lesson`, `material`, `session`, `board`.
- Every nav entry calls `activate_app`; windows keep
  `fullscreen_start`/loader/auth behavior via `registry.launch()`.

## Dependencies & risks

1. **WP-DS-01 must land first** (binding condition 3) — nav/launcher
   visuals wait for tokens.
2. `activate_app` needs per-app adapters (open_* signature variance)
   and `_app_id` window tagging — medium complexity, high reuse value.
3. Multi-instance apps (Whiteboard docs, MarwanAI sessions) need
   instance-keyed reuse — defer to per-module WPs.
4. MarwanAI R4H acceptance + commit still pending — nav integration
   of MarwanAI waits for that gate.
5. Pane container itself is new UI — only justified if ≥2 pane
   candidates pass WP-U-4 evaluation; otherwise trio stays dedicated
   windows with deep links (condition 1 allows this).

## Recommended implementation order

1. **WP-U-1a** (this proposal approved) → implement `activate_app`
   contract + `_app_id` tagging + adapters for Connected/Chat/
   Workspaces/Notifications (already deep-linked) — low risk, immediate
   symmetric-link value.
2. **WP-DS-01** design tokens (parallel-safe, prerequisite for UI).
3. **WP-U-2** launcher/overview home.
4. **WP-U-3** central Settings aggregation.
5. **WP-U-4** pane evaluation for Notes/Lesson Planner/Teaching
   Library → pane container only if justified.
6. Per-module deep-link WPs (Whiteboard, Math Studio, MarwanAI) after
   their own gates clear.
