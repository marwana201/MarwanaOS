# Round 16 — Controlled Release Baseline & Commit Preparation

**Date:** 2026-12-02
**Target:** MarwanaOS `1.0.0-beta.3` (RC12 source baseline)
**Constraint honored:** NO staging, NO commit, NO push/tag/release. All WIP preserved.

---

## 1. Git baseline

| Item | Value |
|---|---|
| Branch | `main` |
| HEAD | `e6c491a chore(broadcast): publish 'HELLO WORLD!'` |
| Submodules | none |
| Stashes | none |
| Status | **71 modified · 102 deleted · 267 untracked entries (1092 files with `-uall`)** |

The HEAD predates essentially the entire modern product — `core/connected/`,
`core/lesson_controller/`, `core/math_content/`, `core/ai_providers/`,
`backend/`, `whiteboard/`, `apps/whiteboard_window.py`, most of `tools/`
and `docs/` have never been committed. This commit is effectively the
first baseline of the current product.

## 2. Change inventory (vs Round 14's 426 collapsed entries)

| Class | Count | Disposition |
|---|---|---|
| Product source (untracked) | ~640 files: `apps` 3, `ui` 21, `core` 99, `whiteboard` 125, `backend` ~114, `tests` 10 | RELEASE |
| Docs (untracked) | 463 files under `docs/` (235 `.md` + screenshots/assets) | RELEASE |
| Tooling (untracked) | ~112 code files under `tools/` (98+ test suites, GUI harnesses, build scripts, benchmarks) | RELEASE (code only) |
| Specs/configs (untracked) | `MarwanaOS-Whiteboard.spec`, `tests/`, root metadata | RELEASE |
| Modified tracked | 71 — all product code, specs, locales, docs, `.github/workflows/release.yml`, `.gitignore` | RELEASE |
| Deleted tracked | 102 — old architecture (`core/whiteboard/*` package, `apps/whiteboard_shell_v2.py`, `core/math_whiteboard_bridge.py`, `experiments/` prototype files, misc `tools/`) | RELEASE (intentional removals) |
| Generated artifacts | `dist_phase*/`, `build_*/`, `.test_data/`, `nul`, `__pycache__` | EXCLUDED (now gitignored) |
| Scratch/test data | `tools/_accept_*/`, `_g4x_data/`, `_tmp_*` data, `_dbg.*`, `_soak_*`, non-code artifacts (127 files: png/csv/json/jsonl/html/pdf/txt/log/sh) | KEEP OUTSIDE |
| Dev probes/one-offs | `tools/_*.py` (11), `tools/g26_*`, `soak_*`, `ambient_*`, `aurora_*`, `tb8*_*`, `taskbar_*_proto*`, `math_vision_battery/` | NEEDS REVIEW (see §5) |
| Secrets/user data | `backend/.env`, `*.db`, `*.db-shm/-wal`, `*.log`, `security/`, `logs/` | EXCLUDED (gitignored or explicit pathspec) |

**Dependency check:** no file under `apps/`, `ui/`, `core/`, `main.py`,
`locales/` imports `tools/` or `experiments/` — the product tree is
self-contained.

## 3. Category A — RELEASE files

### 3.1 Tracked modifications & deletions (173 file-ops)
All 71 `M` and all 102 `D` entries verified as product code, packaging,
locales, docs or intentional old-architecture removals. Staged via
`git add -u` (tracked-only; cannot pull in untracked files).

### 3.2 Untracked product trees (~640 files)
- `apps/` (3 new: `lesson_assistant.py`, `model_catalog.py`,
  `whiteboard_window.py`) — plus all modified app modules via §3.1
- `ui/` (21 new modules — account/auth/owner/connected windows)
- `core/` (99 new — `connected/` 22, `lesson_controller/` 12,
  `math_content/`, `ai_providers/`, `ai_tools/`, etc.)
- `whiteboard/` (125 — Quickdraw JS engine + webapp assets; **required**
  by `MarwanaOS-Whiteboard.spec` datas and the merged `_internal`)
- `backend/` (~114 — FastAPI app: `api/`, `app/`, `core/`, `models/`,
  `repositories/`, `services/`, `schemas/`, `migrations/`, `tests/`,
  `Dockerfile`, `docker-compose.yml`, `alembic.ini`, `.env.example`,
  `requirements.txt`, `app/static/*.html`)
- `locales/` (en/nl — tracked-modified, §3.1)
- `tests/` (10 — quality_pipeline)
- `updater/` — already fully tracked, unmodified; nothing to stage

### 3.3 Untracked tooling (~112 files)
`tools/*.py` + `tools/*.ps1` excluding `_`-prefixed scratch:
test suites (`test_*.py`), GUI harnesses (`*_gui_verify.py`,
`account_gui_verify.py`, `password_gui_verify.py`,
`admin_login_gui_verify.py`, `packaged_smoke.py`), release tooling
(`build_release.ps1` is tracked-M; `sign_manifest.py`,
`generate_manifest.py`, `release_manifest.py`, `test_release_signing.py`),
benchmarks (`bench_editor_perf.py`, `perf_benchmark_g26.py`,
`benchmark_ai_performance.py`, `math_vision_battery/*.py`),
`conftest.py` (Round-15 profile isolation — **required** for suite
correctness), recovery/provisioning helpers (`recover_owner.py`,
`generate_owner_token.py`).

### 3.4 Specs, packaging, root metadata
`MarwanaOS.spec` (M), `MarwanaOS-Updater.spec`,
`MarwanaOS-Whiteboard.spec` (new), `MarwanaOS-diag.spec` (diag variant —
see §5), `installer/MarwanaOS.iss` (M), root `main.py`, `version.json`,
`requirements.txt`, `README.md`, `INSTALL.md`, `RELEASE_NOTES.md`,
`CHANGELOG.md`, `.gitignore` (M), `.github/workflows/release.yml` (M),
`LICENSE` (tracked).

### 3.5 Documentation
`docs/` — all 463 files (phase reports, audits, design reviews, release
docs incl. Round 11.5–16 reports). These are the project's own
documentation history; screenshots are doc assets.

## 4. Category B — KEEP OUTSIDE RELEASE

| Item | Reason |
|---|---|
| `experiments/` untracked remnants (quickdraw prototype `AUDIT.md` etc.) | Prototype; tracked experiment files are being deleted anyway |
| `tools/_accept_*/`, `tools/_dbg.*`, `tools/_g4x_data/`, `tools/_tmp_*` non-code, `tools/_soak_*` | Screenshots, test profiles (`marwanaos.json` fixtures), logs, one-off captures — scratch data, not source |
| `tools/*.png/*.csv/*.json/*.jsonl/*.html/*.pdf/*.txt/*.log/*.sh` non-`_` artifacts (~100) | Generated probe output |
| `backend/*.log` (3), `backend/*.db-shm/-wal` (2) | Runtime logs + SQLite sidecars — user data, not source |
| `dist_phase*/`, `build_*/`, `.test_data/`, `nul`, `__pycache__`, `.venv` | Already gitignored (Round-15 .gitignore update) |
| `manifest.json` | Tracked, unchanged, stale generated hash-manifest — not part of this change set; regenerate separately if still needed |

## 5. Category C — NEEDS REVIEW (not auto-included)

| File(s) | Question for owner |
|---|---|
| `tools/_*.py` — 11 scratch helpers (`_tmp_g474_gui.py`, `_tmp_g475_gui.py`, `_tmp_g476_gui.py`, `_g46_helpers.py`, `_manual_g353_gui.py`, `_manual_g37_live.py`, `_fase24_acceptance.py`, `_fase5b91_live.py`, `_fase5b91_ui.py`, `_fase67_validate.py`, `_ux_token_migrate.py`) | Real acceptance/migration scripts but `_`-prefixed = scratch convention. Recommend **include** (they document G4.x acceptance) or defer to a tooling commit |
| `MarwanaOS-diag.spec` | Diagnostic build variant — recommend include (harmless spec) or exclude if diag builds are retired |
| `tools/g26_orchestrator.sh` + `g26_*.log` | Dev orchestration script + logs — script could be included, logs excluded |

## 6. Security & privacy check

- `backend/.env` — **gitignored** ✓ (real secrets never staged)
- `backend/.env.example` — template only; contains documented
  dev-only placeholder (`dev-only-insecure-secret-change-me`) — safe
- `backend/*.db`, `*.db-shm/-wal` — excluded via pathspec (user data)
- `backend/*.log` — excluded (may contain request data)
- Pattern scan (`AIza…`, `sk-…`, `BEGIN PRIVATE KEY`, hardcoded
  password/secret assignments) across all candidate files: **only
  dummy/test values** in `tools/test_*privacy*/test_*providers*` — safe
- `tools/_g4x_data/marwanaos.json` — test profiles, excluded as scratch
- `security/`, `logs/`, `*.token`, `*.key`, `*.pem` — gitignored ✓
- Git-history secret check: HEAD is ancient; the new files are the
  first commit of this code — no earlier secret commits exist for
  these paths. `updater/` signing docs correctly state the private
  key lives offline.
- **Result: no secrets in the proposed staging set.**

## 7. Test-profile pollution check (Round-15 finding)

Real config `%LOCALAPPDATA%\MarwanaOS\marwanaos.json` currently holds:

```json
"lesson_controller": {"confirm_environment_changes": true,
  "auto_suggest_environments": false,
  "default_environment": "presentation"}
```

- The pair `auto_suggest_environments:false` +
  `default_environment:"presentation"` **exactly matches**
  `tools/test_lesson_controller.py::test_save_and_load_roundtrip`'s
  fixture — strong evidence of test leakage (that test wrote these
  into the real profile before the conftest/tearDown fixes).
- File mtime `2026-12-02 16:59` post-dates the polluted pytest window
  (~14:50) — inconclusive whether a later legit app session rewrote it.
- Both values are also plausible manual user settings, so origin is
  **not provable** either way.
- **No change made** (user data). Recommendation: verify in the app's
  lesson/preference settings; if unintended, re-enable
  `auto_suggest_environments` and set `default_environment` back to
  `laptop`. The conftest + tearDown fixes prevent recurrence.

## 8. RC12 hash re-verification

| File | SHA-256 (re-verified, identical to Round 15) |
|---|---|
| `MarwanaOS.exe` | `9d56ebe05e788de157261d237ee3c3ef10a1ac0c425a995f9dc9ab85800094c1` |
| `MarwanaOS-Updater.exe` | `75fe28a03d1d9cf8349f51c4366d0d90d06bf3e70f535c56ef41eaf827498acd` |
| `MarwanaOS-Whiteboard.exe` | `0223b39dc498d523763f2d92cb4b545c0d973feb5fa57ef5ffd9320e2c99cf37` |

`SHA256SUMS.txt` matches; RC10/RC11/`dist/` untouched.

**⚠ Divergence note:** the user continued editing after the RC12
build — `apps/math_studio.py` (formula chips, `seg_index`) and
`tools/test_math_studio_editor.py` changed post-build. The release
commit will therefore capture source **newer than the RC12 binary** by
a small Math-Studio UI delta. Options: (a) accept — commit is a source
baseline, RC12 remains the verified artifact; (b) rebuild RC13 later.
Flagged for the commit decision, not blocking the baseline.

## 9. Metadata & manifest status

- `version.json` = `1.0.0-beta.3` ✓ (bundled `_internal` verified)
- `RELEASE_NOTES.md`/`INSTALL.md`/`README.md`/`CHANGELOG.md`/
  `installer/MarwanaOS.iss` → beta.3 ✓
- `updater_manifest.json` — **still signed beta.2.1** (Ed25519).
  Release-time action required: on the offline signing machine run
  `tools/sign_manifest.py --key <offline-key> --manifest <new
  beta.3 manifest>` and publish to `main` — never commit the private
  key. Until then beta.3 clients see "no update" (safe).
- `manifest.json` — stale tracked artifact, unchanged; regenerate via
  `tools/generate_manifest.py` if still used.

## 10. Exact staging proposal (NOT executed)

```powershell
# 1) All tracked modifications + deletions (product code, docs,
#    packaging, configs — verified list, cannot add untracked files)
git add -u

# 2) Untracked product trees
git add apps ui core locales whiteboard tests backend docs

# 3) Backend exclusions (user data / runtime artifacts)
git reset -q -- backend/*.log backend/*.db backend/*.db-shm backend/*.db-wal backend/data 2>$null

# 4) Specs & packaging & root metadata
git add MarwanaOS-Updater.spec MarwanaOS-Whiteboard.spec installer/

# 5) Tools — code only (tests, harnesses, build/release, benchmarks,
#    conftest); excludes _-scratch and non-code artifacts
git add 'tools/*.py' 'tools/*.ps1' 'tools/math_vision_battery/*.py' ':(exclude)tools/_*'
# plus any tools subdirs containing needed code (none identified beyond
# math_vision_battery)

# 6) experiments untracked prototype stays out (no add)
```

**Expected outcome:**
- ~950–1000 new files added (untracked product/docs/tools code)
- 71 modifications, 102 deletions staged
- `git diff --cached --stat` generated at staging time for final review
- Excluded: ~180 scratch/artifact files + 5 backend runtime files +
  experiments prototype + all gitignored content

**Reproducibility:** the pathspecs above are deterministic; the only
judgment calls are the Category-C items in §5 (default: exclude
`tools/_*.py` scratch and `MarwanaOS-diag.spec` unless owner says
include — actually `MarwanaOS-diag.spec` is recommended INCLUDE, see
below).

## 11. Independent review (FASE 8)

| Question | Answer |
|---|---|
| All RC12 fixes included? | ✅ toast guard (`ui/toast.py` M), whiteboard persistence (`apps/whiteboard*.py` M+untracked `whiteboard_window.py`), math v2 (`apps/math_studio.py` M + `core/math_*`), lesson 2.8 (`core/lesson_controller/` new), Connected preview (`ui/account_window.py` M + locales M) |
| Missing dependencies? | ✅ none — product tree self-contained; `conftest.py` staged via tools/*.py; locales staged; `whiteboard/` assets staged (required by spec) |
| WIP accidentally included? | ⚠️ the post-RC12 `math_studio.py`/`test_math_studio_editor.py` edits ARE included — unavoidable (they're modifications to release files); flagged §8 |
| Secrets/user data? | ✅ none — .env/db/logs/data dirs excluded; pattern scan clean |
| Consistent release files? | ✅ beta.3 everywhere except signed manifest (documented release-time step) |
| Reproducible? | ✅ pathspec-based, deterministic |
| Exclusions conscious? | ✅ scratch/artifacts/prototype/runtime-data all intentional |
| RC12 unchanged? | ✅ hashes re-verified identical |

## 12. Remaining risks

1. **Source ≠ RC12 binary** by the post-build math_studio delta (§8) —
   decide whether the commit documents "source ahead of RC12" or a
   rebuild follows.
2. `tools/_*.py` + `MarwanaOS-diag.spec` judgment calls (§5).
3. `docs/` is 463 files — large but legitimate project documentation.
4. First baseline commit is huge (~1100 file-ops) — unavoidable given
   git history; recommend the commit message state this explicitly.
5. Real-profile prefs pollution unresolved (§7) — user verification
   pending.

## 13. Recommended next step

**BASELINE READY FOR COMMIT AUTHORIZATION**

On approval: execute §10 staging, run `git diff --cached --stat` +
`git status` review, then a single commit e.g.
`chore(release): MarwanaOS 1.0.0-beta.3 (RC12) source baseline` —
explicitly noting it is the first baseline of the modern product tree.
No push/tag/release implied.
