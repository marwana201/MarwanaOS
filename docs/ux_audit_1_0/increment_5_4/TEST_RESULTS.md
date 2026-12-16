# Increment 5.4 — Test Results

## New: `tools/test_dialog_consistency_54.py` — 9/9 PASS

| Test | Verifies |
|---|---|
| `test_migrated_files_use_open_dialog` | all 9 files import+use contract |
| `test_no_raw_grab_set_in_migrated_files` | zero raw grab_set remains |
| `test_raw_grab_set_only_in_allowed_files` | repo-wide: grab_set only in contract/palette/protected-WIP |
| `test_escape_contract_still_on_dialogs` | every open_dialog call uses escape_closes=True |
| `test_modal_grab_and_escape_cancel` | contract regression |
| `test_modeless_no_grab_escape_closes` | contract regression |
| `test_parent_destroy_cleanup` | contract regression |
| `test_minsize_parameter` | model_catalog path preserved |
| `test_confirm_dialog_result_contract` | 5.1 API backward-compat |

## Re-run suites

- `test_dialog_contract_51.py`: **8/8 OK**
- `test_escape_bindings_52.py`: **8/8 OK**
- `test_icon_accessibility_53.py`: unaffected (no a11y changes)

All on native ARM64 Windows 11, headless-Tk.

## Test-debugging note

Two initial failures were TEST bugs, not code bugs:
`ui/dialogs.py` legitimately contains `.grab_set(` (the
contract) → added to allowlist; regex `[^)]*` broke on nested
`T("...")` parens → fixed pattern. No assertions weakened.

## Not covered (honest)

- Per-dialog runtime behavior (owner auth flows need a live
  backend session — untestable headless).
- Visual appearance — no GUI verification claimed.
