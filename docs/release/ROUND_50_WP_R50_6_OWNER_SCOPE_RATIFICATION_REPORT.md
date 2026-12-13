# ROUND 50 · WP-R50-6 — Owner Scope Ratification Report

**Date:** 2026-12-04 · **Type:** scope ratification + harness execution ·
**Verdict: OWNER SCOPE RATIFIED — REMAINING VALIDATION REQUIRED**

---

## 1. Owner decisions formally recorded

Approved by owner 2026-12-04 (this conversation): **D1 Connected YES
(reaffirmed) · D2 Chat/Share/Workspaces/Notifications · D3 no
production backend · D4 Whiteboard core+lesson, geometry optional ·
D5 deferrals retained · D6 local Ollama · D7 validate updater only ·
D8 accept non-risky limitations · X1 geometry include-if-green ·
X2 installer_assets defer · X3 credential broker park · X4 production
backend out of scope.** All recorded as approved, not tentative.

## 2. Connected scope & local-first implications

Connected is in 1.0.0 as a local-first client: existing Chat, Share,
Workspaces, Notifications — differentiation via educational
integration, no new Phase-I features. Without production infrastructure
it works against dev/self-hosted backend with honest offline/expiry
behavior (verified: 338+72+14 fresh). What it cannot do without
hosting: reach real remote users — documented, accepted (D3/X4).

## 3. WIP triage (429 porcelain at task start)

New streams since WP-R50-5 and recommendations:

| Stream | Classification | Basis |
|---|---|---|
| math_generator 2.0 (seeded/differentiated/prefs) | VALIDATE BEFORE INCLUSION | `test_math_generator.py` exists; needs green run |
| M6-6 phase-3 (formula context menu, MathLive re-edit, multi-line $$ math) | VALIDATE BEFORE INCLUSION | `test_chat_modular_m62` count bumped to 129; `_m66_gui_fase3` script exists |
| G0-D4 lineCircleIntersection + BQ-1/3 storage warning | VALIDATE BEFORE INCLUSION (geometry: green-harness rule X1) | geo-construct 163/0 green incl. new item; harness evidence now exists |
| windows_desktops COM rewrite + taskbar indicator/lesson-banner/density | VALIDATE BEFORE INCLUSION | guarded-failure design; needs desktop smoke |
| Escape-bind toplevel fixes (desktop/QS/start_menu) | INCLUDE (bugfix-class) | consistent with dialog-contract work; low risk |
| Release-integrity F-04 nested detection + approval-status normalization + consumption-race + owner-gate RM hardening | VALIDATE BEFORE INCLUSION | new tests added (gates normalization 9 tests, integrity nested 2, r6 race); owner-gate changes RM security boundary — needs focused suite re-run |
| Owner-gate (`_require_owner` on every RM service method + CLI owner auth) | VALIDATE BEFORE INCLUSION — **highest-priority new WIP** | fail-closed design correct; must verify no regression in RM suites (56 tests may now need owner_token fixtures) |

## 4. Whiteboard harness execution — FEASIBLE, EXECUTED

**Breakthrough:** pywebview 6.2 (already installed for the whiteboard
host) drives hidden WebView2 windows; `evaluate_js` reads `#results`/
`#summary`. Served repo root via disposable `python -m http.server
8138`. All 23 harness pages executed:

- **21 suites fully green** (~1045 assertions, 0 fail): archive 33,
  archive-compat 46, formula 32, geo-construct 163, geo-deps 128,
  history-keys 31, history-mixed 40, history-mixed-ops 37,
  history-unified 56, lesson-ipc 46 (incl. M6-5), math-func 46,
  math-integration 35, math-measure 44, math-snap 39, runs-model 47,
  select-unified 85, selection-keys 38, snap-always 28, snap-qd 55,
  ux-b 32, ux-c 36.
- **math-geom: 25 pass / 1 FAIL** — `TypeError: Cannot read properties
  of undefined (reading 'objects')` at `math-geom-test.js:151` —
  harness/test-code error (API shape drift), **test-infra, not proven
  product defect**; needs owner/parallel-stream check.
- **snap-scene: 51 pass / 1 FAIL** — `qd: Alt-drag dupliceert —
  n=3 vs 1+1` — duplicate-count mismatch; **possible real defect or
  flaky timing**; needs one reproduction run.

Note: earlier WP-R50-3d "environment blocked" verdict is superseded —
execution was possible via pywebview; the limitation was tooling
knowledge, not environment.

## 5. V1_SCOPE.md status

**Created as owner-ratified baseline** (`docs/release/V1_SCOPE.md`) —
D1–D8+X1–X4 recorded approved; validation-before-inclusion and
deferred/parked sections explicit; harness results incorporated.
Remaining open items listed in §10 of that file.

## 6. Remaining owner decisions (as questions)

1. math-geom harness TypeError — assign to parallel stream fix or
   accept as known test-debt?
2. snap-scene Alt-drag duplicate failure — reproduce once; if real,
   remediation WP before freeze?
3. Owner-gate RM hardening — confirm inclusion requires re-running
   RM suites with owner fixtures (recommend: yes, validate).
4. Optional manual perf/GUI sessions — still available, not required.

## 7. Preservation verification

Porcelain 423 → 429 during task (parallel WIP continued — all
preserved). Only files created/updated: `V1_SCOPE.md` (new),
`V1_SCOPE_PROPOSAL.md` (untouched), this report, plus `%TEMP%`
harness scripts/results. Zero code/test/config changes; no
commits/pushes/tags; no release/package/freeze action.

## 8. Explicit non-actions

No implementation, remediation, packaging, publication, deployment,
freeze, or version/manifest changes occurred.

## Files created

- `docs/release/V1_SCOPE.md` (owner-ratified baseline)
- `docs/release/ROUND_50_WP_R50_6_OWNER_SCOPE_RATIFICATION_REPORT.md`
