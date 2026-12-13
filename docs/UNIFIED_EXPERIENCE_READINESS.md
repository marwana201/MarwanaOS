# MarwanaOS Unified Experience — Readiness Report

**Date:** 2026-12-12 (updated; original 2026-12-11) · **Purpose:**
consolidated inventory for the Priority-2 Unified Experience.
**Status update (2026-12-13):** Unified Experience is **COMMITTED and
CLOSED** — WP-U-0 through WP-U-6D executed as a controlled local commit
series (`7cbe0e5`…`aff8f6e`), plus shared i18n infrastructure
(`64d9c91`/`594fc4c`, WP-I18N-FOUNDATION-01). Deferred items remain:
Classroom Timer (needs shared-state-hook design WP), Calendar (phase
C), Marwana Chat (R4H). See §7 and `docs/UNIFIED_EXPERIENCE_WP_U6F_CLOSURE_REPORT.md`.

## 1. Application inventory (what exists today)

### Canonical collaboration nucleus — Connected (audit-verified)

`ui/connected_window.py` (1186 ln) + panes: `connected_chat.py`
(conversations: search/filters/pagination/reply/reactions/typing/
presence/group mgmt), `connected_teams.py` (workspace home),
`connected_common.py` (shared helpers/palette). Tabs: Overview,
Conversations, Teams, Activity, Colleagues. Typed `Destination`
navigation (`core/connected/navigation.py`) with window reuse,
pending-nav, re-authorization on arrival. SSE (chat + notifications)
with polling fallback, toasts, deep links from standalone apps.
**Status: PASS WITH LIMITATIONS** (Committed-13 audit,
`docs/connected/WP_CONNECTED_13_FINAL_INTEGRATION_AUDIT.md`).

### Standalone access points (must be preserved until equivalents verified)

| App | Entry | Relationship to Connected |
|---|---|---|
| Chat (`ui/chat_window.py`) | app registry | Deep link → Connected conversation (13.3). Remains moderation/AI/search surface (D2). |
| Workspaces (`ui/workspaces_window.py`) | app registry | Deep link → Connected workspace home. Keeps destructive admin (D1). |
| Notifications (`ui/notifications_window.py`) | app registry | Escape hatch from Connected Activity (13.5). Owns archive-all/preferences. |
| Share/documents | `share_service` + doc cards | Deep links into Connected conversations; document open/download via permission path. |

### Productivity / creation apps (candidates for integrated modules)

Math Studio (`apps/math_studio.py`), Whiteboard (`apps/whiteboard*.py` +
`whiteboard/app/` JS canvas app), Notes, Calculator, Calendar,
Lesson Planner, Teaching Library, File Manager, Teacher Workspace,
Classroom Timer/Mode, Display Guard, System Monitor, Task Manager,
Terminal, Lesson Assistant, Marwana Chat (`apps/marwana_chat*`).

### AI surfaces

- **MarwanAI Reimagined** — `apps/marwanai_web/` (entire module
  untracked): pywebview workspace, default engine with Tk fallback,
  R4f subprocess mode + handshake, Math Studio IPC bridge.
  **R4G: GO WITH LIMITATIONS, awaiting owner assessment.** 116/116 tests.
- **Marwana Chat** (`apps/marwana_chat*`) — separate chat app, distinct
  from Connected conversations.

### Platform services

`core/connected/*` (client, session, auth, chat, notifications, share,
workspace facades), `core/i18n.py` + `locales/{en,nl}.json` (2895 keys,
parity verified), `core/app_registry.py` (window registry +
`activate_connected` pattern), `core/window_manager.py`,
`core/text_limits.py`, `ui/design.py` (shared palette), `ui/motion.py`.

## 2. Ready to integrate now

- **`activate_app` contract (implemented, WP-U-1a)** —
  `core/app_navigation.py` generic activation with `surface="window"|
  "pane"`, registry kwargs, `_app_id` tagging, `activate_connected`
  wrapper. 19 tests green.
- **Focus Pane host (implemented, WP-U-5A)** — `ui/focus_pane.py` +
  pane route/builder registry; pane↔window transitions, flush-on-close,
  rebuild-on-focus (`_surface_reload`), dirty-state protection.
- **Pane-integrated apps (verified E2E):** Notes (WP-U-5A/5B),
  Lesson Planner (WP-U-5D/5E, `sidebar_width=140`, reload-before-write
  + `LessonConflict` guards), Teaching Library (WP-U-5G,
  path-keyed reconcile + `CAT_ALL` sentinel — category-filter bug
  fixed). **WP-U-5H consolidation audit: PASS** — 24/24 cross-app
  real-Tk checks (switch/teardown/flush/pane↔window/fallbacks),
  368/368 suite, builder-set exact-match assertion added.
  **WP-U-5I Math Toolbox pane (2026-12-13):** stateless 4th pane app —
  `container=`/`compact=` (96px tool buttons), `resolve()` theming,
  ⧉ window→pane, route/builder/title; 13 headless + 22/22 real-Tk
  (NL-dark, EN-light); no `_pane_flush`/`_surface_reload` needed.
- **StartMenu = unified Launcher/Overview (WP-U-2)** — WP-U-1 nav
  groups, `activate_app` routing incl. search deep links + palette.
- **Central Settings extended (WP-U-3)** — General/Account/Connected
  categories, `kind="page"` deep links.
- **Connected shell** — de-facto hub; design language base for the
  unified system (see §1).
- **MarwanAI web workspace** — self-contained window; can remain a
  dedicated workspace window inside the unified shell (do NOT force
  into Tk pane — WebView2 is its renderer).
- **Whiteboard** — already a JS canvas app (`whiteboard/app/`); natural
  dedicated workspace, linkable via document deep links.

## 3. Capabilities that must be preserved

- Standalone Chat: message search, blocks/reports/settings, AI mention
  (D2 deferrals — do not silently drop).
- Standalone Workspaces: archive/restore/delete/transfer, member
  removal/role changes, project archive, resource unlink, visibility.
- Notifications window: archive-all, mark-all-read, preferences.
- Math Studio: full document model + new animation blocks.
- Whiteboard: full canvas feature set incl. animation preview bridge.
- MarwanAI: both engines (web default + Tk fallback), session/config
  persistence, Math Studio IPC.
- All locale parity (en/nl), all existing tests green.

## 4. Architectural dependencies & boundaries

- **Window vs module decision — RESOLVED (WP-U-4):** classification
  matrix in `docs/UNIFIED_EXPERIENCE_WP_U4_EVALUATION.md` —
  Pane: Notes, Lesson Planner, Teaching Library, Math Toolbox(φ-B);
  Hybrid: Classroom Timer, Calendar; Dedicated: Calculator,
  Classroom Mode, Task Manager, Teacher Workspace + all binding
  WP-0 apps; Defer: Marwana Chat (R4H). Dedicated windows remain
  first-class per WP-0 D1.
- Connected window is already 1186 ln + 2 pane modules (~2000 ln total)
  — adding more tabs risks the R1 growth risk; prefer workspace windows
  launched from a unified launcher/nav, not more tabs.
- `app_registry.py` already centralizes app definitions — natural
  integration point for unified navigation.
- i18n: all new surfaces must use `tr()`/`T()`; parity test enforces.

## 5. Shared components worth extracting

- `ui/connected_common.py` palette/helpers → promote to `ui/design.py`
  level for app-wide use (already partially shared via `ui.design`).
- Card/section/list-row patterns from Connected panes → shared
  "surface" widgets for module panes.
- `Destination`/`activate_*` pattern → generic `activate_app(app, kind,
  id)` for cross-app deep links.
- Toast/notification plumbing (`core/connected/toast`,
  `notification_center`) → app-wide transient notifications.

## 6. Known technical debt (carried into Priority 2)

- ~680 uncommitted WIP entries across the repo — every future commit
  needs crafted-patch staging (established procedure). ~~Unified
  Experience work itself is entirely uncommitted~~ — **resolved
  2026-12-13:** all UE work committed (`7cbe0e5`…`aff8f6e`) + shared
  i18n infra (`64d9c91`/`594fc4c`); remaining WIP belongs to other
  streams (MarwanAI, GeoGebra, Tutorials, Release, Whiteboard, etc.).
- `connected.doc_fallback` referenced by code, undefined in catalogs
  (owner WIP).
- `apps/marwanai_web/` entirely untracked — needs commit decision
  (R4H GO WITH LIMITATIONS; ANIMATION_01–05 + IPC-guard also uncommitted).
- ~~AI Math Animations entirely uncommitted~~ — **resolved 2026-12-12**:
  committed `4d12e99`→`eb80456`; integration layer + ANIMATION_01–05 +
  playback trigger remain uncommitted WIP.
- ~~Website deployment awaits owner push authorization~~ — **resolved**:
  WP-WEB-17B live in production; WP-WEB-18 audit PASS WITH LIMITATIONS
  (owner actions only: GSC/Bing/screenreader).
- ~~Backend offline message~~ — **fixed `95c936c`**.
- ~~Golden fixture~~ — **resolved `73a594d`** (345/345 clean-checkout).
- **Locales:** **CLOSED 2026-12-13 (WP-I18N-CLOSURE-01)** — catalogs
  now 2880 keys EN/NL with full parity, 0 missing code-referenced
  keys, 0 empty values; see `docs/I18N_CLOSURE_FINAL_REPORT.md`.
  All pane/launcher/connected surfaces have real translations.
- No live multi-account verification for Connected (hosted pilot owed).
- Dual animation engines (Py + JS) without shared conformance fixture —
  partially mitigated: `tools/js_harness.py` (V8) now runs real ES
  modules headlessly.
- Teaching Library residual defects (post-WP-U-5G): hardcoded
  NL literals in buttons/labels ("+ Materiaal", "Bibliotheek",
  "Nieuw…"), unpersisted custom categories, no add-dedupe —
  category-filter bug FIXED via `CAT_ALL` sentinel.
- 10 pre-existing Tk regressions (9 `test_ai_hardening_m64` + 1
  `test_math_html`) — documented, unrelated to Unified Experience.

## 7. Recommended sequencing

1. **Owner decisions needed FIRST:** MarwanAI module commit (R4H +
   ANIMATION_01–05 + IPC-guard, all GO WITH LIMITATIONS); website
   owner actions (GSC/Bing/screenreader — non-code); product
   acceptance for AI Math Animations.
2. ~~WP-0 approval~~ — **DONE** (`WP0_ARCHITECTURE.md`, D1–D7).
3. ~~WP-U-1a contract / WP-DS-01 tokens / WP-U-2 launcher / WP-U-3
   settings~~ — **DONE and COMMITTED** (`56c6e23`, `7cbe0e5`,
   `beb1a96`, `aff8f6e`).
4. **Current position (2026-12-13):** Unified Experience roadmap
   **complete and committed** — WP-U-0 through WP-U-6D (`7cbe0e5`…
   `aff8f6e`, 13 commits) + shared i18n infrastructure
   (`64d9c91`/`594fc4c`). All pane candidates DONE; Classroom Timer
   needs a shared-state-hook design WP, Calendar stays deferred to
   phase C, Marwana Chat stays deferred (R4H). Documentation closed
   via WP-U-6F.
5. Remaining work is **outside Unified Experience**: per-stream commit
   WPs for MarwanAI, GeoGebra, Tutorials, Release/Owner Console,
   Whiteboard, Math Animations residuals, backend-share, Display
   Guard, and the deferred UE items above. Then Priority-3 1.0.0
   roadmap resumes.
