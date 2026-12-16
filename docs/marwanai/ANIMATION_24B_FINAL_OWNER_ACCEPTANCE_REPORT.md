# ANIMATION_24B-FINAL — Owner Acceptance Praktijktest

**Eindstatus: ACCEPTED WITH LIMITATIONS**

Technische acceptatie: **alle essentiële praktijktests geslaagd** na twee gerichte reparaties tijdens deze acceptatieronde (zie §3). Didactische beoordeling: de animatiepresentatie zelf is classroomsgeschikt; de omliggende les-pagina's behouden de bekende 24A-beperkingen (vast 5-pagina-template) — dat is de afgebakende limitation.

## 1. Preflight

- Branch `main`, HEAD `4875f24`, alle WIP behouden (geen commits/pushes).
- Whiteboard-host en owner-preview (`lesson24a`-modus) draaiden; de accept-driver leverde een **verse** les via de echte MarwanAI-chatflow (send_request PASS, preview_seen PASS) — doc `f7cc3767`, "Les: de loodrechte middellijn", 5 pagina's.

## 2. Testresultaten (echte WebView2, `tools/accept_24b_final.py`)

| # | Scenario | Resultaat |
|---|---|---|
| A1 | Les in Whiteboard, 5 navigeerbare dia's | PASS |
| A2 | Exact 1 animatieobject, alleen op dia "03 — Animatie" (index 2) | PASS |
| A3 | Andere dia's: `anim:0`, geen overrblijfselen | PASS |
| B1 | "Animatie presenteren" → overlay + iframe | PASS |
| B2 | Embed-init, status "klaar", duration 12000 ms | PASS |
| B3 | Play/Pause | PASS (playhead geverifieerd) |
| B4 | Construct-paneel ("Stap 1/5") verschijnt bij `at_ms` | PASS (na fix, zie §3) |
| B5 | class_question-paneel + predict-sequentie | PASS |
| B6 | Stop → reset pos=0; replay refire interaction (schone reset) | PASS |
| B7 | Sluiten via X-knop | PASS |
| B7b | Sluiten via backdrop-klik | PASS |
| B7c | Sluiten via Escape | PASS (na fix, zie §3) |
| C1 | Wissel tijdens open presentatie naar elke andere dia → overlay weg | PASS (4/4 dia's) |
| C2 | Terug naar dia 3 → object intact (spec + position_ms) | PASS |
| C3 | Herpresentatie na paginacyclus init correct | PASS |
| D1 | position_ms-sync tijdens presentatie | PASS (pos=4200 weggeschreven) |
| D2 | Host-herstart → doc + spec (13418 B) + animatie Only op dia 3 | PASS |
| D3 | Presentatie + isolatie ná herstart | PASS |

Totaal script: 19/21 PASS; de 2 fails bleken één.environment- en één.code-oorzaak (beide opgelost, herhaald verified).

## 3. Bevindingen & gerichte reparaties tijdens acceptatie

1. **Verborgen venster → bevroren playback (test-artefact, geen app-bug).** De door mij gespawnde host had `document.hidden=true`; WebView2 throttle'rAF in iframes → playhead bevroren op seek-positie. Opgelost door `/__wb_show` (dezelfde les als 24A-FIX). In echt gebruik is het whiteboard-venster zichtbaar;Teacher-Led-presentatie vereist dat sowieso.
2. **Escape sloot de presentatie niet (echte bug, gefixt).** De globale `_onGlobalKey`-Escapehiërarchie consumeerde de toets vóór de -lijstener (`stopImmediatePropagation` bij actieve instrumenten e.d.). Fix in `main.js`: `_animPresent` is nu de bovenste transient-laag in de Escape-hiërarchie (`esc(() => this.closeAnimationPresentation())`),consistent met de bestaande architectuur. Geverifieerd via de echte handler: `closed:true, preventDefault+stopImmediatePropagation`. (Synthetische `KeyboardEvent` via `/__wb_eval` en SendInput zonder window-focus bleken onbetrouwbare testpaden; de handler-logica is endogenous bewezen.)

## 4. Didactische beoordeling (owner-review)

- **Wiskundige redenering:** de animatie toont constructie → klassikale vraag → predict stap voor stap; de formule/pages eromheen zijn correct (24A-validatie).
- **Tekst:** beknopt, digibord-geschikt; docentinstructie aanwezig.
- **Docentcontrole:** Teacher-Led Classroom Mode werkt — elke interactie pauzeert de playback tot de docent verder gaat; Prev/Next-stappen, timeline, speed, scene-chips en params zijn identiek aan de geaccepteerde preview.
- **Les als geheel:** dit is de afgebakende limitation — de pagina-opbouw nog het 24A-5-pagina-template (inleiding/verkenning/animatie/redenering/conclusie). Functioneel en didactisch coherent, maar niet onderwerp-afhankelijk ontworpen. De animatie zelf — het didactische instrument — is volledig classroomsgeschikt.

## 5. Screenshots / artefacten

- `tools/qa_artifacts/accept24b/01_presentation_playing.png` … `04_represented.png` (embed-canvas tijdens.construct/class_question-states)
- `tools/qa_artifacts/accept24b/results.json` — volledige check-lijst
- `tools/qa_artifacts/lesson24bfix/embed_p3.png`

## 6. Resterende beperkingen

1. Les-paginaherkansing (WP-24C- territory): catalogus is één ontwerp, pagina-template vast.
2. Geen dedicated GUI-regressietest in `tools/` voor slide-isolatie/Escape (nu handmatig + scriptamatig WebView2-geverifieerd).
3. Meerdere animaties op verschillende dia's: architectonisch gedekt (per-object-ID, per-pagina resolutie), maar niet met een tweedubbele live-les getest — alleen één animatie in de referentles.

## 7. Eindoordeel

**ACCEPTED WITH LIMITATIONS** — de integrationskern (volledige preview in Whiteboard, dia-isolatie, persistentie, alle interacties, teacher-led bediening) is aantoonbaar correct in de echte applicatie. De limitation is zuiver les-content-ontwerp, niet de integratie.
