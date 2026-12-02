# Desktop 3.x — Final Test Report

Date: 2026-11-27

## Executed

| Suite | Result |
|---|---|
| `tools/test_desktop_layout.py` | **9/9 PASS** |
| `compileall` (ui/desktop*, ui/command_palette, core/desktop_layout) | PASS |
| Import smoke `ui.desktop`, `ui.command_palette` | PASS |
| `tools/test_window_manager.py` | Not re-run — window manager untouched this pass |

## Right-click repair — verification status

- Root cause identified by event-path analysis (layer intercepts
  Button-3; Tk bindings don't propagate).
- Fix is structural (explicit binds on every interactive surface),
  not a workaround.
- **Real mouse behavior cannot be verified headlessly** — documented
  limitation; manual checklist provided.

## Regression additions

- `_desktop_context_menu` gained optional `force` param — backward
  compatible; original guard intact.
- Palette `_desktop_actions` returns `[]` when surface missing —
  safe fallback verified by code path (surface=None branch).
- Widget `_bind_context` is idempotent (re-binding same sequence is
  harmless in Tk).

## Flaky tests

`test_window_manager.py` suite-ordering flakes (OPEN_WINDOWS state
leak) — pre-existing, unchanged, logged for test-infra pass.
