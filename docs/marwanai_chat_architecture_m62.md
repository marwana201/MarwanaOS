# M6-2 — MarwanaChat Architecture Decomposition

**Status: GO**
**Datum:** 2026-07-24 · **Machine:** Samsung Galaxy Book4 Edge (ARM64)

---

## 1. Samenvatting

`apps/marwana_chat.py` is gecontroleerd gemodulariseerd van
**4.307 → 807 regels** (−82%). De 109 methoden van `MarwanaChat`
zijn verdeeld over 11 thematische mixin-modules in
`apps/marwana_chat_parts/`; de ~650 regels module-niveau
constanten en pure weergavemodelfuncties zijn verplaatst naar
`ui/chat_display.py`. Alle methoden zijn **byte-voor-byte
verplaatst** — geen gedragswijziging, geen API-wijziging.

```
apps/marwana_chat.py            807 r  — UI-skelet: __init__, _build,
                                        thema/config, shortcuts,
                                        runtime, diagnostics, settings,
                                        close, open_marwana_chat
apps/marwana_chat_parts/                — 11 mixins (totaal ~3.300 r)
ui/chat_display.py              665 r  — constanten + purity display-model
```

## 2. Oorspronkelijke architectuur (audit)

De monoliet bevatte 6 verantwoordelijkheidsgroepen:

| Groep | Omvang (origineel) |
|---|---|
| Module-niveau constanten + quality display-model | ~650 r |
| UI-build, thema, settings, shortcuts, close | ~800 r |
| Conversatie-engine (send/poll/finish/stream) | ~900 r |
| Sessiebeheer (lijst, menu's, import/export) | ~430 r |
| Provider/selectie/consent (G3) | ~300 r |
| Lesworkflow (G4.7.5) + tool-confirmatie | ~240 r |
| Kwaliteitscontrole (G4.x quality) | ~290 r |
| Overig UI (dialogs, transcript, commands, …) | ~700 r |

Externe interface was klein en gemeten: `MarwanaChat`,
`open_marwana_chat`, en ~15 module-namen (`THEMES`,
`_quality_report_model`, `_read_text_file`, …) gebruikt door
settings, marwana_ai, app_registry en tests.

## 3. Doelarchitectuur

Mixin-patroon (bewezen tkinter-pragmatiek):methoden behouden
`self.*`-toegang tot alle widgets/state; `MarwanaChat` erft de
mixins — **identieke runtime-structuur, andere bestandsindeling**.
Geen abstractielagen, geen delegates, geen circulaire imports
(parts importeren alleen `ui.chat_display` + core/ui-bibliotheken;
`marwana_chat` importeert de mixins).

| Module | Verantwoordelijkheid |
|---|---|
| `transcript.py` | transcript-zoeken, antwoord kopiëren/exporteren als studie-/PDF-materiaal |
| `sessions.py` | sessielijst, contextmenu, sorteren, archief, bulk, import/export, chatmenu |
| `attachments.py` | bestands-/afbeeldingsbijlagen, attachment-context, retrieval |
| `dialogs.py` | emoji-picker, wiskunde-invoerdialoog |
| `conversation.py` | send/poll/stream/finish/stop, local responses, stream-tail |
| `lesson_flow.py` | G4.7.5 lesworkflow-stappen + tool-confirmatie |
| `memory.py` | autotitel, contextcompactie, wait-idle |
| `providers.py` | G3 provider-/modelselectie, consent, badge, `_work_provider` |
| `commands.py` | regenereren, templates, slash-commando's, follow-ups |
| `reactions.py` | antwoordvarianten, reactie-emoji's |
| `quality.py` | quality-check worker, metadata, rapportweergave |
| `ui/chat_display.py` | constanten, NL-labels, pure quality-report-modelfuncties |

## 4. Migratieplan & uitgevoerde stappen

1. **Module-niveau** → `ui/chat_display.py` (Ast-gebaseerde
   extractie; compat-imports in `marwana_chat` behouden
   `mc.THEMES`, `mc._quality_report_model`, …).
2. **Per mixin** één stap: quality → lesson_flow → providers →
   sessions → attachments → dialogs → transcript → commands →
   reactions → memory → conversation. Na élke stap: AST-parse +
   import-check + relevante tests.
3. **Incident & herstel (eerlijk gerapporteerd):** bij de
   quality-stap had de extractie-helper een off-by-one in de
   trivia-scan (`i = first - 1` i.p.v. `first - 2`) — alleen
   func-bodies waren verplaatst, def-regels bleven verweesd
   achter. Hersteld door de 6 methods + `_QUALITY_COMPACT_NL`
   uit HEAD te herleiden (de regio was identiek aan HEAD) en de
   helper te corrigeren. Geen functionele schade; alle tests
   daarna groen.
4. **Structurele regressietest** `tools/test_chat_modular_m62.py`
   (8 tests): methodenaantal 109_exact, geen duplicaten, public
   surface intact, geen Tk in chat_display, geen circulaire
   imports, self-conventie — vastgelegd in de manifest
   (`chat`-categorie).

## 5. Compatibiliteitsinterfaces

- `apps.marwana_chat` blijft dé module: `MarwanaChat`,
  `open_marwana_chat`, alle constante- en helpernamen
  (via expliciete re-import uit `ui.chat_display`).
- `MarwanaChat.__mro__` bevat alle 11 mixins; elke methode is via
  `self` bereikbaar — tests en GUI-drivers ongewijzigd.
- Geen compat-wrappers nodig; geen API-contract verbroken.

## 6. Testresultaten

| Suite | Resultaat |
|---|---|
| `tools/test_chat_modular_m62.py` (nieuw) | **8/8 PASS** |
| `run_ai_tests.py --all` | **43/43 PASS** (waaronder M6-3 eval + fallback) |
| `run_ai_tests.py --category chat` | 8/8 bestanden PASS |
| quality_pipeline (6 script-suites) | 19+26+50+24+28+35 tests PASS |
| `test_chat_providers_g35` | 43 PASS |
| `test_live_progress_g25` | 10 PASS |
| `test_chat_vision_g23`, `test_vision_g36`, `test_design_tokens`, `test_chat_expansion`, `test_chat_qa`, `test_session_ui`, `test_task_metadata_ui`, `test_pipeline_integration` | allen PASS |

M6-3 evaluatiesuite (`test_ai_eval_m63`): offline suite PASS,
0 foutieve VERIFIED — identiek aan pre-M6-2.

## 7. GUI-acceptatie (echte machine, echte Ollama)

`tools/_tmp_m63_gui.py` — echte `MarwanaChat`-window, sandboxed
local_only config, **Balanced+ Mode geforceerd** (Potato Mode's
0.5b-model is didactisch zwak — M6-3-bevinding, niet M6-2):

| # | Controle | Resultaat |
|---|---|---|
| A | sandbox-config local_only | PASS |
| B | wiskundevraag → streaming-antwoord | PASS |
| C | Math Verifier-diagnostiek | PASS ("Math Verifier: UNSUPPORTED") |
| D | misconceptie 1/2+1/3=2/5 | **PASS** — "De leerling heeft een wiskundige fout gemaakt…" |
| E | annuleren | PASS — geen half antwoord opgeslagen |

**5/5 PASS.** Eerdere runs met auto-geselecteerde Potato Mode
serveerden ter vergelijking: pipeline correct, antwoordkwaliteit
model-afhankelijk (bestaand M6-3-befund, niet meegenomen als
M6-2-regressie).

Lesworkflow/Whiteboard-dekking blijft gedekt door de G4.7.x
GUI-suites (`_tmp_g474/475/476_gui.py`, IPC-niveau) — dieurface is
ongewijzigd omdat `lesson_flow.py` de methods verbatim bevat.

## 8. Prestatie

- Importtijd `apps.marwana_chat`: **0,27 s** (modulair) vs
  0,33 s bij de HEAD-monoliet — geen regressie ( is
  ruido-niveau; mixin-imports zijn even cheap).
- Geen runtime-overhead: mixins zijn gewone Python-classes;
  methode-resolutie identiek.
- Geen dubbele code: extractie was verplaatsing, geen kopie
  (109 methods exact één keer aanwezig — AST-geverifieerd).

## 9. Gewijzigde/nieuwe bestanden

**Nieuw:**
- `ui/chat_display.py` (665 r)
- `apps/marwana_chat_parts/` — `__init__.py` + 11 mixin-modules
- `tools/test_chat_modular_m62.py`

**Gewijzigd:**
- `apps/marwana_chat.py` 4.307 → 807 r
- `tools/ai_test_manifest.json` — `test_chat_modular_m62` in
  `chat`-categorie

**Verwijderd:** `tools/_tmp_m62_extract.py` (eenmalig
migratie-instrument, na correctie niet langer nodig).

## 10. Resterende technische schuld

1. Mixins delen `self.*` met de UI — de grense tussen "UI" en
   "logica" is per mixin niet fysiek afgedwongen; toekomstige
   extractie naar `core/` vereist dependency-injectie van
   widgets/callbacks (bewuste next step, niet in scope).
2. `_open_settings` (~160 r) en `_build` (~250 r) in main zijn de
   grootste resterende brokken — phù hợp voor een eventuele
   M6-x UI-fase.
3. Diverse mixins importeren bibliotheken die slechts een deel
   gebruiken (erfgoed van het gedeelde import-blok) — cosmetisch.
4. De-display-model in `chat_display.py` is nog "dumb data" —
   engine-side kwaliteitsgeneratie blijft in core (bevroren).

## 11. Eindoordeel: **GO**

- `marwana_chat.py`: 4.307 → **807 regels** (richtdoel <2.500
  ruimschoots gehaald).
- 109/109 methods behouden, 0 duplicaten, public surface intact.
- Alle G3/G4/G4.7/M6-1/M6-3-contracten onaangeroerd — methods
  verbatim verplaatst; Quality Engine onaangetast.
- 43/43 AI-tests + volledige quality_pipeline + GUI 5/5.
- Toekomstige wijzigingen zijn per domein testbaar
  (mixin-module = testgrens).

**Stop:** M6-2 afgerond. Wacht op expliciete goedkeuring voor
M6-4 of B6-x.
