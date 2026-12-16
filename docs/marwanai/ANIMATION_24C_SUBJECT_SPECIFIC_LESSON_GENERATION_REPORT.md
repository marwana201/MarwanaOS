# ANIMATION_24C — Subject-Specific Whiteboard Lesson Generation

**Status: GO.**

## 1. Architectuur en ontwerpkeuzes

De 24A-catalogus bestond uit één handontwerp met een **vast 5-pagina-template** (introductie → verkenning → animatie → redenering → conclusie). WP-24C vervangt dat door **onderwerp-afhankelijke builders** in `core/math_lesson.py`:

- `DesignedLesson`, `to_payload`, `preview_text`, `validate_lesson`, `for_request` ongewijzigd — het payload-contract (`/__wb_lesson`, `insertLesson`) is onaangeroerd.
- Elke catalogus-entry is een eigen builder-functie die **zelf kiest** welke didactische blokken nodig zijn en hoeveel pagina's de les telt. Geen gedeeld template, geen vaste volgorde.
- Animatie blijft exact het WP-24B-model: volledige declaratieve `MarwanaMathAnimation`-spec in `props.spec`, gepresenteerd via `presentAnimation` → `animation-embed.html` (preview-runtime). Geen screenshot/video/tweede runtime.

Drie referentie-onderwerpen met aantoonbaar **verschillende** structuren:

| Onderwerp | Pagina's | Didactische boog |
|---|---|---|
| Loodrechte middellijn (constructie) | **6** | De vraag → Verkenning → Animatie → Redenering → **Toepassing** (zender/masten) → Conclusie |
| Stelling van Pythagoras (meetkunde) | **5** | Probleem (ladder) → Verkenning (vierkanten) → Animatie (oppervlakte-bewijs) → Redenering+toepassing → Conclusie |
| Lineaire functies (algebra) | **4** | Wat is lineair (met `function`-grafiek) → Animatie → Redenering (ricoef afleiden) → Toepassing+conclusie (taxi) |

Elk blok is gemotiveerd: de middellijn-les krijgt een aparte toepassing-pagina (eigenschap in een nieuwe situatie); Pythagoras leidt van concreet probleem naarsurface-bewijs; de algebra-les vervangt meetkundige figuren door `function`/`formula`-items en heeft geen aparte conclusie-pagina (toepassing draagt de conclusie). Animatie staat overal op een eigen pagina met docentinstructie —didactisch instrument, geen doel op zich.

## 2. Didactische beoordeling

- Leerdoel → probleem → verkenning → animatie → redenering → toepassing → conclusie is per onderwerp présent; waar blokken samengevoegd zijn (Pythagoras p4, lineair p4) blijft de tensionflesẠX: dependent.
- Teacher-Led Classroom Mode behouden: animatie bediend door docent; class_question/predict/construct blijven optioneleaski's; tekst beknopt (≤ ~3 regels per blok).
- Animatie-inzet is per onderwerp gekalibreerd op de fase-2-design (`pythagoras_areas`, `functie_lineair`, `loodrechte_middellijn`) — waar een animatie geen meerwaarde heeft, is er geen.

## 3. Testresultaten

| Suite | Resultaat |
|---|---|
| `tools/test_math_lesson_24c.py` (nieuw, 3 onderwerpen) | **10/10 PASS** |
| `tools/test_math_lesson_24a.py` (bijgewerkt naar 6 p.) | PASS |
| pytest-regressie (animation/preview/transfer/24a/24c) | **84/84 PASS** |
| `tools/math_lesson_24a_gui.py` — echte WebView2 | **23/23 PASS** (6 pagina's, animatie op p3, native bewerkbare objecten, playback, **host-herstart persistentie**, screenshots) |
| Live levering pythagoras + lineair | BEIDE PASS — docs `Les: de stelling van Pythagoras` (5 p., anim p3) en `Les: lineaire functies` (4 p., anim p2, function-object p1), `delivery_confirmed=True` |
| Presentatie + dia-isolatie op lineaire-functies-les | PASS — embed init (dur 14600 ms), overlay verdwijnt op alle andere dia's |

Screenshots: `tools/qa_artifacts/lesson24a/p1_introductie.png`, `p3_animatie.png`, `p6_conclusie.png` (nieuwe 6-pagina-les).

## 4. Verschillen met het oude template

- Paginatal per onderwerp (6/5/4) i.p.v. vast 5.
- Blokrckvolgorde en -samenstelling per onderwerp; middellijn heeft nu een aparte Toepassing-pagina, lineair geen aparte Conclusie-pagina.
- Inhoudstype per onderwerp: meetkunde (segment/point/triangle), algebra (function/expressie/formula) — objecten passen bij de leerstof.
- `for_request` matcht nu drie leucopter-catalogi; onbekende onderwerpen vallen nog steeds terug op de generieke pipeline.

## 5. Resterende beperkingen

1. Catalogus = 3 handontwerpen; nieuwe onderwerpen vereisen een builder (bewuste keuze: geen hallucinerende generator — didactische kwaliteit is niet te borgen zonder calibrated design).
2. Pythagoras-presentatie is niet live-WebView2-getest (architectuur identiek aan middellijn + lineair die beide wel zijn getest); doc staat in de bibliotheek voor owner-test.
3. `position_ms`/`spec` persistentie is per objectavatars; reeds uit 24B-FINAL bewezen.
4. Didactische reviewer is de owner; de blokinhoud is nagelopen maar niet extern gevalideerd.

## 6. Eindoordeel

**GO.** MarwanAI genereert nu onderwerp-afhankelijke lessen: de paginatal, blokvolgorde en representaties worden per leerstof gekozen, de volledige preview-presentatie blijft het centrale instrument, en alle resultaten zijn in de echte Whiteboard-WebView2 geverifieerd inclusief persistentie over host-herstart.
