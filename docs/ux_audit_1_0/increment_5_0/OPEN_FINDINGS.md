# OPEN_FINDINGS — Increment 5.0

## Status per finding (origineel → 5.0)

| ID | Origineel | 5.0-status | Blokkeert acceptatie? |
|---|---|---|---|
| F-03 startup 11.6s | open P2 | **PENDING-MEASUREMENT** — frozen exe bestaat; GUI-launch vereist | Nee (P2 perf) |
| F-07-rest dialogs | open P2 | **OPEN — candidate 5.1+** — modal/Escape-inconsistentie echt; fix vereist per-app audit | Nee |
| F-09 model_catalog | open P2 | ✅ **FALSE POSITIVE** (4.0) | Nee |
| F-10 whiteboard 613MB | open P2 | ✅ **ACCEPTED-LIMITATION** — platform-cost | Nee |
| F-11 presentation mode | open P2 | ✅ resolved (3.3) | Nee |
| F-12 touch targets | open P2 | ✅ **NOT-APPLICABLE** — geen touch-hardware | Nee |
| F-13 screen reader | open P2 | **OPEN — platform-limited** — kleine app-level wins geïdentificeerd | Als known limitation |
| HW-03 GUI-acceptance | open P2 | ⏳ **PENDING-USER** — checklist accuraat | **Ja — voor "GUI-accepted"** |

## Samenvatting

- **Geen P0/P1 open.**
- **Wel-required voor finale Vloeiendheid-acceptatie:**
  HW-03 handmatige GUI-acceptatie (enige echte gate).
- **Open maar niet-blokkerend:** F-03 meting, F-07-rest
  dialog-contract (candidate), F-13 platform-limitatie.
- **Opgelost/geaccepteerd:** F-09 (fp), F-10 (platform),
  F-11 (3.3), F-12 (n/a).

## Volgende increment-kandidaten

1. **5.1 dialog-contract** — shared helper + per-app
   modal-classificatie (F-07-rest).
2. **5.2 a11y-pass** — icon-button accessible names +
   focus-visible consistency (F-13 app-level).
3. **5.3 startup-meting** — frozen-exe cold/warm benchmark
   (F-03) → data-gedreven optimalisatie.
