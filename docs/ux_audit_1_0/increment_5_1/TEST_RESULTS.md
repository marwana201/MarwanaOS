# Increment 5.1 — Test Results

## New tests: `tools/test_dialog_contract_51.py` — 8/8 PASS

Headless-Tk (real Tk/CTk widgets, withdrawn root — NOT visual,
NOT physical-hardware verification).

| Test | Verifies |
|---|---|
| `test_modal_dialog_creates_with_title_and_transient` | creation, title, existence |
| `test_nonmodal_no_grab` | modeless never grabs |
| `test_escape_closes_modal` | Escape → close-as-cancel on modal |
| `test_escape_guard_suppresses_close` | `on_escape` guard suppresses close, guard invoked once |
| `test_on_close_fires_once_on_any_path` | cleanup hook idempotent |
| `test_parent_destroy_closes_dialog` | no orphaned dialogs |
| `test_repeated_open_close_cycles` | no leaks over 5 cycles |
| `test_confirm_dialog_returns_result_dict` | shared confirm primitive shape |

Run: `.venv/Scripts/python.exe tools/test_dialog_contract_51.py`
→ `Ran 8 tests ... OK` (native ARM64 Windows 11).

## Coverage vs. spec checklist

| Spec item | Status |
|---|---|
| Modal creation/dismissal | ✅ tested |
| Non-modal behavior | ✅ tested |
| Grab release on normal close | ✅ via `_finish`/destroy tests |
| Grab release after exceptions | ⚠️ partial — `_release_grab`/`_finish` swallow exceptions by design; no dedicated throw-test |
| Parent destruction | ✅ tested |
| Escape handling | ✅ tested |
| Escape with unsaved changes | ✅ via `on_escape` guard test |
| Focus restoration | ⚠️ relies on Tk grab semantics — not directly asserted |
| Keyboard navigation | ⚠️ contract adds none; per-dialog app-owned |
| Repeated open/close | ✅ tested |
| Duplicate prevention | ➖ not applicable — contract does not dedupe (callers own singleton policy) |
| Reduced-motion | ➖ dialogs are unanimated; nothing to test |
| Theme/accent | ⚠️ contract is fg_color-transparent; caller-owned (owner_console re-applies SIDEBAR_BG) |

## Environment honesty

These are **headless Tk tests** — real widget objects, real
bind/destroy/grab code paths, but no visible window, no physical
keyboard, no screen reader. GUI/visual verification is
PENDING-USER (see GUI_VERIFICATION.md).
