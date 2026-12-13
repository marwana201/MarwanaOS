# MarwanaOS Updater — Release Management Architecture Audit

**Round:** 1 (read-only) · **Date:** 2026-12-03 · **Auditor:** Devin
**Scope:** architecture audit + development plan for an integrated
Release Manager. No code was modified; this file is the only artifact.

---

## Part 1 — Executive summary

**Current maturity.** The *client-side* updater is production-grade and
battle-tested through five published betas: signed manifests, Ed25519
verification, SHA-256 asset checks, safe ZIP extraction, directory-swap
with backup/rollback, boot-marker startup verification, external updater
runtime, PE-architecture detection, and a `minimum_version` upgrade gate.
All of this is verified live (beta.3→beta.4→beta.5 publications).

**What does not exist yet.** Everything on the *authoring* side is still
a manual, script-and-API procedure executed by an agent/operator: build
via `tools/build_release.ps1`, ZIP packaging by ad-hoc Python, manifest
generation via `tools/release_manifest.py`, Ed25519 signing via
`tools/sign_manifest.py`, GitHub Release creation via ad-hoc REST calls
with the git credential, and manifest publication as a hand-made commit
to `main`. There is **no GitHub API client in the repository**, no
release-state machine, no publication preview, and no in-app Release
Manager UI.

**Main strengths.** Cryptographic trust chain is already correct and
pinned; the manifest schema is strict and forward-compatible; build
script has real safety guards (`-DistPath` validation, required-file
checks, SHA256SUMS); updater runtime is hardened against the failure
modes that actually occurred (self-lock, silent success, child leaks).

**Main limitations.** Release operations are not reproducible from the
repo alone (key path, GitHub auth, tag/asset naming are conventions, not
code); the Inno installer version is hardcoded in `installer/MarwanaOS.iss`;
manifest asset URLs still use the pre-rename `marwana20` host; the
updater manifest only covers the ZIP asset — the Setup `.exe` shipped
since beta.5 is invisible to the updater; no idempotency or remote-state
reconciliation exists anywhere.

**Overall readiness.** ~60% of the *verification* machinery needed by a
Release Manager already exists and is reusable. The missing 40% is
entirely new: GitHub API layer, orchestration/state machine, isolated
release workspace, validation pipeline, and UI. **Ready to plan;
implementation should start with foundations (config + GitHub read-only
client + validation), not UI.**

---

## Part 2 — Current architecture

### Component map (verified in code)

| Module | Responsibility | Key evidence |
|---|---|---|
| `core/version.py` | Version source of truth: `version.json` → `_internal/version.json` when frozen; `parse_semver` | `VERSION_FILE`, `get_version()`, `parse_semver()` |
| `core/updater.py` | Legacy unsigned check: `VERSION_URL` → `main/version.json`, `get_latest_version()`, `compare_versions()` | lines 7–52 |
| `core/auto_update.py` | App-side orchestrator: async check, signed-manifest preference, legacy fallback, notification, external-runtime staging, updater launch | `DEFAULT_MANIFEST_URL` (l.37), `_check_signed_manifest` (l.263), `_check_legacy` (l.304), `_stage_updater_runtime` (l.474), `cleanup_updater_runtimes` (l.107), `install_update` (l.386) |
| `core/boot_marker.py` | Boot-marker write/read protocol (pid+version+timestamp) | 65 lines |
| `updater/manifest.py` | Strict manifest schema: `ReleaseManifest.from_dict`, `ReleaseAsset`, channel ∈ {stable,beta}, arch ∈ {x64,arm64}, HTTPS-only URLs, SHA-256 format, unique architectures, `minimum_version` | l.30–97 |
| `updater/integrity.py` | `OFFICIAL_RELEASE_PUBLIC_KEY` (pinned, l.15–17), `verify_ed25519_signature`, `canonicalize_manifest_payload` (sorted-key JSON, signature field excluded), `verify_manifest_authenticity`, `sha256_file`, `verify_sha256` | l.38–92 |
| `updater/release_provider.py` | `GitHubReleaseProvider.get_manifest()` — HTTPS fetch of manifest URL, 404→`ManifestNotFoundError`, signature verification inside `from_dict` | l.18–47 |
| `updater/update_checker.py` | `UpdateChecker.check()`: channel match → arch detect (`binary_architecture()` PE-header first, `normalized_architecture()` fallback) → `minimum_version` gate → `newer_than` → asset lookup; `newer_than` uses `core.version.parse_semver` | l.55–99 |
| `updater/download_manager.py` | HTTPS-only download to `.part` file, atomic `replace()` on completion | l.15–30 |
| `updater/package.py` | ZIP safety: member-name traversal/device-name/ADS rejection, symlink rejection, mandatory `MarwanaOS.exe` at root, resolved-path containment, `package_version()` | l.17–99 |
| `updater/orchestrator.py` | `UpdateEngine.run()`: download → SHA-256 → extract → version-match → parent-pid wait (Toolhelp32 snapshot, fail-safe) → backup → dir swap → post-install version check → launch → boot-marker wait (120 s) → cleanup; `_rollback()` with `_retry_fs` lock retries, `.failed` quarantine, backup preservation; `_terminate_process` bounded terminate→kill→verify | l.231–476 |
| `updater/rollback.py` | `create_backup` (copytree to timestamped dir), `restore_backup` (`.failed` quarantine + `_retry_lock` + `_copy_restoring` resumable-ish retry) | l.90–117 |
| `updater/installer.py` | `stage_verified_package` + `create_installation_plan` — plan-only helpers, unused by the live path | l.21–38 |
| `updater_app.py` | Standalone updater CLI: `--install-dir --manifest-url --parent-pid --app-exe`, single-instance mutex, isolated mode (`--manifest/--package/--public-key-hex`) | l.1–166 |
| `tools/release_manifest.py` | Manifest generator CLI: `--version --channel --asset(repeat) --architecture(repeat) --download-base-url --minimum-version --release-notes-file --output` | l.47–115 |
| `tools/sign_manifest.py` | Ed25519 signer CLI: `--key --manifest --output`, writes `ed25519_signature` | l.1–103 |
| `tools/build_release.ps1` | Full build: venv→pip→PyInstaller ×3 specs (MarwanaOS, Updater, Whiteboard)→merge `_internal`→copy docs→required-file check→`SHA256SUMS.txt`; `-DistPath` safety validation, `-ValidateOnly` | l.1–164 |
| `tools/build_installer.ps1` + `installer/MarwanaOS.iss` | Inno Setup 7 → `MarwanaOS-Setup-<ver>-win-x64.exe`; **version hardcoded in .iss** (`AppVersion "1.0.0-beta.5"`) | .iss l.3–10 |
| `tools/build_arm64_release.py` | ARM64 build helper (exists; not used for current x64 releases) | — |

### Data flow (verified)

```
version.json ──► PyInstaller datas ──► _internal/version.json ──► get_version()
RELEASE_NOTES.md ──► dist\MarwanaOS\ (copy) ──► Settings→Updates viewer
                       └──► updater_manifest.release_notes (via --release-notes-file)

App boot ──► AutoUpdateService.check_for_updates_async
   ├─ GitHubReleaseProvider(DEFAULT_MANIFEST_URL=main/updater_manifest.json)
   │    └─ ReleaseManifest.from_dict → verify_manifest_authenticity (Ed25519)
   ├─ UpdateChecker.check(): channel/arch/min_version/newer_than/asset_for
   └─ fallback _check_legacy: main/version.json (notification only)

User confirms ──► install_update() ──► _stage_updater_runtime()
   (%LOCALAPPDATA%\MarwanaOS\updater-runtime\run-<epoch>-<pid>,
    real copies of updater exe + _internal, signature-verified)
   ──► MarwanaOS-Updater.exe --install-dir --manifest-url --parent-pid
        └─ UpdateEngine.run(): download→sha256→extract→swap→boot-marker→rollback-on-fail

Release authoring (manual today):
   build_release.ps1 → dist\MarwanaOS → ad-hoc zip → release_manifest.py
   → sign_manifest.py → GitHub Release (REST) → commit manifest to main
```

### Dependency relationships

- `updater/` is shared between the app bundle (via `core.auto_update`)
  and the standalone `MarwanaOS-Updater.exe` (same `_internal`).
- `updater.manifest` lazily imports `updater.integrity`; `integrity`
  needs `cryptography` (already a runtime dep).
- `update_checker` depends on `core.version.parse_semver` — core is
  importable inside the updater bundle.
- Signing path (`tools/sign_manifest.py`) shares `canonicalize_manifest_payload`
  semantics with `verify_manifest_authenticity` — **canonicalization must
  never diverge** between signer and verifier.

---

## Part 3 — Existing release workflow (actual, verified)

Reconstructed from `docs/release/ROUND_*.md` (esp. ROUND_46) + scripts:

1. **Code freeze** on a release branch or `main` (beta.5 shipped from
   `main` @ `a77732d`; betas 3–4 used `release/beta-N` branches).
2. **Version bump** — `version.json`, `CHANGELOG.md`, `RELEASE_NOTES.md`
   edited by hand (no tool enforces consistency).
3. **Build** — `tools/build_release.ps1` → `dist\MarwanaOS\`
   (MarwanaOS.exe + MarwanaOS-Updater.exe + MarwanaOS-Whiteboard.exe +
   shared `_internal` + docs + SHA256SUMS.txt). ~minutes, PyInstaller.
4. **Installer (optional but shipped since beta.5)** —
   `tools/build_installer.ps1` → Inno Setup reads
   `installer/MarwanaOS.iss` (**version manually edited per release**).
5. **ZIP** — ad-hoc Python `zipfile` run by the operator (flat root:
   `MarwanaOS.exe`, `MarwanaOS-Updater.exe`, `MarwanaOS-Whiteboard.exe`,
   `_internal\`, docs). **No script in repo produces the release ZIP.**
6. **Manifest** — `tools/release_manifest.py` with `--asset` ×2
   (x64 + arm64 alias → same ZIP), `--download-base-url`,
   `--minimum-version`, `--release-notes-file` → unsigned JSON.
7. **Sign** — `tools/sign_manifest.py --key
   %LOCALAPPDATA%\MarwanaOS-Keys\marwanaos_release_private.pem`.
8. **Git** — push branch; create annotated tag `vX.Y.Z`.
9. **GitHub Release** — REST API `POST /releases` (no `gh` CLI; auth =
   git-credential token via `git credential fill`), body =
   `RELEASE_NOTES.md`, `prerelease=true`; `POST
   /releases/{id}/assets` per file (ZIP + Setup exe + SHA256SUMS.txt).
10. **Verify** — re-download assets, compare SHA-256; `GET` release.
11. **Manifest publish** — replace `updater_manifest.json` on `main`
    (isolated temp worktree), commit `chore(release): publish …`, push.
12. **Live check** — fetch `raw.githubusercontent.com/…/main/
    updater_manifest.json`, `ReleaseManifest.from_dict` + gate matrix.

**Automated:** steps 3, 6, 7 (scripts exist and are safe).
**Manual/ad-hoc:** 1, 2, 5, 8–12 (convention + agent/operator work).
**Missing entirely:** ZIP step script, tag/release existence checks,
asset upload verification automation, rollback of partial publication.

---

## Part 4 — GitHub integration

**Existing:** *none in code.* All GitHub interaction to date was
operator-side: `git push`/`git tag` via git credential manager, and
REST calls via `git credential fill` → `urllib`/`curl` (documented in
ROUND_42–46). No `requests`/`httpx` GitHub client, no token storage, no
API wrapper, no rate-limit handling.

**Auth available on this machine (verified):** Git Credential Manager
holds a GitHub OAuth token for `github.com` usable for `api.github.com`
(read + write on owned repos). `gh` CLI is absent. Token must never be
logged or persisted by new code — retrieve per-session via
`git credential fill` or ask the user.

**Required capabilities vs. status:**

| Capability | Status |
|---|---|
| Check tag exists | MISSING (trivial: `GET /git/ref/tags/{tag}` or `git ls-remote`) |
| Check release exists | MISSING (trivial: `GET /releases/tags/{tag}`) |
| Create draft release | PROVEN ad-hoc (beta.3 draft → publish flow worked) |
| Upload assets | PROVEN ad-hoc (uploads.github.com, `?name=`) |
| Verify uploaded assets | PARTIAL — size/state checked via API; SHA re-download done manually |
| Publish release | PROVEN (`PATCH draft:false`) |
| Retrieve published release | PROVEN |
| Detect remote conflicts | MISSING — no reconciliation logic exists |
| Rate-limit/retry | MISSING — single-shot calls only |

**Risks:** token scope unknown beyond observed push+release writes;
credential-helper dependence is machine-specific; repo renamed
`marwana20`→`marwana201` — old URLs redirect but **new code should use
the canonical host**; asset URLs inside manifests still embed `marwana20`
(works via redirect, but should be regenerated with `marwana201` for
beta.6+).

---

## Part 5 — Manifest & signing architecture

- **Schema** (`updater/manifest.py`): `version`, `channel`∈{stable,beta},
  `assets[]`{architecture∈{x64,arm64}, url(https), sha256(64-hex),
  filename}, `release_notes`, optional `minimum_version`,
  `ed25519_signature`|`signature`. Strict: unknown arch rejected,
  duplicate arch rejected, unsafe filenames rejected, signature verified
  **before** field parsing when `require_signature`.
- **Generation** (`tools/release_manifest.py`): computes SHA-256 per
  asset file, builds `url = download_base_url + filename`. **No size
  field** — integrity is hash-based only.
- **Signing** (`tools/sign_manifest.py` + `integrity.py`): canonical
  JSON (sorted keys, `(",",":")` separators, signature fields stripped)
  → Ed25519 sign with PEM private key → `ed25519_signature` hex.
  Public key pinned in `updater/integrity.py:15`.
- **Verification**: identical canonicalization on read path — proven
  compatible across beta.2.1/3/4/5 parsers (old parsers ignore unknown
  fields; `minimum_version` honored since beta.2.1).
- **Key management**: private key at
  `%LOCALAPPDATA%\MarwanaOS-Keys\marwanaos_release_private.pem`, never
  in repo, never displayed. **No key-rotation/versioning mechanism.**
- **Publication**: file lives at repo-root `updater_manifest.json` on
  **`main`** — the only URL the updater fetches
  (`core/auto_update.py:37`, `core/updater.py:7`). Served via
  `raw.githubusercontent.com`. Git LF-normalization changes file bytes
  but not canonical payload → signature survives (verified live).
- **Gaps for Release Manager:** manifest currently cannot express the
  Setup `.exe` asset (schema allows it — `assets[]` is generic — but the
  updater would try to install it as the app package; **needs an
  `asset_role`/`kind` field or a separate installer-asset list before
  the Setup exe can join the manifest safely**); no `published_at`,
  `commit`, or `size` fields; arm64 alias is a convention, not schema.

---

## Part 6 — Release Manager requirements matrix

| Requirement | Status | Evidence / gap |
|---|---|---|
| A. Release configuration (version, channel, notes, commit, arch, min-version, assets) | PARTIALLY | All data exists as CLI flags/files; no single config object or persistence |
| B1. Isolated release workspace | PARTIALLY | `git worktree` used manually; `-DistPath` protects `dist\`; no automated workspace creation/cleanup |
| B2. Verify source state | MISSING | No preflight (dirty-tree, HEAD, tag existence) automation |
| B3. Prepare build inputs | PARTIALLY | `version.json` manual; `.iss` version manual |
| B4. Generate assets | PARTIALLY | Build+installer scripted; ZIP ad-hoc |
| B5. Calculate hashes | IMPLEMENTED | `integrity.sha256_file`, `Get-FileHash`, SHA256SUMS.txt |
| B6. Release metadata | PARTIALLY | manifest generator exists; no release-record object |
| C1. Required files | IMPLEMENTED | `build_release.ps1` required-file check (l.137–148) |
| C2. PE architecture validation | IMPLEMENTED | `binary_architecture()` PE-header (`update_checker.py:29`) — reusable for built exes |
| C3. Version consistency | PARTIALLY | `package_version()` checks staged zip; no cross-check version.json↔.iss↔manifest↔tag |
| C4. ZIP contents | IMPLEMENTED | `package.validate_archive`/`extract_package` |
| C5. Installer presence | PARTIALLY | `build_installer.ps1` exists; not wired into validation |
| C6. Hash validation | IMPLEMENTED | `verify_sha256` |
| C7. Manifest schema | IMPLEMENTED | `ReleaseManifest.from_dict(require_signature=False)` usable pre-sign |
| C8. Manifest signature | IMPLEMENTED | `verify_manifest_authenticity` + `sign_manifest.py` |
| C9. Release notes validation | MISSING | No check notes exist/non-empty/match version |
| C10. Min-version rules | IMPLEMENTED | gate logic in `update_checker.py:91`; policy (what value) is manual |
| C11. Tag/release existence | MISSING | no code |
| C12. Conflicting remote assets | MISSING | no code |
| D1. Final signed manifest | IMPLEMENTED | tools exist; ordering is manual |
| D2. GitHub release metadata | MISSING | ad-hoc only |
| D3. Asset upload list | MISSING | ad-hoc only |
| D4. Publication preview | MISSING | — |
| D5. Prerequisite verification | PARTIALLY | pieces exist, no aggregator |
| E1–E5. Publish release/assets/verify/publish-manifest/verify-live | PARTIALLY | all proven ad-hoc; none in code, no state machine, no idempotency |
| F. Final verification + report | PARTIALLY | ROUND_*.md reports are manual; no generator |

---

## Part 7 — Risk register

| # | Risk | Likelihood | Impact | Severity | Existing mitigation | Recommended mitigation |
|---|---|---|---|---|---|---|
| R1 | Manifest published pointing at missing/wrong-hash asset (404/corrupt for all users) | Medium | Critical | **High** | SHA-256 in manifest + updater verify; manual re-download checks | Publication state machine: manifest commit ONLY after asset re-download SHA verified; live-fetch verification as gate |
| R2 | Partial publication (release created, upload fails midway) | Medium | High | **High** | None — ad-hoc | Draft-release staging + asset-state reconciliation before publish; idempotent resume |
| R3 | Tag/release name collision or accidental overwrite | Low | High | Medium | Manual `ls-remote` checks | Preflight existence checks; never delete/replace — fail loudly |
| R4 | Signing with wrong/expired key or canonicalization drift | Low | Critical | **High** | Pinned pubkey; signer/verifier share canonicalizer | Sign only after validation gate; verify signed manifest through `ReleaseManifest.from_dict` before publish; key-fingerprint display (pubkey only) in UI |
| R5 | Private key exposure via logs/UI | Low | Critical | High | Key outside repo; never displayed so far | Key path config only; UI shows fingerprint, never contents; audit-log redaction |
| R6 | Stale `marwana20` URLs (repo renamed to `marwana201`) | Certain (present) | Low | Low | GitHub redirects work (verified) | Config-driven base URLs; regenerate manifest URLs on `marwana201`; update `DEFAULT_MANIFEST_URL`/`VERSION_URL` eventually |
| R7 | `.iss` version drift (hardcoded `AppVersion`) | Certain per release | Medium | Medium | Manual edit each release | Generate `.iss` from version.json at build time or validate equality in C3 |
| R8 | Setup `.exe` enters manifest assets → updater would "install" the installer | Medium | High | **High** | Currently excluded by convention | Schema `asset_role` field or separate installer asset list; validation rule: updater-installable assets must be ZIP with `MarwanaOS.exe` root |
| R9 | Build overwrites `dist\` or scratch dirs | Low | Medium | Low | `-DistPath` validation + protected `dist` rule | Isolated release workspace dir (e.g., `release-work/<ver>/`) as standard |
| R10 | Concurrent release operations / double-publish | Low | High | Medium | None | Single-instance guard + publication lock file + remote-state check before each write |
| R11 | Git LF-normalization changes manifest bytes | Certain | None | Info | Signature survives (canonical payload) | Document; compare canonical JSON not raw bytes in verification |
| R12 | Credential expiry mid-publication | Medium | Medium | Medium | Manual re-auth | Detect 401/403 → pause state machine, ask user to re-auth, resume idempotently |
| R13 | arm64 alias mistaken for native build later | Low | Medium | Low | Release-notes honesty | Schema comment + UI label "compatibility alias"; replace when native arm64 ships |

---

## Part 8 — Proposed target architecture

Modular, layered; reuse `updater/` primitives wherever possible.

```
┌──────────────────────────── Release Manager UI (apps/release_manager.py)
│  overview · config · notes · build progress · validation · assets ·
│  manifest/sign · GitHub status · live verify · report
└──────────────┬─────────────────────────────────────────────
               │ commands / events (GUI thread marshal, like chat)
┌──────────────▼─────────────────────────────────────────────
│  Release Orchestrator (core/release_orchestrator.py — NEW)
│  state machine: CONFIGURED→PREPARING→BUILDING→VALIDATING→
│  MANIFEST_READY→AWAITING_CONFIRMATION→PUBLISHING→VERIFYING→
│  PUBLISHED | FAILED(state, diagnostics)
│  - explicit confirm gate before any remote write
│  - idempotent steps keyed on remote state
│  - audit log (JSONL) per release
└──┬──────────┬──────────┬──────────┬──────────┬──────────────┐
   │          │          │          │          │              │
 Release    Build     Artifact   Manifest/  GitHub       Remote
 Config     Runner    Validator  Signing    Client        Verifier
 (NEW)      (wrap     (reuses   (wraps     (NEW)         (reuses
            ps1/spec  package/  tools/*,   REST+auth    provider/
            scripts)  integrity/ verify     + retry +    manifest/
                      update_    pre-sign   rate-limit)  checker)
                      checker)
```

**Component boundaries**

- **ReleaseConfig** (NEW, `core/release_config.py`): single dataclass —
  version, channel, notes path, min_version policy, arch list, asset
  roles, base URLs (`marwana201`), key path, workspace dir. Persisted as
  `release-config.json` (gitignored or docs/). Validates itself.
- **ReleaseOrchestrator** (NEW): owns the state machine; each stage is a
  function returning `(ok, diagnostics)`; state persisted to
  `<workspace>/release-state.json` so an interrupted run resumes by
  re-checking remote state, not by blind retry.
- **BuildRunner** (NEW, thin): invokes `build_release.ps1 -DistPath
  <workspace>/dist`, `build_installer.ps1` with generated `.iss`
  (template + version injection — removes R7), captures logs.
- **ArtifactValidator** (reuses): `package.validate_archive`,
  `binary_architecture()` on built exes, `package_version()` vs
  `version.json`, ZIP flat-root check, SHA256SUMS regeneration,
  required-file list (mirror of ps1 check in Python for testability).
- **ManifestPipeline** (wraps existing): `release_manifest.py` logic
  imported as functions (refactor CLI→library, keep CLI), `sign_manifest.py`
  likewise; adds `asset_role` support decision (Part 11).
- **GitHubClient** (NEW, `core/github_client.py`): stdlib `urllib` (no
  new dep) or `requests` if already present — check `requirements.txt`
  first. Methods: `get_ref`, `find_release_by_tag`, `create_draft`,
  `upload_asset`, `get_release`, `publish`, `list_assets`. Auth via
  `git credential fill` helper, token held in memory only, `Authorization:
  Bearer`, retry w/ backoff on 5xx/timeout, honor `Retry-After`/`X-RateLimit-*`,
  never log token. Base URL configurable (`marwana201`).
- **PublicationState** (NEW): maps each remote object (tag, release,
  assets, manifest commit) to observed-vs-expected; drives idempotent
  resume: "release exists? → skip create", "asset size+digest match?
  → skip upload", "manifest on main == signed bytes (canonical)? →
  skip commit".
- **RemoteVerifier** (reuses): fetch live manifest URL + asset URLs,
  `ReleaseManifest.from_dict`, `UpdateChecker` gate matrix, SHA-256 of
  re-downloaded ZIP.
- **AuditLog** (NEW): append-only JSONL in workspace + summary in report.
- **UI** (`apps/release_manager.py`, registered like other apps):
  see Part 8 UI note below.

**Key boundary rule:** nothing under `updater/` changes semantics —
the client updater must remain able to consume manifests produced by
the Release Manager byte-for-byte (same canonicalization).

---

## Part 9 — Failure and recovery model

GitHub has **no transaction** across release+assets+manifest-commit.
Design accordingly:

| Failure point | Detection | Recovery |
|---|---|---|
| Build fails | non-zero exit, missing required files | stay in BUILDING/FAILED; artifacts quarantined in workspace |
| Validation fails | validator reports | no remote writes possible (gate) |
| Tag exists already | `GET /git/ref` preflight | if points to expected commit → reuse; else STOP (never move tags) |
| Release exists | `GET /releases/tags/{tag}` | if draft owned by us → resume; if published/foreign → STOP |
| Asset upload interrupted | per-asset state check (name+size) | resume uploads idempotently; `.part`-style verification by re-download SHA before publish |
| Publish (`draft:false`) fails | API error | stay draft; retry; draft is invisible to users — safe staging |
| Manifest commit/push fails | git non-zero / non-ff | release already public BUT manifest absent → users see "no update" (fail-safe direction); retry push; alert |
| Manifest live but asset URL 404 | live verifier | **critical**: publish order must be assets→verify→manifest; if detected post-hoc, options: fix forward (re-upload asset) — never yank published release silently; report |
| Signing failure | exception pre-publish | abort before any remote write |
| Wrong key used | post-sign `from_dict` verify fails | abort; pubkey fingerprint shown for manual confirm |
| Auth expiry mid-run | 401/403 | pause → UI prompt re-auth → resume from state |
| Process killed mid-publish | state file + remote reconciliation on restart | each step re-derives truth from remote, never assumes |

**Safe publication sequence (recommended):**
1. Preconditions: tag absent-or-correct, release absent-or-our-draft.
2. Create **draft** release (invisible).
3. Upload all assets; verify each by API metadata + re-download SHA-256.
4. **Only then** publish (`draft:false`) — users can now download.
5. Immediately verify public asset URLs (unauthenticated GET).
6. Generate+sign manifest → commit to `main` → push.
7. Live-verify manifest URL end-to-end.
8. Report.

Failure between 4 and 6 leaves a public release with the *old*
manifest — users simply don't see an update (fail-safe). Failure
between 6 and 7 is detected by live verification. This ordering
guarantees the manifest never references unavailable assets.

**Draft releases as staging:** yes — use them as the staging mechanism
(beta.3 proved the flow). They are invisible to anonymous users and the
updater (manifest still points to previous release).

---

## Part 10 — Phased implementation roadmap

**Phase R1 — Foundations (no remote writes)**
- Objective: ReleaseConfig + workspace + validators + manifest pipeline
  as importable library + GitHubClient read-only methods.
- Scope: `core/release_config.py`, `core/github_client.py` (GET only),
  `tools/release_manifest.py`→library refactor (CLI preserved),
  `core/artifact_validator.py`, workspace layout
  `release-work/<version>/`, `.iss` version injection.
- Reuses: package/integrity/update_checker/build_release.ps1.
- New: ~4 modules + tests (`tools/test_release_config.py`,
  `test_github_client_mock.py`, `test_artifact_validator.py`).
- Tests: mocks for HTTP; temp dirs; no network in unit tests.
- Risks: canonicalization drift — mitigated by round-trip test
  sign→verify→from_dict.
- Acceptance: `release-config validate` passes on beta.5 inputs;
  validators catch planted defects (wrong arch, bad hash, nested zip root).
- Exclusions: any POST/PATCH, UI, orchestrator.

**Phase R2 — Orchestration & state machine (local only)**
- `core/release_orchestrator.py` with states through VALIDATING +
  MANIFEST_READY; dry-run mode produces full publication preview
  (what would be created/uploaded/committed, with hashes).
- Persistence of state; resume logic against *local* artifacts.
- Tests: state-transition unit tests, failure-injection per stage.
- Acceptance: dry-run on beta.5 inputs produces correct preview;
  every injected failure lands in FAILED with diagnostics, no remote calls.

**Phase R3 — GitHub write path + draft publication**
- POST/PATCH/upload methods, retry/rate-limit, auth helper.
- Publication sequence through draft+assets+verify+publish, gated by
  explicit confirm token (CLI arg or UI callback).
- Tests: mocked HTTP server / respx-style fixtures; idempotency tests
  (run twice → same remote state).
- Acceptance: full publish against a **test repository or test tag
  prefix** — never `marwana201/MarwanaOS` main releases without approval.

**Phase R4 — Live verification + audit report**
- RemoteVerifier + JSONL audit + markdown report generator
  (supersedes manual ROUND_*.md).
- Acceptance: post-publish report auto-generated; live manifest fetch
  verified through `ReleaseManifest.from_dict`.

**Phase R5 — Release Manager UI**
- `apps/release_manager.py` + registry entry; glass design system;
  staged wizard (overview→config→build→validate→manifest→publish→report);
  big primary action "Publiceer release" enabled only in
  AWAITING_CONFIRMATION with all-green validation; diagnostics in
  expandable sections; background worker thread + GUI marshal (pattern
  from `marwana_chat` quality pipeline).
- Acceptance: UI drives R1–R4 end-to-end in dry-run; real publish only
  after explicit confirm.

**Phase R6 — Hardening**
- Installer asset role decision implemented; `asset_role` schema bump
  (with backward-compat: old manifests without role = "app-zip");
  key-rotation procedure doc; chaos tests (kill mid-upload); docs.

Ordering rationale: read-only client + validation first because every
later phase depends on trustworthy remote state; UI last because it is
thin orchestration over proven stages.

---

## Part 11 — Open architectural decisions (need approval)

| # | Decision | Options | Recommendation |
|---|---|---|---|
| D1 | HTTP client | stdlib `urllib` (zero deps, verbose) vs `requests`/`httpx` (check requirements.txt first) | Prefer existing dep if present; else `requests` (ubiquitous, mature) — avoid new exotic deps |
| D2 | Auth source | `git credential fill` (current, machine-bound) vs env var vs Windows Credential Manager direct vs GitHub App/PAT | Keep `git credential fill` for now (proven); design `AuthProvider` interface so PAT/env can slot in; never store token |
| D3 | Manifest asset roles (Setup exe) | (a) `asset_role` field in schema, (b) separate `installer_assets[]`, (c) keep installer out of manifest forever | **(a)** `role: "app"|"installer"|"checksum"` defaulting to `"app"` — backward compatible, single manifest, updater ignores non-app roles after schema bump |
| D4 | Where Release Manager lives | new top-level app vs Settings→Developer section vs separate tool | New app `apps/release_manager.py` registered in app_registry (hidden until ready?) — consistent with app model; consider `hidden=True` flag initially |
| D5 | Release branch strategy | continue `main`-based releases (beta.5) vs return to `release/beta-N` branches | Keep current `main` flow; Release Manager should support both via config (`source_ref`) |
| D6 | Signing key location/rotation | keep `%LOCALAPPDATA%\MarwanaOS-Keys` | Keep; document rotation runbook in R6; UI shows pubkey fingerprint only |
| D7 | Workspace location | inside repo (`release-work/`, gitignored) vs `%LOCALAPPDATA%\MarwanaOS\release-work` | Outside repo — builds contain binaries; avoids OneDrive sync locks that already plague `build\`/`dist\` |
| D8 | arm64 alias future | keep alias mechanism | Keep; document replacement procedure |
| D9 | `.iss` version injection | generate `.iss` per release from template vs keep manual + validation | Generate from template in BuildRunner (removes R7); keep `installer/MarwanaOS.iss` as template with placeholders |
| D10 | Manifest `size`/`commit`/`published_at` fields | add optional metadata fields | Add optional `size_bytes`, `source_commit` — schema ignores unknown fields in old parsers (verified), so safe |

---

## Part 12 — Final recommendation

**Start with Phase R1 (Foundations).** It is the only phase with zero
remote-write risk, it converts today's tribal-knowledge release steps
into testable code, and it unblocks every later phase. Concrete first
deliverable after approval: `ReleaseConfig` + `GitHubClient` (read-only)
+ `ArtifactValidator` + manifest/signing library refactor + dry-run
preview on the beta.5 inputs — all verifiable without touching GitHub
writes or the running app.

**Explicitly do NOT start with:** the UI (premature without proven
stages), the orchestrator's write path (needs R1 primitives), or any
schema change for installer assets (needs D3 approval first).

---

## Appendix — Verified facts vs. assumptions

**Verified in code/state:** all module behaviors cited above; beta.5
publication (ROUND_46 + live manifest fetch); repo rename to
`marwana201`; 111 WIP items (20 M + 91 ??) including backend/ and
docs/release ROUND reports; no GitHub client in repo; `.iss` hardcoded
version; manifest URLs on `marwana20` host.

**Documentation-only claims (not re-verified this round):** RC13–15
build reports' internal details; quality-pipeline "frozen" status.

**Assumptions flagged:** token scopes (only observed push+release
writes); `requests` availability (not checked in requirements.txt —
verify in R1); updater never exercised the Setup-.exe path (true by
inspection — manifest schema has no role concept and only ZIP assets
were ever published).

**Unverified behavior:** whether `git credential fill` token has
`workflow`/fine-grained scopes needed for future operations; GitHub
rate limits under automation load.
