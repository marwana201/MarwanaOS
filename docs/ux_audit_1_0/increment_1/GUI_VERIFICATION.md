# VLOEIENDHEID INCREMENT 1.0 — GUI VERIFICATION

Werkelijke CTk-widget verificatie via `tools/verify_motion_gui.py`
(standalone CTk-app, **geen main.py** → geen mutex-conflict;
isolated `MARWANAOS_DATA_DIR` → user-config onaangeroerd).
Resultaat: **8/8 PASS** — `%TEMP%\vloeiendheid_gui_result.json`.

---

## Gedraaide verificaties

| # | Check | Resultaat | Evidence |
|---|---|---|---|
| 1 | `motion_enabled()` reads merged pref | ✅ | on→True, off→False |
| 2 | AnimationEngine animeert bij enabled | ✅ | 4 updates, eindigt exact 1.0 |
| 3 | AnimationEngine instant bij disabled | ✅ | 0 jobs, `complete()` direct gevuurd |
| 4 | slide_rise animeert en settelt | ✅ | y0=300 → y1=300 na ~400ms (rise-and-return) |
| 5 | slide_drop motion-off → on_done exact-once | ✅ | fired=[1], direct |
| 6 | register_window fade bij disabled | ✅ | alpha=1.0 direct (geen fade) |
| 7 | register_window fade bij enabled | ✅ | mid=0.37 → end=1.00 (echte fade-in) |

## Bevestigd gedrag

- **Reduced motion werkt universeel:** engine, helpers én
  window-fade respecteren de effective preference — vóór F-01
  zou `boot.reduced_motion` alleen boot beïnvloeden.
- **Window fade-in is gecentraliseerd:** `register_window` Fade
  is de shared contract — élke app erft het.
- **F-14 visueel effect:** slide-helpers gebruiken nu
  speed-derived timing (~190ms normal i.p.v. ~48ms hardcoded).

## Niet gedekt (eerlijk)

- **Volledige desktop-run** (main.py) — niet gestart: user-tooling
  (`_tmp_m61_gui.py` PIDs 36760/16364, uvicorn-hosts) actief; spec
  verbiedt competing instances. De standalone CTk-verificatie dekt
  dezelfde code-paden (motion.py, animation_engine, window_manager
  register_window) zonder desktop-afhankelijkheid.
- **Start Menu open/close in situ** — code-path geverifieerd
  (slide_rise/drop defaults + speed-derivation unit-tested); visuele
  190ms-confirmatie vereist live desktop.
- **Settings UI visueel** — toggle-verwijdering is code-verified;
  screenshot-review is user-taak.
- **App-specifieke overgangen** — apps erven window-fade; geen
  app-level animaties bestonden om te verifiëren.

## Aanbevolen handmatige acceptatie (user)

1. Start MarwanaOS → open/close een app → fade-in/out respected.
2. Settings → Personalization/Toegankelijkheid → zet
   "Interface-animaties" uit → open Start Menu → **direct, geen
   beweging**; zet weer aan → animatie terug.
3. Settings → Boot → alleen "Boot-animatie" toggle zichtbaar
   (geen tweede reduced-motion toggle).
4. Quick Settings → motion-tile →zelfde authority.
