# WP-U-5C — Lesson Planner Focus Pane Evaluation

**Date:** 2026-12-12 · **Status:** evaluation only — **no pane
implemented**. Awaiting owner review.

## 1. Summary & verdict

**GO WITH LIMITATIONS.** Lesson Planner is structurally *simpler* than
Notes (no autosave, no background threads, synchronous writes, fully
i18n'd, scrollable form already) and fits the proven Focus Pane
contract with one additive `container=` param. Two real adaptations are
required: **pane-width layout** (~250 px sidebar is too wide for a
~460 px pane) and **write-merge discipline** (whole-list
`write_json` from two surfaces can drop each other's lessons). Neither
is architectural; both are bounded. The standalone window must remain
byte-identical in behavior.

## 2. Architecture analysis (verified in code)

`apps/lesson_planner.py` — 192 lines, single `open_lesson_planner(app,
lesson_index=None)`:

- **UI:** left `CTkScrollableFrame` (250 px, lesson list + "New lesson"
  + empty state) + right `CTkScrollableFrame` form (title, date,
  goals/phases/notes textboxes with hint placeholders, Save /
  Duplicate / Export / Delete buttons). The user's recent WIP already
  made `main` scrollable — directly benefits a short pane.
- **Storage:** `lessons.json` — flat list of
  `{title, date, goals, phases, notes}`. **No ids, no autosave, no
  dirty tracking, no persist threads.** Writes are synchronous
  `write_json` inside `save()`/`remove()`/`duplicate()` on the UI
  thread.
- **Deep link:** `kind="lesson"`, `target_id=<index>` →
  `{"lesson_index": int}` via existing AppRoute
  (`multi_instance=True` for targeted activation).
- **Other surfaces/dialogs:** only `export_txt()` →
  `filedialog.asksaveasfilename(parent=window)` — `parent` must become
  `window.winfo_toplevel()` in pane mode (same fix Notes needed for
  messageboxes).
- **Keyboard/focus:** no `schedule_focus`, no shortcuts — nothing to
  port; parity is automatic.
- **Theme/i18n:** same legacy dark constants as Notes had
  (`BG/BG_DEEPEST/PANEL*/BORDER/TEXT/MUTED`) → identical
  `resolve()`-shadowing fix applies. All visible text already `tr()`.
- **Close semantics:** closing the window **silently discards unsaved
  form edits** (no protocol, no dirty flag) — pre-existing behavior;
  pane must match it, not "improve" it unilaterally.

## 3. Current functionality & storage consumers

| Consumer | Access | Notes |
|---|---|---|
| `apps/lesson_planner.py` | sole **writer** | index-addressed list |
| `apps/teacher_workspace.py` | read-only | `_todays_lesson_index()` matches `date == today` → **index**; preset stats count lessons |
| `core/search_engine.py` | read-only | `_lesson_results` enumerates → `lesson_index` payloads |
| `ui/search_actions.py` | deep-link caller | routes via `activate_app` w/ direct-open fallback |

Pane adds a **second writer surface** — today there is exactly one.

## 4. Pane suitability vs the proven contract

| Contract item | Assessment |
|---|---|
| `container=` builder | ✅ additive — same pattern as `open_notes`; skip toplevel/title/geometry/minsize/`register_window`/`return window` semantics (return the container) |
| `pane_supported` route | ✅ one flag on existing AppRoute |
| Lifecycle/cleanup | ✅ trivial — no threads, no pending writes; `_pane_flush` can be a no-op or omitted (form state is ephemeral by design) |
| Rebuild-on-focus | ✅ free — pane `show()` rebuilds; window gets `_surface_reload` hook (cheap: re-read list + re-render, skip when a lesson is selected-and-dirty… note: there is no dirty flag, so reload is always safe *unless* the user has unsaved form edits — see §6) |
| Deep links | ⚠️ `lesson_index` works but is **index-fragile** (insert/delete/duplicate shifts indices — pre-existing; search results and teacher-workspace "today" lookup share the fragility). Pane does not worsen it; document |
| Window fallback | ✅ unchanged |
| **Width** | ❌→🔧 left sidebar fixed 250 px; at ~460 px pane the form gets ~190 px. Needs `sidebar_width`/collapsed adaptation |
| **Concurrent writes** | ❌→🔧 whole-list `write_json` — last save wins *everything*, including the other surface's appended lessons |

**Classification:** *geschikt met beperkte aanpassingen* — not
turnkey, not window-only.

## 5. UX proposal for the pane (~460 px)

- **Header (pane chrome, already generic):** "Lesplanning" title +
  ↗ window + ✕ close.
- **List:** narrow sidebar (~120–140 px) showing `date` + truncated
  title; "New lesson" button on top; selected row highlighted as today.
  A collapse toggle (☰) is a *phase-2* nicety, not required — the
  scrollable form already handles vertical space.
- **Form:** unchanged field order (title → date → goals → phases →
  notes → actions); the existing scrollable `main` makes it usable at
  pane height. Save/Duplicate/Delete stay; Export stays (dialog
  parents toplevel).
- **During a lesson:** pane is glanceable/editable; nothing auto-opens
  it (explicit activation only, per WP-U-2/5A semantics).
- **Window parity:** every function remains in both surfaces — the
  pane is a second view, never a reduced feature set.

## 6. Risk analysis (vs Notes pilot)

| Risk | Notes pilot | Lesson Planner | Mitigation |
|---|---|---|---|
| Concurrent writes | per-id merge + conflict copies | **whole-list overwrite** — worse primitive | reload-before-write at action time (§8) |
| Data loss on close | autosave + flush join | unsaved form edits dropped — **pre-existing**, pane matches | keep parity; optional dirty-guard later |
| Selection/state loss | rebuild-on-focus reloads | same — selected index resets on pane reopen | acceptable parity; deep link restores |
| Same-lesson dual edits | conflict copy | last save wins per lesson | document; stable-id migration is the real fix (phase 3) |
| Dialog parenting | fixed via `winfo_toplevel()` | `export_txt` needs same one-line fix | required change |
| Index drift | n/a (id-keyed) | deep links/search/"today" all index-based | pre-existing; recommend stable ids later |
| Theme | fixed via resolve() | same fix, copy pattern | required change |
| Regressions | stress suite exists | 20+ `test_lesson_*` core tests unaffected (they don't touch this UI); no dedicated Tk stress test | add pane tests |

## 7. Differences vs the Notes reference

- **No autosave/persist threads** → no `_pane_flush` complexity, no
  merge worker; writes are synchronous and user-initiated.
- **No stable ids** → Notes' id-keyed merge doesn't transfer; the
  equivalent protection is *reload-before-write* (read disk inside the
  action, apply the form state, write) which is simpler and sufficient
  for manual saves.
- **Index selection** vs Notes' id selection — deep-link and
  reload-on-focus must guard `0 <= index < len(lessons)` (already done
  for `lesson_index` param).
- **Form is ephemeral until Save** — pane close needs no flush; a
  `_surface_reload` that discards in-progress form edits is *consistent*
  with window semantics but should skip reload while the form is
  "dirty"… which doesn't exist yet → recommend a minimal dirty flag as
  part of phase 1 (small, additive).

## 8. Required preparatory changes (before any pane builder)

1. `open_lesson_planner(app, lesson_index=None, *, container=None)` —
   additive; pane mode skips toplevel/register/chrome, narrows sidebar
   (~130 px), returns container.
2. `resolve()`-shadowing for the same ~8 constants (dark-identical).
3. `export_txt` parent → `window.winfo_toplevel()`.
4. **Reload-before-write** in `save()`/`remove()`/`duplicate()`:
   re-read `lessons.json` inside the action and reconcile (apply form
   item at selected index / append / remove-by-content-match) so a
   second surface's lessons are never dropped. ~30 lines, UI-thread,
   no threads.
5. Minimal **dirty flag** (fields differ from loaded lesson) so
   `_surface_reload`/pane rebuild can avoid discarding unsaved edits —
   and optionally a close-confirm later (parity decision for owner).
6. Builder + `pane_supported=True` + `focus_pane._TITLES` entry
   (`lesson_planner.title` key exists).
7. i18n: likely zero new keys (all UI text already `tr()`); add only
   what the collapse toggle needs if implemented.

## 9. Phased implementation proposal

| Phase | Content | Risk |
|---|---|---|
| **5C-1 prep** | items 1–5 above in window mode only + tests | low — window behavior must stay identical |
| **5C-2 pane** | builder registration, route flag, pane UX pass, screenshots | low — reuses proven host |
| **5C-3 hardening** | optional dirty-close confirm, stable lesson ids (additive `id` field, lazy-assign on load — enables Notes-style merge + robust deep links), sidebar collapse | medium — touches storage shape; defer to owner decision |

Keep phase 1 minimal: container param + theme + dialog parent +
reload-before-write + dirty flag. No new architecture layers.

## 10. Test plan

Headless (`test/test_focus_pane_lesson_planner.py`):
- route `pane_supported` + `lesson_index` kwargs mapping;
- reload-before-write merge cases (edit-at-index, append-new,
  remove-shifted-index, concurrent-append preservation);
- dirty-flag transitions; locale parity for any new keys.

Real-Tk (extend verify pattern):
- pane open/close/reopen; deep link `kind="lesson"`;
- pane↔window transitions; window survives;
- save→disk→other-surface-reload round-trip;
- export dialog parent (smoke); dark/light screenshots;
- existing `test_lesson_*` suite regression.

## 11. Git status

HEAD `73a594d`, `origin/main` `7eedca7` — 14 unpushed commits, remote
untouched, **no commit**, ~630 WIP entries preserved (incl. user's
fresh lesson_planner scrollable-frame WIP, respected — pane work builds
on it, not around it).

**Stopped after evaluation — awaiting owner review. No pane code
written.**
