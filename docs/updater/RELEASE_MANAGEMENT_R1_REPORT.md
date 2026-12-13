# MarwanaOS Release Management — Phase R1 Report

**Date:** 2026-12-03 · **Scope:** foundations only — configuration,
workspace, read-only GitHub client, artifact validation, manifest/signing
libraries, installer version injection, tests, docs.
**Explicitly NOT done:** no builds, no GitHub writes, no commits/pushes/
tags/releases, no production-key use, no UI, no orchestration.

---

## 1. Executive summary

Phase R1 is **complete**. Six new `core/` modules + one CLI + five test
modules (119 new tests, all passing) convert the audit's reusable
verification machinery into importable, independently testable code.
The GitHub client is provably GET-only (test-enforced). The manifest
pipeline is now a library sharing the client's exact canonicalization;
the live beta.5 manifest still verifies. The canonical `.iss` template
is untouched while version injection is available for workspaces.

Remaining for later phases: orchestration/state machine (R2), GitHub
write path (R3), live verification + reports (R4), UI (R5), hardening (R6).

## 2. Repository safety

- **Initial state:** `main` @ `6372ac0`, ~116 porcelain entries
  (user WIP incl. backend/, docs/, experiments/, modified apps+core).
- **Final state:** same user WIP fully preserved; 0 stashes; no commits,
  no pushes, no tags, no branch switches.
- **Files added by R1:** `core/release_config.py`,
  `core/release_workspace.py`, `core/github_client.py`,
  `core/artifact_validator.py`, `core/release_manifesting.py`,
  `core/installer_script.py`, `tools/release_config.py`,
  `tools/test_release_{config,workspace}.py`,
  `tools/test_{github_client,artifact_validator,manifest_pipeline}.py`,
  `docs/updater/RELEASE_MANAGEMENT_R1.md`, this report.
- **Files modified by R1:** `core/version.py` (+`is_strict_semver`,
  additive only), `tools/release_manifest.py` and
  `tools/sign_manifest.py` (delegating refactor; CLI contract preserved).
- **Unintended side effects:** none. Test suite generated usual
  caches/logs (`__pycache__`, `.pytest_cache`, backend test logs) —
  pre-existing patterns, not source changes.

## 3. Implemented components

| Component | File | Tests |
|---|---|---|
| ReleaseConfig + validation | `core/release_config.py` | `tools/test_release_config.py` — 25 tests |
| ReleaseWorkspace | `core/release_workspace.py` | `tools/test_release_workspace.py` — 12 tests |
| GitHubClient (GET-only) + AuthProviders | `core/github_client.py` | `tools/test_github_client.py` — 24 tests |
| ArtifactValidator + reports | `core/artifact_validator.py` | `tools/test_artifact_validator.py` — 31 tests |
| Manifest build/sign/verify library | `core/release_manifesting.py` | `tools/test_manifest_pipeline.py` — 27 tests |
| Installer .iss version injection | `core/installer_script.py` | same file (installer + D3 + CLI classes) |
| Strict semver gate | `core/version.py::is_strict_semver` | covered via config/installer tests |
| Config CLI | `tools/release_config.py` (`validate`, `seed`) | manual + `python -m` verified |

Detail per component: `docs/updater/RELEASE_MANAGEMENT_R1.md`.

## 4. GitHub safety — explicit confirmation

- **GET-only:** every client method issues `urllib.request.Request(...,
  method="GET")`; `test_every_request_is_get` records and asserts the
  method on 6 different calls; `test_client_has_no_write_methods` asserts
  absence of create/upload/publish/delete/edit/tag-update methods.
- **No POST/PATCH/DELETE, no uploads, no release creation/publication,
  no commits/pushes/tags** — none exist in code; none were executed.
- **Token handling:** memory-only; `git credential fill` parsed for
  `password=`; tokens absent from exceptions (test asserts a 401 message
  does not contain the token), config, docs.
- **Live GitHub contact during R1:** none — all tests use injected mock
  transports; zero real API calls were made.

## 5. Manifest compatibility

- **Canonicalization:** signing uses
  `updater.integrity.canonicalize_manifest_payload` — the identical
  function the verifier uses (test `test_canonicalization_matches_updater`
  proves byte-equality of the signed payload vs. verifier payload).
- **Round-trips (temporary Ed25519 keys only):** sign→verify OK;
  tampered manifest, wrong public key, malformed/short signatures all
  rejected; non-Ed25519 key rejected; self-verification gate inside
  `sign_manifest_dict`.
- **Existing manifests:** live `updater_manifest.json` (beta.5, signed
  with the production key) parses and verifies under
  `OFFICIAL_RELEASE_PUBLIC_KEY` — `test_existing_live_manifest_still_valid`.
- **CLI compatibility:** `tools/release_manifest.py` and
  `tools/sign_manifest.py` exercised end-to-end via subprocess tests —
  same flags, same output shape, exit codes preserved.
- **D3 investigation (installer assets):** evidence in
  `TestD3BackwardCompatibility` — unknown top-level fields are ignored by
  current parsers AND signature-covered; unknown asset fields ignored;
  **an `.exe` inside `assets[]` is treated as the app package** (risk R8
  confirmed). Recommendation: separate top-level `installer_assets[]`
  collection in a future schema decision — NOT implemented in R1.
- **Production key:** never read, copied, or used. Pinned public key
  unchanged.

## 6. Artifact validation — checks implemented

Build dir (required exes, readability, PE arch x64/arm64, `_internal`,
packaged version.json) · ZIP (SHA-256 compute/verify, `validate_archive`
safety, flat-root top-level, required members, packaged version via
temp extraction) · Installer (independent: filename, version-in-name,
arch, hash; archive-suffix rejected; cannot pass as app ZIP) · Release
notes (exists/readable/non-empty/version-mention) · Version consistency
(labelled sources, `v`-prefix normalization) · Manifest schema+signature.
Results are structured `CheckResult` (PASS/WARNING/FAIL/SKIPPED,
blocking vs warning, expected/actual/resolution) — 31 dedicated tests.

## 7. Installer handling

Canonical `installer/MarwanaOS.iss` verified byte-identical before/after
rendering (test `test_canonical_template_unchanged`). Generated scripts
are isolated to caller-chosen output paths; `AppVersion` +
`AppVersionNumeric` injected from strict semver
(`1.0.0-beta.5`→`1.0.0.5`, matching the live template). No installer was
built; `build_installer.ps1` untouched.

## 8. Test results (exact)

New tests — all executed, all passing:

| Command | Result |
|---|---|
| `tools/test_release_config.py` | 25 tests — OK |
| `tools/test_release_workspace.py` | 12 tests — OK |
| `tools/test_github_client.py` | 24 tests — OK |
| `tools/test_artifact_validator.py` | 31 tests — OK |
| `tools/test_manifest_pipeline.py` | 27 tests — OK |
| **Total new** | **119 tests — OK** |

Regression (targeted, `.venv` python):

| Command | Result |
|---|---|
| `tools/test_release_signing.py` | 47 tests — OK |
| `tools/test_update_foundation.py` | passed |
| `tools/test_update_engine.py` | 59 tests — OK |
| `tools/test_auto_update_runtime.py` | 23 tests — OK (via run_tests.py; standalone run lacks sys.path bootstrap — pre-existing quirk, not a regression) |

Full suite `tools/run_tests.py`: completed; **2 failures, both
pre-existing and unrelated to R1**:

- `test_config_persistence.py::test_corrupt_json_returns_defaults_without_overwrite`
  — `core/config.py` is modified in the user's WIP (not by R1); the test
  encodes the old contract. Documented, not "fixed".
- `test_math_studio_editor.py` — timed out at 150 s inside a tkinter UI
  test; `apps/math_studio.py`, `core/math_studio.py`, `core/math_html.py`
  are all user-WIP files. Flaky/environment, unrelated to R1 modules.

No R1 change caused or could cause either failure (R1 touches none of
those files' code paths).

Manual verifications: `py_compile` on all 14 touched/new files — OK;
`python -m tools.release_config seed` and `tools/release_config.py
validate` paths exercised.

## 9. Known limitations

- No orchestration, state machine, write path, live verification, or UI
  (by design — R2+).
- `list_release_assets` reads a single page (≤100 assets — ample today).
- GitHub client has no live-network test (mocks only, per spec).
- `GitCredentialManagerProvider` resolves once per instance.
- Asset `role` field validated but unused until the D3 schema decision.
- `download_base_url` override warns on non-github hosts but does not
  enforce the exact `/releases/download/` path shape.
- Installer version consistency covers filename+arch+hash; the Inno
  version-info resource is not parsed.

## 10. R2 recommendations

Proceed to **Phase R2 — Release Orchestration & state machine (local
only)**: `core/release_orchestrator.py` driving CONFIGURED → PREPARING →
BUILDING → VALIDATING → MANIFEST_READY with a persisted
`state/release-state.json`, dry-run publication preview, and
failure-injection tests — reusing R1's config/workspace/validator/
manifesting modules. GitHub writes remain forbidden until R3 is
explicitly approved. First decision needed: none blocking — R2 is local.
