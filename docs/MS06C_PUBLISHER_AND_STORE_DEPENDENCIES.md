# MS-06c — Publisher Identity and Store Dependencies

Exact dependency map. No publisher name, CN, package identity or org
data is invented anywhere.

## Step dependency table

| Step | Needs publisher CN? | Needs package family? | Needs Partner Center? | Needs Store signing? | Status |
|---|---|---|---|---|---|
| Static validation, inventory gate, manifest spec | NO | NO | NO | NO | DONE (MS-06b) |
| Payload staging + checksums + build metadata | NO | NO | NO | NO | DONE |
| Migration executor (synthetic) | NO | NO | NO | NO | DONE |
| Channel-detection logic + updater gate | NO | NO (degrades to unknown=fail-safe) | NO | NO | DONE |
| **Manifest RENDER** | **YES** | partial (name known) | effectively yes (CN comes from registration) | NO | BLOCKED |
| `makeappx pack` → `.msix` | YES (manifest) | YES | no (can pack test-signed) | test-signing possible w/o Partner Center | BLOCKED on CN |
| Test-signed install in isolated env | YES | YES (family for channel=store) | NO | test cert (isolated env only) | BLOCKED |
| Tier-3 packaged validation | YES | YES | NO | test cert | BLOCKED |
| Store submission | YES | YES | **YES** | Store signs | BLOCKED |
| Tier-4 Store-signed validation | YES | YES | YES | YES | BLOCKED |
| `store` channel detection live | YES | YES | YES | n/a | BLOCKED |
| Real migration on user data | owner authorization | — | — | — | OWNER DECISION |

## What CAN still proceed without publisher (remaining prep)

- All documentation/test-plan work (this phase).
- Synthetic migration edge cases.
- Static CI expansion.
- Owner Console release-record integration for packaging evidence.
- Dry-run `makeappx` command construction (documented, not executed).

## What CANNOT proceed

Everything producing or installing a real `.msix`, any signing, any
Partner Center object, any Store submission, real `store`-channel
verification.
