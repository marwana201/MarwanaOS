# Round 19 — Baseline Commit Preparation & Authorization Gate

**Date:** 2026-12-02 · **Mode:** read-only verification. **NO COMMIT EXECUTED.**

---

## 1. Executive Summary

- Git state **identical** to Round 18: `main` @ `e6c491a`, 71 M / 102 D /
  1092 untracked files. Zero drift during this audit.
- All Round 16/17/18 conclusions re-verified against the live tree.
- Exact staging plan finalized: **~1,122 file-ops** (173 tracked +
  ~949 untracked), ~144 files deliberately excluded.
- Two-commit strategy confirmed: baseline first (honest source snapshot),
  beta.4 metadata second (clean RC13 provenance).
- **Verdict: READY FOR COMMIT AUTHORIZATION** — pending only the user's
  explicit go-ahead.

## 2. Current Git State

| Item | Value |
|---|---|
| Branch / HEAD | `main` @ `e6c491a chore(broadcast): publish 'HELLO WORLD!'` |
| Modified (tracked) | 71 |
| Deleted (tracked) | 102 |
| Untracked files (`-uall`) | 1092 |
| Symlinks | none (no `120000` entries; `find` scan inconclusive on OneDrive but git reports none) |
| Stashes / submodules | none |
| Delta vs Round 18 | **none** |

## 3. Round 18 Delta

None. File counts, HEAD, and the 12-file post-RC12 source delta are
unchanged. Quickdraw richtext remains ACTIVE-WIP (user still editing
`runs-model-test.js`); math chips + `math_html` unchanged since Round 18
verification (12/12 tests green).

## 4. Full Baseline Inventory

### 4.1 INCLUDE — tracked (173 ops via `git add -u`)

- **71 modified**: all product code (`apps/*`, `core/*`, `ui/toast.py`),
  packaging (`MarwanaOS.spec`, `installer/MarwanaOS.iss`), docs
  (`README/INSTALL/RELEASE_NOTES/CHANGELOG`), `version.json`,
  `requirements.txt`, `.gitignore`, `.github/workflows/release.yml`,
  `locales/*`, `tools/*` test/build files, `docs/release_pipeline.md`.
- **102 deleted**: see §5 — all verified intentional.

### 4.2 INCLUDE — untracked product trees (~949 files)

| Path | Files | Contents |
|---|---|---|
| `apps/` | 3 | `lesson_assistant.py`, `model_catalog.py`, `whiteboard_window.py` |
| `ui/` | 21 | account/auth/owner/connected windows, toast, motion, design |
| `core/` | 99 | `connected/` (22), `lesson_controller/` (12), `math_content/`, `ai_providers/`, `ai_tools/`, `whiteboard_bridge.py`, `math_html.py`, etc. |
| `whiteboard/` | 125 | Quickdraw engine + app + persistence + JS tests (`NUL`/`nul` auto-ignored) |
| `backend/` | 114 | FastAPI app minus 5 runtime artifacts (§11) |
| `tests/` | 10 | quality_pipeline |
| `docs/` | 463 | all project documentation incl. Round 11.5–19 reports |
| `tools/` | 112 | all non-`_` `.py`/`.ps1`: test suites, GUI harnesses, `conftest.py`, build/release/benchmark tooling |
| Root | 2 | `MarwanaOS-Whiteboard.spec`, `MarwanaOS-diag.spec` (diag = build tooling, include) |

### 4.3 EXCLUDE — untracked (~144 files)

| Path | ~Files | Reason |
|---|---|---|
| `tools/_accept_*/`, `_g4x_data/`, `_tmp_*` non-code, `_dbg.*`, `_soak_*` data, non-code artifacts (`.png/.csv/.json*/.html/.pdf/.txt/.log/.sh`) | ~127 | screenshots, test-profile fixtures, probe output — scratch data |
| `tools/_*.py` (11) | 11 | `_tmp_g474/475/476_gui.py`, `_g46_helpers.py`, `_manual_g353/g37`, `_fase24/5b91/5b9/67`, `_ux_token_migrate.py` — one-off acceptance/migration scratch. **Decision: keep out of baseline** (can be committed later in a tooling commit if wanted) |
| `backend/*.log` ×3, `*.db-shm/-wal` ×2 | 5 | runtime logs + SQLite sidecars — user data |
| `experiments/` untracked remnant | 1 | quickdraw-prototype leftover (`AUDIT.md`) — prototype, not product |
| `dist_phase*/`, `build_*/`, `.test_data/`, `nul`, `__pycache__`, `.venv`, `dist-*/` | — | already gitignored |

## 5. Deletion Review (all 102)

| Group | Count | Why deleted | Successor | Verdict |
|---|---|---|---|---|
| `core/whiteboard/*` (package) | 21 | Old Python whiteboard architecture replaced by Quickdraw JS engine | `whiteboard/` engine + `core/whiteboard_bridge.py` (neutral items, docstring explicitly documents replacement) | ✅ intentional |
| `apps/whiteboard_shell_v2.py` | 1 | Tkinter shell superseded | `apps/whiteboard.py` → `apps.whiteboard_window` (pywebview) + browser fallback | ✅ intentional — zero live imports (only stale `.pyc`) |
| `core/math_whiteboard_bridge.py` | 1 | Old bridge | `core/whiteboard_bridge.py` (new, in PYZ with `_latex_only`/`algebra_result_to_items`) | ✅ intentional |
| `tools/test_whiteboard_*.py` | 6 | Tested deleted Python models | `whiteboard/app/test/*.js` + `tools/test_lesson_whiteboard_g474.py` | ✅ intentional |
| `experiments/quickdraw-prototype/*` | 73 | Prototype graduated to production | `whiteboard/` tree (engine + app) | ✅ intentional |

- No live imports/specs/tests reference any deleted path (grep-verified;
  only `manifest.json` lists them — stale generated file, §9).
- No unexplained functional loss. **All 102 deletions approved.**

## 6. REVIEW File Decisions

| File(s) | Decision |
|---|---|
| `tools/_*.py` ×11 | **EXCLUDE** — scratch/one-off; user may commit later if desired |
| `MarwanaOS-diag.spec` | **INCLUDE** — legitimate diagnostic build spec |
| `tools/g26_orchestrator.sh` + `.log`s, `g26_supervisor.py` | **EXCLUDE** — dev orchestration + logs (one-off G2.6 pipeline) |
| `tools/ambient_*`, `aurora_*`, `tb8*_*` probes (~12 `.py`) | **EXCLUDE** — visual-verification probes, dev-only |
| `tools/math_vision_battery/` | **EXCLUDE** — benchmark suite w/ ~80 fixture PNGs + result logs; dev tooling, defer to tooling commit |
| `tools/soak_fase3*.py` | **EXCLUDE** — perf soak scripts |
| `tools/proto_formula_pdf.html` | **EXCLUDE** — prototype scratch |

*(Note: the 112 INCLUDE tools files are `test_*.py`, `*_gui_verify.py`,
`*_verify*.py`, `packaged_smoke.py`, `conftest.py`, `build_*.ps1`,
`sign_manifest.py`, `generate_manifest.py`, `release_manifest.py`,
benchmarks like `bench_editor_perf.py`, recovery helpers — all real
project tooling.)*

## 7. WIP Protection

| WIP | Handling |
|---|---|
| Quickdraw richtext (`richtext.js`, `index.js` export, `runs-model-test.*`) | **Included in baseline as source** (it's part of the tree) but **excluded from beta.4 claims** — inert code path; user keeps editing post-commit, which is fine: baseline is a snapshot, WIP continues on top |
| Math chips + `math_html` | In baseline + in RC13 scope (verified) |
| All other active edits | Baseline captures current state honestly — commit message will note it's a snapshot, not a release |

Nothing is deleted or reverted to simplify staging.

## 8. Security & Privacy

Re-verified on the exact include-set (unchanged since Round 16/18):
- No `.env`, keys, tokens, passwords, DPAPI blobs, user profiles, personal
  docs, DBs, logs, browser profiles in the include set.
- `backend/.env.example` = documented dev placeholders only.
- Pattern scan: only dummy/test credentials in `tools/test_*`.
- `.gitignore` covers `security/`, `logs/`, `*.token`, `*.key`, `*.pem`,
  `.test_data`, `dist*/`, `build*/`, `nul`.
- Post-RC12 files (`math_html.py`, chips, tests, richtext) — clean;
  `math_html` uses fixed browser paths + local files only.

## 9. Manifest Assessment (`manifest.json`)

Re-verified Round 18 chain: generated by `tools/generate_manifest.py`
(source-tree SHA-256 manifest, currently beta.1/125 files incl. deleted
paths). **No runtime consumer** — `core/backup.py`'s `manifest.json` is a
different in-zip manifest; updater uses `updater_manifest.json`;
`sign_manifest.py` is a generic tool. It is **tracked and unmodified** →
**does not enter this commit at all**. Recommendation (not executed):
regenerate after baseline via `tools/generate_manifest.py`, or retire it
— separate decision.

## 10. Exact Proposed Staging List

```powershell
# A) All tracked modifications + deletions (173 ops; cannot add untracked)
git add -u

# B) Untracked product trees
git add apps ui core whiteboard tests docs

# C) Backend minus runtime artifacts
git add backend -- ':(exclude)backend/*.log' ':(exclude)backend/*.db' ':(exclude)backend/*.db-shm' ':(exclude)backend/*.db-wal' ':(exclude)backend/data'

# D) Specs
git add MarwanaOS-Whiteboard.spec MarwanaOS-diag.spec

# E) Tools — code only, excludes _-scratch and non-code artifacts
git add 'tools/*.py' 'tools/*.ps1' 'tools/math_vision_battery/*.py' -- ':(exclude)tools/_*' ':(exclude)**/*.png' ':(exclude)**/*.csv' ':(exclude)**/*.json' ':(exclude)**/*.jsonl' ':(exclude)**/*.html' ':(exclude)**/*.pdf' ':(exclude)**/*.txt' ':(exclude)**/*.log' ':(exclude)**/*.sh'
```

*(math_vision_battery .py files: optional — see §6; simplest is to drop
that line and leave the whole battery out. Recommend dropping it.)*

## 11. Explicit Exclusion List

- `tools/_*` (all), `tools/*.png|csv|json|jsonl|html|pdf|txt|log|sh`
- `tools/{ambient,aurora,tb8*,taskbar,g26,soak,math_vision_battery}*`
  dev probes/benchmarks/orchestration
- `backend/*.log`, `backend/*.db*`, `backend/data/`
- `experiments/` untracked remnant
- everything gitignored (`dist*/`, `build*/`, `.venv`, `__pycache__`,
  `.test_data`, `nul`, `security/`, `logs/`)

## 12. Commit Content Summary

| Metric | Value |
|---|---|
| File-ops total | **~1,122** (173 tracked + ~949 untracked) |
| Additions | ~949 new files |
| Modifications | 71 |
| Deletions | 102 |
| Estimated diff size | large (first baseline; docs ~463 files incl. screenshots) — `git diff --cached --stat` will quantify at staging |
| Contents | complete modern product tree: shell, ~25 apps, Connected preview, Whiteboard+Quickdraw, Math Studio (+chips/PDF), Teacher Workspace, backend, locales, tests, docs, release tooling |

## 13. Proposed Commit Message

```
chore(release): establish MarwanaOS product baseline

First complete baseline of the modern product tree — desktop shell,
apps, Connected preview, persistent Whiteboard, Math Studio,
Teacher Workspace, backend, locales, tests and release tooling.
Supersedes the pre-modern history at e6c491a. Source snapshot includes
post-RC12 work (Math Studio formula chips, formula-PDF export,
Quickdraw rich-text model WIP); RC12 binaries remain the verified
v1.0.0-beta.3 artifact.
```

## 14. Baseline / Release Commit Strategy

**Two commits — confirmed:**

- **Commit 1 (this proposal):** source baseline as-is, no version bump.
  Honest snapshot; WIP continues on top.
- **Commit 2 (later, at RC13 prep):** beta.4 metadata —
  `version.json` → `1.0.0-beta.4`, `installer/MarwanaOS.iss` AppVersion,
  `RELEASE_NOTES.md`, `README.md`, `INSTALL.md`, `CHANGELOG.md`.
  UI version display is dynamic (`core/version.py` reads version.json)
  → no code change needed. `updater_manifest.json` stays untouched
  until offline re-sign.

Benefit: RC13 binary can be tied to commit 2 exactly; commit 1 remains
a truthful "what the code was" record.

## 15. RC13 Source Readiness

Baseline contains everything RC13 needs: chips, `math_html`, all RC12
fixes, specs current. Post-commit-2 source = RC13 build input.
Quickdraw richtext is inert (no runtime imports) — safe to leave in
tree. Verify post-build: PYZ contains `core.math_html` + `seg_index`;
richtext presence harmless.

## 16. Remaining Risks

1. ~949-file first commit is inherently large — mitigated by
   pathspec-scoped staging + `--stat` review before commit.
2. `tools/_*.py` exclusion is a judgment call — recoverable later.
3. User keeps editing → baseline is a snapshot; commit message states
   this. Any post-commit edits simply become the next delta.
4. `manifest.json` stale — non-blocking, tracked+unchanged.
5. GUI tests deferred until mutex free (Round 18 plan unchanged).

## 17. Authorization Checklist

- [ ] User approves staging list (§10/§11)
- [ ] User approves commit message (§13)
- [ ] User confirms `tools/_*.py` + dev probes stay out
- [ ] User confirms richtext stays in tree but out of beta.4 claims
- [ ] `git diff --cached --stat` reviewed before commit
- [ ] Then: commit 1 → commit 2 (beta.4 bump) → RC13 build → test plan

## 18. Final Verdict

**READY FOR COMMIT AUTHORIZATION**

| Gate | Status |
|---|---|
| Baseline inventory | ✅ complete & verified |
| Deletion review | ✅ all 102 intentional |
| WIP protection | ✅ snapshot approach, nothing reverted |
| Security review | ✅ clean |
| Staging list | ✅ exact pathspecs |
| Commit proposal | ✅ message + counts ready |
| RC13 preparation | ✅ source ready; build gated on commits |

---

**NO COMMIT HAS BEEN EXECUTED.**

### Authorization block

- **Proposed commit:** `chore(release): establish MarwanaOS product
  baseline` (full message §13)
- **Files:** ~1,122 ops — 71 M, 102 D, ~949 new
- **Excluded WIP/scratch:** `tools/_*`, dev probes, benchmark data,
  backend runtime files, experiments remnant, all gitignored output
- **Risks:** large first commit; judgment-call exclusions recoverable;
  snapshot-not-release semantics documented in message
- **Consequence of authorization:** I will execute §10 staging, show
  `git diff --cached --stat`, and create commit 1 only — no push, no
  tag, no build, no beta.4 bump (that is commit 2, separately gated).

**Awaiting explicit authorization.**
