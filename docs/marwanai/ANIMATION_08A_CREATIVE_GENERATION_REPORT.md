# WP-MARWANAI-ANIMATION-08A — Creative Generation, Didactisch Ontwerp & Animatiediversiteit

**Datum:** 2026-12-13 · **Status:** technisch PASS / owner-acceptatie OPEN (preview live)

## 1. Probleem-analyse (waarom altijd dezelfde animatie)

De pipeline had drie structurele gaten:

1. **Enkele deterministische builder** — `_BUILDERS` bevatte
   alleen `pythagoras`; élk herkend onderwerp → identieke spec.
2. **Geen concept-laag** — `build_spec` ging direct van topic-key
   naar builder/AI; er was geen didactisch ontwerp (leerdoel,
  .Verloop, interactie) vóór de spec.
3. **"Bedenk zelf …" → clarify-vraag** — zonder `over X`-topic
   gooide `extract_topic` `None` → `AnimationSpecError` →
   "Ik heb een onderwerp nodig". Precies het gedrag dat de
   owner afkeurde.

Bovendien: `preview_text` was een technische samenvatting
(objecten/duren) zonder het *verhaal* van de animatie.

## 2. Oplossing: didactische ontwerpCatalogus

Nieuw `core/math_animation_designs.py` — een registry van
**Designs**: elk met eigen entity-set, timeline-boog, parameters,
NL-pitch (`didactics.goal/arc/interactions`) en topic-routing.
Builders zijn deterministisch en gedraaid door
`validate_or_raise` — geen vrije JS/AI-code.

### Ontwerpen (allemaal echte, gevalideerde specs)

| Design | Inhoud | Interactie |
|---|---|---|
| `pythagoras_klassiek` | ANIMATION-05-spec: driehoek + 3 vierkanten + live formules | a/b-sliders, c afgeleid |
| `pythagoras_areas` | **Ander verloop:** c²-vierkant als doel eerst, gekleurde oppressive vullingen per vierkant, oppervlakte-arc | a/b-sliders |
| `gelijkvormig_driehoeken` | Grote + geschaalde kleine driehoek, ratio-labels a′/a=b′/b=c′/c=k | k/p/q-sliders |
| `oppervlakte_vs_omtrek` | Gevulde rechthoek; oppervlakte (kwadratisch) vs omtrek (lineair) | w/h-sliders, area/per-afgeleid |

Elke spec draagt `didactics` + `math.design` + `math.topic_nl` —
`preview_text` schrijft nu **Leerdoel / Verloop / Interactie** uit
die pitch (géén kale objectenaantallen als hoofdmoot).

## 3. Selectie-logica (`build_spec`)

1. `extract_topic` + `_topic_key` (ongewijzigd).
2. **`designs.choose_design`** — topic → kandidaat-designs;
   hash-spread + `variant`-rotatie bij 'andere/variant/opnieuw'.
3. `_BUILDERS` (legacy-fallback).
4. **Self-idea** (`_SELF_IDEA_RE`): `designs.self_concept` —
   leerjaar-context (`havo 3/vwo/vmbo/brugklas`) stuurt de
   keuze; zonder context deterministische rotatie over de
   self-idea-pool → opeenvolgende 'bedenk zelf' geeft
  -waarschijnlijk andere concepten.
5. AI-spec (bestaand pad) → eerlijke clarify (ongewijzigd).

`is_animation_request` accepteert self-idea-formuleringen
("bedenk zelf", "verzin", "verrassend", "creatief", "surprise
me") mits animatie-context (noun/hint/deictic/werkwoord/topic).

## 4. Preview/response-bugs

- **Los 'svg'**: een bare `preview`-commando zónder open
  animatie-flow viel door naar de provider → vrije model-output
  (svg/JSON-). Nu: `_BARE_PREVIEW_RE` exact-match → deterministische
  `anim_no_proposal`-melding (nl/en); longer zinnen blijven bij de
  provider. De echte preview-flow (proposal → `preview`) is
  ongewijzigd en getest (22/22 WebView2).
- LaTeX-modalfix en deduplicatiefix onaangeroerd.

## 5. Geteste variatie (echte runs)

| Verzoek | Ontwerp |
|---|---|
| "Maak eenanimatie over de stelling van Pythagoras" | `pythagoras_klassiek` |
| "… een ANDERE animatie over Pythagoras" | `pythagoras_areas` |
| "Bedenk zelf eenanimatie over iets wiskundigs" | rotatie over pool |
| "… voor havo 3 over functies" | `gelijkvormig_driehoeken` |
| "Bedenk zelf … voor vmbo over een perceel" | `oppervlakte_vs_omtrek` |
| "Laat mij zien wat je creatief kunt bedenken" | self_concept-keuze |

Getoonde preview-tekst (areas-design):
> Leerdoel: Zien dat de twee kleine vierkante samen precies even
> groot zijn als het vierkant op de schuine zijde.
> Verloop: driehoek → c² als doel → gekleurde oppervlaktevullingen
> → a²+b²=c² → formule.
> Interactie: sleep a of b — vlakken en labels herberekenen live.

## 6. Tests

| Laag | Resultaat |
|---|---|
| `test_math_animation_designs.py` (nieuw) | **9/9 PASS** — self-idea, rotatie, topic-routing, wiskundige correctheid (area=w·h, per=2(w+h)), validatie, bare-preview-regex |
| `test_marwanai_web_animation.py` | 20 PASS (incl. self-idea-request + bare-preview deterministisch) |
| Animatie/regressie-totaal | **162 PASS** |
| JS-harness (V8) | 3/3 PASS |
| Preview-QA echte WebView2 | Pythagoras **22/22**, gelijkvormig **10/10** (generiek pad) |
| Provider | ongewijzigd — designs zijn deterministisch; AI-pad onaangeroerd |

Extra fix unterwegs: `_patch_stagger` kon de timeline
niet-chronologisch maken → validator weigering; `patch_animation_spec`
sorteert nu stabiel op `at_ms` vóór validatie.

## 7. Gewijzigde bestanden

- `core/math_animation_designs.py` **(nieuw)** — catalogus + selectie.
- `core/math_animation_gen.py` — self-idea/variant-regexen,
  design-keuze in `build_spec`, `topic_nl`-titels,
  didactische `preview_text`, timeline-sort in patcher.
- `apps/marwanai_web/chat_engine.py` — `_BARE_PREVIEW_RE` +
  deterministisch no-proposal-antwoord.
- `apps/marwanai_web/accept_driver.py` — `MARWANAI_OWNER_REQUEST`.
- `locales/nl.json`, `locales/en.json` — `anim_no_proposal`.
- `tools/test_math_animation_designs.py` **(nieuw)**,
  `tools/test_marwanai_web_animation.py`, `tools/animation_preview_qa.py`.

## 8. Beperkingen (eerlijk)

- De catalogus dekt 4 designs; exotische onderwerpen vallen nog
  terug op AI-spec of clarify — dat is bewust (geen nep-resultaten).
- "bedenk zelf"-rotatie is deterministisch (seed+counter), geen
  ML-variatie;-owner kan met 'andere/variant' expliciet rotéren.
- De 'svg'-bug is afgedekt voor het bare-preview-geval;zou
  provider-output in andere contexts nog losse markup tonen, is
  dat provider-gedrag — geen enginebug.
- Visuele acceptatie van de nieuwe designs (colors/opbouw) is
  subjectief — owner's preview bepaalt.

## 9. Owner-preview

Live geopend via `tools/marwanai_owner_preview.py` met
`MARWANAI_OWNER_REQUEST` — de request asks MarwanAI om **zelf**
een animatie te bedenken (self-idea-pad + pitch in het
ANIMATIEVOORSTEL). In de chat kan de owner:

1. Het voorstel lezen (Leerdoel/Verloop/Interactie).
2. `preview` → afspelen, sliders uitproberen.
3. `ja` → Math Studio openen en aanpassen.
4. `Maak een andere animatie over hetzelfde onderwerp` → variant.
5. `Bedenk zelf eenanimatie` → volgende self-idea.
6. `zet in een nieuwe les` / `voeg toe aan de bestaande les` →
   Whiteboard (WP-08-pad,zie rapport 08).

**Stop: geen commit/push/tag/release — wacht op feedback.**
