# Increment 5.2 — Test Results

## New: `tools/test_escape_bindings_52.py` — 8/8 PASS

Headless-Tk tests. Because event delivery to unmapped CTk
windows is environment-flaky, the suite verifies the defect
class **deterministically via `bindtags()` inspection** plus
contract-level delivery where reliable.

| Test | Verifies |
|---|---|
| `test_ctkframe_bind_proxies_to_canvas_not_in_child_chain` | the defect: panel canvas absent from child bindtags; toplevel present |
| `test_toplevel_bind_catches_descendant_scope` | popup_window toplevel is in descendant bindtags; bind registers |
| `test_ctkentry_bind_proxies_to_inner_entry` | entry-level binds land on real tk.Entry (working sites confirmed) |
| `test_escape_alias_is_valid_on_toplevel` | `<Escape>` and `<KeyPress-Escape>` both register — retracts 5.1 "dead alias" claim |
| `test_contract_binds_keypresse_escape` | ui.dialogs contract binding intact |
| `test_modal_escape_closes_once` | Escape → destroy, on_close fires exactly once |
| `test_repeated_escape_presses_safe` | no double-free/exception on repeat |
| `test_escape_does_not_close_sibling` | scoped dismissal — sibling dialog unaffected |

Run: `.venv/Scripts/python.exe tools/test_escape_bindings_52.py`
→ `Ran 8 tests ... OK` (native ARM64). Benign bgerror noise
during interpreter teardown observed — no test impact.

## Existing suite

`tools/test_dialog_contract_51.py` → **8/8 OK** (re-run after
5.2 changes; contract untouched).

## Coverage honesty

- bindtags tests prove *placement correctness* — that a
  toplevel bind CAN receive descendant keys and a canvas bind
  CANNOT. Physical key delivery verified only for plain-Tk
  reference case; CTk delivery assumed identical (same Tk
  bindtags mechanism) — flagged for GUI verification.
- The 6 fixed call sites are verified by code inspection +
  bindtags semantics, not per-site runtime tests (instantiating
  desktop/panels headless is impractical).
