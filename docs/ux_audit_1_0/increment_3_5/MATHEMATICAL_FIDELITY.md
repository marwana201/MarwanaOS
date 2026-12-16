# MATHEMATICAL_FIDELITY — Increment 3.5 Phase E

## Wat exact behouden blijft

| Inhoud | Pad | Fysieke betekenis |
|---|---|---|
| Pure-latex prompts/antwoorden | `_latex_only` → `{"kind":"formula","latex":…}` → MathLive-object | Exacte LaTeX-bron → native formule-weergave, geen tekst-afbeelding |
| Lineaire grafieken | `graph`-blok → `{"kind":"function","expr":"a*x+(b)","label":"y = …"}` + formula-label | Echte function-renderer; label en curve consistent (`_graph_expression`/`_graph_label` van zelfde slope/intercept) |
| Figuur-blokken | rectangle/triangle/circle/cuboid → polygon/triangle/circle/segment-items | Native vector-shapes op de whiteboard, geen screenshot |
| Algebra-oplossingen | `algebra_result_to_items` → solutions als formula-items (`\,`-gespaced), interval als text, stappen als text | Oplossing exact uit AlgebraEngine overgenomen |
| Punten/orientatie | Alle items in Quickdraw-pagina-coördinaten (y omlaag), layout deterministisch | Posities reproduceerbaar; `document_to_items` is deterministisch (getest: twee runs identiek) |

## Bewuste conversies met expliciete limieten

| Situatie | Gedrag | Zichtbaar voor docent? |
|---|---|---|
| Gemengde tekst+formule in één veld | Platte displaytekst (latex-inline NIET gerenderd) | Ja — preview toont "tekst", niet "formules" |
| Ongeldige grafiek-parameters | Placeholder "(grafiek kon niet worden over palabra worden overgezet)" | Ja — item zelf is de melding |
| Onbekende figure-strings | "Figuur: X"-caption zonder figuur-items | Ja — caption blijft |
| stats-tabellen | Platte tekstregels | Ja — preview toont "tekst" |
| include_answers=False | Antwoord/uitsleg/stappen ontbreken | Ja — absence is de keuze van de docent |

## Betrouwbaarheidstests (bestaand + nieuw)

- `test_math_whiteboard_roundtrip.py` (44): latex-puur vs gemengd,
  answers aan/uit, graph met ongeldige parameters, determinisme,
  document-non-mutatie, block-scope isolatie.
- `test_math_whiteboard_transfer_35.py` (16): normalisatie
  (clamp/NaN/pts/kinds-allowlist), paginering, validatie,
  preview-summary, deliver-wrapper.
- `test_math_content_model.py`, `test_math_formula.py`,
  `test_lesson_whiteboard_g474.py`: regressie van de onderliggende
  modellen en het les-IPC-pad.

## Wat NIET gepretendeerd wordt

- Geen "universële wiskundige conversie" — alleen de boring-gewijze
  item-soorten die de whiteboard native snapt.
- Geen editable-terugkoppeling: whiteboard-objecten zijn geen
  live-linked Math-Studio-blokken; latere studio-wijzigingen
 Appearance NIET retroactief.
- Geen matrix/symbolic-objecten — Math Studio produceert die
  content-types niet (BLOCK_TYPES: text/question/graph/geometry/
  stats/steps/hint).
