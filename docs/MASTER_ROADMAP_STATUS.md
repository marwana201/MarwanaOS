# MarwanaOS Master Roadmap Status

Living status document — updated as workstreams progress.
Last updated: 2026-12-15 · HEAD `9b56b26` (`main` = `origin/main`)

## Current priority (owner decision, 2026-12-11)

1. **Finish active workstreams** (no scope expansion)
2. **MarwanaOS Unified Experience** — highest dev priority after (1)
3. **Remaining 1.0.0 roadmap** — only after Unified Experience is stable

Git restrictions remain: no push/fetch/deploy/tags without explicit
approval; no destructive Git ops; preserve all parallel WIP.

---

## Priority 1 — Active workstreams

| # | Workstream | Status | Next step |
|---|---|---|---|
| 1 | WP-Connected-13.4 selective commit | ✅ Done — `1c6f1d5` | — |
| 2 | WP-Connected-13.5 notification escape hatch | ✅ Committed — `472afc2` (incl. D-1 count fix + 13.2 test fix) | — |
| 3 | Connected 13 integration audit | ✅ Done — PASS WITH LIMITATIONS (`docs/connected/WP_CONNECTED_13_FINAL_INTEGRATION_AUDIT.md`) | — |
| 4 | International website (`marwanaos-website`, separate repo) | ✅ **Complete pending owner actions** — WP-17B production release SUCCESS (`main` `4bdd4d3` live on Cloudflare Pages, 14/14 pages verified); WP-18 final audit PASS WITH LIMITATIONS (technical SEO/a11y/perf green; GSC/Bing/screenreader = owner actions only). Re-verified 2026-12-12: `check_i18n` 25/25 PASS. `functions/` intentionally unpublished (Share Functions, 404 on prod by design) | Owner actions only: GSC verification + sitemap, Bing import, NVDA checklist; optional WP-WEB-19 content phase |
| 5 | MarwanAI Reimagined | ✅ R4H GO WITH LIMITATIONS + **ANIMATION_01–05 complete** (NL→animation specs, lesson placement, conversational editing, GUI acceptance, dynamic parameters/sliders — all uncommitted, owner-review pending). **WP-MARWANAI-IPC-GUARD-01 (2026-12-12):** R4h cosmetic IPC edge fixed — malformed POSTs now 400 instead of blank Math Studio window; web suites re-verified **153/153 PASS** (`docs/marwanai/REIMAGINED_IPC_GUARD_01_REPORT.md`) | **Owner action:** accept limitations + authorize commit WP for module (`apps/marwanai_web/`, `marwana_chat_parts/`, `marwana_ai.py` deletion, animation WIP) |
| 6 | AI Math Animations | ✅ Release-ready (PASS WITH LIMITATIONS) + committed through `eb80456`; ANIMATION_01–05 extended scope complete (uncommitted). **WP-MATHANIM-PLAYBACK-01 (2026-12-12):** whiteboard playback-trigger gap closed — context-menu Play/Pause/Stop for animation objects + `animationPlaying()` + V8 menu test (`docs/AI_MATH_ANIMATIONS_PLAYBACK_01_REPORT.md`) | Owner product acceptance; optional: slider-position persistence, Increment-3.5 transfer rework, real-browser visual QA |
| 7 | Whiteboard UX + frozen Share (WP-WHITEBOARD-UX-01 t/m -13) | ✅ **CLOSED — OWNER ACCEPTED 2026-12-15** — contextmenu + clipboard-image paste `1cfbced`, locales in frozen datas `5769118`, Share hiddenimports in frozen build `9b56b26` (all on `origin/main`, verified). Owner practical test: whiteboard works, share-links created, public links open directly with no noticeable wait | None for UX scope — see known limitations below |

### Connected 13 program — completed WPs

| WP | Scope | Commit | Tests |
|---|---|---|---|
| 12B | Activity actions, team-chat link, live unread, ownership | `b9e4199` | 24 |
| 13.1 | Conversation depth (pagination, reply, edit/delete, reactions, typing/presence, group mgmt) | `06bb93e` | 41 |
| 13.2 | Teams as workspace home | `eef8b3f` | 24 |
| 13.3 | Symmetric deep links Chat/Workspaces → Connected | `07d4e10` | 13 |
| 13.4 | Conversation search + filters | `1c6f1d5` | 22 |
| 13.5 | Notification-center escape hatch | `472afc2` | 5 |

Deferred per blueprint §8 / owner decisions D1–D2: blocks, reports,
chat settings, AI mention, workspace transfer/delete in Connected,
collab presence, standalone app removal.

### Known blockers / notes

- **Committed test defect D-1: RESOLVED** in `472afc2` — count assertion
  now 81 = committed locale count; verified against staged blobs.
- **`notif_sse` working-tree failures** — both verified WIP artifacts
  (109 working `connected.*` keys vs committed 81; `connected.doc_fallback`
  referenced by uncommitted tr-sweep, undefined in working locales).
  Committed state is clean for both tests.
- **13.2 test fix: committed** in `472afc2` (locale-agnostic
  `test_workspace_stats`).
- **Live multi-account verification** still unavailable — all Connected
  workflow claims are contract/unit-verified only (documented limitation
  since WP-9; hosted pilot recommended before 1.0.0 sign-off).
- **~581 uncommitted WIP entries** preserved across all streams.
- **Backend offline message root-caused** (WP-MASTER-PRIORITY-02 §2):
  `backend_host._spawn` uses `sys.executable`; launches under the
  WindowsApps system Python fail with "No module named uvicorn"
  (evidence in `backend/backend_host.log`). Launch via project `.venv`;
  optional interpreter-fallback hardening WP proposed. Unrelated to
  animation commits; `backend/` also carries uncommitted share WIP.
- **Fixture-test hygiene: RESOLVED** (`73a594d`) — golden V1 fixture
  committed; clean-checkout suite fully green (345/345 @ HEAD).
- **Backend offline message: FIXED** (`95c936c`) — `backend_host`
  resolves a uvicorn-capable interpreter (project `.venv` first,
  `sys.executable` fallback, clear error when none). Launch via
  `.venv` still recommended; running backend unaffected.
- **Whiteboard-UX known limitations (accepted, non-blocking):**
  pre-existing baseline test fails — history-keys Escape→select
  re-entry (1) and conceptmap resize (2); separate WPs proposed.
  Render cold-start (~30-60s free-tier spin-down) can delay the
  *first* share creation/open — infrastructure limitation, not a
  viewer defect; opening existing links is direct (owner-verified).
  Frozen whiteboard share requires `MARWANA_CONNECTED_BASE_URL`
  (or `connected.base_url` config) — `core.config` is not bundled;
  without it share targets `localhost:8000`.

---

## Priority 2 — MarwanaOS Unified Experience (queued)

Goal: one cohesive premium desktop app — one navigation, one design
language (Elegant Floating Glass / Scientific Minimalism), light+dark
themes, opt-in widgets.

**First step when Priority 1 completes:** comprehensive inventory &
architecture audit — classify each app as integrated module vs dedicated
window, map reusable services/UI, preserve standalone entry points until
integrated equivalents verified. No cosmetic reskin of old apps.

Integration targets: Chat, Share, Workspaces/Teams, Notifications,
Whiteboard, Math Studio, MarwanAI, Settings, other capabilities.

---

## Priority 3 — Remaining 1.0.0 roadmap

Resumes after Unified Experience reaches stable integrated state.
Existing 1.0.0 scope/release requirements remain in force.

---

## Dependencies

- Unified Experience audit **depends on** Connected 13 completion
  (Connected is the canonical collaboration environment — audit should
  treat it as the integration nucleus).
- 13.5 commit is independent; can be authorized anytime.
- International website and MarwanAI streams are independent of each
  other and of Connected; safe to interleave.

## Next recommended work package

**WP-MASTER-PRIORITY-01 executed (2026-12-12):** actual-state inventory
of all three Priority-1 workstreams verified against repo evidence
(not just reports). Website confirmed complete (WP-17B live + WP-18
PASS WITH LIMITATIONS; `check_i18n` 25/25 re-verified). MarwanAI
web suites re-verified green (**153/153**) and the last documented
cosmetic defect fixed (IPC payload guard). AI Math Animations'
last documented implementation gap closed (whiteboard playback
trigger, V8-verified). All changes uncommitted; ~668 WIP preserved.

**i18n note:** `locales/*.json` now carry **2880 keys EN/NL, full
parity, 0 missing code-referenced keys** — WP-I18N-CLOSURE-01 applied
103 recovered/reviewed keys per language + NL value fix + shareapp
fallback sync (see `docs/I18N_CLOSURE_FINAL_REPORT.md`). Commit group
C0 (locales) is now content-complete pending owner approval.

**WP-MASTER-PRIORITY-03 complete (2026-12-12):** release-hygiene fixes
committed (`95c936c` interpreter selection, `73a594d` golden fixture),
clean-checkout suite green (345/345).

**WP-U-0 APPROVED (2026-12-12):** `docs/UNIFIED_EXPERIENCE_WP0_ARCHITECTURE.md`
D1–D7 + 3 binding conditions (dedicated windows first-class; no
standalone removal before tested replacement; WP-DS-01 precedes module
integration). **WP-U-1 preparation delivered for review:**
`docs/UNIFIED_EXPERIENCE_WP_U1_PROPOSAL.md` — `activate_app` contract,
15-module classification matrix, nav/launcher structure, migration
order. **WP-U-1a implemented (2026-12-12, uncommitted):** generic
`activate_app` contract in `core/app_navigation.py` + registry kwargs/
`_app_id` tagging + `activate_connected` wrapper — 19 new tests green,
no regressions (`docs/UNIFIED_EXPERIENCE_WP_U1A_REPORT.md`). **WP-DS-01 implemented (2026-12-12, uncommitted):** theme layer
(`resolve()`/`theme_name()` light+dark) in `ui/design.py`,
`INTERACTION_MS` motion token, shared `ui.notify` transient API —
16/16 new tests, no new regressions
(`docs/UNIFIED_EXPERIENCE_WP_DS01_REPORT.md`). **WP-U-2 implemented (2026-12-12, uncommitted):** StartMenu is now the
unified Launcher/Overview — `core/nav_groups` WP-U-1 grouping, all
activation via `activate_app` (incl. search deep links + command
palette), theme-aware shared factories/glass (dark+light), 26
`launcher.*` locale keys — 17/17 new tests, no new regressions
(`docs/UNIFIED_EXPERIENCE_WP_U2_REPORT.md`, screenshots in
`docs/wp_u2/`). **WP-U-3 implemented (2026-12-12, uncommitted):** central Settings
extended — new General/Account/Connected categories, `kind="page"`
deep links into Settings, 24 locale keys, FAINT-import + missing
language_restart_notice WIP bugs fixed — 12/12 new tests, no new
regressions (`docs/UNIFIED_EXPERIENCE_WP_U3_REPORT.md`, screenshots in
`docs/wp_u3/`). **WP-U-4 evaluation delivered (2026-12-12, uncommitted):** pane
classification — Pane: Notes, Lesson Planner, Teaching Library,
Math Toolbox(φ-B); Hybrid: Classroom Timer, Calendar; Dedicated:
Calculator, Classroom Mode, Task Manager, Teacher Workspace + all
binding WP-0 apps; Defer: Marwana Chat (R4H). Focus-Pane architecture +
phased roadmap in `docs/UNIFIED_EXPERIENCE_WP_U4_EVALUATION.md`.
**WP-U-5A Notes Focus Pane pilot delivered (2026-12-12, uncommitted):**
`ui/focus_pane.py` host + `activate_app(surface="pane")` + Notes
`container` mode with merge-on-write JSON guard, rebuild-on-focus and
pane↔window transitions. 18 headless + 24 real-Tk checks pass; notes
autosave stress 6/6. Report: `docs/UNIFIED_EXPERIENCE_WP_U5A_REPORT.md`,
screenshots `docs/wp_u5a/`. **WP-U-5B stabilization audit delivered (2026-12-12, uncommitted):**
GO WITH LIMITATIONS — recent-apps unified (`record_recent`), same-id
concurrent-edit conflicts now preserved as marked conflict copies
(base-fingerprint merge), Notes fully theme-resolved (dark-identical),
pane lifecycle hardened. 98 focused + 26 real-Tk + 6 autosave-stress
checks pass; zero new regressions. Report:
`docs/UNIFIED_EXPERIENCE_WP_U5B_AUDIT.md`. **WP-U-5C Lesson Planner pane
evaluation delivered (2026-12-12, uncommitted):** GO WITH LIMITATIONS —
simpler than Notes (no autosave, sync writes, full i18n) but needs
pane-width sidebar adaptation + reload-before-write merge (whole-list
writes) + dialog-parent + theme fixes. Phased plan in
`docs/UNIFIED_EXPERIENCE_WP_U5C_EVALUATION.md`. **WP-U-5D Lesson Planner pane
foundation delivered (2026-12-12, uncommitted):** container-builder +
sidebar_width + reload-before-write reconcile helpers (LessonConflict
guards, no wrong-lesson writes) + dirty-state/_pane_flush/_surface_reload
+ dialog-parent + theme resolve-shadowing. 13 headless + 11 real-Tk +
84 regression checks pass. NOT pane-registered — awaiting owner review
before WP-U-5E activation. Report:
`docs/UNIFIED_EXPERIENCE_WP_U5D_REPORT.md`. **WP-U-5E Lesson Planner pane
integration delivered (2026-12-12, uncommitted):** `pane_supported` +
builder (sidebar 140px) + window→pane ⧉ button + deep-link kwargs —
89 headless + 12 real-Tk E2E checks pass, zero regressions. Report:
`docs/UNIFIED_EXPERIENCE_WP_U5E_REPORT.md`. **WP-CONNECTED-UI-DUPLICATION
repaired (2026-12-12, uncommitted):** root cause = async data callbacks
re-rendered tabs without clearing `content` (stacked duplicates);
fixed via idempotent clear-first renders + narrowed `_docs_done`, plus
NL/EN i18n repair (mixed "Geen gesprekken yet" + 12 hardcoded NL
strings). 6 new real-Tk dedup tests + 171 connected tests pass.
Report: `docs/connected/CONNECTED_UI_DUPLICATION_REPORT.md`. **WP-U-5F
Teaching Library pane evaluation delivered (2026-12-12, uncommitted):**
GO WITH LIMITATIONS — simplest audited app (227 ln, no threads/dirty/
WebView) but needs container-builder + theme shadowing + dialog
parents + compact header + path-keyed reload-before-write + route/
builder registration; pre-existing defects found (broken category
filter at HEAD due to missing i18n keys, unpersisted custom categories,
no add-dedupe). Cross-cutting risk: locales/*.json reverted to HEAD
(~1700 uncommitted i18n-WIP keys lost ~17:20) — affects all pane apps.
Report: `docs/UNIFIED_EXPERIENCE_WP_U5F_EVALUATION.md`. **i18n-loss
resolved 2026-12-13:** catalogs restored to 2777 keys
(`a8112f2`) + closure; now 2895 keys parity (`6679d38`,
WP-I18N-CLOSURE-01, plus concurrent geo WIP). **WP-U-5G Teaching Library pane integration
delivered (2026-12-13, uncommitted):** `container=`/`compact=`,
`resolve()` theme shadowing (dark+light), `winfo_toplevel()` dialogs,
2-row compact header, path-keyed reload-before-write reconcile
(`_fingerprint`/`_reconcile_*`/`LibraryConflict`), `_surface_reload`
(no `_pane_flush` — no dirty state), route `pane_supported` +
`_BUILDERS`/`_TITLES` + window→pane ⧉, `CAT_ALL="__all__"` sentinel
fixing the category-filter bug in NL+EN. 26 new headless tests +
18/18 real-Tk smoke (NL-dark, EN-light) + 368/368 suite. Residual:
hardcoded NL literals ("+ Materiaal", "Bibliotheek"), unpersisted
custom categories, no add-dedupe. Report:
`docs/UNIFIED_EXPERIENCE_WP_U5G_REPORT.md`. **WP-U-5H consolidation
audit delivered (2026-12-13, uncommitted): PASS** — 24/24 cross-app
real-Tk (Notes+LP+TL switching/teardown/flush/fallbacks), builder-set
exact-match assertion added, `settings.py` `tutorials_status_*` i18n
fix. Report: `docs/UNIFIED_EXPERIENCE_WP_U5H_AUDIT.md`. **WP-U-5I
Math Toolbox pane delivered (2026-12-13, uncommitted):** stateless
4th pane app — `container=`/`compact=` (96px tool buttons),
`resolve()` theming, ⧉, route/builder/title; 13 headless + 22/22
real-Tk (NL-dark, EN-light); no flush/reload hooks needed. Report:
`docs/UNIFIED_EXPERIENCE_WP_U5I_REPORT.md`. All low-risk pane
candidates DONE; Classroom Timer needs shared-state-hook design WP,
Calendar deferred phase C.

**WP-U-6 COMMIT SERIES EXECUTED (2026-12-13):** all Unified Experience
work is now committed — `7cbe0e5` DS-01 → `56c6e23` nav contract →
`beb1a96` launcher → `7f8a26e` Focus Pane+Notes → `2a78204` Lesson
Planner → `ce33190` Teaching Library → `a3f82a0` Math Toolbox →
`962ffc4` Connected dedup → `0abb163` UE docs → `7723833` dialogs fix
→ `c03103c` U6B report → `aff8f6e` WP-U-3 Settings (isolation via
crafted blobs; Tutorials/MarwanAI/Classroom/F-01/clamp excluded) →
`64d9c91`+`594fc4c` shared i18n infrastructure (WP-I18N-FOUNDATION-01;
repaired latent ImportErrors in committed settings.py and
whiteboard_window.py). Clean-checkout suite green; ~680 parallel-WIP
entries preserved. Reports: `docs/UNIFIED_EXPERIENCE_WP_U6{A..F}_*`,
`docs/UNIFIED_EXPERIENCE_WP_U6C_SETTINGS_AUDIT.md`,
`docs/I18N_FOUNDATION_01_REPORT.md`. Remaining UE scope: NONE —
deferred items only (Classroom Timer design WP, Calendar phase C,
Marwana Chat R4H).

Owner-decision gates still open:

1. **MarwanAI:** accept R4H limitations → commit WP for
   `apps/marwanai_web/` (+ `marwana_chat_parts/`, `marwana_ai.py`
   deletion — active migration WIP).
2. **Website:** commit/deploy WP-10 SEO batch (parallel WIP, 11 files).
3. **Animations:** product acceptance.
4. ~~Unified Experience: WP-0 approved → review WP-U-1 proposal
   (`activate_app` contract + module matrix) → then WP-U-1a contract
   implementation and WP-DS-01 design tokens.~~ — **RESOLVED
   2026-12-13:** full UE roadmap implemented AND committed (WP-U-0
   through WP-U-6D + i18n foundation); see WP-U-6 series reports.
