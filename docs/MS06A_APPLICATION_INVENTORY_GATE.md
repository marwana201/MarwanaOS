# MS-06a — Canonical Application Inventory Gate

Implementation: `core/release_inventory_gate.py` (new).
Canonical source: `core/app_status.py` — STABLE(16) / BETA(1) /
IN_DEVELOPMENT(6). Unchanged.

## Three inventories, strictly separated

- **canonical** — `STABLE_APPS` (16), source of truth
- **proposed** — what the release intends to ship
- **verified** — optional package-content evidence

## Classification (`classify_app`)

| Class | Meaning | Store verdict |
|---|---|---|
| stable | in `STABLE_APPS` | required, exactly 16 |
| beta | in `BETA_APPS` (MarwanAI only) | rejected |
| in_development | in `IN_DEVELOPMENT_APPS` | rejected |
| unclassified | in NO canonical set — incl. beta-default registry apps (Owner Console, GeoGebra Studio, AHK Center, Classroom Mode, MarwanaCraft, Invitations) and unknown names | **rejected — fail closed** |

Note: `status_for()` maps unknown→beta for UI warning purposes; the
gate deliberately distinguishes `BETA_APPS` membership from
beta-default, so unclassified names fail closed rather than being
lumped into "beta".

## Rules

- Store distribution: proposed must equal canonical EXACTLY.
- GitHub distribution: stable required; `BETA_APPS` members allowed
  only with explicit `allow_beta=True`; in-development and
  unclassified always rejected.
- Duplicates rejected in proposed AND verified.
- verified ⊄ proposed or proposed ⊄ verified → `unexpected` violations.
- Missing stable / extra apps reported per-app.

## Explicit non-claims

Membership in the canonical stable set does NOT assert MSIX
compatibility — the gate verifies inventory only. Packaged compatibility
remains Tier-3 evidence (currently BLOCKED).

## Evidence attachment

`store_gate_summary(report)` produces a compact dict suitable for
`ReleaseRecord.gate_results` / `integrity` evidence.

## Test coverage

15 tests: canonical count=16, MarwanAI beta, dev-suite membership,
all violation kinds, duplicates, verified-mismatch, github-beta
allow/deny, summary shape — all PASS.
