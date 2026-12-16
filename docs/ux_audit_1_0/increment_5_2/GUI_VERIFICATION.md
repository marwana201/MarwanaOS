# Increment 5.2 — GUI Verification Requirements

**Nothing GUI-verified.** Evidence = bindtags semantics +
headless contract tests + code inspection.

## Manual checks for the user (Book4 Edge)

Quick pass (~5 min) when convenient:

1. **Start Menu**: open → click somewhere neutral (focus leaves
   search) → press Escape → menu closes. (Was broken before.)
2. **Quick Settings / Notifications / Window Overview /
   Clock panel / Recommendation card**: open each → Escape →
   closes.
3. **Window Overview**: open → arrow keys move selection →
   Enter activates → Escape closes. (Nav was dead before.)
4. **MARWANA Chat**: Escape still stops generation (regression
   check on untouched protected path).
5. **Settings → shortcut capture**: start capture → Escape →
   capture cancels cleanly.

## Classroom acceptance impact

- 8 classroom_manual_acceptance tests remain **PENDING-USER**.
- None of the 6 fixed sites are classroom components
  (desktop shell popups only) → **no revalidation needed**.
- math_studio/marwana_chat Escape paths untouched (protected
  WIP, verified working-by-design).

## What remains unverified

- Physical Escape delivery on CTkToplevel in real usage —
  assumed per Tk bindtags; confirm in check #1-3 above.
- Whether any popup relies on Escape NOT working (none found
  by inspection).
