# MS-06a — Static Release Gates

Implementation: `core/release_static_checks.py` (new).
All checks are pure/deterministic — no network, no builds, no secrets.
Findings use the existing `ConfigIssue` style (error blocks / warning
informs), consistent with `release_config.validate()`.

## Checks implemented

| Check | What it verifies |
|---|---|
| `check_version_sources` | version.json / release-config / release-record / tag agreement; strict semver |
| `check_channel_consistency` | build-side channel agreement (error); manifest drift → warning (MS06-AUDIT-03); store+beta rejected |
| `check_repository_identity` | owner/name == `marwana201`/`MarwanaOS` canonical |
| `check_msix_manifest` | XML well-formed, Identity attrs, arch validity, Dependencies/TargetDeviceFamily, MinVersion shape |
| `check_package_inventory` | declared Payload@File vs supplied listing/root; unsafe paths rejected; missing evidence → warning (never silent PASS) |
| `check_artifact_checksums` | digest format, duplicate filenames, optional file re-hash |
| `check_release_metadata` | store/beta rejection, finalized⇒digest, duplicate inventory |
| `run_static_suite` | aggregator over real repo files |

## Inconsistency register (`INCONSISTENCY_REGISTER`)

The three MS-06 audit items are codified — classified, not repaired:

| ID | Item | Authoritative source | Status |
|---|---|---|---|
| MS06-AUDIT-01 | owner slug marwana201 vs marwana20 | `release_config.CANONICAL_OWNER` + rename docstring | **resolved in code**; stale signed manifest URLs → intentionally deferred (redirect; fix at next signing) |
| MS06-AUDIT-02 | arm64 asset → x64 zip | `release_pipeline.md` x64-only + `SUPPORTED_ARCHITECTURES` | **blocking** for arm64 claims; deferred to next manifest signing (signed artifact immutable); owner action flagged |
| MS06-AUDIT-03 | version.json 1.0.0 vs manifest 1.0.0-beta.5 | version.json = build source; manifest = last published | **intentionally deferred** — different purposes; drift reported as warning |

`inconsistency_report()` gives an owner-readable dump for diagnostics.

## Honest-missing-evidence rule

`check_package_inventory` with no payload listing/root emits a WARNING
("no payload evidence supplied") rather than PASS — absent evidence is
never counted as verification.
