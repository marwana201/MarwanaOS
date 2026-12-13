# WP-MASTER-PRIORITY-02 — Commit Readiness & Localization Closure Audit

**Date:** 2026-12-12 · **Scope:** audit + commit plan only. No staging,
no commits, no file modifications (this report excepted).

## 1. Git inventory (verified)

- Branch `main`, HEAD `73a594d`, `origin/main` `7eedca7` — **14 unpushed commits**.
- Working tree: **668 status entries** (M / D / ??) — all preserved.
- Largest buckets: unrelated parallel WIP ~485 (i18n migration sweeps,
  share/backend, display_guard, ai_providers, assorted apps),
  whiteboard/backend 66, Connected 34, Unified 33, MarwanAI 20,
  Animations 19, Math Studio 11.

## 2. Commit groups

### Group A — AI Math Animations (+ PLAYBACK-01) — **commit-ready, self-contained**

| Files | State |
|---|---|
| `core/math_animation.py` (+105/−7), `core/math_animation_engine.py` (+139/−2) | ANIMATION_05 parameters/bindings — cohesive |
| `core/math_animation_gen.py`, `core/animation_proposals.py`, `tools/mwai_anim_e2e.py`, `tools/test_math_animation_gen.py`, `tools/js_harness.py` | untracked, cohesive |
| `whiteboard/app/src/math/animation{Dynamics,Object,PreviewApp,Runtime}.js`, `animation-preview.html`, `whiteboard/app/test/animation-{menu,parameters}-test.js` | cohesive (PLAYBACK-01 + ANIMATION_05) |
| `apps/marwanai_web/chat_engine.py` (`_animation_sync_preview`) | **inside untracked marwanai_web — belongs to Group C, NOT here** |
| docs: `AI_MATH_ANIMATIONS_*`, `docs/marwanai/ANIMATION_0*` | ride along or docs commit |

- **Exclude:** `ui/animation_engine.py`, `ui/motion.py` (unrelated
  SPEEDS refactor), `apps/math_studio.py`/`core/math_studio.py`/
  `math_whiteboard_transfer.py`/Increment-3.5 tests (mixed WIP),
  `tools/mwai_anim_e2e_result.json` (runtime artifact — never commit),
  `math_studio_documents.json` (runtime artifact).
- **Tests on exact content:** `pytest tools/test_math_animation*.py`
  89/89 PASS (this session); V8 harness `animation-{menu,runtime,
  dynamics,parameters}-test.js` PASS. JS preview-bridge/object tests
  remain Node/Page-limited (documented).
- **Overlap:** none with other groups except shared `locales/*`
  (anim work uses no new tr() keys — verified).

### Group B — MarwanAI Reimagined (+ ANIMATION_01–05, IPC-GUARD-01) — **commit-ready, self-contained, largest**

| Files | State |
|---|---|
| `apps/marwanai_web/` (whole dir, untracked) | R4A–R4H + ANIMATION_01–05 + IPC guard |
| `apps/marwana_chat_parts/` (untracked), `apps/marwana_chat.py` (−3711), `apps/marwana_ai.py` (deleted) | R4F extraction — must commit together |
| `tools/test_marwanai_web_{foundation,chat,r4d,r4e,r4f}.py`, `test_math_ai_document_integration.py` (M) | test suite |
| `docs/marwanai/`, `docs/marwanai_*.md` | reports |

- **Tests:** web suites **153/153 PASS** re-verified this session
  (incl. new IPC-guard test). Known: 10 pre-existing Tk regressions
  (documented, unrelated), model-dependent Ollama selftest.
- **Overlap:** `chat_engine.py` contains ANIMATION_* integration —
  belongs here (Group A's Python anim modules are its dependency;
  commit A first or together).
- **Owner gate:** R4H acceptance = GO WITH LIMITATIONS — commit needs
  explicit authorization (module is entirely untracked).

### Group C — Connected UI duplication repair — **blocked on i18n**

| Files | State |
|---|---|
| `ui/connected_window.py` (M, 26 hunks, +75/−61) | **mixed**: dedup clear-first renders + i18n tr-sweep + other WIP |
| `ui/connected_chat.py`, `ui/connected_teams.py` | check — likely same mix |
| `test/test_connected_ui_dedup.py` (??), `docs/connected/CONNECTED_UI_DUPLICATION_REPORT.md` + 8 screenshots | clean, committable |
| `locales/*` keys `connected.org_*/chat_opened_with/...` (12 keys) | **recovered, values verified** — see §3 |

- **Tests:** 6/6 dedup + 171 connected tests pass on working tree;
  **1 current failure** `test_no_mixed_language_empty_state` — the NL
  catalog value `connected.no_conversations_yet` still contains the
  buggy literal "yet" (value-level defect, see §3.4).
- **Commit path:** crafted per-hunk staging of `connected_window.py`
  (dedup hunks only) — same procedure as WP-MATHANIM-INTEGRATION-01.
  Alternatively commit file whole only if owner accepts the i18n
  sweep riding along (it does — tr() calls need the catalog anyway).

### Group D — Unified Experience WP-U-1a→U-5E — **blocked on i18n**

| Files | State |
|---|---|
| `core/app_navigation.py`, `core/nav_groups.py`, `ui/focus_pane.py` (??) | **clean new files** |
| `test/test_{app_navigation,unified_launcher,settings_center,focus_pane_notes,lesson_planner_pane_foundation}.py` (??) | clean |
| `docs/UNIFIED_*`, `docs/wp_u*/`, `docs/MASTER_*` (??) | clean |
| `apps/notes.py` (14 hunks), `apps/lesson_planner.py` (6), `apps/settings.py` (24), `ui/start_menu.py` (21), `apps/teaching_library.py` (11, i18n-only WIP — NOT pane work) | **mixed**: WP work + i18n sweep + user WIP |
| `locales/*` keys: `focus_pane.*`(3), `notes.title/conflict_suffix`, `lesson_planner.*`(2), `settings.*`(~25), `launcher.*`(~20) | **missing from catalog** — see §3 |

- **Tests on working tree:** 7 failures — ALL missing-locale-key
  assertions (launcher×2, settings×2, lesson_planner×1, focus_pane×1,
  connected-mixed-lang×1). Functional tests all pass.
- **Commit path:** either (a) i18n-closure commit FIRST, then code
  commits go green; or (b) crafted locale-key subsets per commit
  (complex, error-prone — not recommended).

### Group E — i18n catalog foundation — **prerequisite for C & D**

`locales/en.json` + `nl.json` (2777 keys each, perfect parity, 0 empty).
The restored catalog is itself uncommitted parallel-WIP data. Committing
it wholesale is additive/safe and unblocks every WP test. Recommended
as the **first** commit of the sequence, together with the ~95 missing
code-referenced keys (recovery plan §3.5) and the `no_conversations_yet`
NL value fix.

### Not commit-ready (active WIP — exclude)

- ~485 OTHER items: i18n tr() sweeps in ~30 apps, share/backend WIP,
  display_guard, ai_providers, classroom/teacher apps, `core/*` misc.
- `apps/math_studio.py` + Increment-3.5/B6-MS files (mixed unfinished).
- `apps/teaching_library.py` i18n WIP (pane integration = WP-U-5G, future).
- `whiteboard/app/src/{main.js,math/objects.js,contextmenu.js,i18n-nl.js}`
  remainder (i18n WIP; contextmenu.js carries PLAYBACK-01 — see note).
- `tools/mwai_anim_e2e_result.json`, `math_studio_documents.json` —
  runtime artifacts, never commit.
- `core/i18n.py` rewrite — survives, committable with Group E.

## 3. i18n closure audit

### 3.1 Catalog state

- `en.json` = `nl.json` = **2777 keys**, **0 en-only, 0 nl-only,
  0 empty values**. Parity is perfect at key level.
- `core/i18n.py` fallback chain: active lang → en → title-cased key;
  `get_missing_keys()` tracking available for verification.

### 3.2 Missing code-referenced keys — **~95 real** (scan: all
`tr()/T()/_tr()` literals incl. `settings.`-prefixed wrapper args)

| Module | Keys | Workstream | Recoverability |
|---|---|---|---|
| `connected.*` | 12 | Track-B dedup | **FULL — values recovered** from user-diff in session history (`history_6c79…`), EN+NL verified |
| `marwanai.engine.anim_*`/`thinking_anim` | ~14 | ANIMATION_01–05 | **MOSTLY — values recovered** from locale grep outputs (`history_5df7…`) EN+NL; ~2 remain |
| `launcher.*` | ~20 | WP-U-2 | **EN recovered** (file-view block `history_4c3ff…`); NL must be authored (test anchors: `group.create`→"Maken & Lesgeven", `favorites` contains "Favorieten") |
| `settings.*` | ~25 | WP-U-3 | **must be authored**; anchors from `test_settings_center.py`: `nav_general`→"General"/"Algemeen", `connected_open` NL→"Connected openen" |
| `focus_pane.*` | 3 | WP-U-5A | must be authored (no surviving values) |
| `notes.title`, `notes.conflict_suffix`, `lesson_planner.write_failed`, `lesson_planner.conflict_body` | 4 | WP-U-5B/D | `notes.title` ("Notes"/"Notities"), `conflict_body` (EN+NL), `fm.title` recovered; `conflict_suffix`/`write_failed` must be authored |
| old app titles (`calc/cal/fm/term/system_monitor.*/task_manager.*`) | ~11 | parallel i18n migration (unfinished) | `fm.title` recovered ("File Manager"/"Bestandsbeheer"); rest must be authored — these tr() calls are uncommitted WIP |
| `invitations.gate.body`, `share.tab.me` | 2 | e2e script only | script-referenced; author or drop from scope |
| `connected.doc_fallback` | 1 | pre-existing | **likely a code bug**: `connected.document_fallback` exists; recommend code fix to use it (owner decision) |

### 3.3 False positives excluded

- Dynamic prefixes verified resolving: `inv.done.*`, `inv.status.*`,
  `taskbar.effect_*`, `taskbar.tint_*`, `ws.role.*`, `settings.fb_cat_*`,
  `pos_/prio_/size_/speed_/wallpaper_/taskbar_tint_` — all have catalog
  entries for their concrete suffixes.
- Test-fixture literals: `no.such.key`, `nonexistent.sample_key`,
  `builtins.open`, `manifest.json`, `readme.txt`, NOPREFIX literals in
  `test_i18n_foundation.py`/`test_consistency_pack_59.py`.

### 3.4 Value-level defect found

`connected.no_conversations_yet` NL = "Geen gesprekken **yet** — …"
(bilingual bug persisted in restored catalog). Needs value fix:
"Nog geen gesprekken — start een nieuw gesprek om te beginnen."
(Causes the 1 remaining dedup-test failure.)

### 3.5 Fallback catalogs

- `whiteboard/app/src/i18n-nl.js` (untracked WIP, 285 keys) +
  `backend/app/static/shareapp/wb/app/src/i18n-nl.js` (225) — NL-only
  generated fallbacks for `whiteboard.*`; my PLAYBACK-01 keys were
  hand-synced into both. Generator `tools/gen_wb_i18n_fallback.py`
  referenced in header **does not exist** — regeneration path broken
  (owner note).
- EN side has no JS fallback — relies on host bridge `window.t`
  (injected from `locales/en.json` via `core/webview_i18n.py`).

### 3.6 Recovery sources used (provenance)

1. Session-history user-diffs (`history_6c79…`): connected.* EN+NL.
2. Session-history locale grep outputs (`history_5df7…`, `history_4a2a…`):
   marwanai anim keys EN+NL.
3. Session-history file-views (`history_4c3ff…`): launcher.* EN block,
   `notes.title`, `fm.title`.
4. Test-file assertions: launcher/settings anchor values.
5. `dist_preview` packaged catalog (2760 keys): covers everything
   through 2026-12-11 — already merged into current catalog.

## 4. Release readiness

- **Green now:** ANIM (89 pytest + V8), MARWANAI (153), Connected
  suite minus 1 i18n failure, Unified functional tests.
- **Blocked:** Unified + Connected-dedup commits — 7 locale-key test
  failures until Group E lands.
- **Pre-existing (not regressions):** 10 Tk failures (9 m64 + 1
  math_html), 2 `test_connected_notif_sse` i18n failures (documented
  WIP artifacts), model-dependent Ollama selftest, JS tests needing
  Node/Page.
- **1.0.0 blockers:** none new; the i18n closure + commit sequence is
  the gating item, plus owner acceptances (MarwanAI R4H, animations,
  website owner actions).

## 5. Proposed commit order

1. **C0 — i18n foundation:** `locales/{en,nl}.json` (full restored
   catalog + ~95 recovered/authored keys + `no_conversations_yet` fix)
   + `core/i18n.py`. *Gate: owner approves authored translations.*
2. **C1 — AI Math Animations:** Group A files (exclude artifacts +
   unrelated SPEEDS/Increment-3.5 WIP).
3. **C2 — MarwanAI Reimagined:** Group B (module + extraction +
   tests + docs). *Gate: owner commit authorization.*
4. **C3 — Connected dedup:** crafted hunks of `connected_window.py`/
   panes + test + report + screenshots.
5. **C4 — Unified Experience:** `core/app_navigation.py`,
   `core/nav_groups.py`, `ui/focus_pane.py`, new tests, docs — then
   crafted hunks of `notes.py`/`lesson_planner.py`/`settings.py`/
   `start_menu.py` per WP (or per-WP commits U-1a/U-2/U-3/U-5 if owner
   prefers granularity).
6. Remaining WIP stays uncommitted per stream ownership.

## 6. Risks

- **Locale commit scope:** C0 commits the entire restored catalog —
  includes keys for unfinished migrations (harmless, additive) but is
  a large diff (~4k lines/file vs HEAD). Alternative: per-group crafted
  key-subsets — much slower, higher error risk.
- **Mixed files:** `connected_window.py`, `notes.py`, `settings.py`,
  `start_menu.py`, `lesson_planner.py` each mix WP work with i18n
  sweeps — crafted staging required (proven procedure).
- **Authored translations:** ~50 keys have no surviving source —
  values must be authored (EN certain, NL needs care); owner or
  i18n-workstream review recommended before C0.
- **`connected.doc_fallback`:** code-vs-catalog mismatch — decide fix
  direction before C3.
- **Runtime artifacts:** keep `math_studio_documents.json`,
  `mwai_anim_e2e_result.json` out of every commit.

## 7. Owner decisions required

1. Approve C0 scope (full catalog commit vs per-group subsets).
2. Approve/produce ~50 authored locale values (or delegate to
   i18n workstream).
3. Authorize MarwanAI module commit (R4H GO WITH LIMITATIONS).
4. Decide `connected.doc_fallback` handling.
5. Confirm Unified Experience commit granularity (single vs per-WP).

**Audit complete — awaiting owner approval before any commit.**
