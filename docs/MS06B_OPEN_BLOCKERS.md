# MS-06b — Open Blockers

## Hard blockers (owner / external action required)

| # | Blocker | Owner action | Impact |
|---|---|---|---|
| B1 | **Publisher CN + PublisherDisplayName unavailable** | Register publisher in Partner Center; set `store.publisher_cn`, `store.publisher_display_name` in release-config.json | Manifest render, pack, sign, submit — ALL downstream MSIX steps |
| B2 | **Package family name unknown** | Same registration yields `<Name>_<PublisherHash>` → set `store.package_family` | Channel detection can never return `store`; packaged installs stay `unknown` (safe, but Store updates unverifiable) |
| B3 | **Partner Center account** | Owner creates account, reserves app name | First Store submission is manual by Microsoft policy |
| B4 | **Legal entity / support contact / privacy URL** | Owner provides | Store listing requirements (carried from MS-05) |
| B5 | **x64 test environment** | Owner authorizes/provides | Native x64 validation impossible on ARM64 host |

## Carried technical blockers

| # | Item | Status |
|---|---|---|
| T1 | MS06-AUDIT-02: arm64 manifest asset → x64 ZIP | **BLOCKING** — fix at next owner-authorized manifest signing; NOT touched (would require re-signing) |
| T2 | Website "17 stable" vs canonical 16 | Awaiting separate owner-authorized website change |
| T3 | Pre-existing test failures (UI `_after_ids`, identity timing, `.iss` version drift) | Documented in MS06A audit; unrelated to MS-06b |
| T4 | Packaged-runtime validation (Tier-3) | Blocked on B1+B2 — needs real `.msix` |
| T5 | Store-signed validation (Tier-4) | Blocked on B1+B3 |

## Decisions still needed from owner

- StartupTask `Enabled` policy for Store build (currently false).
- Whether `store.*` config keys should live in release-config.json vs
  a dedicated `msix-config.json` (current: release-config, consistent
  with existing architecture).
- Authenticode signing for GitHub-channel artifacts (MS-06 open item).
- `capability_gap` category for the 5 non-data audit findings (MS-06a
  audit recommendation).

## Explicitly NOT blockers for MS-06b acceptance

- No `.msix` produced — by design (identity absent).
- No signing — by boundary.
- No Store submission — by boundary.
