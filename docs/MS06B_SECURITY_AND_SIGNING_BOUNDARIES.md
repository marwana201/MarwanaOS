# MS-06b — Security and Signing Boundaries

## Boundaries honored (verified)

- **No secrets**: no keys, certs, passwords or tokens added anywhere.
  Publisher CN absence is a blocker, not a placeholder.
- **No signing**: nothing signed; `makeappx`/signtool never invoked.
- **No Partner Center / Store actions**: no accounts, uploads, submissions.
- **No production credentials**: env vars only carry NON-secret config
  (publisher CN is public identity data once registered).
- **No weakening of gates**: `assert_publish_allowed`, ReleasePhase,
  TOCTOU approvals, inventory gate all untouched and still fail-closed.
- **No parallel release engine**: packaging feeds INTO the existing
  record/gate architecture (`msix-build-metadata.json` is evidence,
  not a new state machine).

## New attack-surface review

| Surface | Assessment |
|---|---|
| `distribution_channel.py` ctypes call | Read-only Windows API; failure → unpackaged path; no injection vector |
| `msix_manifest.py` XML render | Spec fields are config-controlled; `ET`-validated output; no user input interpolation beyond config |
| `msix_package.py` file copy | Copies within caller-specified dirs; `rglob` bounded to bundle; no path traversal (relative paths only) |
| `store_migration.py` | Refuses real user-data dir by default; no overwrite (dst must not exist); rollback deletes only the dst it created |
| `auto_update.py` gate | Only ADDS denials; cannot grant updater access that was previously absent |
| `tools/msix_build.py` | Local CLI; reads repo config; writes only to `--out` |

## Residual risks (documented, not hidden)

- Until `store.package_family` is configured, a hypothetical foreign
  MSIX named `MarwanaOS_*` would resolve `unknown` → updater denied.
  Fail-safe direction is correct (denial, not silent GitHub updates).
- `MARWANAOS_MSIX_PUBLISHER` env override could inject a wrong CN into a
  manifest — but manifests are unsigned evidence artifacts until
  Partner Center registration; the static gate + owner review remain.
  Documented, acceptable for this phase.
- Checksums in `msix_package` cover the unpacked layout, NOT a signed
  `.msix` — stated in build metadata (`signed:false, packed:false`).
