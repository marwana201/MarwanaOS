# Increment 5.1 — GUI Verification Requirements

**Nothing in this increment is GUI-verified.** All evidence is
headless-Tk automated tests + code inspection.

## Manual checks for the user (Book4 Edge)

When convenient, verify in the running desktop:

1. **Owner console confirm** (requires owner session):
   trigger any `_confirm_dialog` action → dialog appears,
   Escape closes it WITHOUT running the action, Cancel button
   behaves identically, confirm button still works.
2. **Focus**: dialog takes focus on open; closing returns
   focus to the console.
3. **Parent close**: closing the owner console while a confirm
   is open leaves no orphaned dialog.

## Classroom acceptance impact

- The 8 tests in `classroom_manual_acceptance/` remain
  **PENDING-USER** — untouched.
- `_confirm_dialog` lives in the owner console, which is not
  exercised by the classroom checklist → **no classroom test
  requires revalidation** from this increment.
- `lesson_flow.py`/`providers.py` grab dialogs were NOT
  migrated (protected WIP) → classroom flows unchanged.

## What remains visually unverified

- All 67 other CTkToplevel call sites (Tier 2/3/4 in
  DIALOG_INVENTORY.md).
- Whether `<KeyPress-Escape>` binding feels identical to a
  native Escape in real usage (it is the same Tk event, but
  only physical testing confirms).
