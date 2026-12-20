# MS-06e — Store Configuration Readiness (Workstream C)

READ-ONLY inventory. No production config written.

## Verified current state

`release-config.json` has **no `store` key at all** (verified by
inspection). `tools/msix_build.py --validate-only` →
`identity_blocked` / `MSIX-PUBLISHER-MISSING`; inventory PASS 16/16.

## Required `store.*` values — classification

| Value | Status | Source |
|---|---|---|
| `store.package_name` | READY — default `"MarwanaOS"` already correct | `msix_manifest.py:171` |
| `store.publisher_cn` | **BLOCKED — needs G1** | Partner Center |
| `store.publisher_display_name` | **BLOCKED — needs G1** | Partner Center |
| `store.package_family` | **BLOCKED — needs G1** (derived `<Name>_<PublisherHash>`) | Partner Center |
| `store.min_version` / target SDK | READY — technical, can be set once package identity known | engineering |
| `store.capabilities` (runFullTrust etc.) | READY — technical, must match manifest template | engineering |
| `MARWANAOS_STORE_PACKAGE_FAMILY` env (alternative to config) | READY — runtime override path exists | `distribution_channel.py` |
| `MARWANAOS_CHANNEL` / `channel.marker` (installer marker) | READY — MS-06b mechanism | distribution_channel |

## Values that must remain unset until verified

- `publisher_cn`, `publisher_display_name`, `package_family` —
  inventing them produces an uninstallable/unsigned-identity-mismatch
  package; fail-closed design already enforces this.
- Any `download_base_url`/Store-listing URLs — depend on actual Store
  product ID post-submission.

## Owner decisions needed (config-level)

- Confirm `package_name = "MarwanaOS"` (vs alternative).
- Decide whether `store.*` lives in `release-config.json` (recommended,
  versioned) vs env-only (CI-friendly).
- Confirm channel matrix: GitHub stable + Store stable; beta handling
  for Store channel (Store has no beta channel — likely stable-only
  initially).

## Blocking findings: NONE new — all config work is downstream of G1.
