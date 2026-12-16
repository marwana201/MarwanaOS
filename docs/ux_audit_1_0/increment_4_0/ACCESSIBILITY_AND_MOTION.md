# ACCESSIBILITY_AND_MOTION — Increment 4.0 Phase E

## Verified (code + tests)

| Vereiste | Status | Bewijs |
|---|---|---|
| Één reduced-motion authority | ✅ | `motion.enabled` canonical; `boot.reduced_motion` folded (1.0); `test_motion_unification` groen |
| Geen tweede motion-setting | ✅ | 4.0 voegt niets toe |
| Geen animatie-om-animatie | ✅ | geen nieuwe tweens in 4.0 |
| Focus states | ✅ | CTk-defaults ongewijzigd |
| Keyboard-nav | ✅ | widget-knoppen/tab-order bestaand |
| Contrast/leesbaarheid | ✅ | tokens + statuskleuren+tekst (niet alleen kleur) |
| Notifications obscuren geen controls | ✅ | ToastManager bounds/position |
| Control sizes | 🟡 | F-12 touch-targets open — GUI-audit vereist |
| Screen-reader | 📋 | F-13 platform-limitation (Tkinter a11y-tree beperkt) |

## 4.0-wijzigingen

**Geen** — 4.0 is audit-only voor a11y/motion; geen nieuwe
UI/animatie toegevoegd → geen nieuwe a11y-risico's.

## Open

- F-12 touch-target consistency: per-widget meting vereist
  GUI-toegang → PENDING.
- F-13 screen-reader: platform-constraint, documented
  limitation — geen simple fix.
