# GeoGebra-integratie — licentie en distributie

Status: WP-MARWANAOS-GEOGEBRA-01 (dec 2026). Bron: https://www.geogebra.org/license

## Wat we nu doen (runtime-load)

GeoGebra Studio laadt de officiële engine **bij runtime** via
`https://www.geogebra.org/apps/deployggb.js` in een WebView2-venster.
MarwanaOS bundle't **geen** GeoGebra-code, installers of materials.

- De gebruiker heeft zelf een internetverbinding nodig.
- Er worden geen GeoGebra-materials gedistribueerd — alleen door de
  gebruiker zelf opgeslagen `.ggb`-constructies (lokale data).
- Attributie in de UI: "GeoGebra® is een handelsmerk van GeoGebra
  GmbH — geogebra.org" + link (voldoet aan de attributie-eis).

## Licentie-feiten (officieel)

GeoGebra GmbH hanteert een duale licentie:

- **Non-commercial use** is gratis voor iedereen (studenten, docenten,
  instituten) onder de GeoGebra Non-Commercial License Agreement.
  "Non-commercial" hangt af van het **gebruik, niet de gebruiker**:
  classroom/onderwijs-gebruik zonder commercieel voordeel is OK.
- **Commercial use vereist een License & Collaboration Agreement**
  (contact: office@geogebra.org). Commercieel = materials
  verkopen of gebruiken voor revenue/commercieel voordeel.
- Source code: EUPL v1.2 · Taalbestanden/vertalingen: CC BY-NC-SA 4.0 ·
  UI-afbeeldingen/styles: CC BY-NC-SA.

## Gevolg voor MarwanaOS

| Scenario | Status |
|---|---|
| Runtime-load via geogebra.org, classroom/onderwijs | **Toegestaan** (non-commercial, met attributie) |
| Commercieel MarwanaOS-product met GeoGebra Studio | **Licentie vereist** — eerst office@geogebra.org benaderen |
| GeoGebra Math Apps Bundle bundelen/distribueren | Non-commercial OK met attributie; commercieel NIET zonder agreement |
| GeoGebra-materials (-lesbestanden) meedistribueren | Materialen van derden hebben eigen licenties — niet doen |
| `.ggb`-bestanden in `.mwbd` meereizen (WP-03) | OK — het zijn de **eigen constructies van de gebruiker** (lokale data die het document bijexporteert), geen GeoGebra-materialen. Delen van een .mwbd = delen van eigen werk, net als PDF. Let op: een `.mwbd` met andermans constructies deelt die constructie mee — zelfde regel als bij `.ggb`-bestand zelf delen. |
| Scraping/officiële endpoints misbruiken | Niet doen (buiten scope) |

## Verplichte vervolgstap vóór commerciële release

1. Bepaal of MarwanaOS commercialized wordt (prijsmodel).
2. Zo ja: License & Collaboration Agreement aanvragen bij
   office@geogebra.org — dek zowel runtime-embedding als eventuele
   bundling van de Math Apps Bundle.
3. Documenteer de verkregen licentie in deze map.
4. Privacy: constructies van gebruikers zijn lokale data; ze worden
   nooit naar GeoGebra-servers gestuurd (behalve wat de engine zelf
   doet — GeoGebra's eigen account/cloud features blijven bruikbaar
   maar niet vereist).

## Open punten

- GeoGebra's eigen UI kan een account/login prompts tonen — dat is
  GeoGebra-funcționaliteit, geen MarwanaOS-accountkoppeling.
- `.ggb`-bestanden van gebruikers zijn eigendom van de gebruiker;
  MarwanaOS slaat ze lokaal op zonder upload.
