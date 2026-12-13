# ROUND 50 · WP-R50-1 — 1.0.0 Product Scope Definition Report

**Date:** 2026-12-04 · **Type:** scope-definition/documentation only ·
**Verdict: PROPOSAL COMPLETE**

---

## 1. Executive summary

A complete, evidence-based 1.0.0 scope proposal has been prepared as
`docs/release/V1_SCOPE_PROPOSAL.md` (explicitly marked **NOT APPROVED**).
Every major workstream was assessed against Round-50 findings and this
session's fresh verification. The proposal recommends: local-first
product including Connected client functionality, **no production
backend required**, Whiteboard geometry limited to the verified
optional construct set, and a bounded Category-2 validation list
(B6-MS9, M6-5, whiteboard JS harnesses, quota, backup drill, perf
probe). Eight owner decisions are registered with recommended defaults.

**The scope is not approved. Nothing is frozen, released, or implemented.**

## 2. Mission and boundaries

WP-R50-1 per Round 50 §22: produce the defensible scope proposal that
gates WP-R50-2/3. No implementation, no code/test/config changes, no
`version.json` change, no `V1_SCOPE.md`, no release/freeze action.

## 3. Repository preservation baseline

- Branch `main`, HEAD `6372ac0` = `origin/main` (unchanged throughout).
- `git status --porcelain`: **386 entries** (was 384 at Round 50 —
  continued parallel WIP: G0-D3 angle-bisector geometry in
  `whiteboard/app/src/math/*` observed during this task).
- Target filenames verified absent before writing — no overwrites.
- No staging/commit/push/tag/reset/clean/stash performed.

## 4. Historical scope decisions

- Round 49 F-01/F-31: scope undefined → this WP resolves the *proposal*.
- Round 49 F-02/F-30: Connected production question → resolved in
  proposal as "local-first, no production backend" (D1/D3).
- Round 50 §24 deferred list carried forward into Category 3.
- Product docs (`docs/product_vision`, `docs/roadmap`, UX audits)
  confirm teacher-oriented lesson-workflow focus and Glass direction.

## 5. Current architecture

Local-first Python/Tkinter desktop (`main.py`, `core/`, `apps/`, `ui/`)
+ whiteboard JS app (`whiteboard/app/`) + Connected client/backend
(`connected/`) + updater/release tooling (`core/release_*`,
`tools/release_*`, `tools/update_*`) + MarwanAl local Ollama. All
streams verified present and consistent with prior audits.

## 6. Workstream-by-workstream scope proposal

Full detail in `V1_SCOPE_PROPOSAL.md` §4–§6. Summary:

- **Desktop/OS core — REQUIRED.** Complete per Rounds 21–33 + fresh
  window_manager/notification/settings/storage tests.
- **Connected — REQUIRED (local-first).** Auth/chat/workspaces/share/
  invites/notifications; **production backend OUT of 1.0.0 scope**
  (recommended). Local signed-out + degraded-offline verified.
- **Math Studio — REQUIRED + validation.** Core ready; B6-MS9/2.6C WIP
  → Category 2 (green-or-park).
- **Whiteboard — REQUIRED + validation.** Core canvas/lesson/persistence
  required; geometry optional-verified; quota → Category 2.
- **MarwanAl — REQUIRED.** Local Ollama NL+EN; external providers
  optional/deferred.
- **Display Guard — REQUIRED.** Single-monitor ARM64; multi-monitor
  documented limitation.
- **Updater — REQUIRED as component.** Live e2e deferred to pre-RC
  stable-cycle (WP-R50-4).
- **Release Management — REQUIRED (local scope).** R6+A-01 verified;
  production publishing permanently out of scope.

## 7. Four-category classification

Applied per capability in the proposal: Category 1 (required) covers
the daily-teacher loop; Category 2 (included-needs-validation) covers
active WIP: B6-MS9, math_html UDD, M6-5 profiles, geometry harnesses,
quota, R6B/C policy surface, backup drill, perf probe, non-Connected
lifecycle spot-check. Category 3 defers I/J roadmap, mentions, group
invites, offline queue, two-person approval, live publication,
installer_assets emission, extended geometry, native ARM64, multi-
monitor. Category 4 excludes production hosting, any release activity,
new features.

## 8. Acceptance criteria

Defined measurably per workstream in proposal §8: startup/window-cycle
budgets, whiteboard save/reopen round-trip + quota behavior, math suite
green + clean PDF export, Connected offline/expiry honesty, updater
tamper rejection + ARM64 detection, RM suite green + live barriers,
cross-cutting backup drill + published perf numbers + clean re-audit.

## 9. Infrastructure versus product scope

Explicitly separated: **zero external infrastructure required** for
1.0.0 local product. Connected production backend, live updater
hosting for stable channel, and any external AI provider are all
outside local scope. MarwanAl needs only local Ollama.

## 10. Deferred functionality

See proposal §6/§7 — all deferred items are non-essential to the daily
lesson loop and carry no silent-loss or security risk.

## 11. Dependencies and work packages

- **WP-R50-1 (this):** proposal delivered → owner decision required.
- **WP-R50-2:** WIP validation-or-park per proposal Category 2 —
  depends on owner ratifying scope (or at least the include/park
  boundary for active WIP).
- **WP-R50-3:** reliability drills (quota, backup, perf, lifecycle
  spot-check) — depends on D4/D8 defaults.
- **WP-R50-4:** stable-cycle updater e2e — pre-RC, depends on 1–3.
- **WP-R50-5:** independent re-audit → owner freeze decision.

## 12. Owner decision register

Eight decisions (D1–D8) documented in proposal §11 with recommended
defaults, evidence, and consequences. Headline defaults:
**Connected local-first yes / production backend no; geometry
optional-verified; AI local-Ollama minimum; live updater e2e pre-RC.**
No decision was made unilaterally — all are recommendations only.

## 13. Scope proposal reference

`docs/release/V1_SCOPE_PROPOSAL.md` — self-marked PROPOSAL/NOT
APPROVED; contains vision, objectives, workstreams, required
capabilities, validation requirements, deferred/excluded scope,
acceptance criteria, infrastructure assumptions, limitations,
decision register, dependencies, and path to freeze.

## 14. Outstanding uncertainties

- Whiteboard JS harness freshness (cannot execute browser tests here).
- B6-MS9/M6-5/R6B-C WIP final state — parallel stream still editing.
- Whether owner wants Connected production backend (would add an
  infrastructure WP before freeze).
- Exact geometry construct set to certify at 1.0.0.
- Active-workload perf numbers (WP-R50-3 will produce them).

## 15. Exact files inspected and created

Inspected: Round 50 audit, Round 49 audit, release/updater/connected/
whiteboard/math-studio reports, `version.json`, git status, WIP files
(`lesson_workflow.py`, `math_html.py`, `math_studio.py`, whiteboard
`main.js`/`math/*`, `ai_test_manifest.json`).

Created (only changes):
- `docs/release/V1_SCOPE_PROPOSAL.md`
- `docs/release/ROUND_50_WP_R50_1_SCOPE_DEFINITION_REPORT.md`

## 16. Repository preservation confirmation

386 porcelain entries preserved; no code/test/config/report modifications;
no commits/pushes/tags; no release/package/sign/freeze activity; all
parallel WIP untouched (including G0-D3 geometry edits made during this
task by the user).

## 17. Explicit non-approval statement

**This scope proposal has NOT been approved by the owner and is NOT
authoritative.** It requires explicit owner review and sign-off before
`V1_SCOPE.md` may be created and before WP-R50-2/3 may proceed.
