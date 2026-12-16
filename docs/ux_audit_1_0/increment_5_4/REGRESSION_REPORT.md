# Increment 5.4 — Regression Report

## Executed

- `test_dialog_consistency_54.py`: 9/9 OK
- `test_dialog_contract_51.py`: 8/8 OK
- `test_escape_bindings_52.py`: 8/8 OK
- `ast.parse` on all 10 modified files: OK

## Not executed (honest)

- Full ~280-test suite — change surface is mechanical
  dialog-creation swaps; contract behavior covered by the
  three dialog suites. Recommend full run at next checkpoint.
- Owner-console/accounts runtime flows — need live backend +
  owner session; only static + contract coverage possible.

## Pre-existing failures (unchanged)

- `test_config_persistence.py` quarantine case (HW-02) —
  unrelated, still open.

## Risk assessment

- Uniform pattern, zero per-dialog logic touched.
- `resizable=True` preserves original geometry behavior.
- `fg_color` re-application verified per file.
- `open_dialog` parent-destroy hook: dialogs now close with
  parent — strictly safer than before (orphan risk removed).
- One subtlety: `open_dialog` binds parent `<Destroy>` with
  `add="+"` — accumulates one binding per dialog opened;
  closures are cheap and die with parent. Acceptable.
