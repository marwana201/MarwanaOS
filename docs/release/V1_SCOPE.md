# V1_SCOPE — MarwanaOS 1.0.0 Product Scope (OWNER-RATIFIED)

**Status: OWNER-APPROVED baseline** — ratified by the owner on
2026-12-04 via WP-R50-6 owner decisions (D1–D8 + additional rulings,
recorded in `ROUND_50_WP_R50_6_OWNER_SCOPE_RATIFICATION_REPORT.md`).
Supersedes `V1_SCOPE_PROPOSAL.md` (retained as historical proposal).

---

## 1. Product vision

Local-first teacher operating environment: Elegant Floating Glass
desktop running Whiteboard, Math Studio, Marwana AI (local Ollama),
Connected collaboration (local-first), Display Guard, a safe updater,
and local Release Management tooling.

## 2. Owner-approved decisions (2026-12-04)

| # | Decision | Ruling |
|---|---|---|
| D1 | Connected in 1.0.0 | **YES — explicitly reaffirmed** |
| D2 | Collaboration scope | Existing Chat, Share, Workspaces, Notifications |
| D3 | Production backend | **Not required** for initial 1.0.0 |
| D4 | Whiteboard | Core + lesson mode; construction geometry optional |
| D5 | Deferred features | Proposed deferrals retained |
| D6 | AI | Local Ollama integration |
| D7 | Updater | Validate existing component; no RC/release process |
| D8 | Limitations | Accept only non-risky documented limitations |
| X1 | G0-D3/G0-D4 geometry | Include **only if validation green** |
| X2 | R6B `installer_assets[]` | **Defer** |
| X3 | R6C credential broker | **Park** |
| X4 | Production backend | Outside initial 1.0.0 scope |

## 3. In scope — required capabilities

- **Desktop/OS core:** startup/shutdown, App Registry, Start Menu,
  Taskbar, Window Manager, notifications/Quick Settings,
  personalization/wallpaper, command palette, global shortcuts,
  config persistence, error handling. Glass design preserved.
- **Whiteboard:** canvas/rendering, pages, zoom/pan, universal
  selection, rich text, math content, lines/shapes, alignment/snapping,
  grids, persistence, import/export, lesson mode.
- **Math Studio:** parsing/rendering, symbolic+numeric ops, graphing,
  verification, HTML/PDF pipeline, editing.
- **MarwanAl:** local Ollama chat, Dutch-default + English, model
  selection, context/limits, honest offline/error behavior.
- **Connected (local-first):** auth/session/account, chat, workspaces,
  share, invitations, notifications; graceful offline/expiry/recovery.
  Works against dev/self-hosted backend; **no production hosting
  required or implied**.
- **Display Guard:** detection/config/recovery, ARM64 on Book4 Edge;
  multi-monitor documented limitation.
- **Updater:** discovery, version compare, manifest+signature
  verification, integrity, download, install/rollback logic, ARM64 +
  x64-emulation, user-data preservation — as component; live e2e is a
  pre-RC activity, not 1.0.0 scope.
- **Release Management (local):** prepare/validate/plan/simulate/
  approve/history/recover, policy-enforced authorization, honest
  local-unverified identity, owner-session gate. Production publishing,
  write credentials, two-person approval: **out of scope**.
- **Backup/persistence:** snapshot create/verify/restore with integrity
  manifest (e2e-verified WP-R50-3b).

## 4. Validation-before-inclusion (must be green to ship)

- Whiteboard JS harnesses (23 executed via pywebview, WP-R50-6):
  21 fully green (~1045 assertions); math-geom 25/1 (harness
  TypeError, test-infra) and snap-scene 51/1 (Alt-drag duplicate
  count — needs reproduction) → see WP-R50-6 report.
- G0-D3/D4 geometry constructs — include only on green harness evidence.
- math_generator 2.0, M6-6 phase-3, BQ storage-warning, Escape-bind
  fixes, windows_desktops COM indicator, release-integrity F-04 /
  approval-status normalization / consumption-race tests,
  owner-gate RM hardening — targeted suites must pass; otherwise park.
- Active-workload perf: same-device artifact evidence stands;
  optional manual session remains available.

## 5. Deferred / parked

Connected I/J roadmap, @mentions, group invites, project overrides,
offline write-queue, two-person approval, live publication,
`installer_assets[]` emission (X2), credential broker production use
(X3), native ARM64 installer, multi-monitor Display Guard, external AI
providers, advanced geometry beyond certified construct set,
`tools/_*` debug-artifact cleanup (post-freeze hygiene WP).

## 6. Explicit exclusions

Production backend hosting · any release/beta.6/RC/package/sign/tag/
publish activity · new feature development during freeze prep.

## 7. Acceptance criteria

Per WP-R50-1 proposal §8 (unchanged, now ratified): measurable
startup/window-cycle budgets, whiteboard round-trip + quota behavior,
math suite green + clean PDF export, Connected offline/expiry honesty,
updater tamper rejection + ARM64 detection, RM suite green + live
barriers intact, backup drill pass, published perf evidence, clean
re-audit.

## 8. Infrastructure assumptions

Zero external infrastructure required for the local 1.0.0 product.
Connected works local-first; MarwanAl needs local Ollama only.

## 9. Known accepted limitations

Multi-monitor unsupported · verified-only approval not default ·
whiteboard ~5 MB practical ceiling (BQ warning mitigates) · live
updater e2e pre-RC · x64-emulation perf untested · interrupted-restore
non-atomic · `SecurityError` import nit (backup.py:191) · no GPU/frame
metrics · no >1 h active soak · test PYTHONPATH quirk.

## 10. Remaining owner decisions

See WP-R50-6 report §6 — harness-gap acceptance (if execution
incomplete), per-stream include/park confirmations after validation,
optional manual perf/GUI sessions.
