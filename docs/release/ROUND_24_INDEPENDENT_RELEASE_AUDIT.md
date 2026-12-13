# Round 24 — Independent Release Audit & Installer Readiness

**Date:** 2026-12-03 · **Auditor:** independent pass over frozen source `17e2b7a`
**Target:** MarwanaOS v1.0.0-beta.4 (RC13)
**Verdict: RELEASE READY WITH CONDITIONS**

---

## 1. Executive Summary

RC13 is technically sound: correct version, all Round-15 fixes and both
post-RC12 features verified inside the binaries, 29/29 packaged smoke on
the real executable, clean security scope, and documentation that matches
the artifact. **No product-code defects found.** The conditions are
process controls for the installer round — most importantly, the Inno
script sources `dist\MarwanaOS\`, which currently holds a **beta.2.1**
build, so an unguarded installer build would ship wrong binaries under a
beta.4 label.

## 2. Baseline & Hash Verification

| Check | Result |
|---|---|
| Branch / HEAD | `main` @ `17e2b7afb9d5b89d23bda7c57b1dfc5b1ed09813` ✅ |
| Parent chain | `17e2b7a` → `aceafc2` ✅ |
| `_internal/version.json` | `1.0.0-beta.4` ✅ |
| RC12/RC10/RC11 | untouched; RC12 hashes re-verified identical ✅ |

Recomputed RC13 SHA-256 (match Round 23 exactly):

| File | SHA-256 |
|---|---|
| `MarwanaOS.exe` | `20a29e767d18f1224b569c0e829a4b50afa8a382c3a27c7b952cc066da558ce7` |
| `MarwanaOS-Updater.exe` | `0b5209cf5c0ed8283f76d54c48a6fcd19df7b6a0e6b963b9933f424fac87f739` |
| `MarwanaOS-Whiteboard.exe` | `e06e1cdec6be56b39b526ad9dcb89e0afafa25d82f94e80269343c7fd59fa9a1` |

## 3. Product Audit (by component)

- **Desktop/shell:** registry-driven lazy launch (`core/app_registry.py`,
  `_lazy` → `importlib` at launch); ~20 apps registered incl. hidden
  (AHK Center, MarwanaCraft). Single-instance mutex, boot markers,
  corrupt-config recovery — all proven in packaged smoke 29/29.
- **Apps:** all `apps/*.py` modules present, tracked, and inside the
  PyInstaller `collect_submodules('apps')` scope. `apps/whiteboard_window.py`
  is the spawned pywebview host (separate exe).
- **MARWANA AI / Chat:** Ollama + API-key providers; optional, fails safe
  when unavailable (documented; provider code audited R16–17).
- **Whiteboard/Quickdraw:** persistence markers in binary
  (`private_mode=False`, `storage_path`, port 47832 docstring,
  `/__wb_formula_result`, `_drain_oversize_body`). `richtext.js` ships as
  dormant model code — re-exported by index but no UI path consumes it;
  **not an active user feature**.
- **Math Studio:** chips (`seg_index`, `_formula_chips`, `_token_spans`)
  and `core.math_html` PDF path (`draw_document_pdf_html`,
  `_edge_executable`) verified in PYZ.
- **Teacher Workspace:** Lesson Controller Phase 2.8 markers
  (`set_relevance_fingerprint`, `_suppression_fp`,
  `relevance_fingerprint`) ×13 in PYZ.
- **Connected:** `core/connected/*` + `ui/account_window.py` contain an
  explicit preview notice (`acct.preview.offline` /
  `_connected_preview_notice`); DPAPI credential storage; backend
  (`backend/`) is repo-only, intentionally not bundled.

## 4. Installer Audit — `installer/MarwanaOS.iss`

| Aspect | Finding |
|---|---|
| Version | `AppVersion=1.0.0-beta.4`, `VersionInfoVersion=1.0.0.4` ✅ |
| AppId | stable GUID → upgrade-in-place across betas ✅ |
| Architectures | `x64compatible` allowed+installed — correct for x64 and ARM64/Prism ✅ |
| MinVersion | 10.0 (Win10 1903+ claim in notes is stricter than script; script allows older Win10 — minor doc/impl mismatch, Low) |
| Privileges | `admin` default, `PrivilegesRequiredOverridesAllowed=dialog` → per-user install possible ✅ |
| Files source | **`..\dist\MarwanaOS\*` — HARDCODED. `dist\MarwanaOS` currently contains a beta.2.1 build.** ⚠️ |
| Scope | `[Files]` glob copies the entire dist dir → exes + `_internal` + bundled docs only; cannot pick up dev files (dist is build output) ✅ |
| User data | installer/uninstaller never reference `%LOCALAPPDATA%\MarwanaOS` (documented in `[Code]`) → survives install/upgrade/uninstall ✅ |
| Icons/Run | Start Menu + optional desktop icon + postinstall launch ✅ |
| Missing | no file associations, no firewall rules — none required ✅ |

**Installer defect summary:** the script itself is correct, but its
input path is stale. Building it as-is packages beta.2.1 binaries under
a beta.4 installer name. This is a **process hazard, not a code bug** —
mitigated by the Round-25 staging plan below (no `.iss` edit needed if
a temporary compile-time variant or staged `dist/` is used; editing the
tracked `.iss` would itself require source-change authorization).

## 5. Updater Audit

- Pipeline (`updater/orchestrator.py`): signed manifest → HTTPS download
  → SHA-256 → safe extract → backup → directory swap → post-install
  version check → relaunch → **rollback on failure**. User data never
  touched.
- Manifest schema (`updater/manifest.py`): `version`, `channel`∈{stable,
  beta}, `assets[]`{architecture∈{x64,arm64}, url, sha256, filename},
  optional `minimum_version`, `release_notes`, `ed25519_signature`.
- Auth: Ed25519 signature over canonical JSON (sorted keys, signature
  field excluded), verified against embedded public key
  `df6e24e5…9092f` in `updater/integrity.py`. Private key correctly
  offline/out-of-tree.
- Fallback: unsigned `version.json` pointer check is **notification
  only** — cannot trigger an install. Correct fail-safe design.
- Arch detection reads the PE machine type → x64 exe under Prism maps to
  `x64` asset — consistent with the single-arch RC13 build.
- `updater_manifest.json` in repo is **still beta.2.1** — expected;
  must be regenerated after release ZIP exists.

## 6. Security & Privacy Results

| Layer | Result |
|---|---|
| Source repo | No secrets found: pattern sweep over `apps/ core/ ui/ updater/ whiteboard/` clean; `.env` gitignored; only test fixtures contain key-like strings |
| Installer input | `dist/` tree = build output only; `_internal` listing shows no `.env`, `.db`, `.log`, profiles, or dev tools |
| Executable | Bundled datas limited to `assets/` (boot/icons/wallpaper), `locales/` (en/nl), `version.json`; `backend/`, `tools/`, `docs/`, `tests/` NOT bundled |
| Runtime | DPAPI credential storage; whiteboard localhost endpoints are same-process host; broadcast integrity digest verified |

No sensitive values reproduced here; findings are locations/types only.

## 7. Documentation Control

`README.md`, `INSTALL.md`, `RELEASE_NOTES.md`, `CHANGELOG.md`,
`version.json`, `installer.iss` all consistently say **1.0.0-beta.4**;
beta.3 history preserved in CHANGELOG. Claims verified against RC13:
chips ✅, PDF export ✅ (conditional wording retained), Connected
preview-only ✅, Snapdragon-X-Plus-only hardware ✅, rich-text engine
explicitly excluded ✅, Ollama/API-key optionality stated ✅.

## 8. Test Evidence

| Suite | Status |
|---|---|
| Packaged smoke (RC13 exe) | 29/0/0 — executed R23, evidence in `docs/phase_v/shots/` |
| pytest batch (connected+math_studio_editor+math_html+distpath+password) | 129 passed, 1 environmental Tcl flake (R23) |
| `test_toast_shutdown` | 6/6 unittest OK; pytest-mode TclError = environment |
| `test_math_html` + `test_build_release_distpath` | **re-run R24: 21/21 PASSED** |
| Admin/account GUI suites | not re-run — requires mutex-free session; classified "not re-executed", prior 10/10 + 19/19 evidence stands |
| GUI-input/injection tests | not run — MarwanaOS usage state unknown; no processes touched |

## 9. Risk Register

| ID | Finding | Severity | Evidence | Impact | Recommended action |
|---|---|---|---|---|---|
| R24-01 | `.iss` sources `dist\MarwanaOS` = beta.2.1 build | **High** (process) | `installer/MarwanaOS.iss:44`; `dist/MarwanaOS/_internal/version.json`=beta.2.1 | Wrong binaries ship under beta.4 label if built unguarded | Round-25 staging: build RC13→isolated dir, point temp .iss variant or stage `dist/` only after backing up; add pre-compile version.json check |
| R24-02 | `updater_manifest.json` stale beta.2.1 | Medium | file content | Updater offers wrong/no beta.4 update | Regenerate after ZIP + re-sign offline |
| R24-03 | Release ZIP artifact undefined/unhashed | Medium | manifest needs asset sha256 of `MarwanaOS-1.0.0-beta.4-win-x64.zip` | Blocks manifest signing | Define zip layout (contents of RC13 dir, `MarwanaOS.exe` at root per `updater/package.py:58`) in Round 25 |
| R24-04 | GUI verify suites not re-run on RC13 | Low | mutex/user-state constraint | Residual UI regression risk | Optional pre-release run when app closed |
| R24-05 | "rich text" listed in whiteboard feature bullet while engine is WIP | Low | RELEASE_NOTES.md:39 vs :95 | Possible misread | Known-Issues section already clarifies; optional wording tweak (needs auth) |
| R24-06 | Root `manifest.json` stale beta.1 hash-manifest, no consumer | Low | R18 verified no consumer | Confusion only | Regenerate or remove later |
| R24-07 | pytest-mode Tcl flake on toast suite | Informational | environmental | None — unittest green | none |
| R24-08 | Connected backend unhosted | Informational | by design, preview notice in UI | Users see preview notice | Communicate in release post |

## 10. Installer Readiness Plan (Round 25 — NOT executed)

1. **Stage input:** copy `dist_phase5/RC13/MarwanaOS/` → `dist/MarwanaOS/`
   (after archiving current stale `dist/` aside) OR create a temp `.iss`
   variant with `Source: "..\dist_phase5\RC13\MarwanaOS\*"` and
   `OutputDir` under `dist_phase5/RC13/Installer/`. Verify
   `_internal/version.json`=beta.4 immediately before compile.
2. **Build:** `ISCC installer\MarwanaOS.iss` (via `tools/build_installer.ps1`
   only if `dist/` is staged; otherwise temp script).
3. **Output:** `MarwanaOS-Setup-1.0.0-beta.4-win-x64.exe` in isolated dir.
4. **Clean-install test:** VM or second profile → install → launch →
   verify version, shortcuts, data dir creation.
5. **Upgrade test:** install beta.3 build → run beta.4 setup → verify
   in-place upgrade, `%LOCALAPPDATA%\MarwanaOS` data preserved.
6. **Uninstall test:** verify app removed, user data retained.
7. **Hashes:** SHA-256 the setup exe; compare packaged `_internal`
   version.json.
8. **ZIP for updater:** zip *contents* of RC13 dir (exe at root) →
   `MarwanaOS-1.0.0-beta.4-win-x64.zip` → SHA-256 → build new
   `updater_manifest.json` (version, channel=beta, asset url/sha256,
   filename, `minimum_version` policy TBD, release_notes) → sign offline
   with Ed25519 key → verify signature locally before publish.
9. **Independent verify:** re-run `verify_manifest_authenticity` +
   `verify_sha256` against the signed manifest and zip.

## 11. Open Blockers

None for installer build. Signing requires the offline private key
(user-held). GitHub Release must exist (or URL be deterministic) before
the manifest asset URL is final — ordering constraint, not a blocker.

## 12. Definitive Release Advice

**RELEASE READY WITH CONDITIONS**

Conditions (all Round-25 process controls, zero product changes):
1. Never compile the installer against the current stale `dist/` —
   stage RC13 input and verify `version.json` pre-compile (R24-01).
2. Produce the updater ZIP with correct root layout and hash it before
   manifest regeneration (R24-03).
3. Re-sign `updater_manifest.json` offline; do not publish the stale
   beta.2.1 manifest (R24-02).
4. Keep publication behind separate explicit authorization.

RC13 itself requires no rebuild and no source change.
