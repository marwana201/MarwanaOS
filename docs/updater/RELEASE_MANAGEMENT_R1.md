# Release Management — Phase R1: Foundations

**Status:** implemented (read-only foundations; no publication capability)
**Reference:** `docs/updater/RELEASE_MANAGEMENT_ARCHITECTURE_AUDIT.md`
**Follow-up:** Phase R2 (orchestrator + state machine, still local/dry-run)
is documented in `RELEASE_MANAGEMENT_R2.md` / `RELEASE_MANAGEMENT_R2_REPORT.md`
and consumes these modules without modifying their contracts.

Phase R1 converts the manual release workflow's *verification* parts into
reusable, testable Python modules. It deliberately contains **no write
path**: no GitHub POST/PATCH/DELETE, no uploads, no commits, no tags, no
signing with the production key.

---

## 1. Component map

| Module | Responsibility |
|---|---|
| `core/release_config.py` | `ReleaseConfig` dataclass + JSON round-trip + `validate()` returning `ConfigIssue` (error/warning). Canonical repo `marwana201/MarwanaOS`. Defaults for manifest URL, workspace root (`%LOCALAPPDATA%\MarwanaOS\release-work`), signing-key path (never read). |
| `core/release_workspace.py` | `ReleaseWorkspace.create/open/exists/list_versions`; fixed sub-layout `config source build artifacts manifest logs reports state`; `workspace.json` metadata; traversal-safe `resolve_inside`; `WorkspaceConflictError` on existing version — never overwrites. |
| `core/github_client.py` | **GET-only** GitHub REST client. `AuthProvider` protocol + `StaticTokenProvider`, `EnvTokenProvider`, `GitCredentialManagerProvider` (`git credential fill`, in-memory only). Typed errors: `GitHubAuthError` (401), `GitHubPermissionError` (403), `GitHubNotFoundError` (404), `GitHubUnprocessableError` (422), `GitHubRateLimitError` (429/403+limit), `GitHubServerError` (5xx), `GitHubNetworkError`, `GitHubInvalidResponseError`. Bounded retries on network/5xx only. Injectable `transport` for tests. |
| `core/artifact_validator.py` | `ArtifactValidator` + `CheckResult`/`ValidationReport` (PASS/WARNING/FAIL/SKIPPED, blocking vs warning). Validates build dir (required exes, `_internal`, packaged `version.json`), PE architecture via `binary_architecture`, ZIP via `updater.package.validate_archive`/`extract_package`/`package_version`, installer independently, SHA-256 via `updater.integrity`, release notes, version consistency across sources, manifest dicts via `ReleaseManifest.from_dict`. |
| `core/release_manifesting.py` | Library form of the manifest pipeline: `manifest_for_files` (hash assets, build URLs), `build_unsigned_manifest`, `serialize/deserialize`, `load_signing_key`, `sign_manifest_dict` (canonicalizes via `updater.integrity.canonicalize_manifest_payload` — single canonicalizer), `sign_manifest_file`, `verify_manifest_dict`, `parse_manifest_file`. |
| `core/installer_script.py` | Reads canonical `installer/MarwanaOS.iss` (never modifies it), injects `AppVersion`/`AppVersionNumeric` for a validated semver, writes generated `.iss` to an arbitrary output path. `installer_numeric_version()`, `extract_installer_version()`, `validate_rendered_script()`. |
| `core/version.py` | Added `is_strict_semver()` — full SemVer 2.0.0 gate (`parse_semver` keeps its lenient fallback for legacy callers). |
| `tools/release_config.py` | CLI: `validate --config <path>` (exit 1 on errors) and `seed` (prints minimal config from `version.json`). Read-only. |
| `tools/release_manifest.py`, `tools/sign_manifest.py` | Refactored to delegate to `core/release_manifesting`; CLI flags/messages unchanged. |

## 2. Configuration format

`release-config.json` (see `tools/release_config.py seed` output):

```json
{
  "version": "1.0.0-beta.6",
  "channel": "beta",
  "source_ref": "main",
  "source_commit": "<40-hex or empty>",
  "release_notes_path": "RELEASE_NOTES.md",
  "minimum_version": "1.0.0-beta.5",
  "architectures": ["x64"],
  "repository_owner": "marwana201",
  "repository_name": "MarwanaOS",
  "download_base_url": "",
  "manifest_url": "",
  "workspace_root": "",
  "signing_key_path": "",
  "assets": [{"path": "...", "architecture": "x64", "role": "app"}]
}
```

Empty URL/workspace/key fields resolve to canonical defaults
(`marwana201`, `%LOCALAPPDATA%` locations). Validation distinguishes
**errors** (block) from **warnings** (e.g. legacy `marwana20` owner,
missing `source_commit`, workspace inside repo, key file absent).

## 3. Workspace layout

```
%LOCALAPPDATA%\MarwanaOS\release-work\<version>\
  workspace.json   config/  source/  build/  artifacts/
  manifest/        logs/    reports/  state/
```

Creation is deterministic; an existing directory is a hard conflict.
There is intentionally no delete API in R1.

## 4. GitHub read-only interface

```
get_repository()  get_ref(ref)  tag_exists(tag)
get_release_by_tag(tag)  release_exists(tag)  get_release(id)
list_release_assets(id)  get_rate_limit_status()
```

- All requests are `GET`; tests assert the HTTP method on every call.
- Anonymous access works (public repo); auth is optional and degrades
  gracefully. `git credential fill` output is parsed for `password=` and
  cached in memory only.
- Tokens never appear in exceptions, logs, config, or reports.
- Rate-limit signals (`Retry-After`, `X-RateLimit-Remaining/Reset`) are
  parsed into `GitHubRateLimitError`.

## 5. Authentication handling

| Provider | Source | Persistence |
|---|---|---|
| `GitCredentialManagerProvider` | `git credential fill` (Git Credential Manager) | memory only, per client instance |
| `EnvTokenProvider` | env var (default `MARWANAOS_GITHUB_TOKEN`) | none |
| `StaticTokenProvider` | explicit token (tests/automation) | caller-owned |

Missing/expired credentials → anonymous or typed `GitHubAuthError`;
never a crash, never a leaked secret.

## 6. Artifact validation coverage

- **Build dir:** required executables present/readable, PE arch matches
  expectation (`x64`/`arm64`; non-PE → FAIL), `_internal/` present,
  packaged `version.json` equals expected version.
- **ZIP:** SHA-256 computed (+ verified when expected supplied),
  `validate_archive` safety (traversal/device-name/link rejection,
  `MarwanaOS.exe` at root), flat-root top-level check (unexpected →
  WARNING), required members (`MarwanaOS-Updater.exe`, `_internal/`),
  packaged version via temp-dir extraction.
- **Installer:** independent validation — filename convention, version in
  name, PE arch, SHA-256; explicitly rejects archive-suffixed installers
  and can never pass as an app ZIP.
- **Release notes:** exists, readable, non-empty; missing version
  mention → WARNING.
- **Version consistency:** arbitrary labelled sources compared after
  `v`-prefix normalization; disagreement → FAIL.
- **Manifest:** `ReleaseManifest.from_dict` schema+signature gate.

## 7. Manifest pipeline

- `manifest_for_files()` = old CLI logic as a function (HTTPS enforced,
  per-asset SHA-256, `base_url + filename`).
- `sign_manifest_dict()` signs `canonicalize_manifest_payload()` output
  — **the same function the verifier uses**; self-verifies before
  returning. `tools/sign_manifest.py` behavior is preserved (same output
  format, same fields).
- Test-key round-trips: sign→verify OK; tampered/wrong-key/malformed →
  rejected; live `updater_manifest.json` (beta.5) still parses + verifies
  under the pinned official key.

## 8. Installer version handling

`installer/MarwanaOS.iss` remains the **canonical, unmodified template**
(`AppVersion "1.0.0-beta.5"`). `render_installer_script(version,
output_path=...)` produces an isolated generated `.iss` in e.g. the
release workspace — existing manual `build_installer.ps1` flows are
unaffected. `installer_numeric_version()` maps semver → Inno 4-part
numeric (`1.0.0-beta.5` → `1.0.0.5`, matching the current template).
Strict semver enforced via new `core.version.is_strict_semver()`.

## 9. Canonical repository / stale-URL status

- All R1 defaults generate `marwana201/MarwanaOS` URLs.
- `ReleaseConfig` warns (not errors) on `marwana20` owner.
- **Not changed in R1:** `core/auto_update.py:DEFAULT_MANIFEST_URL`,
  `core/updater.py:VERSION_URL`, live `updater_manifest.json` asset URLs,
  `tools/release_manifest.py` docstring example (updated to marwana201).
  These keep working via GitHub redirects; migration is a separate,
  justified change (client-updater behavior must not change silently).

## 10. D3 investigation — installer assets in the manifest

Evidence gathered in `tools/test_manifest_pipeline.py::TestD3BackwardCompatibility`:

1. `ReleaseManifest.from_dict` **ignores unknown top-level fields** — a
   future `installer_assets[]` collection parses fine on current clients.
2. Unknown **asset-level** fields (`role`, `size_bytes`) are also ignored.
3. Unknown fields **are signature-covered** — post-sign tampering is
   still detected.
4. **Risk confirmed:** an `.exe` inside `assets[]` IS selected by
   `asset_for()` — a Setup exe published there would be treated as the
   app package by today's updater. It must never be placed in `assets[]`.

**Recommendation (deferred to a schema-decision phase):** keep installers
OUT of `assets[]`; prefer a separate top-level `installer_assets[]`
collection (backward compatible per evidence #1) over an `asset_role`
field, because old parsers would still treat a role-tagged asset as
app-installable if a future asset slipped into `assets[]`. No schema
change was made in R1.

## 11. Security boundaries

- GET-only client; write methods do not exist (test-enforced).
- Production private key never touched; tests generate temporary keys.
- Signing key path is config data only — never read by validation.
- No tokens in config, logs, exceptions, or reports.
- ZIP inspection extracts only to `tempfile` dirs, never the repo.
- Workspace paths reject traversal; existing workspaces never overwritten.
- `is_strict_semver` prevents loose-version acceptance in release gates.

## 12. Test commands

```bat
.venv\Scripts\python.exe tools\test_release_config.py
.venv\Scripts\python.exe tools\test_release_workspace.py
.venv\Scripts\python.exe tools\test_github_client.py
.venv\Scripts\python.exe tools\test_artifact_validator.py
.venv\Scripts\python.exe tools\test_manifest_pipeline.py
.venv\Scripts\python.exe tools\release_config.py validate --config release-config.json
.venv\Scripts\python.exe tools\release_config.py seed
```

Or the full suite: `.venv\Scripts\python.exe tools\run_tests.py`

## 13. Known limitations (R1)

- No orchestration/state machine (R2), no GitHub writes (R3+), no UI (R5).
- `list_release_assets` fetches one page (100 assets) — sufficient today.
- `GitCredentialManagerProvider` caches per instance; no refresh logic.
- No live-network integration test (by design — mocks only).
- `download_base_url`/`manifest_url` overrides are validated for HTTPS
  but not for exact GitHub path shape (warning only for non-github host).
- Installer "version consistency where possible" = filename + arch +
  hash; Inno version-info resource is not parsed.
- `assets[]` role field is validated but not yet consumed by any pipeline.

## 14. Deferred decisions

- D3 manifest schema for installer assets → separate decision (evidence above).
- `marwana20`→`marwana201` migration of client URLs → needs explicit approval.
- HTTP client stays stdlib `urllib` (no `requests` in requirements).
- Auth: GCM provider implemented; PAT/env documented; Windows Credential
  Manager provider deferred.
- Workspace root default is outside the repo; override allowed with warning.
