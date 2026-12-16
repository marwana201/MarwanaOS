# ACCESSIBILITY_AND_VISUAL_QUALITY — Increment 3.6 Phase G

## Scope van visuele wijziging

Increment 3.6 is **policy-only**: er is géén nieuwe UI,
renderer of animatie toegevoegd. De toast-ervaring is
byte-voor-byte de bestaande Elegant Floating Glass-toast;
alleen *welke* notificaties hem bereiken verandert contextueel.

## Behouden waarborgen

| Vereiste | Status |
|---|---|
| Elegante Floating Glass | Ongewijzigd — `ui/toast.py` onaangeroerd |
| Contrast/leesbaarheid | Ongewijzigd — design-tokens |
| Priority-communicatie | Ongewijzigd — kleur + icoon/text (niet alleen kleur) |
| Keyboard/toegang | Ongewijzigd — CTk-defaults + action-knoppen |
| Reduced-motion (1.0 authority) | Ongewijzigd — geen nieuwe animaties; `motion.enabled` canonical |
| Scherm-schaal | Ongewijzigd — DPI-metrics in ToastCard |
| Focus-stelen | Geen — toasts transient, geen raise |

## Les-context en readable signals

- Suppressie is **stil** — geen "meldingen gedempt"-indicator
  toegevoegd (spec: geen dashboard-clutter; de docente ervaart
  gewoon minder interrupties).
- HIGH/CRITICAL-toasts tijdens les blijven volledig leesbaar —
  zelfde kaart, zelfde tekst, zelfde actions.
- Settings-label is korte NL zin — geen jargon ("Minder
  meldingen tijdens lessen").

## Eerlijk

Geen visuele verificatie mogelijk in headless env; codepad is
letterlijk ongewijzigd t.o.v. bestaande, geteste toast —
risico is daarom structureel nihil. GUI-checklist in
GUI_VERIFICATION.md.
