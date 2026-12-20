# MS-06 — Current Release Architecture Audit

Date: MS-06 read-only audit. No changes made.

## Existing pipeline (verified in repo)

### GitHub Actions
- `.github/workflows/release.yml` — manual (`workflow_dispatch`) or `v*` tag push;
  `windows-latest`, Python 3.13; runs compileall + `tools/run_tests.py` +
  whiteboard x64 smoke gate; builds 4 PyInstaller specs
  (MarwanaOS, Updater, Whiteboard, Geogebra), merges companion exes,
  assembles ZIP + Inno Setup installer, writes SHA256 checksums,
  uploads artifacts (30-day retention). **No secrets, no signing.**
- `.github/workflows/whiteboard-x64-smoke.yml` — push/PR gate; real
  pywebview host smoke on native x64 runner.
- `.github/workflows/ai-tests.yml` — offline MarwanAI regression gate.

### Build tooling
- `tools/build_release.ps1` — canonical local build (3 exes + merge +
  SHA256SUMS.txt). `tools/build_installer.ps1` — Inno compile.
- `tools/build_arm64_release.py` — explicitly NOT a release pipeline
  (docs/release_pipeline.md warning).
- Specs: `MarwanaOS.spec`, `MarwanaOS-Updater.spec`,
  `MarwanaOS-Whiteboard.spec`, `MarwanaOS-Geogebra.spec`,
  `MarwanaOS-diag.spec`.

### Versioning & channels
- `version.json` = single version source (`"version": "1.0.0"`).
- `release-config.json` = release config: channel `stable`,
  `architectures: ["x64"]`, asset list, signing_key_path (empty).
- `updater_manifest.json` = signed GitHub manifest currently at
  **1.0.0-beta.5 / channel beta**, Ed25519-signed.
- Channels supported by updater schema: `stable`, `beta` only
  (`updater/manifest.py` line 69).

### Signing & integrity
- Ed25519 manifest signing: offline `tools/sign_manifest.py`,
  private key never in repo/CI; public key embedded in
  `updater/integrity.py` (`OFFICIAL_RELEASE_PUBLIC_KEY`).
- SHA256 checksums for all artifacts; HTTPS-only enforcement;
  safe-zip extraction; no-downgrade SemVer check.
- Inno installer rendered from `version.json` via
  `core/installer_script.py` (template validation gate).

### In-app release management (R1–R6, substantial existing system)
`core/release_*.py` (~19 modules): orchestrator (dry-run state machine),
workspace, validator, manifesting, preview, plan, gates (fresh
re-verification, FAIL/STALE/SKIPPED all block), approval (append-only,
TOCTOU-safe digest binding, `local-unverified` approver), authorization
policy, candidate, state persistence, publication transaction
(idempotent ops, REMOTE_RESULT_UNKNOWN reconciliation), simulation
client, live client, recovery, events, manager service façade, owner
console integration (tests: `tools/test_release_*.py` ~25 files).

### MSIX prototype (MS-03/04)
- `ms04-prototype/` — AppxManifest.xml, static_check.py, tier1_tests.py,
  results, tools (makeappx/signtool via NuGet), built+signed test MSIX
  (124 MB, 1413 files). Prototype only — no production MSIX pipeline.

## Inconsistencies found (reported, NOT repaired)

| # | Finding | Severity |
|---|---|---|
| 1 | `release-config.json` `repository_owner: "marwana201"` vs manifest URLs `github.com/marwana20/MarwanaOS` — owner slug mismatch | Medium — verify canonical GitHub owner before automation |
| 2 | `updater_manifest.json` contains an `arm64` asset whose URL/filename is the **x64 zip** — misleading; no real ARM64 asset exists | Medium — updater picks by arch; arm64 entry could serve wrong binary |
| 3 | `version.json` = `1.0.0` (stable) while signed manifest = `1.0.0-beta.5` (beta) — version/channel drift; no single release truth across files | Medium — design must define authoritative release record |
| 4 | No Authenticode signing anywhere — Inno installer + exes unsigned → SmartScreen friction | Low/known |
| 5 | No MSIX production pipeline — only ms04-prototype | Expected gap (this design fills it) |
| 6 | Store channel concept absent from updater schema (`stable`/`beta` only) | Design gap |
| 7 | `release.yml` does not build the `MarwanaOS-diag.spec` exe — intentional? verify | Low |
| 8 | GitHub Release creation is manual (workflow uploads artifacts only) | Known manual step |

## Assessment

The GitHub half of the release system is mature and security-conscious
(offline signing, fail-safe updater, TOCTOU-safe approvals). The MSIX/Store
half does not exist yet. The in-app release manager already implements most
of the required approval/gate/state machinery — MS-06 should EXTEND it,
not rebuild it.
