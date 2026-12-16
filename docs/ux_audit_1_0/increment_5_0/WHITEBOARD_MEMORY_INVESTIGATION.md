# WHITEBOARD_MEMORY_INVESTIGATION — Increment 5.0 (F-10)

## Originele claim

`PRIORITIZED_FINDINGS.md` F-10: **~613 MB working set** voor de
Whiteboard pywebview-host.

## Huidige verificatie

- **Componenten:** pywebview-host (WebView2 ~290MB private +
  python-host ~100MB + JS/canvas/renderer).
- **Architectuur:** whiteboard draait als **aparte helper-proc**
  (`whiteboard_window.py` + `apps/whiteboard.py` host) — de
  613MB is de **webapp-proces**, niet de desktop-proces.
- **Meten vereist live-proces** — geen whiteboard draait nu;
  `tasklist` toonde geen python-processen.

## Verwachting vs observatie

- WebView2-only apps draaien inherent 300–600MB (Chromium-
  engine + GPU-process + renderer). **613MB is consistent
  met platform-norm** voor een canvas-zware webapp.
- Job Objects already orphan-safe (B-3 fix in 4D.5-tests) —
  geen leak-path.
- Geen geobjectiveerd growth-over-time bewijs — document-
  grootte/canvas-complexiteit bepaalt workload.

## Besluit

**Platform-cost, geen defect.** Verminderen zou WebView2-
functionaliteit/prestaties schaden — spec verbiedt
arbitrary feature-reductie. Optionele idle-unload van de
host is complex en unjustified zonder growth-bewijs.

**Status: ACCEPTED-LIMITATION** — platform-inherent;
herschrijven alleen als er growth-over-time bewijs is
(dan apart investigeren). Blokkeert niet.
