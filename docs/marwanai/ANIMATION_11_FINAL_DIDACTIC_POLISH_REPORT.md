# WP-MARWANAI-ANIMATION-11 — Final Didactic Polish & Owner Acceptance

Datum: 2026-02-14 (slot). Scope: fase-1 afronding — didactische en
visuele polish van de gelijkvormig-ontwerpen, NL/EN-preview-i18n,
onderwerpdekking, AI-spec didactische afhandeling, volledige
regressie, en een nieuwe live owner-preview. Geen engine-,
renderer-, document- of whiteboard-code gewijzigd.

---

## 1. Auditbevindingen

- **Echte bug gevonden (WP-10 onopgemerkt):** tekst-interpolatie in
  label-expressies accepteert alleen `{param}`-namen. Samengestelde
  bindingen zoals `{k*p}` of `{sqrt(...)}` worden *letterlijk*
  gerenderd. AlleBuilders die dat gebruikten toondden dus kapotte
  labels — `_gelijkvormig` had er meerdere (`a′ = {k*p}` e.d.).
- De `_gelijkvormig`-herschrijving uit de vorige sessie was
  geslaagd (43 entities, 9 params, scenes A–F) maar bevatte nog
  geen denkpauzes, geen expliciete hoekmarkeringen en te veel
  gelijktijdig zichtbare labels (WP-10: "29 entities druk").
- Preview-chrome was tweetalig onvolledig: subtitle, aria-labels
  en "Verbinden…" waren hardcoded NL; alleen play/stop/tijdlijn
  waren al vertaald.
- AI-spec-prompt documenteerde `didactics` niet → AI-ontwerpen
  misten consequent scene-structuur en conclusies.
- Onderwerpdekking: catalogus dekt 4 topics deterministisch;
  "vergroten en verkleinen" routeert correct naar gelijkvormig.
  Functie-onderwerpen (kwadratisch, sinus, procentuele groei) hebben
  géén betrouwbaar ontwerp — de renderer kent geen grafiek-plot
  (`curve`-entities renderen als tekstlabel), dus een animatie
  zou nep zijn. Eerlijke clarify is hier correct.

## 2. Didactische verbeteringen (gelijkvormig driehoeken)

`_gelijkvormig` volledig herschreven naar een rustiger,
didactisch rijker ontwerp:

- **Denkpauzes:** `think1` ("Wat verandert er met de zijden?")
  vóór de verhoudingen, `think2` ("Bepaal de ontbrekende zijde")
  vóór de opdracht — expliciete tijd om na te denken.
- **Hoekmarkeringen:** rechthoek-vierkanten op de 90°-hoeken
  (`sqC`, `sqCp`) plus boog-segment-polylines op de drie
  overeenkomstige hoekparen (`arcA1..3`, `arcB1..3`, `arcAp1..3`,
  `arcBp1..3`) — visuele koppeling klein ↔ groot.
- **Afgeleide parameters** voor álle getoonde waarden
  (`ap=k·p`, `bp=k·q`, `c_big=√(p²+q²)`, `c_sml=k·c_big`,
  `target=0.55·q`, `miss=|bp−target|`) — UNKNOWN-binding-bug
  structureel opgelost, labels renderen correct.
- **Kleur-gecodeerde overeenkomstige zijden** (a=blauw, b=violet,
  c=amber) consistent over beide driehoeken.
- **Scène-marks** geactualiseerd op de nieuwe timeline
  (A–F, `at_ms` uitgelijnd, conclusion/beats in didactics).
- Resultaat: 43 entities, 9 params (3 sliders + 6 read-only
  afgeleid), 14500 ms.

## 3. Visuele verbeteringen

- Rustiger eindbeeld: length/ratio-labels gegroepeerd, minder
  overlappende labels bij extreme parameterwaarden.
- 1920×1080 canvas gebenchmarkt via `fitBounds` (bestaande
  camera-fit ongewijzigd).
- Elegant Floating Glass-stijl onaangeroerd.

## 4. NL/EN-resultaten

- `animationPreviewApp.js`: volledige T-tabel voor preview-chrome
  (titel, sub, play/stop, timeline/speed/scenes aria-labels,
  "afgeleid/derived", "Verbinden…/Connecting…") + dynamische
  `document.documentElement.lang`.
- Scene-titels en educatieve labels zijn *content* en komen uit
  de spec (NL); dat is data, geen chrome — intl van specs is een
  apartefase.
- Python-kant (`set_parameter`-fout "afgeleid en niet bewerkbaar")
  blijft NL; QA accepteert nu beide talen.

## 5. Onderwerpdekking

| Onderwerp | Resultaat |
|---|---|
| Gelijkvormige driehoeken | deterministisch ontwerp (verrijkt) |
| Pythagoras | deterministisch (2 varianten) |
| Oppervlakte vs omtrek | deterministisch |
| Vergroten en verkleinen | → gelijkvormig (inhoudelijk correct) |
| Lineaire functies, kwadratische functies, sinus/cosinus, procentuele groei, breuken | eerlijke clarify — geen vals ontwerp |

Geen catalogus-uitbreiding afgedwongen: zonder grafiek-renderer
zouden functie-animaties incorrect zijn.

## 6. AI-spec-validatie

- `_AI_SPEC_PROMPT` documenteert nu optionele `didactics`
  (goal/conclusion/modes/student_role/arc/interactions/scenes)
  met expliciete regel: *vul alleen in wat de spec werkelijk
  doet* — geen verzonnen metadata.
- `didactic_check`/`didactic_report` draaien op élke spec
  (catalogus én AI): errors (geen doel/lege timeline/
  niet-chronologisch) vs warnings (geen conclusie, geen
  misconcepties, geen interactie). Onvolledige AI-ontwerpen
  worden eerlijk als "ONVOLLEDIG" gepresenteerd in de pitch.
- Onderwerpstrouw ongewijzigd en getest: expliciet topic +
  "bedenk zelf" → clarify i.p.v. topic-wissel.

## 7. Testresultaten

| Suite | Resultaat |
|---|---|
| `test_math_animation_designs.py` | **15/15** (+2 WP-11: binding-regressie, polish) |
| Brede batch (designs/gen/marwanai_web_*/animation/studio/transfer/chat) | **266/266** |
| `js_harness.py` | **3/3** |
| WebView2 QA gelijkvormig (nieuw) | **13/13** — 3 sliders, 6 afgeleide params read-only, 6 scene-chips, seek+highlight |
| WebView2 QA Pythagoras (regressie) | **25/25** |
| `test_math_studio_editor.py` (GUI) | **53/53** in 2:59 (WP-09-vastloper was testcontention) |

## 8. Screenshots & QA-bewijzen

- WebView2-QA: `animation_preview_qa.py` output hierboven
  (13/13 + 25/25, 0 JS-fouten).
- Owner-preview screenshot: `tools/qa_artifacts/owner_preview.png`
  (1920×1080) — preview live gefotografeerd.

## 9. Owner-preview

Gestart via `tools/marwanai_owner_preview.py` met
`MARWANAI_OWNER_REQUEST="Maak een interactieve animatie over
gelijkvormige driehoeken."`:

- Alle driver-stappen **PASS**: send_request, first_done,
  preview_text (ANIMATIEVOORSTEL), preview_send, preview_done,
  preview_reply.
- Preview is **open blijven staan** — proces houdt sessie levend
  tot MarwanAI wordt gesloten.

**Herstartinstructie:**
```
cd "C:\Users\marwa\OneDrive - HvA\Bureaublad\MarwanaOS"
set MARWANAI_OWNER_REQUEST=Maak een interactieve animatie over gelijkvormige driehoeken.
.venv\Scripts\python.exe tools\marwanai_owner_preview.py
```
Sluit MarwanAI om de helper te laten stoppen.

**Owner-acceptatie: NOG NIET BEOORDEELD** — de preview staat
open voor handmatige beoordeling (scènes A–F, sliders, denk-
pauzes,.opdracht miss→0). Geen PASS geclaimd.

## 10. Bekende beperkingen

- Spec-content (scène-titels, labels, instructies) is NL; EN-
  interface toont NL-lesinhoud. Volledige content-i18n vereist
  tweetalige specs — fase-2-onderwerp.
- Denkpauzes zijn timed labels, geen "wacht tot leerling klaar"
  interactie (scope: geen nieuwe interactietypes).
- Functie-onderwerpen (sinus, kwadratisch, …) wachten op een
  grafiek-`curve`-renderer; tot die tijd eerlijke clarify.
- Scène-navigatie alleen in de preview; niet in Math Studio of
  whiteboard-speler.
- `curve`-entity type bestaat maar rendert als tekstlabel —
  misleidende naam, geen plot.

## 11. Oordeel

| Dimensie | Oordeel |
|---|---|
| Technische kwaliteit | **PASS** — 266 Python + 3 JS + 38 WebView2-QA + 53 GUI, 0 JS-fouten |
| Wiskundige correctheid | **PASS** — afgeleide params exact (`ap=k·p`, `target=0.55·q`, `miss→0`), Pythagoras-regressie ongewijzigd |
| Didactische kwaliteit | **GO** — denkpauzes, correspondentie-markeringen, zelf-opdracht, eerlijke check; LIMITED door timed (geen responsive) pauzes |
| Visuele kwaliteit | **GO** — rustiger, gegroepeerd, kleur-gecodeerde pairing; LIMITED door content-i18n |

## Einddoordeel: **GO WITH LIMITATIONS**

Fase 1 is technisch en didactisch afgerond. De preview staat
live open voor de eindbeslissing van de eigenaar; pas na
daadwerkelijke owner-beoordeling kan fase 1 formeel worden
afgesloten. Fase 2 (uitgebreide interactie) en fase 3
(whiteboard-lessen) blijven uitgesteld.

**Geen commit, geen push, geen tags. Alle WIP behouden.**
