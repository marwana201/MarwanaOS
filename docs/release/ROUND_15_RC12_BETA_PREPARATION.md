# Round 15 — RC12 Foundation & Public Beta Preparation

**Date:** 2026-12-02
**Build:** `dist_phase5/RC12/MarwanaOS/` — version `1.0.0-beta.3`
**Scope:** source reconciliation, Connected gating, metadata, RC12 build + binary proof + verification

---

## 1. Repository baseline (FASE 0)

`git status`: **261 untracked / 102 deleted / 66 modified** — the git
HEAD predates essentially the entire modern product (`core/connected/`,
`core/lesson_controller/`, `core/math_content/`, `core/ai_providers/`,
`backend/`, `whiteboard/`, `apps/whiteboard_window.py`, most of
`tools/` are all untracked). Git is **not** a usable release baseline.

### Inventory of the 426 entries

| Category | Contents |
|---|---|
| Product source (untracked, required) | `core/connected/` (22), `core/lesson_controller/` (12), `core/math_content/`, `core/ai_providers/`, `core/ai_tools/`, `apps/lesson_assistant.py`, `apps/model_catalog.py`, `apps/whiteboard_window.py`, `backend/` (FastAPI), `whiteboard/` (JS engine+assets), `ui/` additions, `updater/` |
| Tests/docs (untracked) | 137 files under `tools/` (incl. ~98 test suites + GUI harnesses), 48 under `docs/` |
| Modified tracked | 19 `apps/`, 18 `core/`, 11 `ui/`, `main.py`, specs, locales, `INSTALL.md`, `.github/workflows/release.yml` |
| Deleted tracked | 73 `experiments/` + 22 `core/` + 6 `tools/` + 1 `apps/` — old architecture removed |
| Generated/artifacts (must NOT ship/commit) | `dist_phase*/`, `build_phase*/`, `build_*_work/`, `.test_data/`, `nul`, `__pycache__`, `.venv` |
| Experimental | `experiments/quickdraw-prototype/` (prototype, partially git-ignored already) |

**Action taken:** `.gitignore` extended with `dist_phase*/`,
`build_phase*/`, `build_*_work/`, `.releasebuild/`, `.test_data/`,
`nul`. No commits made (per stop rules).

**Proposal — controlled release commit (awaiting approval):**
single commit adding all product source, tests, docs, packaging and
metadata; excluding the generated dirs above and `experiments/`
prototype (or a separate experimental commit). This gives RC12 a
traceable baseline.

## 2. Source-to-binary reconciliation (FASE 1)

All four Round-14 divergences verified **present in source** and
**proven inside the RC12 binaries** (§5):

### 1A Whiteboard persistence — FIXED & PROVEN
Source: `apps/whiteboard_window.py` (`private_mode=False`,
`storage_path=_webview_storage()`, `candidates=[47832,0]`,
`/__wb_formula_result` endpoints), `apps/whiteboard.py`
(`WB_PREFERRED_PORT=47832`, same endpoint parity in fallback).
Binary proof: Whiteboard exe contains `private_mode`, `storage_path`,
`whiteboard-webview`, int const `47832`, `/__wb_formula_result`,
`_drain_oversize_body`; main exe `apps.whiteboard` contains
`WB_PREFERRED_PORT`, `/__wb_formula_result`, `_drain_oversize_body`.
Dev acceptance (G4.7.4): 19/19 Python + 31/31 browser + 13/13 real GUI
incl. persistence-over-restart — post-dates RC11, now inside RC12.

### 1B Toast shutdown guard — FIXED & PROVEN
`ui/toast.py::_do_show` liveness probe + `_shutting_down` guard.
Binary: `_shutting_down` in RC12 PYZ `ui.toast`.
Tests: `tools/test_toast_shutdown.py` 6/6 (direct run; see §8 note on
pytest/Tcl flakiness).

### 1C Math Studio v2 — PRESENT & PROVEN
`new_block(kind, prompt, answer, explanation, points)`,
`update_block_fields`, `field_segments`, `set_block_formula`,
`latex_to_text`/`block_field_display` in `core/math_content`.
Binary: `explanation`, `points`, `field_segments` in RC12 PYZ
`apps.math_studio`.
Legacy `text`/`latex`/`expr`/`ref` segments preserved (migration
helpers `is_v2_block`/`migrate_block`/`migrate_document` exist and are
exported).

### 1D Lesson Controller Fase 2.8 — PRESENT & PROVEN
`set_relevance_fingerprint`, `_suppression_fp`,
`CombinedLessonContext.relevance_fingerprint`, wiring in `state.py`.
Binary: all markers in RC12 PYZ.

## 3. Integration & regressions (FASE 2) — defects found & fixed

Two real defects surfaced by the suites and were repaired:

1. **Test-profile pollution (harness + real-data risk).**
   `tools/test_math_studio.py` imports `core.*` without setting
   `MARWANAOS_DATA_DIR`; when pytest collects it first,
   `core.config.APP_DATA_DIR` binds the **real**
   `%LOCALAPPDATA%\MarwanaOS` profile. `test_lesson_controller.py`
   then wrote test preferences (`auto_suggest_environments=false`,
   `default_environment=presentation`) into the user's actual
   `marwanaos.json`, and order-dependent lesson tests failed.
   **Fixes:** new `tools/conftest.py` sets `MARWANAOS_DATA_DIR` to a
   temp dir before any test module imports; `TestPreferences.tearDown`
   in `test_lesson_controller.py` restores default preferences.
   ⚠️ The real profile may already contain the two leaked keys —
   flagged for the user (not modified, it's their data).

2. **Whiteboard 413 responses lost to TCP reset.** All eight
   oversize-payload branches in `apps/whiteboard_window.py` and
   `apps/whiteboard.py` answered 413 without draining the request
   body; Windows aborts the connection (WinError 10053) so clients saw
   a reset, not the status. **Fix:** `_drain_oversize_body()` (bounded
   8 MB) before each 413 — `test_lesson_payload_limit` now 19/19.

3. **Harness flake (not a defect):** `test_math_studio_editor.py::
   test_text_edit_preserves_formula_segment` failed once in a mixed
   batch, passes isolated and whole-file (26/26) — GUI timing flake.

## 4. Connected decision (FASE 3) — **Option B implemented: Preview gating**

Hosted Connected (Option A) is **not feasible** now: no hosted
backend, no TLS endpoint, no ops budget; `DEFAULT_BASE_URL` is
`http://localhost:8000` and `backend_host.py` only supervises a local
dev backend.

**Implemented (minimal, honest, non-architectural):**
`ui/account_window.py::_connected_preview_notice()` — when the
configured base URL is localhost **and** `backend_host.last_state()`
is a definite bad state (`remote`/`unavailable`/`disabled`/`offline`),
the auth view's status label shows a preview notice (new i18n key
`acct.preview.offline`, en+nl). Dev runs with a live backend
(`online`/`starting`/`unknown`) and user-configured remote URLs see no
notice. Local features are untouched; no auth architecture changed.

Verified in binary: `_connected_preview_notice` + `acct.preview.offline`
in RC12 PYZ `ui.account_window`.

**Future (Option A) requirements documented:** hosted FastAPI backend,
TLS/domain, `DEFAULT_BASE_URL` or config UI, CORS, rate limiting,
secrets management, DB backups, monitoring, privacy policy, ops owner.

## 5. Release metadata (FASE 4)

Version proposal adopted: **`1.0.0-beta.3`** (semver progression from
beta.2.1; RC12 is the third public-beta candidate).

| File | Change |
|---|---|
| `version.json` | → `1.0.0-beta.3` (bundled into `_internal`, verified in RC12) |
| `RELEASE_NOTES.md` | rewritten for the real feature set; honest known issues (Connected preview, ARM64-tested wording) |
| `INSTALL.md` | artifact names → beta.3 |
| `README.md` | current-release + download refs → beta.3 |
| `installer/MarwanaOS.iss` | `AppVersion 1.0.0-beta.3`, numeric `1.0.0.3` |
| `CHANGELOG.md` | beta.3 entry added |
| `updater_manifest.json` | **unchanged** — still signed beta.2.1; re-signing needs the offline Ed25519 key (not in repo). beta.3 > manifest → no false update offer; republication is a release-time step |
| `manifest.json` | stale generated hash-manifest (beta.1); legacy artifact, not used by updater |

## 6. Git hygiene (FASE 5)

See §1. `.gitignore` hardened. **No commit performed.** Release-basis
proposal in §1 awaits approval.

## 7. RC12 build (FASE 6)

`tools/build_release.ps1 -DistPath dist_phase5\RC12` — full pipeline
(3 specs, merge, checksums). `dist/`, RC10, RC11 untouched.

| Executable | SHA-256 |
|---|---|
| `MarwanaOS.exe` | `9d56ebe05e788de157261d237ee3c3ef10a1ac0c425a995f9dc9ab85800094c1` |
| `MarwanaOS-Updater.exe` | `75fe28a03d1d9cf8349f51c4366d0d90d06bf3e70f535c56ef41eaf827498acd` |
| `MarwanaOS-Whiteboard.exe` | `0223b39dc498d523763f2d92cb4b545c0d973feb5fa57ef5ffd9320e2c99cf37` |

`SHA256SUMS.txt` verified; `_internal` complete; `version.json` =
beta.3; docs/locales present.

## 8. PYZ source-to-binary proof (FASE 7)

Method: CArchive/PYZ extraction + marshal walk of `co_consts`/`co_names`
(same technique that proved RC11's gaps).

| Fix | RC12 Whiteboard exe | RC12 main exe PYZ |
|---|---|---|
| Whiteboard persistence | `private_mode`✓ `storage_path`✓ `whiteboard-webview`✓ int `47832`✓ `/__wb_formula_result`✓ `_drain_oversize_body`✓ | `apps.whiteboard`: `WB_PREFERRED_PORT`✓ `/__wb_formula_result`✓ `_drain_oversize_body`✓ |
| Toast guard | — | `ui.toast._shutting_down`✓ |
| Math Studio v2 | — | `apps.math_studio`: `explanation`✓ `points`✓ `field_segments`✓ |
| Lesson 2.8 | — | `recommendations.set_relevance_fingerprint`✓ `_suppression_fp`✓ `combined_context.relevance_fingerprint`✓ |
| Connected preview | — | `ui.account_window._connected_preview_notice`✓ `acct.preview.offline`✓ |

## 9. RC12 test totals (FASE 8)

| Suite | Result |
|---|---|
| `test_admin_login_email` + `test_account_window_close` + `test_password_field` | 11/11 |
| `test_build_release_distpath` | 9/9 |
| `test_connected` | 66/66 |
| `test_toast_shutdown` (direct) | 6/6 |
| Lesson suites (controller, combined, context_recommendations, lifecycle_28, quality, ui, g474, content_g473, generator_g472, math_context, display_context, workspace_assistant) | all green after harness fixes |
| `test_math_studio_editor` | 26/26 |
| **Packaged smoke RC12** (`--scenario all`) | **29/0/0** |
| **Admin GUI RC12** (packaged) | **10/10** |
| **Account GUI RC12** (packaged) | **19/19** (first attempt flaked on palette-open; rerun clean) |
| **Password GUI RC12** (packaged) | **6/6** |
| Orphan processes after all runs | **0** |

Known harness notes: `test_toast_shutdown.py` is stable via direct
`python tools/test_toast_shutdown.py` (6/6) but flaky under pytest —
intermittent `Can't find a usable tk.tcl` from the WindowsApps Python
store build when multiple CTk interpreters cycle in one process.
Environmental, not app-related.

## 10. Hardware evidence (FASE 9)

- **Physically tested:** Samsung Galaxy Book4 Edge (Snapdragon X Plus
  ARM64, Win11, 16 GB) — all RC12 verification ran here; bundle is
  consistent x64-under-Prism.
- **Automated:** packaged smoke, GUI harnesses (real input injection).
- **Code-inspected:** PE arch checks, `binary_architecture()`.
- **Not tested:** x64 physical hardware, multi-monitor, low-RAM,
  long-session soak.
- Claims must stay scoped: "tested on Windows 11 ARM64 via x64
  emulation".

## 11. Public beta acceptance checklist (FASE 10)

| Gate | Status |
|---|---|
| Core desktop/apps/shell | ✅ packaged-verified |
| Whiteboard persistence | ✅ in binary + dev-accepted; packaged persistence-over-restart not re-run this round (PYZ proof + G4.7.4 GUI acceptance) |
| Math Studio v2 / Lesson 2.8 | ✅ in binary + suites green |
| Connected | ✅ honest preview gating; no misleading UI |
| Security/privacy | ✅ unchanged posture; preview notice reduces confusion |
| Updates | ✅ signed-manifest path intact; manifest republication pending (offline key) |
| Install/distribution | ✅ zip path ready; installer script beta.3 (Inno artifact not rebuilt this round) |
| Documentation | ✅ beta.3 notes/install/changelog honest |
| Artifacts | ✅ 3 exes + _internal + docs + SHA256SUMS; no test profiles/logs/secrets in bundle |

## 12. Files changed in Round 15

- `tools/conftest.py` (new) — pytest profile isolation
- `tools/test_lesson_controller.py` — tearDown prefs restore
- `apps/whiteboard_window.py`, `apps/whiteboard.py` — `_drain_oversize_body` on all 413 branches
- `ui/account_window.py` — `_connected_preview_notice` + status-label hook
- `locales/en.json`, `locales/nl.json` — `acct.preview.offline`
- `version.json` → beta.3; `RELEASE_NOTES.md` rewritten; `INSTALL.md`,
  `README.md`, `CHANGELOG.md`, `installer/MarwanaOS.iss` → beta.3
- `.gitignore` — artifact/scratch exclusions

## 13. Resterende beperkingen

- `updater_manifest.json` still signed beta.2.1 — must be re-signed
  with the offline key at actual release time.
- Inno installer artifact not rebuilt (script updated only); zip path
  is the verified distribution route.
- Whiteboard JS dev-test pages still bundled under
  `_internal/whiteboard/app/test/` (localhost-only, LOW).
- Real user profile may contain two test-leaked
  `lesson_controller` preference keys (§3.1) — user should verify
  Settings → lesson preferences.
- pytest+CTk flakiness for multi-interpreter GUI tests (harness).
- No commits yet — release baseline proposal pending approval.

## 14. Conclusie

# **RC12 READY FOR PUBLIC BETA REVIEW**

RC12 contains every fix RC11 lacked — proven inside the binaries, not
just the source — passes the full verification matrix (source suites,
packaged smoke 29/0/0, admin 10/10, account 19/19, password 6/6), ships
honest beta.3 metadata, gates Connected truthfully, and leaves RC10/
RC11/`dist/` and all WIP untouched.

**Not publication** — per stop rules. Next steps awaiting approval:
(1) controlled release commit, (2) optional Inno rebuild, (3)
manifest re-sign + GitHub Release when the user decides.
