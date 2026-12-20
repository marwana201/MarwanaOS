# MS-06b — Application Inclusion Report

## Canonical inventory (unchanged)

`core/app_status.py`: **16 stable** apps, **1 beta** (MarwanAI),
**6 in-development** (Connected, Chat, Workspaces, My Account,
Notifications, MarwanaOS Share). No status was changed.

## Three inventories — current state

| Inventory | Content | Status |
|---|---|---|
| Canonical stable | 16 apps (`canonical_stable_inventory()`) | source of truth |
| Proposed Store set | = canonical 16 | `evaluate_inventory(store)` → **PASS** (verified by `tools/msix_build.py --validate-only`) |
| Verified package contents | — | **NOT YET VERIFIED** — no MSIX package exists; the payload is a single frozen `MarwanaOS.exe` |

## Honest limitation

MarwanaOS ships as ONE executable containing all apps; there is no
per-app package boundary to inspect statically. "Verified package
contents" therefore cannot be produced until a real `.msix` exists and
Tier-3 packaged tests enumerate the registry at runtime. Until then the
gate verifies the *proposal* only — reported as such, never claimed as
verified.

Beta/dev exclusion is enforced at two levels:

1. **Proposal level**: `evaluate_inventory(distribution="store")`
   rejects beta/dev/unclassified/duplicate/missing entries — fail-closed.
2. **Runtime level** (pre-existing): the app registry/launcher already
   gates beta and in-development apps behind status checks; this phase
   did not modify app statuses or launcher behavior.

## Per-app assessment

All 16 stable apps were previously assessed in MS-02/MS-05 (compatibility
matrix, legal/dependency inventory). No app was promoted to raise the
count. Each app's MSIX compatibility remains "proven at source level,
pending packaged validation" — canonical membership does NOT imply
MSIX compatibility.
