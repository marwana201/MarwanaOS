# MS-06b — Update Channel Integration

## Rule (owner decision, now enforced in code)

> Store installs update via the Store; GitHub installs keep the existing
> updater. The two must never compete. Uncertain detection → `unknown`
> → no updater.

## Implementation

`core/distribution_channel.py` + gates in `core/auto_update.py`:

| Detected channel | `_run_check` | `install_update` |
|---|---|---|
| `github` (unpackaged) | normal signed-manifest flow | allowed |
| `store` (packaged, family match) | immediate `is_available=False`, no network | denied |
| `unknown` (packaged non-matching / contradictory) | same fail-safe | denied |

Blocked checks publish `UPDATE_CHECK_COMPLETED` with an explanatory
`error_message` and `channel=<detected>` — visible in Owner Console,
never silent.

## Fail-safe design details

- `GetCurrentPackageFamilyName` via ctypes; non-Windows → unpackaged.
- Family-name ownership check prevents false positives from foreign
  packaged runtimes (verified: fixed a real regression on this dev
  machine where Store-Python hosts the source checkout).
- Contradictory signals (`MARWANAOS_CHANNEL=store` while unpackaged,
  marker=store unpackaged) → `unknown`, not `store` — we never claim a
  channel we can't prove, and `unknown` denies the updater.
- `store` is only returned on an EXACT family match against the
  configured `store.package_family` — which is unset until Partner
  Center registration, so no real package can claim `store` prematurely.

## Outstanding

- `store.package_family` value — pending publisher registration.
- Store-update behavior itself (MSIX auto-update via Store) — pending
  first Store publication; nothing to integrate yet.
- ARM64 manifest→x64-asset inconsistency (MS06-AUDIT-02) remains
  BLOCKING and untouched — fix belongs to the next owner-authorized
  manifest signing.
