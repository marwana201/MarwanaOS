# MS-06e — Publisher Readiness (Workstream B)

READ-ONLY. No registration performed; no organizational data invented.

## What Partner Center enrollment delivers (one registration → all artifacts)

| Artifact | Source | Used by |
|---|---|---|
| Publisher CN (`CN=...`) | Partner Center account identity | `msix_manifest` `publisher` field → manifest `<Identity Publisher>` + package signature |
| Publisher display name | Partner Center public profile | `PublisherDisplayName` in manifest |
| Package family name (`<Name>_<PublisherHash>`) | Derived from name+publisher | `store.package_family` → `detect_distribution_channel()` store detection; `MARWANAOS_STORE_PACKAGE_FAMILY` env |
| Store signing | Microsoft (Store re-signs submissions) | Final `.msix`/`.appx` for Store customers — NOT needed for test-signed Tier-3 |

## Required owner/legal inputs (cannot be automated or invented)

1. **Legal entity or individual** registering as publisher — sole
   proprietor is acceptable for Microsoft Store; decides CN string.
2. **Publisher display name** — public-facing name shown in Store.
3. **Contact/verification info** — Partner Center identity verification
   (may require ID/payment-method verification even for free apps —
   owner must complete interactively).
4. **Account holder eligibility** — must be the account owner; cannot
   be delegated to an agent.

## What CAN be prepared without registration (already done)

- `core/msix_manifest.py` — manifest templating, fail-closed on
  missing publisher (verified: `identity_blocked` output).
- `core/msix_package.py` — payload staging, checksums (MS-06b).
- `core/store_migration.py` — migration executor design.
- `tools/msix_build.py --validate-only` — full static validation path.
- `.github/workflows/msix-static.yml` — CI static gate.
- `release_inventory_gate` — canonical 16-app inventory PASS.

## Post-registration automation (future authorized phase)

Once `publisher_cn`, `publisher_display_name`, `package_family` are
supplied (via `release-config.json store.*` or env), the remaining
steps are mechanical: fill config → render manifest → stage payload →
build `.msix` → test-sign in isolated env → Tier-3. No further owner
input needed for those steps beyond the signing/test authorizations.

## Blocker classification

**EXTERNAL REGISTRATION REQUIRED** — owner action, €0-compatible
(individual developer account is free for Store submissions of free
apps; verify current Partner Center terms at registration time).
