# WP-MASTER-PRIORITY-02 — Release Readiness & Unified Transition Report

**Date:** 2026-12-12 · **Scope:** audit + architecture proposal only.
No commits, staging, pushes, config or account changes were made.
All parallel WIP preserved (~581 working-tree entries).

---

## 1. AI Math Animations — release-readiness verdict

**Verdict: READY FOR 1.0 SCOPE — PASS WITH LIMITATIONS.** No
1.0-blockers identified.

### Commit chain verified (all local, `origin/main` untouched)

| Commit | Scope |
|---|---|
| `4d12e99` | spec/engine/preview host+client/studio helpers/tests |
| `dc3bc53` | JS runtime/renderer/preview page + JS tests |
| `053224c` | objects.js registration + main.js playback + bridge item |
| `eb80456` | math_studio.py animation UI + model.py + locales |

Dependencies are linear and complete: Studio UI → document model →
bridge → whiteboard object → JS runtime → isolated preview. E2E smoke
passed on the exact committed state (clean worktree): create → edit →
validate → token-auth preview → transfer → spec preserved → stable
re-serialization.

### Tests (committed state)

- Python: **79 passed, 1 failed** — `test_golden_v1_fixture_migration_
  preserves_all` fails on plain HEAD because its fixture
  `tools/fixtures/math_studio_v1_golden.json` is **uncommitted WIP**
  (B6-MS9/model workstream, not animations). Pre-existing hygiene
  issue, unrelated to the animation commits.
- JS: no Node on this machine; all JS suites executed in Edge
  WebView2 via pywebview — runtime, dynamics, object (undo/redo +
  persistence round-trip), formula, geo-deps regressions,
  preview-bridge, staged main.js module-eval — **all PASS**.

### Classification

**1.0-blockers: none.**

**Acceptable known limitations:**
- Playback-trigger UI: `playAnimation`/pause/stop/seek API exists in
  `main.js` but has no caller — same state as the working tree;
  animation objects render/play through the rAF pipeline. Controls
  can ship post-1.0 without breaking anything.
- Math Studio UI click-test not automatable headless — flows verified
  at model/bridge/e2e level; manual GUI check recommended once.
- JS tests depend on WebView2 harness, not `node --test`.

**Optional post-1.0:**
- Increment-3.5 `math_whiteboard_transfer.py` rework (still uncommitted
  WIP — safe to defer; current bridge path works).
- `ui/animation_engine.py` SPEEDS refactor + `ui/motion.py` (uncommitted
  WIP, separate concern).
- Shared Py/JS conformance fixture for the dual animation engines.
- Committing `math_studio_v1_golden.json` fixture or gating its test —
  repo-hygiene fix, owner decision (belongs to B6-MS9 stream).

---

## 2. "MarwanaOS-backend is onbereikbaar" — root cause found

**Verdict: environment/launch issue, NOT a code defect and NOT related
to the animation commits.**

### Evidence chain

1. The exact string is `locales/nl.json → acct.err.offline`, emitted by
   `ui/account_window.py::_offline_message()` when a sign-in/account
   call returns `outcome.offline` and `backend_host.last_state()` is
   not `"starting"`. (`owner.acct.err.offline` is the owner-console
   variant.)
2. Backend = the local Connected FastAPI service (`backend/`,
   `uvicorn app.main:app`, `http://localhost:8000`). Config default
   `core/connected/config.py → DEFAULT_BASE_URL`; env override
   `MARWANA_CONNECTED_BASE_URL`.
3. `core/connected/backend_host.py` is the dev-mode supervisor:
   `main.py:922` calls `warm_start()` at boot → `ensure_ready()` probes
   `/api/v1/health`, spawns **at most one** uvicorn child.
4. **Live probe now:** port 8000 LISTENING, `/api/v1/health` →
   `{"status":"ok"}`. A healthy backend is running (PID 22656,
   spawned via `.venv\Scripts\python.exe -m uvicorn`).
5. **Smoking gun** in `backend/backend_host.log`: repeated
   `C:\...\PythonSoftwareFoundation.Python.3.13\...\python.exe:
   No module named uvicorn` — spawn attempts failing because
   `_spawn()` uses `sys.executable -m uvicorn` (backend_host.py:129).
   When MarwanaOS runs under the WindowsApps **system Python** (no
   backend deps installed), the child exits instantly → state
   `unavailable` → user sees the offline message.
6. Interleaved successful starts in the same log correspond to runs
   under the project `.venv` interpreter.

### Conclusion

The message appears when (a) no healthy backend is listening AND
(b) the app was launched with an interpreter lacking `uvicorn`. Once
a backend is up, `ensure_ready` short-circuits on health and sign-in
works — which matches "sometimes it works". Animation/Connected
commits are unrelated; `backend_host.py` is unchanged since baseline
`aceafc2`.

### Safe next step (no action taken)

- Immediate: launch MarwanaOS via the project `.venv` interpreter so
  `sys.executable` resolves to an env with backend deps.
- Optional hardening (small WP, owner decision): `backend_host` could
  prefer a sibling `.venv\Scripts\python.exe` when `sys.executable`
  lacks uvicorn, or surface `last_error()` ("spawn failed…") in the UI
  instead of the generic offline text.
- Note: `backend/` has extensive uncommitted share-service WIP — the
  running backend executes working-tree code; mid-refactor states
  could also produce transient failures.

---

## 3. Workstream status (evidence-based)

| Workstream | Status | Concrete blocker / next owner action |
|---|---|---|
| **Connected** | ✅ **Complete** — committed through `472afc2`; integration audit PASS WITH LIMITATIONS; D-1 resolved | Hosted multi-account pilot before 1.0.0 sign-off (standing limitation) |
| **AI Math Animations** | ✅ Implemented + integrated + committed (4 commits); release-ready per §1 | Owner product acceptance; optional fixture-test hygiene decision |
| **International Website** | ✅ **Live in production** — WP-WEB-08 executed full release (GitHub push, merge to `main`, Cloudflare Pages auto-deploy, live QA 8/8 pages); WP-WEB-09B merged @ `bf46203` | WP-WEB-10 SEO improvements are **local/uncommitted** (11 files: meta descriptions, sitemap lastmod, JSON-LD `inLanguage`) — owner/parallel session to commit+deploy; 1 unpushed merge commit on `preview/next-01` |
| **MarwanAI Reimagined** | ✅ R4H final acceptance: **GO WITH LIMITATIONS** for release (tech/UX/migration/release all GO w/ limitations; 10 pre-existing Tk regressions documented; model-dependent selftest caveat) — report `docs/marwanai/REIMAGINED_R4H_FINAL_ACCEPTANCE_CLOSURE_REPORT.md` | **Owner decision:** accept limitations & authorize commit of untracked `apps/marwanai_web/` (+ `marwana_chat_parts/`, deleted `marwana_ai.py` migration WIP — active parallel edits in progress) |

**Actually ready:** Connected, Animations (pending acceptance), Website
(already live). **Awaiting owner:** MarwanAI release decision + commit
authorization; website WP-10 commit/deploy.

---

## 4. Unified Experience — WP-0 architecture proposal

Based on `docs/UNIFIED_EXPERIENCE_READINESS.md` (inventory verified
against code). Design target: **Elegant Floating Glass + Scientific
Minimalism** — calm, premium, consistent; light+dark themes.

### 4.1 Shell & navigation

- **One central desktop shell**: existing `main.py` MarwanaOS shell +
  `core/app_registry.py` remains the single window/launcher authority.
  No second shell, no embedded browser chrome.
- **One consistent navigation**: promote the Connected
  `Destination`/`activate_connected` pattern into a generic
  `activate_app(app, kind, id)` contract in `app_registry` — every
  module gets deep-linkable destinations (conversation, workspace,
  document, session) usable from any surface.
- **Navigation surfaces**: Connected window stays the collaboration
  hub (Overview/Conversations/Teams/Activity/Colleagues); a unified
  launcher (app grid / sidebar) provides entry to all modules;
  standalone windows remain reachable until integrated equivalents
  are verified.

### 4.2 Design system

- Promote `ui/connected_common.py` Floating Glass palette + card/
  section/list-row patterns to `ui/design.py` level **before** any
  app integration (WP-DS-01). `ui/motion.py` for shared motion.
- All new surfaces use `tr()`/`T()`; en/nl parity test enforced.

### 4.3 Module classification (proposal for sign-off)

| Class | Members | Rationale |
|---|---|---|
| **Integrated collaboration** (already inside Connected) | Conversations, Teams/Workspaces home, Activity, Colleagues, Notifications escape hatch | Audit-verified nucleus; do not duplicate |
| **Dedicated workspace windows** (launch from unified nav, keep own window) | Whiteboard (JS canvas), Math Studio (dense editor), MarwanAI (WebView2 — cannot be a Tk pane), File Manager, Terminal, System Monitor | Renderer/workspace density justifies separate windows; deep-link into shell |
| **Pane-able modules** (candidates for tabs/panes later) | Notes, Calculator, Classroom Timer/Mode, Display Guard, Lesson Planner, Teaching Library, Task Manager | Small, self-contained tools |
| **Platform services** (not user-facing modules) | `core/connected/*` facades, auth/session, i18n, window_manager, toast/notification plumbing | Shared infrastructure |
| **Settings & account** | Central settings surface + `ui/account_window.py` profile; owner console stays owner-only | Single account entry point |

Specialized windows allowed to stay standalone: display/guard-type
always-on-top utilities, file dialogs, print/export previews — listed
explicitly at WP-0 sign-off.

### 4.4 Preservation guarantees

- Standalone Chat/Workspaces/Notifications keep working unchanged
  until their Connected equivalents are verified superior; deep links
  already symmetric (13.3/13.5).
- Math Studio documents, Whiteboard files, MarwanAI sessions/config,
  all `core/connected` data and locales untouched by integration.
- No cosmetic reskin of old apps — integration means real module
  embedding with shared design tokens, not restyling.

### 4.5 Suggested WP sequence (post sign-off)

1. **WP-U-0**: classification sign-off (this §4.3) + app inventory
   deep-dive per pane-able candidate.
2. **WP-DS-01**: design-system foundation (promote palette/surfaces).
3. Per-module integration WPs, each with: preserve-standalone gate,
   deep-link contract, locale parity, regression suite.

---

## 5. Git status & external-action confirmation

- Repo `MarwanaOS`, branch `main`, HEAD `eb80456`.
- `origin/main` = `7eedca7` — **12 unpushed commits**, no fetch/push
  performed; remote ref unchanged.
- ~581 working-tree entries (modified + untracked) — all preserved;
  nothing staged by this WP.
- Website repo: `preview/next-01` @ `bf46203`, origin @ `55b8cfb`
  (1 unpushed merge commit), 11 modified files (WP-10 WIP) — untouched.
- **Nothing published externally**: no push, fetch, deploy, tag,
  release, or config/account change.

---

## Recommended next actions (owner decisions)

1. MarwanAI: accept R4H limitations → authorize commit WP for
   `apps/marwanai_web/` (+ related untracked parts).
2. Website: commit/deploy WP-10 SEO batch (parallel session's WIP).
3. Animations: product acceptance; decide fixture-test hygiene.
4. Backend message: relaunch via `.venv`; optionally approve the
   interpreter-fallback hardening WP.
5. Unified Experience: review §4 proposal → WP-U-0 sign-off.
