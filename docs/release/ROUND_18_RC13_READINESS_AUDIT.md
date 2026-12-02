# Round 18 — Release Freeze & RC13 Readiness Audit

**Date:** 2026-12-02 · **Target:** `v1.0.0-beta.4` (candidate RC13)
**Mode:** audit only — no commits, staging, builds, signing, or artifact changes.
**Repo state:** `main` @ `e6c491a` · 71 M / 102 D / 1092 untracked files —
**identical to Round 16/17** (no drift during this audit).

---

## 1. Executive Summary

- RC12 (= published-line beta.3 artifact) is intact and hash-verified.
- The entire post-RC12 delta is **12 files**, fully enumerated and
  PYZ-verified (§15). It is UI/export/engine-layer only — no datamodel,
  storage or serialization changes.
- **Quickdraw rich text is ACTIVE-WIP model-layer only** — `richtext.js`
  is a clean, well-tested *pure model* (212 lines, strong invariants,
  legacy-compatible by design) but is **not imported by any editor/UI/
  store code**. It cannot affect RC13 runtime unless wired in. Verdict:
  **EXCLUDED from beta.4** — zero risk to ship without it, real risk to
  ship with it.
- Math Studio chips + formula-PDF export are coherent, guarded
  implementations; `test_math_html.py` passes **12/12** (incl. a real
  headless-Edge PDF test on this ARM64 machine).
- Baseline plan from Round 16/17 re-verified; one new finding:
  `whiteboard/app/src/nul` and `whiteboard/NUL` are junk artifacts —
  already gitignored, harmless, but should be deleted eventually.
- **Verdict: READY WITH CONDITIONS** — conditions are procedural
  (freeze → baseline commit → build → verify), not technical blockers.

## 2. Full product inventory

Unchanged since Round 14/15 audits (verified again via git status —
identical file counts). Product tree: `apps/` (26 modules), `ui/` (shell,
account/connected windows, toast, motion, design tokens), `core/`
(registry, window mgmt, config, connected/, lesson_controller/,
math_content/, ai_providers/, ai_tools/, whiteboard_bridge, math_html…),
`whiteboard/` (Quickdraw engine + app + persistence), `backend/` (FastAPI,
preview-only), `updater/`, `locales/` (en/nl), `tests/`, `tools/` (~110
code files: suites, GUI harnesses, release tooling).

## 3. Product-area status

| Area | Status | Evidence |
|---|---|---|
| Desktop shell / taskbar / start / palette / window mgmt | RELEASE-READY (in RC12) | Round 15 packaged smoke 29/0/0; Round 14 audit score ~4 |
| Apps (~25) | RELEASE-READY w/ known limits | per-app audit Round 14; AHK Center hidden pending rebuild (known issue) |
| MARWANA AI / Ollama | RELEASE-READY w/ offline degradation | Round 14; local-only, honest offline notices |
| Whiteboard (persistent docs, 413 fix, host lifecycle) | RELEASE-READY (in RC12) | Round 15 PYZ proof + G4.7.4 acceptance |
| Quickdraw rich text | **ACTIVE-WIP → EXCLUDED** | §4 |
| Math Studio chips + formula-PDF | CONDITIONAL → include after build+verify | §5 |
| Teacher Workspace / Lesson Controller 2.8 | RELEASE-READY (in RC12) | Round 15 PYZ `set_relevance_fingerprint` |
| Connected | RELEASE-READY as honest preview | localhost-default + dead-backend notice in RC12; no hosted backend — documented limitation |
| Installer / Updater | CONDITIONAL | beta.4 needs rebuild + manifest re-sign (offline key) |
| Security/privacy | RELEASE-READY | Round 14/16 scans clean; DPAPI, atomic writes, signed updates |

## 4. Quickdraw WIP freeze-decision

| File | Status | Basis |
|---|---|---|
| `quickdraw/packages/core/src/richtext.js` | **ACTIVE-WIP / EXCLUDED** | Pure model only; zero imports outside `index.js` re-export and its own test |
| `quickdraw/packages/core/src/index.js` | CONDITIONAL | Only change = `export * from './richtext.js'` — inert unless richtext wired in |
| `whiteboard/app/test/runs-model-test.js` + `.html` | ACTIVE-WIP | Browser-only harness (no node on this machine); user editing assertions right now (`style.b === 1` normalization fix mid-flight) |
| All other quickdraw/app files | RELEASE-READY (in RC12) | unchanged since build |

Answers to the required questions:
- **Complete enough?** No — model layer only; no editor selection,
  styling UI, DOM↔runs mapping (header itself defers this to "R1-D").
- **Datamodel stable?** The *design* is sound (plaintext mirror
  invariant, runs omitted when styleless → legacy `.mwbd` docs need no
  migration), but it is unexercised in the product.
- **Backward compatible?** By construction yes — `runs` prop is optional;
  `effectiveRuns`/`syncRichText` handle legacy objects. Unproven in
  real documents because nothing writes `runs` yet.
- **Undo/redo correct?** Untested — no editor path exists.
- **Interaction bugs?** Unknown — no UI exists.
- **Tested?** Model unit tests exist (browser harness); user is fixing
  assertion mismatches *as we speak* — not green/verified.
- **Minimal remaining scope:** DOM selection mapping, style application
  UI, persistence round-trip through `.mwbd`, undo integration, MathLive
  interplay — i.e., most of the feature.
- **Safe to exclude?** **Yes, completely** — dead code path; excluding
  it changes nothing at runtime. `index.js`'s re-export is inert.
  Recommendation: keep files in repo (they're part of the baseline
  source), they simply don't affect the build because nothing imports
  them into the runtime path. Optionally gate behind a later phase.

## 5. Math Studio post-RC12 audit

**Formula chips (`seg_index`)** — chain verified end-to-end in source:
`_formula_chips` → per-latex-segment ƒ-chip → `_open_formula(field,
seg_index)` → bounds+type validation → request-id-guarded MathLive URL →
write-back re-validates segment existence (~line 788). Stale-widget
guard prevents destructive downgrades (§`_commit_edit` baseline logic).
Tests: `tools/test_math_studio_editor.py` updated (26/26 in Round 15 —
re-run needed post-edit). **No datamodel change** — chips are a view/
edit affordance over existing `field_segments`.

**Formula-PDF export (`core/math_html.py`, 389 lines)** — deterministic
HTML renderer + headless-Edge PDF (`render_html_pdf`, `_edge_executable`
detection) with Pillow fallback preserved in `_export(engine="html")`
try/except → degrade, never data loss. `tools/test_math_html.py`
**12/12 PASSED** including a real Edge render on this machine. Unicode/
Dutch text handled via HTML (UTF-8) — superior to Pillow path. Caveat:
requires Edge/Chrome present; absent → graceful fallback (status
message, Pillow PDF). Acceptable for beta.4 with honest known-issue note.

## 6. Whiteboard audit

In RC12 (verified): persistence chain, `.mwbd` storage, port 47832,
`__wb_formula_result`, `_drain_oversize_body` (413 fix ×8), pywebview
host + browser fallback, lesson mode, MathLive. Post-RC12: only the
quickdraw richtext WIP (§4) — **excluded, zero runtime impact**.
`apps/whiteboard.py` launches `apps.whiteboard_window`; deleted
`whiteboard_shell_v2` fully superseded.

## 7. MARWANA AI audit

Unchanged since RC12 — Ollama integration, model modes, chat, lesson
generation, offline degradation. No post-RC12 delta. Carries forward as
beta.3 content; no new claims.

## 8. Teacher Workspace & Education

Unchanged since RC12 — lesson controller Fase 2.8 fingerprint suppression
verified in PYZ. No post-RC12 delta.

## 9. Connected audit

Unchanged since RC12 — preview gating (`acct.preview.offline`) intact.
Honest limitation stands: localhost-default backend, no hosted service.
Notes must keep the preview-only wording.

## 10. Desktop & Core audit

Unchanged since RC12 — taskbar-unmap heal edits mentioned in Round-16
summary were evaluated then; no new post-17:34 changes under `ui/` or
`core/` except `math_html.py`/`whiteboard_bridge.py` (covered).

## 11. Windows / Installer / Updater

- Specs: `MarwanaOS.spec`, `-Updater.spec`, `-Whiteboard.spec` current;
  `MarwanaOS-diag.spec` = diagnostic variant (recommend include in
  baseline as tooling).
- `core/math_html.py` packaging: pure-Python + stdlib subprocess →
  PyInstaller picks it up automatically; **verify hidden imports not
  needed** — it uses lazy `from core.math_html import …` inside function
  (safe) and stdlib only. RC13 PYZ check must confirm `core.math_html`
  present.
- PDF export needs **no bundled browser** — uses system Edge/Chrome.
- Updater: SemVer precedence handles beta.3→beta.4; signed manifest
  still beta.2.1 → **offline re-sign required at release** (never
  commit key, never fake-sign).
- Installer `.iss` AppVersion → beta.4 at release time.

## 12. Security & Privacy

Re-scanned candidate set (Round 16 method): no secrets; `.env`/db/logs/
data excluded; `.env.example` contains documented dev placeholders only.
New post-RC12 files (`math_html.py`, tests, richtext.js) contain no
secrets — `math_html` shells out to a fixed browser path with a local
HTML file (no injection surface: content is escaped document data).

## 13. Performance & Reliability

No post-RC12 perf changes. PDF export adds an *optional* headless-
browser step only on explicit user action (~seconds, local). Chips are
O(segments) render — trivial. No new background threads.

## 14. Developer Infrastructure

- `tools/conftest.py` profile isolation (Round 15) — prevents recurrence
  of the real-config pollution.
- `manifest.json` (root, tracked, **unchanged** → not in commit):
  generated source-hash manifest, beta.1, lists deleted files. Chain:
  written only by `tools/generate_manifest.py`; **no runtime consumer**
  (`core/backup.py`'s manifest.json is a different in-zip manifest;
  updater uses `updater_manifest.json`). Verdict: stale generated
  artifact — regenerate post-baseline or retire; not a blocker.
- Test isolation: `.venv` has pytest; `test_math_html.py` 12/12 green.

## 15. Post-RC12 source delta — traceable table

| Change | File | RC12 proof | Test proof | Beta.4 decision |
|---|---|---|---|---|
| Formula chips seg_index | `apps/math_studio.py` | PYZ: `seg_index`✗ `chip`✗ | `test_math_studio_editor.py` (updated) | **INCLUDE** after build+PYZ verify |
| HTML-PDF export | `apps/math_studio.py` + `core/math_html.py` (new) | PYZ: `math_html`✗, `engine`✗ | `test_math_html.py` 12/12 | **INCLUDE** |
| Rich text model | `quickdraw/.../richtext.js`, `index.js` | absent from RC12 `_internal` | browser harness, WIP | **EXCLUDE** (inert anyway) |
| Runs-model tests | `whiteboard/app/test/runs-model-*` | n/a | mid-fix by user | exclude from claims |
| Bridge docstring | `core/whiteboard_bridge.py` | `_latex_only` etc. already in PYZ | n/a | no note needed |
| Test updates | `test_math_formula.py`, `test_math_studio_editor.py` | n/a | suites | include in commit |
| Scratch | `proto_formula_pdf.html`, `_fase24_acceptance.py` | n/a | n/a | **KEEP OUT** (Round-16 C-list) |

Boundary method: PYZ marker absence + mtime > 17:34:46 + functional
inspection — not timestamps alone.

## 16. Git baseline integrity

Re-verified Round 16/17: 71 M + 102 D + 1092 untracked; deletions all
traceable (old `core/whiteboard/*` ×21 → Quickdraw engine;
`whiteboard_shell_v2`/`math_whiteboard_bridge` → `whiteboard_window`/
`whiteboard_bridge`; 6 old-arch tests → JS test suite; 73 experiment
files → `whiteboard/`). No unexplained functional loss. Pathspec staging
plan unchanged and still valid. New junk files `whiteboard/NUL`,
`whiteboard/app/src/nul` are gitignored — optionally delete later.

## 17. Release documentation & metadata

Version bump targets at release time: `version.json`, `.iss`,
`RELEASE_NOTES.md`, `README.md`, `INSTALL.md`, `CHANGELOG.md`.
`updater_manifest.json` → offline re-sign. Historical beta.3 references
in `docs/` stay. Draft EN+NL notes in Round-17 report remain accurate;
**update needed**: add nothing about richtext; keep chips+PDF claims
conditional on RC13 build verification.

## 18. RC13 proposed scope

| Area | Beta.4? | Evidence | Remaining action |
|---|---|---|---|
| Full product (RC12 content) | YES | Round 15 PYZ + tests | carry over |
| Math chips + formula-PDF | YES (conditional) | §5, 12/12 tests | build + PYZ verify |
| Quickdraw richtext | **NO — excluded** | §4 | future phase |
| Connected preview | YES as preview | RC12 | honest notes |
| Everything else | YES | unchanged | — |

## 19. RC13 test plan

1. Full unittest suite (`.venv` pytest) · 2. connected 66 · 3. toast 6 ·
4. password/account/admin GUI (mutex-free, user-approved) · 5. packaged
smoke · 6. whiteboard persistence across restart · 7. 413 regression ·
8. `test_math_studio_editor` re-run · 9. **chips GUI test (new — manual
   or scripted)** · 10. `test_math_html` 12/12 + PDF-open check ·
11. lesson-controller suites · 12. installer build + beta.3→beta.4
   upgrade · 13. single-instance/shutdown · 14. secrets scan ·
15. **PYZ verify `core.math_html`, `seg_index`, and confirm
   `richtext` presence is harmless/inert**.

## 20. Release blockers

None technical. Procedural gates only: baseline-commit authorization,
source freeze, RC13 build, manifest re-sign, publish approval.

## 21. Open decisions

1. Baseline commit authorization (Round 16 plan ready).
2. Version bump inside baseline commit vs separate release commit —
   **recommend separate**: baseline captures verified RC12-equivalent
   source; a small follow-up commit bumps metadata → RC13 build → the
   binary then provably matches a commit. (Alternative: single commit —
   acceptable but couples a 1100-file baseline to release metadata.)
3. Richtext: excluded — confirm user agrees it stays out of notes.
4. `manifest.json` regenerate/retire (non-blocking).
5. `nul` artifact cleanup (non-blocking).

## 22. Recommended release sequence

User's 17-step order is sound. Amendments:
- Step 8→9: do version bump as **separate commit after baseline** (or
  fold in — decision §21.2).
- Insert after step 10: **freeze-check** — `git status` must show only
  intended release diffs; any new WIP after freeze → evaluate.
- Step 14 signing stays offline-key, release-time only.
- Add: delete or gitignore-confirm `nul` artifacts before freeze (cosmetic).

## 23. Final verdict

**READY WITH CONDITIONS**

| Gate | Status |
|---|---|
| Baseline commit | READY — awaiting authorization |
| Beta.4 version bump | READY — files identified, do at release commit |
| RC13 source freeze | READY — after user confirms richtext exclusion & WIP settle |
| RC13 build | READY — specs current; verify `math_html` in PYZ post-build |
| Installer | READY — rebuild with RC13 |
| Updater signing | BLOCKED on offline key (by design) — release-time step |
| Publication | NOT AUTHORIZED |

**Recommended next step:** authorize the baseline commit (Round 16 §10
plan), then freeze source, bump to beta.4, build RC13, run §19 plan.
