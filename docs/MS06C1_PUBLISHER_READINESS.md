# MS-06c.1 — Publisher Readiness

No publisher name, CN, package identity or org data is invented.
This maps what can be prepared independently vs what registration gates.

## The five identity artifacts (all from ONE Partner Center registration)

| Artifact | Format | Used by | Obtainable without Partner Center? |
|---|---|---|---|
| Publisher display name | free text | manifest `PublisherDisplayName`, Store listing | NO — must match registered publisher |
| Publisher CN | `CN=<legal entity>` | manifest `Identity@Publisher`, signing cert subject | NO — comes from Partner Center enrollment |
| Package identity Name | e.g. `MarwanaOS` | `Identity@Name` (chosen at reservation) | partially — name reservable only via Partner Center |
| Package family name | `<Name>_<PublisherHash>` | channel detection `store` match | NO — derived from CN hash |
| Store signing | Store re-signs submitted package | Tier-4 | NO — Store-only |

## Preparations possible WITHOUT registration (all doable at €0)

1. `store.*` config schema exists (`msix_manifest.spec_from_config`).
2. Manifest template complete except identity fields.
3. Payload staging, checksums, build metadata — identity-independent.
4. Channel detection fail-safe path (`unknown`→deny) already live.
5. Test plans for every post-registration step (MS-06c docs).
6. Test-signing PROCEDURE can be documented (cert creation happens in
   isolated env later, owner-authorized).
7. `makeappx` command lines can be drafted (not executed).

## Sequence once owner registers

```
Partner Center enrollment (owner, ~days, may need identity verification)
  → reserve app name "MarwanaOS" → obtain CN + family name
  → set store.* in release-config.json
  → msix_build.py --bundle → manifest renders → validate
  → makeappx pack → test-sign (isolated env) → Tier-3 matrix
  → owner submission in Partner Center (manual first time)
  → Store signing → Tier-4
```

## Risks/notes

- Partner Center individual vs company enrollment affects the CN form;
  owner decides legal entity FIRST (carried blocker B4).
- Name reservation is first-come — "MarwanaOS" availability unknown
  until checked in Partner Center.
- Publisher CN changes are painful post-release → get it right once.
