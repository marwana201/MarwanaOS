# Regression Test Report — Full Program

Date: 2026-11-27 · Covers Phases 0–11.

## Executed across program

| Suite | Result |
|---|---|
| `compileall` apps/ui/core (final) | PASS |
| Import smoke — 24 modules (final) | PASS |
| `tools/test_owner_recovery.py` | 40/40 PASS (pre-program baseline) |
| `tools/test_window_manager.py` | 15/16 — 1 pre-existing ordering flake, passes isolated |
| Whiteboard tests (6 files) | Not run — no whiteboard code changed; deferred to interactive pass |
| Backend `tests/test_chat.py` | User-added AI-flag tests present; not executed here |

## Functional regression checklist (code-verified)

- 27 apps registered; IDs/entry points unchanged.
- Settings keys/callbacks/validation untouched.
- `.mwb` serialization, geometry, layers, undo — untouched.
- lessons/library/notes/calendar/calculator JSON schemas unchanged.
- Auth (Argon2id/JWT/refresh), share/workspace APIs, updater
  signatures, owner recovery journal — untouched.
- Hotkeys: Ctrl+Space palette, Ctrl+S notes, Alt+arrows snap — intact.
- Auth gate return-destination allowlist — secure by design.

## Not verified (honest)

- Live click-through of all 27 apps (no GUI launch).
- Whiteboard `.mwb` round-trip on real files.
- Multi-monitor/DPI edge cases.
