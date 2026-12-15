# GeoGebra — QA-rapport (WP-MARWANAOS-GEOGEBRA-05A, finale hardening)

Datum: 2026-12-13 · Scope: `/__ggb_eval`-bounding, shutdown-fix,
hardware-hercheck, i18n, volledige regressie · Methode: echte
desktop + echte GeoGebra-engine + geautomatiseerde suites.
Voortbouwend op WP-04 (`REAL_WORLD_TESTS.md` bevat de volledige
historie van bevindingen 1–5).

## Bevindingen-classificatie (cumulatief)

| # | Bevinding | Ernst | Status |
|---|---|---|---|
| 1 | Poortcollisions: `SO_REUSEADDR` → stille dubbele hosts | **Kritiek** | **Opgelost** (WP-04) — exclusieve bind, live geverifieerd |
| 2 | Geo-proxy onbegrensd: `/eval`-doorvoer → JS-injectie | **Hoog** | **Opgelost** (WP-04) — GET/POST whitelists |
| 3 | Meerdere objecten op één fileId syncen niet consistent | **Gemiddeld** | **Opgelost** (WP-04) — `geoFindAllByFile`, 8 tests |
| 4 | `/__ggb_eval` oneindige hang (hidden venster + engine-load) | Laag→Middel | **Opgelost** (WP-05A) — bounded eval + gestructureerde states |
| 5 | `/__ggb_shutdown` doodde proces niet (`destroy()` hang) | **Hoog** | **Opgelost** (WP-05A) — destroy + onafhankelijke `os._exit`-fallback, live geverifieerd <8s |
| 6 | conceptmap-suite rood | — | **Niet geo** — ongetrackte WIP (`#tb-cmap` listener ontbreekt); buiten scope, niet aangeraakt |
| 7 | Multi-monitor/DPI-varianten ongetest | Gemiddeld | **Open** — hardware-afwezig (1 monitor); code is virtueel-desktop-neutraal, geen simulatie als test gepresenteerd |
| 8 | GUI-interacties (slepen/dblklik) niet desktop-geautomatiseerd | Laag | Model-niveau gedekt (84 tests) |

## WP-05A testresultaten

- `/__ggb_eval`: timeout/state-machine live geverifieerd —
  `timeout` bij hidden+loading (~5.2s, `ok=false`), `ok` bij
  ready (~0.6s), `empty_expr`, `eval_error`, 5 concurrent-evals,
  `timeout`-param geclamped. Timeout ≠ succes, altijd.
- `/__ggb_load` gebruikt dezelfde bounded helper (zelfde defect
  dortheen aanwezig).
- `/__ggb_shutdown`: proces + WebView2-kinderen weg <8s.
- i18n: `whiteboard.geo.*` pariteit nl↔en bevestigd.

## Statussen (six-category)

| # | Status | Oordeel |
|---|---|---|
| 1 | **Technisch geïmplementeerd** | **Ja** — engine-E2E, portable .mwbd, sync, undo/redo, dock, bounded eval, shutdown |
| 2 | **Geautomatiseerd getest** | **Ja** — 84/84 webtests, 19/19 python, 56+33+39 regressies |
| 3 | **Op echte desktophardware getest** | **Ja** — alle engine-scenario's echt uitgevoerd (WP-04) + WP-05A live-checks |
| 4 | **Multi-monitorhardware getest** | **Nee** — geen tweeschermen-machine beschikbaar; open hardwarevalidatie |
| 5 | **Visueel gecontroleerd** | **Grotendeels** — badge/overlay pixel-verified; live-dock visueel niet gescreend |
| 6 | **Commerciële licentie bevestigd** | **Nee** — non-commercial/classroom OK; commerciële release vereist License & Collaboration Agreement (office@geogebra.org), geen schriftelijke bevestiging |

## Releasegereedheid (MarwanaOS 1.0.0)

GeoGebra is **technisch gereed** voor integratie in 1.0.0, mits de
openstaande voorwaarden expliciet geaccepteerd worden:

- **Niet releaseklaar als commercieel product** zolang licentie (6)
  en multi-monitor-validatie (4) open staan.
- Voor niet-commercieel/classroom-gebruik is de integratie
  gereed: alle kritieke en hoge defecten zijn opgelost en
  regressies zijn groen.

## Restpunten

1. Commerciële licentie aanvragen (eigenaar-beslissing).
2. Multi-monitor/DPI smoke op een tweeschermen-machine.
3. Conceptmap-WIP afronden (buiten geo-scope, wel regressie-rood).
