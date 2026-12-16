# Increment 5.5 — Regression Report

## Executed

- `test_dialog_consistency_55.py`: 5/5 OK (new)
- `test_dialog_consistency_54.py`: 9/9 OK
- `test_dialog_contract_51.py`: 8/8 OK
- `test_escape_bindings_52.py`: 8/8 OK

## Product code changed

**None.** Zero regression surface — audit-only increment.

## Pre-existing failures (unchanged)

- `test_config_persistence.py` quarantine case (HW-02).

## Inventory drift guard

`test_grab_inventory_exact` now fails loudly if:
- a NEW raw grab_set appears outside the allowlist, or
- an allowlisted file loses its grab_set without updating
  the test (forcing conscious re-audit).
