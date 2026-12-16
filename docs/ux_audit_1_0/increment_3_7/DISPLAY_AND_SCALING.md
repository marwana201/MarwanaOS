# DISPLAY_AND_SCALING — Increment 3.7 Phase G

## Gemeten display-configuratie (feitelijke machine)

| Eigenschap | Waarde | Bron |
|---|---|---|
| Resolutie | **1920×1080** | Win32_VideoController |
| Refresh | 60 Hz | idem |
| Schermen | **1** (single internal) | System.Windows.Forms.Screen |
| GPU | Adreno X1-45 (gelijktijdig driver) | Win32_VideoController |
| Windows-schaal | LogPixels niet expliciet → waarschijnlijk **100 %** (default 96 DPI) | registry-check |
| MarwanaOS-schaal | config `appearance`/DPI-metrics in ToastCard — code-inspect | — |

## Wat is geverifieerd (code + tests op ARM64)

- **Toast-plaatsing:** `ToastManager` gebruikt screen-bounds +
  `max_visible_toasts` + position-config — geen hardcoded
  pixel-coördinaten; past zich aan 1920×1080 aan.
- **Widget-plaatsing:** `desktop_layout` is grid/rel-positioneel —
  niet resolutie-hardcoded; classroom-preset is spec-data.
- **DPI-bewustzijn:** ToastCard gebruikt DPI-metrics (3.x-ontwerp);
  CustomTkinter is DPI-aware.
- **Whiteboard-canvas:** WebView2 past zich aan container-grootte;
  geen vaste pixel-grootte in contract.
- **Presentation Mode:** `target_window`/screen-bounds logica is
  display-agnostisch; single-display-pad is het enige pad dat
  hier getest kon worden.

## Wat NIET is geverifieerd (eerlijk)

- **Windows-schaalwijziging** (100 %→125 %→150 %) — zou echt
  screenshot + toast-positie vereisen; **niet getest** om de
  usersessie niet te wijzigen (spec §9: geen permanente
  Windows-instellingen-wijziging).
- **MarwanaOS-in-app-schaal** — vereist GUI.
- **Toast-overlap op echt scherm** —-visueel-open.
- **Whiteboard-canvas rendering** op Adreno — GPU-path is
  WebView2-intern.

## Multi-monitor

**Geen externe display aanwezig** → **NOT HARDWARE-VERIFIED**.
Spec §9 eist expliciet: single-display success mag multi-monitor
niet infereren. Handmatige acceptatie vereist: externe monitor
aansluiten → window-move, presentation-target, toast-positie,
herstel-na-disconnect.

## Conclusie

**Single-display 1920×1080@60: code-gebaseerd CONSISTENT**
(geen hardcoded posities). **Scaling + multi-monitor: NOT
VERIFIED** — handmatige tests vereist.
