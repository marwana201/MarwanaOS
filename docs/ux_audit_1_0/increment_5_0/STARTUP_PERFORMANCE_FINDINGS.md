# STARTUP_PERFORMANCE_FINDINGS — Increment 5.0 (F-03)

## Originele claim

`PERFORMANCE_BASELINE.md`: **11.6 s cold startup** — Phase 1.5
baseline, frozen exe + lazy imports reeds geoptimaliseerd.

## Huidige verificatie

- **Frozen exe bestaat:** `dist/MarwanaOS/MarwanaOS.exe` +
  `_internal/` — build is aanwezig.
- **Meten vereist GUI-launch:** cold-start = exe starten →
  desktop window. Dat opent een echte desktop op het scherm
  van de gebruiker — **disturbance** (spec: geen actieve
  desktop simuleren, geen competing instance).
- **Geen headless timing** beschikbaar: de 11.6s includeerde
  window-rendering + desktop-compose die niet headless
  betrouwbaar te isoleren is.

## Wat WEL is code-gemeten (dev-venv, ARM64)

| Pad | Tijd |
|---|---|
| `import customtkinter` | 0.41 s |
| `load_config()` cold | 2.8 ms |
| startup-imports (totaal) | ~0.41 s (Phase-meting) |

De 11.6s cold zit dus **niet** in Python-imports of config —
de dominant is desktop-rendering/window-compose/first-frame,
die alleen frozen-exe + GUI kan meten.

## Besluit

**Niet reproduceerbaar in deze sessie** zonder de desktop te
openen. Documented limitation:

- Vereist: frozen exe cold-start meting op de Book4 Edge
  (PowerShell `Measure-Command` op proces-start → window-
  ready, of in-app timestamp-log), bij voorkeur 3× cold +
  3× warm voorMediaan.
- Geen optimalisatie zonder meting — spec: "only measured".

**Status: OPEN — PENDING-MEASUREMENT (frozen exe, GUI-launch
vereist).** Blokkeert Vloeiendheid-acceptatie niet (P2, geen
correctheidsdefect).
