# Conceptmap — visuele QA-notities (WP-WHITEBOARD-CONCEPTMAP-02)

Datum: 12-12-2025. Renderer: headless Edge, deterministische QA-pagina
`whiteboard/app/test/conceptmap-qa.html` (echte `renderConceptMaps` +
`renderConceptChrome`, camera z=1, canvas 1280×800).

## Artefacten

| Bestand | Scene | Inhoud |
|---|---|---|
| `screenshots/qa-selected.png` | `?s=selected` | Centraal geselecteerd begrip + 4 plusrichtingen, 7 nodes, 8 connecties, 5 kleuren |
| `screenshots/qa-branch.png` | `?s=branch` | Vertakte boom 9 nodes, 3 niveaus, "Meetkunde" geselecteerd |
| `screenshots/qa-large.png` | `?s=large` | Radiale kaart 18 nodes, 6 kleuren, ring+hub connecties |

Geometrie-export per scene: `whiteboard/app/test/conceptmap-qa.html`
schrijft node-rects, plus-posities, grip en connectie-midpoints in
`#geom` (JSON) — gebruikt voor pixel-verificatie.

## Pixel-verificatie (PIL, exacte samplepunten uit #geom)

| Controle | Verwacht | Gemeten | Resultaat |
|---|---|---|---|
| Canvas-achtergrond | #FFFFFF | (255,255,255) | OK |
| Node-bg lavendel | #E7E5F4 | exact, 34/34 nodes over 3 scenes | OK |
| Node-bg blue/green/rose/yellow/purple | palet | exact | OK |
| Selectierand | #6952C8 | (105,82,200) exact op x-3/x-4 | OK |
| Verbindingslijn | #D9D9D9 | (217–224 grijs) | OK |
| Plusknop vul | #FFFFFF | (255,255,255) interior | OK |
| Plusknop glyph | #6E63B8 | exact middelpunt | OK |
| Grip | lunne paarse ring | gerendered | OK |

## Vergelijking met GeoGebra Notes

Overeenkomsten: witte canvas, afgeronde lavendel blokken met paarse
rand, lichtgrijze gladde verbindingscurves, subtiele witte plusknoppen
met grijs/blauwe rand op 4 zijden van de selectie, paarse
selectierand, verbindingsgreep bovenop de rand (visueelonderscheiden
van plusknoppen).

Aanzienlijke afwijkingen: **geen aantoonbare**. Bekende cosmetische
verschillen: onze connectiecurves gebruiken een uniforme S-boog
(k = 38% van de afstand, max 90px) zonder obstacle-avoidance-router
 zoals GeoGebra's eigen layout; plusknoppen staan op vaste 20px
 offset van de rand.

## Conclusie

Technische visuele criterios van het WP zijn pixel-bevestigd. De
definitieve esthetische beoordeling t.o.v. de GeoGebra-screenshot
vereist menselijk oog — de artefacten liggen klaar voor owner review.

## WP-03 — Resize-handles (toegevoegd)

- 8 resize-handles op geselecteerde nodes (nw/n/ne/e/se/s/sw/w), subtiele vierkantjes,
  eigen cursor per richting, geen conflict met plusknoppen/grip.
- Hoeken: w+h · zijkanten: alleen w of h · bovengrens NODE_MAX_W/H, ondergrens MIN_W/H.
- Tegenoverliggend ankerpunt blijft exact stabiel; verbindingscurves herberekenen live.
- Tekst wrapt automatisch (wrapNodeText) en h groeit mee bij smalle breedtes;
  handmatig vergrote h krimpt niet automatisch (geen ongewenste lege-ruimte-vechterij).
- Één pointer-gesture = één unified-history undo-entry; undo/redo herstelt afmetingen exact.
- Verbindingsgreep verplaatst van top-centre naar top-plus-zone om 'n'-handle-conflict te vermijden.

Tests: conceptmap.html 113/113 · history-unified 56/56 · archive 33/33 · math-integration 39/39.
