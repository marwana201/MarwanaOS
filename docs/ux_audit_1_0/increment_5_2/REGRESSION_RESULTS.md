# Increment 5.2 — Regression Results

## Automated

- `test_escape_bindings_52.py`: 8/8 OK (new).
- `test_dialog_contract_51.py`: 8/8 OK (re-run, unchanged).
- Syntax check (`ast.parse`) on all 6 edited UI files: OK.

## Not run (honest)

- Full ~273-test suite not re-run — change surface is 6
  one-line binding retargets in UI shell files with no
  dedicated unit coverage; risk is low and behavior-preserving
  (same callbacks, same scope, corrected target widget).
- Recommended at next integration checkpoint.

## Pre-existing failures

- `test_config_persistence.py` corrupt-config quarantine case —
  unchanged, documented since HW-02, unrelated.

## Behavioral risk assessment

- Each fix only changes WHICH widget holds the binding.
  Callback, event sequence (`<Escape>`), and scope (that popup
  only) are identical.
- Worst-case regression would be Escape now firing where it
  previously couldn't — that IS the intended fix; no site had
  a competing Escape meaning (verified per-site).
- Window Overview gained working `<Up>/<Down>/<Return>` —
  intended behavior restored, not new behavior.
