# Increment 5.1 — Accessibility & Keyboard Review

## What the contract guarantees

- **Escape = cancel** on every migrated/contract dialog —
  dismissible dialogs close; `on_escape` guards prevent silent
  discard of unsaved work.
- **Focus on open**: modal dialogs `focus_force` after grab.
- **Focus restore**: Tk's grab/focus model returns focus to the
  previously focused window on grab release; the contract does
  not add explicit restore (Tk handles it) — noted as a
  limitation for verification.
- **Meaningful titles**: `dlg.title(title)` required by
  contract; callers supply localized titles.
- **Keyboard-operable buttons**: migrated dialogs keep standard
  CTkButtons (Tab/Enter native). No focus-order changes.

## Platform limits (unchanged, honest)

- CTkToplevel exposes no UIA accessibility tree — screen-reader
  support remains platform-limited (F-13, Increment 5.0).
- No aria-labels/accessible-name API in CustomTkinter.

## Verified keyboard facts (headless Tk)

- `<Escape>` alias binding does NOT fire on CTkToplevel;
  `<KeyPress-Escape>` does — contract uses the latter.
- Key events require mapped+focused toplevel; real usage
  satisfies this, tests simulate it.

## Not done (deferred)

- Tab-order audit per dialog — app-owned, not contract scope.
- Visible focus-ring styling — Elegant Floating Glass already
  provides hover/focus feedback; no change.
- Reduced-motion: dialogs have no animation; contract adds none.
