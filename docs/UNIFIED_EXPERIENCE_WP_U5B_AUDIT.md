# WP-U-5B — Focus Pane Stabilization & Extensibility Audit

**Date:** 2026-12-12 · **Status:** audit + targeted fixes, uncommitted —
awaiting owner review. No second pane app integrated.

**Verdict: GO WITH LIMITATIONS** — the architecture is sound for a
second pane app (Lesson Planner) after the fixes below; residual risks
are documented, none blocking.

## 1. Start state

- branch `main`, HEAD `73a594d`, `origin/main` `7eedca7`, 14 unpushed
  commits, ~623 WIP entries — all preserved; no staging/commit/push.
- WP-U-5A reference values confirmed accurate.

## 2. Recent-apps finding & fix — RESOLVED

**Finding:** pane activation bypassed `AppRegistry.launch()`, so pane
opens never reached `recent_apps`/`recent_apps_ts` while window opens
did — inconsistent app identity for the same user action.

**Fix:** extracted `AppRegistry.record_recent(name)` (identical logic,
name-deduped, timestamped); `launch()` now delegates to it; the
`activate_app` pane branch calls it **only after a successful
`pane.show()`** — failed builds, `None` returns and internal rebuilds
never register. Pane↔window transitions share the `"Notes"` identity,
so no double registration (dedupe by name, re-activation re-orders).

**Tests:** 4 new cases (records once, nothing on failure/`None`,
dedupe+order+timestamp via real `AppRegistry` against isolated data
dir) + real-Tk `recent_apps has Notes` check in both themes.

## 3. Same-ID concurrent edits — RESOLVED (was real data-loss risk)

**Finding (confirmed by code trace + a caught regression):** the WP-U-5A
merge protected *different* ids, but for the **same id** last-writer-wins
applied wholesale — including a nastier sub-case: `toggle_favorite` on a
note another surface had edited would write back the stale title/body
and silently revert their content edit.

**Fix — optimistic concurrency via content fingerprints:**
- `state["base"]` maps `id → (title, body)` as last disk-synced
  (init from load, `load()`, `_reload_from_disk`, and resynced to the
  merged payload after every successful persist).
- `_merge_touched()` resolves touched ids where disk also changed:
  - disk unchanged / convergent edit → ours wins;
  - **metadata-only touch** (favorite) → disk content kept + our flag;
  - **genuine both-edited conflict** → ours keeps the id, disk version
    preserved as `<id>__conflict_<ms>_<seq>` titled with localized
    `notes.conflict_suffix` — **no work lost in either direction**.
- Delete still beats update; touched-resurrect after external delete
  remains explicit (documented).
- During implementation a baseline bug (base updated at `save()` time)
  caused autosave loss — caught by the real-Tk suite and fixed: base
  now tracks disk-sync state, not latest edit.

**Residual (documented):** the *editor* can still hold stale text if a
note is edited in surface B while surface A has it open — A's next save
on that id produces a conflict copy rather than a silent merge. This is
the safe direction (nothing lost); `_surface_reload`/pane rebuild bound
the staleness window. True field-level merge is out of scope.

## 4. Theme audit — RESOLVED

**Finding:** notes.py passed ~10 legacy dark constants (`BG`, `BG_ALT`,
`BG_DEEPEST`, `PANEL*`, `BORDER`, `TEXT`, `MUTED`) directly to widgets —
pane and window shared the builder so both were identically dark-only;
light mode would have shown dark surfaces inside a light pane.

**Fix:** local `resolve()` shadowing at the top of `open_notes()` —
dark values are byte-identical to the constants (token map mirrors
them), light mode now gets the shared ramp. Both surfaces are
dual-theme with zero per-call-site edits. Accent/status colors are
theme-independent by design. No redesign; factories were already
theme-aware from WP-U-2.

## 5. Generics audit — hardened, contract documented

| Aspect | State after 5B |
|---|---|
| Lifecycle/cleanup | `_teardown` flushes `_pane_flush` + destroys host; `close()` always `place_forget`; builder failure now resets `_open` and hides the pane before re-raising → `activate_app` window fallback stays clean |
| Host ownership | pane owns `_frame`/`_body`; builders receive a plain frame — **contract: build into `host`, never create toplevels or `register_window`** |
| Fresh rebuild | `show()` always tears down + rebuilds (rebuild-on-focus) |
| Resize | debounced relayout (pending job cancelled before reschedule — was un-cancelled) |
| Focus/keyboard | app-owned (`schedule_focus` in Notes); pane close leaves focus on desktop — acceptable |
| Error/fallback | builder exception → clean close + raise → window path; missing host → window path |
| Theme refresh | chrome resolves at creation; live theme switch needs shell-wide refresh (pre-existing limitation, same as taskbar) |
| Deep nav | `nav_kwargs` passthrough via route `launch_kwargs`; `note_id` verified |
| App switch/close | single `_current`; flush-before-destroy preserves autosave |

**Minimum interface for future pane apps:** an `open_*` accepting
`container=<frame>` that (a) builds only into the frame, (b) returns the
content widget, (c) exposes `_pane_flush` for save-on-close (optional but
recommended for stateful apps), and registration of one builder in
`ui/focus_pane._BUILDERS` + `pane_supported=True` on its `AppRoute`.
Lesson Planner fits this contract (JSON store + index deep link).

## 6. Files changed (5B)

| File | Change |
|---|---|
| `core/app_registry.py` | `record_recent()` extracted; `launch()` delegates |
| `core/app_navigation.py` | pane branch records recency on success only |
| `apps/notes.py` | merge v2 (`_merge_touched`, `base` fingerprints, conflict copies), theme-resolved locals |
| `ui/focus_pane.py` | lifecycle hardening (teardown flags, failure cleanup, relayout debounce) |
| `locales/en.json`, `nl.json` | `notes.conflict_suffix` |
| `test/test_focus_pane_notes.py` | +10 tests (98 total in focused run) |

## 7. Test results

- Focused suite: **98/98 PASS** (18→28 new/updated WP-U-5* tests).
- Real-Tk verify: **26/26 PASS** both themes (incl. recent_apps,
  autosave, transitions, rebuild-fresh).
- `tools/test_notes_autosave.py`: **6/6 OK**.
- Full `test/` discover: **299 ran, 2 failed, 4 errors** — identical
  pre-existing set (`notif_sse` i18n WIP, `pydantic_settings` env).
  **Zero new failures.**

## 8. Remaining risks

- Stale-editor conflict copies (safe direction, documented above).
- Quick Notes widget still does unguarded read-modify-write — its edits
  can be lost to a racing Notes persist (pre-existing; merge preserves
  the widget's record whenever Notes didn't touch that id).
- Pane bypasses `registry.launch` side-effects beyond recents (loader,
  fullscreen flag) — intentional; window path unchanged.
- Live theme switch doesn't restyle an open pane (shell-wide
  limitation).

## 9. Advice for WP-U-5C (Lesson Planner evaluation)

GO — prerequisites met: contract documented, lifecycle hardened,
recents unified, conflict-safe persistence pattern proven on Notes.
Lesson Planner additionally needs: `container=` param + `_pane_flush`
(if it has unsaved state), builder registration, route `pane_supported`,
and verification that its lesson-context/orchestrator integrations
(`core.lesson_context`) tolerate a non-toplevel host. Teaching Library
can follow the same pattern afterward.

## 10. Git status

HEAD `73a594d`, `origin/main` `7eedca7` — 14 unpushed commits, remote
untouched, **no commit**. ~623 WIP entries preserved incl. MarwanAI
ANIMATION_03 and user's parallel WIP.

**Stopped after the audit — no further pane integrations without
separate approval.**
