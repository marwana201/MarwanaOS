# Test Results — freshly executed in 5.11

## Nieuw

`tools/test_shared_menu_skin_511.py` → **10/10 PASS** (0.35s)

- TokenContract ×4: style = design-tokens, muted/danger variants,
  surface kwargs, geen eigen hex's buiten danger.
- WidgetBehavior ×3: echte CTkButton via withdrawn Tk-root —
  geometry/contract, invoke→command, disabled-state,
  separator+label.
- MigrationEvidence ×3: chat_window gebruikt menu_item en geen
  ACCENT-fill meer in _conv_menu; protected WIP importeert
  menu_skin niet; tk.Menu-vermelding in docstring.

## Regression — freshly executed

| Suite | Uitvoering | Resultaat |
|---|---|---|
| test_shared_menu_skin_511 | unittest direct | **10/10 OK** |
| test_dialog_consistency_54 | unittest direct | 8/9 — 1 fail: grab_set drift `ui/connected_window.py` (user WIP) |
| test_dialog_consistency_55 | unittest direct | 4/5 — zelfde drift |
| test_escape_bindings_52 | unittest direct | **8/8 OK** |
| test_icon_accessibility_53 | pytest isolated | **8/8 PASS** |
| test_consistency_pack_59 | pytest isolated | **17/17 PASS** |
| dialog-54 ContractRegressionCase | pytest batch | 5× TclError transient (batch interpreter-contention; isolated OK) |

## Pre-existing / niet-5.11-oorzaak

- `ui/connected_window.py` raw `.grab_set(` ×2 (regels 684, 893)
  — nieuw user-WIP (Connected-app); dialog-inventory tests
  flaggen correct. **Deferred**: file is actief WIP.
- pytest-batch TclError's bij meerdere GUI-modules = bekend
  interpreter-reuse artefact (conftest tk_root mitigate partial).
