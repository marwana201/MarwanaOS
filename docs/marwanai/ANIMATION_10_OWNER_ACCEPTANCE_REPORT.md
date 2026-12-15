# WP-MARWANAI-ANIMATION-10 — Owner Acceptance & Didactic Quality Refinement

**Status: GO WITH LIMITATIONS** — de didactische architectuur is
in de echte MarwanAI-omgeving gevalideerd, scene-navigatie is
gebouwd en WebView2-verified, en de Math Studio-GUI-suite is
eindelijk groen. Handmatige owner-beoordeling van de
interactieve preview staat open (de preview is NU live).

---

## 1. Owner-preview (echte flow)

`main.py → MARWANA CHAT → launcher → WebView2 workspace`,
request: *"Maak een interactieve animatie over
gelijkvormige driehoeken."* via `MARWANAI_OWNER_REQUEST`.

| Stap | Resultaat |
|---|---|
| request → ANIMATIEVOORSTEL | PASS (first_done PASS) |
| Didactische pitch in voorstel | PASS — bevat Leerdoel, Doelgroep, Werkvorm, Scènes A–F, Leerlingen, Conclusie |
| `preview`-commando | PASS (preview_send/done/reply) |
| Preview in browser | OPEN — MarwanAI-host + PreviewHost |
| Dubbele berichten / losse `svg`-tekst | niet waargenomen (`preview_reply` PASS, `last_messages` schoon) |

Tweemaal uitgevoerd; de eerste sessie sloot de owner zelf af.
De **huidige preview is live** — sessie
`125d6bfb-0a54-4e81-97f0-b491a9c03dcc`, helper
`tools/marwanai_owner_preview.py` houdt het proces open tot
MarwanAI sluit. Screenshot:
`tools/qa_artifacts/owner_preview.png` (ververst bij launch).

**Wat de eigenaar kan testen:** scene-chips A–F onder de
transportbalk (klik = spring naar scène), sliders k/p/q,
opdracht "sleep k tot afwijking 0", playback/pauze/scrub,
herladen van de preview-URL.

## 2. Visuele QA-bewijzen

`tools/animation_preview_qa.py` (echte WebView2) produceerde
screenshots in `tools/qa_artifacts/animation_preview/`:
`01_initial_t0`, `02_generic_param`, `04b_scene_bar` (met de
nieuwe scene-balk), `05_labels_endstate`, plus de
Pythagoras-reeks (`02_a3_b4` … `04_a5_5_b12`).

Resultaten: gelijkvormig **13/13 PASS**, Pythagoras **25/25
PASS** (zie §5).

## 3. Didactische beoordeling — gelijkvormige driehoeken

Beoordeling als havo-3-lesmateriaal, vier niveaus:

| Niveau | Oordeel | Toelichting |
|---|---|---|
| **Technisch correct** | PASS | `validate_or_raise` schoon; 0 JS-fouten; seek/scene-nav werkt; params k,p,q bewerkbaar, target/miss afgeleid-en-readonly. |
| **Wiskundig correct** | PASS | Overeenkomstige zijden per paar zelfde kleur; `a′/a=b′/b=c′/c=k` uitgedrukt in labels; opdracht wiskundig consistent (`target=0.55·q`, `miss=|k·q−target|` → 0 bij k=0.55). |
| **Didactisch begrijpelijk** | GO met kanttekeningen | Scènes A–F geven een echte leerlijn (intro → factor → verhoudingen → opdracht → conclusie). Kanttekeningen: (a) de E-opdracht is subtiel — "sleep k tot b′={target}" vereist dat de leerling snapt dat k de factor is; (b) geen expliciete denk-pauze per scène — de docent moet zelf pauzeren (scene-jump helpt nu); (c) gelijke hoeken worden in tekst/formule getoond maar niet met hoekbogen gevisualiseerd. |
| **Visueel effectief** | PASS met noot | 29 entities is druk; QA toonde geen clipping, maar bij maximale params (p=q=15, k=1) is de canvas vol. Scene-balk + fitBounds-camera compenseert grotendeels. |

Eindoordeel didactiek: **de animatie leert stap voor
stap** — van "twee gelijkende driehoeken" naar "alle
verhoudingen = k" naar een controleerbare eigen opdracht.

## 4. Scènenavigatie — GEÏMPLEMENTEERD

De WP-09-beperking is weg: scènes waren metadata zonder
tijdstippen. Oplossing (klein, geen tweede engine):

- **`core/math_animation_designs.py`** — elke `scenes[]`-entry
  draagt nu `at_ms` (afgeleid van de timeline-groepering van
  elke builder; 17 marks over 4 designs).
- **`whiteboard/app/animation-preview.html`** — `#scenes`-sectie
  + chip-styling (rustig, consistent met WP-07).
- **`whiteboard/app/src/math/animationPreviewApp.js`** —
  `buildScenes(spec)` rendert klikbare chips
  (`A Introductie` … `F Conclusie`), `markScene(t)` markeert de
  actieve scène op elke playback-tick, klik →
  `bridge.send('seek', {value: at_ms})` via het bestaande
  command-protocol. Specs zonder marks (bv. AI-specs) krijgen
  geen balk — graceful degradation.
- **`tools/animation_preview_qa.py`** — 3 nieuwe generieke
  checks: chips aanwezig, chip-klik seekt playback,
  actieve scène gemarkeerd.

Resterende beperking: de scene-balk staat in de **preview**;
in het Whiteboard-/Math-Studio-animatieobject is de
eigen renderer nog zonder scene-nav (buiten scope — geen
tweede engine).

## 5. Vier onderwerpstests

| Verzoek | allow_ai | Resultaat | Didactic check |
|---|---|---|---|
| gelijkvormige driehoeken | False | `gelijkvormig_driehoeken` | 0 errors, 0 warnings |
| stelling van Pythagoras | False | `pythagoras_klassiek` (of areas bij variant) | 0/0 |
| oppervlakte van een rechthoek | False | `oppervlakte_vs_omtrek` | 0/0 |
| lineaire functies | False | `AnimationSpecError` → eerlijke clarify | — |
| lineaire functies | **True** | zelfde clarify — **provider leverde geen bruikbare spec** (geen fake animatie) | — |

Conclusie: onderwerpstrouw intact; catalogus-dekking is
beperkt tot 4 topics — een expliciet onbekend topic landt
EERLIJK bij clarify (nooit een verwisselde animatie). De
AI-laag is het vangnet maar leverde in deze geteste
aanroep geen spec (provider/on bruikbaar antwoord
afwezig); de "onvolledige ontwerpen"-presentatie via
`didactic_check` in de pitch is afgedekt
(`test_didactic_check_flags_incomplete`).

## 6. Math Studio GUI-tests

`tools/test_math_studio_editor.py`: **53/53 PASS in 180.8s**.

De WP-09-vastloper is verklaard en opgelost: er draaiden
tonelijk concurrerende GUI-pytest-processen plus
whiteboard-eval-drivers op dezelfde desktop (vreemde
processen, niet van deze WP). Zodra die weg waren, ran de
suite in 3 minuten groen. Geen codewijziging aan Math
Studio nodig — het was puur testcontention.

## 7. Regressietestresultaten

| Suite | Resultaat |
|---|---|
| `test_math_animation{,_engine,_gen,_designs,_studio,_preview,_whiteboard_transfer}` | **175/175 PASS** |
| `test_marwanai_web_{animation,chat}` + `test_latex_modal_regression` | meegeteld in 175 |
| `tools/test_math_studio_editor.py` (GUI) | **53/53 PASS** |
| `tools/js_harness.py` | **3/3 PASS** |
| WebView2 `animation_preview_qa.py` — gelijkvormig | **13/13 PASS** |
| WebView2 `animation_preview_qa.py` — Pythagoras | **25/25 PASS** |
| Owner-preview flow (2×) | alle driver-stappen PASS |

NL/EN: preview-pitch en scene-titels zijn NL-bron;
`title_key`/locales ongewijzigd — EN-dekking van de NIEUWE
scene-strings is een open punt (chips tonen NL-titels uit
de spec, geen locale-sleutel).

## 8. Gewijzigde bestanden (WP-10)

| Bestand | Wijziging |
|---|---|
| `core/math_animation_designs.py` | `at_ms` op alle 17 scene-marks |
| `whiteboard/app/animation-preview.html` | `#scenes`-sectie + chip-CSS |
| `whiteboard/app/src/math/animationPreviewApp.js` | `buildScenes`/`markScene` + seek-op-klik |
| `tools/animation_preview_qa.py` | 3 scene-navigatie-checks |

Geen engine/renderer/document/whiteboard-code aangeraakt.

## 9. Bekende beperkingen

- Scene-nav bestaat alleen in de **preview-pagina**, niet in
  het Whiteboard-/Studio-animatieobject.
- Scene-marks zijn per builder handmatig gekalibreerd — bij
  het wijzigen van een timeline moet `at_ms` meekun
  (geen automatische afleiding).
- AI-specs zonder `didactics.scenes` krijgen geen navigatie
  (by design; de check waarschuwt wel in de pitch).
- De E-opdracht is een parameter-opdracht (k→miss=0), geen
  vrije invoer; er is geen quizbord.
- Catalogus-dekking: 4 topics; andere expliciete onderwerpen
  → AI of clarify.
- EN-teksten voor scene-titels ontbreken (NL-only content).
- Handmatige owner-acceptatie van de preview loopt NU — het
  eindoordeel over "begrijpelijk/attraktief" is pas definitief
  na de owner's eigen test.

## 10. Aanbevelingen volgende stap

1. **Owner test de live preview** — scene-chips, opdracht,
   sliders; rapporteer wat onduidelijk is.
2. Op basis van feedback: eventueel hoekbogen voor gelijke
   hoeken (Scène B), expliciete "ne-denk"-tekens per scène,
   of scene-nav doorvoeren naar het Whiteboard-object.
3. Catalogus uitbreiden (lineaire functies is de logische
   kandidaat voor de eerste expandie).
4. Fase 2 (uitgebreide animatie-interactie) pas starten na
   owner-acceptatie van fase 1.

## 11. Eindoordeel

**GO WITH LIMITATIONS.**

MarwanAI kan aantoonbaar een wiskundige animatie ontwerpen
die technisch werkt (175+53+13+25 tests + 3/3 JS-harness),
wiskundig klopt (afgeleide params, verhoudingen, miss→0),
visueel begrijpelijk is (scene-balk, colors per
correspondentie) en een leerling stap voor stap helpt —
mits de owner de live preview bevestigt. De grootste open
punten: handmatige acceptatie, catalogus-dekking (4 topics),
AI-specs zonder scene-structuur, en scene-nav buiten de
preview.