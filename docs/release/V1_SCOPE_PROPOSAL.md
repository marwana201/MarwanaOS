# V1_SCOPE_PROPOSAL — MarwanaOS 1.0.0 Product Scope (DRAFT — NOT APPROVED)

> **STATUS: PROPOSAL ONLY.** This document has **not** been approved by the
> owner and is **not** authoritative. It becomes binding only after explicit
> owner sign-off, at which point it should be renamed/ratified as
> `docs/release/V1_SCOPE.md`. Prepared under WP-R50-1 following
> `ROUND_50_V1_FINAL_READINESS_FREEZE_AUDIT.md`.

---

## 1. Product vision

MarwanaOS is a teacher-oriented local-first operating environment:
a calm, premium "Elegant Floating Glass" desktop that runs a coherent set
of lesson-focused applications — Whiteboard, Math Studio, Marwana AI —
with optional Connected collaboration services and a safe self-update
mechanism. The first stable release, **MarwanaOS 1.0.0**, must deliver a
complete, coherent, reliable product — not every planned feature.

## 2. 1.0.0 objectives

- A coherent local desktop OS usable daily by a teacher.
- Reliable lesson workflow: plan → content → whiteboard placement.
- Math Studio and Whiteboard as trustworthy core applications.
- Optional, honest Connected functionality that degrades gracefully
  offline.
- Safe updater with verified artifacts; no live-publishing capability.
- Documented, accepted limitations — no silent gaps.

## 3. Included workstreams

Desktop/OS core · all bundled apps (incl. Whiteboard, Math Studio,
Marwana AI, Calculator, Notes, File Manager, etc.) · Connected client ·
Display Guard · Updater · Release Management (local scope).

## 4. Required capabilities (Category 1)

- **Desktop core:** startup/shutdown, App Registry, Start Menu, Taskbar,
  Window Manager, notifications/Quick Settings, personalization +
  wallpaper, command palette, global shortcuts, config persistence,
  error handling. *Evidence:* mature per Rounds 21–33; window_manager 16
  fresh-green; lifecycle fixes verified.
- **Whiteboard:** canvas/rendering, pages, zoom/pan, universal selection,
  rich text, math content, lines/shapes, alignment/snapping, grids,
  persistence, import/export, lesson mode. *Geometry:* included as the
  optional `Invoegen > Constructiegeometrie` component only — essential
  construct types (point/segment/line, midpoint, perpendicular
  bisector/line/foot, parallel line, intersection, angle bisector
  internal+external — the currently implemented G0-C/D set) at
  Category 2 pending harness verification; advanced geometry deferred.
- **Math Studio:** expression parsing/rendering, symbolic+numeric ops,
  graphing, verification, HTML/PDF export pipeline, editing.
- **MarwanAl:** local Ollama chat, Dutch-default + English, model
  selection, context handling, text limits, offline/error behavior.
- **Connected (local):** auth/session/account, chat, workspaces, share,
  invitations, notifications, offline behavior, session expiry,
  backend-unavailable recovery — **local-first; production backend NOT
  required for 1.0.0** (recommended default, see §11).
- **Display Guard:** display detection/config, runtime changes,
  recovery, ARM64 on Book4 Edge; multi-monitor documented limitation.
- **Updater:** discovery, version compare, manifest+signature
  verification, integrity, download, install/rollback logic, ARM64 +
  x64-emulation handling, user-data preservation — as a *component*;
  live e2e validation pre-RC.
- **Release Management:** local prepare/validate/plan/simulate/approve/
  history/recover with policy-enforced authorization and honest
  local-unverified identity. *Evidence:* R6 PWW + A-01 PASS.

## 5. Validation requirements (Category 2 — included, needs evidence)

- B6-MS9 Math Studio incremental renderer + math_html UDD cleanup →
  targeted suites green or park.
- M6-5 lesson profiles (lesson_workflow + whiteboard IPC) → `test_lesson_profile_m65` + whiteboard JS harnesses green.
- Whiteboard geometry construct suites (geo-construct, math-geom,
  snap, selection, lesson-ipc) → run green.
- Whiteboard LocalStorage quota → test + mitigation-or-documented-limit.
- Backup→restore drill on isolated profile.
- Active-workload performance probe (app cycles, wb load, WebView2
  accumulation) on Book4 Edge.
- Non-Connected window lifecycle spot-audit (S4 pattern).

## 6. Deferred functionality (Category 3)

- Connected roadmap I/J (publish-to-workspace, comments, web surface),
  @mentions, group invitations, project overrides.
- Offline write-queue (document manual retry UX instead).
- Two-person approval; live publication; production write credentials.
- `installer_assets[]` emission (R6B WIP — adopt only if validated).
- Advanced/extended geometry beyond the G0-C/D construct set.
- Native ARM64 installer (evaluate vs x64-Prism adequacy).
- Multi-monitor Display Guard (hardware-blocked).
- Credential broker / policy-mode config surface (R6C/A-02 WIP) —
  include only if WP-R50-2 validates; defaults unchanged otherwise.

## 7. Explicit exclusions (Category 4)

- Production Connected backend hosting/deployment.
- Live release publication of any kind.
- Any new feature development during freeze preparation.
- beta.6 / RC / release-candidate artifacts.

## 8. Acceptance criteria (per workstream, measurable)

- Desktop: cold start < documented threshold; 50 app open/close cycles
  no leak/crash; WM close paths clean (R6 pattern).
- Whiteboard: doc save→reopen round-trip lossless; large-doc load within
  measured budget; quota behavior tested (fail-safe or enforced limit).
- Math Studio: targeted suites green; PDF export works headless-Edge
  with no `%TEMP%` residue.
- Connected: all local flows work signed-out; expired-session and
  backend-down paths degrade honestly; S4 lifecycle pattern holds.
- Updater: tampered manifest/signature/asset rejected (existing tests);
  ARM64 detection correct on Book4 Edge.
- Release Mgmt: R6+A-01 suites green; live-publication barriers intact.
- Cross-cutting: backup→restore drill passes; perf probe numbers
  published; no new CRITICAL/HIGH findings in re-audit.

## 9. Infrastructure assumptions

- **Local product requires NO external infrastructure** for 1.0.0 core.
- Connected production backend (PostgreSQL, TLS, hosting, secrets) is
  **out of scope** unless the owner pulls it in — local Connected works
  against dev/self-hosted backend only.
- MarwanAl requires local Ollama; external providers optional.
- Updater infrastructure (manifest hosting) already exists for beta.5;
  stable-channel manifest is a later release-protocol step, not scope.

## 10. Known limitations (accepted candidates)

- Multi-monitor unsupported (single Book4 Edge screen).
- Verified-only approval not default-enforced (dev-mode default).
- Whiteboard ~5 MB LocalStorage practical document ceiling (pending
  WP-R50-3 test → enforce or document).
- Live updater e2e unproven until stable-cycle validation.
- x64-under-emulation performance untested beyond detection logic.

## 11. Owner decision register (recommended defaults — NOT approved)

| # | Decision | Recommended default | Evidence | Blocks work? |
|---|---|---|---|---|
| D1 | Connected in 1.0.0? | **Yes, local-first** | S1–S5 verified; desktop already integrates | WP-R50-1 ratification |
| D2 | Connected capabilities | Auth/chat/workspaces/share/invites/notifications | Core collaboration set complete | — |
| D3 | Production backend at freeze? | **No** — dev/self-hosted only | No infra exists; local-first design | — |
| D4 | Whiteboard essentials | Core canvas+lesson mode+persistence; geometry optional-verified | Teacher workflow focus | — |
| D5 | Deferrable items | §6 list as proposed | Non-essential to daily lesson loop | — |
| D6 | Minimum AI | Local Ollama chat, NL+EN, honest offline errors | External providers optional | — |
| D7 | Updater pre-freeze validation | Component tests + ARM64 detection; live e2e pre-RC | Live e2e needs install | WP-R50-4 |
| D8 | Acceptable limitations | §10 list | Documented, non-silent | — |

## 12. Dependencies

WP-R50-2 (WIP validation-or-park) depends on this scope; WP-R50-3
(reliability drills) depends on D4/D8; WP-R50-4 (stable-cycle updater
e2e) depends on WP-R50-1..3 + owner release-protocol decision;
re-audit (WP-R50-5) depends on all.

## 13. Proposed path to freeze

Owner approves scope → WP-R50-2 green-or-park WIP → WP-R50-3 drills →
re-audit → explicit owner freeze decision. No release at any step.
