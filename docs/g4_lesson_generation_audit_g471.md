# G4.7.1 — Audit: Whiteboard Lesson Generation

**Status:** AUDIT ONLY — geen productiecode gewijzigd.
**Datum:** 2026-12-02 · **Machine:** Samsung Galaxy Book4 Edge (ARM64, Win11)

---

## 1. Bestaande functionaliteit (feitelijk geverifieerd)

### 1.1 Whiteboard-3.0 architectuur
- **Host**: `apps/whiteboard_window.py` — pywebview-venster in eigen proces, static server + 3 IPC-endpoints:
  - `GET /__wb_pending` — insert-queue ophalen én legen (webapp pollt ~800ms)
  - `POST /__wb_insert` — neutrale items-array → queue
  - `POST /__wb_show` — hidden venster tonen/maximaliseren
- **Webapp**: `whiteboard/app/src/` — vanilla JS, Quickdraw + wiskunde-objecten.
  - `document.js` (322 regels): `WhiteboardDocument` met `pages[]`, `Page` met Quickdraw-store, backgrounds, formats, page_name. Helpers: `addPage`, `duplicatePage`, `renamePage`, `removePage`, `movePage`, `duplicateDocument`.
  - `lesson.js` (44 regels): `cloneDocumentForLesson` — geïsoleerde werkkopie met eigen `document_id` (`les-…`), bounce-bestendige pagina-id's. **Lesmodus bestaat al** (bedoeld voor "les geven op kopie").
  - `persistence.js`: `WebStorageBackend` (localStorage, multi-document, `currentId`) + `DocumentStore`. Documenten = `.mwbd`.
  - `archive.js` (479 regels): `.mwbd` = ZIP (store-only) + JSON-document + optionele afbeeldingen. **Import bestaat in de UI** ("Document importeren (.mwbd)…").
  - `history.js` + QD undo/redo + `_mathHistory` + `_uniHist` — `insertExternal` commit als één undobare transactie mét rollback.
  - `main.js` `insertExternal()` (regel 1583–~1720): valide kinds = `text`, `formula` (LaTeX/MathLive), `expressie`, `function`, `segment`, `circle`, `triangle`, `polygon`, `point`, `ellipse`. Auto-enabling van math-laag, atomische commit, rollback bij fout.

### 1.2 Python-kant
- `apps/whiteboard.py`: `open_whiteboard(objects=[...])` — post items + show. **Éénrichtingsverkeer; geen read-back.**
- `core/whiteboard_bridge.py`: `document_to_items()` — zet een Math-Studio-document om in neutrale items met verticale layout (title/subtitle/blocks/answers). `_figure_items` voor rechthoek/driehoek/cirkel/cubus.
- `core/math_visualizer.py` (1753 regels): grafieken (line/bar/histogram/boxplot), meetkunde (driehoek, polygon), `to_whiteboard_items()`Conversie. `math_step_verifier.py`, `math_intelligence.py` (MathResponsePlan).
- `core/ai_tools/` (G4.6): registry/policy/executor/orchestrator/catalog/chat_bridge — 20 tools, whiteboard.* = 5 tools (`get_status`, `get_document_summary`, `create_document`, `add_visualization`, `add_math_expression`).
- `apps/lesson_planner.py`, `core/lesson_controller/` (context, recommendations, transitions, profiles) — didactische intelligentie/laag.
- `core/teacher_intel.py`, `difficulty_estimator.py`, `task_understanding.py`, `context_intelligence.py`.

## 2. Ontbrekende functionaliteit

| # | Gat | Impact |
|---|-----|--------|
| G1 | **Geen multi-page IPC** — insert landt altijd op `this.active`; er is geen `new_page`/`goto_page`-item of endpoint | Blokkeert elke les >1 pagina |
| G2 | **Geen read-back** — `get_document_summary` kan webapp-state niet uitlezen (alleen host-status) | "Voeg pagina toe aan bestaande les"/"maak eenvoudiger" kan niet verifiëren |
| G3 | **Geen document-spec import via IPC** — `.mwbd`-import is UI-only (file picker); geen Python-writer voor `.mwbd` | Alternatief leverkanaal voor complete lessen vereist óf JS-import óf Python-`.mwbd`-writer |
| G4 | **Geen lesson generator** — geen module die didactische structuur → whiteboard-spec vertaalt | Het eigenlijke G4.7.1-product |
| G5 | Geen item-kind voor geneste structuren (sectie/titel-hiërarchie) — alleen platte text/formula/function | Layout isPossible maar primitiever dan lestructuur |
| G6 | Geen page-targeting in `insertExternal` (items hebben x,y maar geen page_id) | G1's uitingsvorm |

**Deels aanwezig:** paginamodel (G1 deels — model ja, IPC nee), lesconcept (`lesson.js` kopieert docs maar bouwt geen lessen), didactische context (lesson_controller), wiskundige content (visualizer/verifier), preview-mogelijkheid (chat kan tekst/structuur tonen).

## 3. Architectuurvoorstel

```
lesopdracht (chat)
   │
   ▼
core/lesson_generator.py  (NIEUW — Lesson Planner)
   │  LessonPlan: titel, leerdoelen, secties[], niveau, tijdsindeling
   ▼
core/lesson_content.py    (NIEUW of deel van generator)
   │  per sectie: text/formula/function/figure specs
   │  math_intelligence + math_step_verifier voor correctheid
   ▼
core/lesson_whiteboard.py (NIEUW — Document Builder)
   │  LessonDocument spec: [{page_name, items[]}]
   │  hergebruikt whiteboard_bridge-layout-logica per pagina
   ▼
WHITEBOARD IPC (UITBREIDING — vereist, G1/G6)
   POST /__wb_lesson  →  webapp: nieuwe les-pagina's of nieuwe doc
   GET  /__wb_state   →  read-back voor summary/controle (G2)
   ▼
whiteboard/app/src/main.js — insertLesson()/insertExternal-extensie
   │  gebruikt bestaande addPage(), insertExternal-items, DocumentStore.save
   ▼
les staat als bewerkbaar document in de whiteboard-bibliotheek
```

**Kernbeslissingen:**
1. **Les als nieuw document, niet als mutatie van het actieve** — consequent met `lesson.js`-filosofie en G4.6-regel "geen automatische overschrijving". Bevestiging (level 2) dekt "nieuw document aanmaken"; "bestaande les wijzigen" is level 2+ en later fase.
2. **Één endpoint, geen chatty protocol**: `POST /__wb_lesson {title, pages:[{name, items:[...]}]}` — de webapp maakt pagina's + items in één commit, met undo per pagina of document-breed (Qd- en math-history veganDel_statement). Items blijven exact de bestaande neutrale kinds → `insertExternal`-logica hergebruiken.
3. **Read-back**: `GET /__wb_state` → `{document_id, name, pages:[{name, object_count}], active_page}` — maakt `whiteboard.get_document_summary` échte Functionaliteit en dehydratiecheck mogelijk.
4. **Geen Python `.mwbd`-writer** — de ZIP+JSON-spec is JS-side gedefinieerd; dupliceren in Python is riskant. IPC is het natte pad.

## 4. Voorgestelde toolcontracten (via bestaande registry/policy — geen bypass)

| tool_id | level | confirm | input → output |
|---|---|---|---|
| `lesson.plan` | 0 | nee | `{topic, level, duration_min?, goals?}` → `LessonPlan` (secties,Didactiek) — read-only |
| `lesson.preview` | 0 | nee | plan → menselijk leesbare pagina-overzichten (tekst) |
| `lesson.build_document` | 1 | nee* | plan → `LessonDocument`-spec (valideert wiskunde via verifier) |
| `whiteboard.add_lesson` | 2 | **ja** | spec → `{document_id, page_count, object_count}` — "maak nieuw lesdocument" |
| `whiteboard.add_pages` | 2 | **ja** | spec → pagina's toevoegen aan *huidig* document (scenario "extra pagina") |
| `whiteboard.get_document_state` | 0 | nee | → echte doc-state via `/__wb_state` (verbetert bestaande summary) |

\* build is pure data-transformatie; confirm zit op de muterende whiteboard-acties.

Chat-flow (bestaande `send()` + tool-bridge uitbreiden):
`lesson.plan` → `lesson.preview` (toont docent de opbouw) → gebruiker past aan → `lesson.build_document` → `whiteboard.add_lesson` → confirm-dialog (toont # pagina's/objecten) → executor → resultaat in chat.

## 5. Security- & privacyanalyse

- **Ongewijzigd G4.6-model**: alle whiteboard-mutaties level≥2 → ConfirmationBroker, single-use, args-gebonden. `lesson.plan/build` zijn level 0/1 (pure, geen side-effects).
- **Prompt injection**: lesinhoud is AI-gegenereerd maar landt als *data* in items; items hebben geen exec-pad. LaTeX in `formula`-items wordt door MathLive gerenderd — check XSS in latex-strings (MathLive escaped; verifieer bij implementatie).
- **Documentbescherming**: nieuwe lessen = nieuw document → bestaand doc kan niet overschreven worden. `add_pages` op bestaand doc = level 2 + undo-dekt (QD+math history).
- **Privacy**: lesgeneratie kan grotendeels lokaal (template+math-engines); LLM-gegenereerde.didactische tekst is optioneel via bestaande provider-gates — `local_only` mag nooit gedwongen worden tot cloud. Geen leerlinggegevens involved.
- **IPC-auth**: endpoints binden op 127.0.0.1, poort is ephemeral; POST-bodies zijn trusted-internal maar items worden gevalideerd in `insertExternal` (unknown kinds skipped). `/__wb_lesson` moet dezelfde strikte item-validatie hergebruiken.
- **Geen nieuwe shell/file/exec-paden** — builders produzeren alleen data.

## 6. UX-ontwerp

- Chat toont **les-preview** als genummerde paginalijst (titel + sectie per pagina) vóór bevestiging — docent ziet exact wat er komt.
- Bevestigingsdialog voor `whiteboard.add_lesson` toont: aantal pagina's, en per pagina, doel "nieuw document".
- Whiteboard gebruikt bestaande paginanamen (`Pagina 1`… of les-sectienamen), backgrounds/formats onaangeroerd.
- Les wordt direct bewerkbaar (alle objecten native: sleep/verplaats/wis — undo werkt).
- Consistent met "overzicht en eenvoud": preview is tekst-first; geen settings-_complexiteit.

## 7. Gefaseerde roadmap

| Fase | Inhoud | Acceptatie |
|---|---|---|
| **G4.7.2** | `lesson_generator.py`: LessonPlan-model + deterministische templates per niveau (vmbo/havo/vwo,Wndering) + sectiekeuze op basis van `difficulty_estimator`/`lesson_controller`-context. Geen whiteboard. | plan-structuur tests, didactische checklist |
| **G4.7.3** | `lesson_content.py`: secties → item-specs; math_visualizer/verifier integratie; preview in chat. | wiskundige correctheid op fixtures, preview-tekst |
| **G4.7.4** | Whiteboard-IPC: `/__wb_lesson` + `insertLesson()` in main.js + `GET /__wb_state`; python-side `lesson_whiteboard.py`-builder; tools `whiteboard.add_lesson`/`add_pages`/`get_document_state`. | webapp-test (JS), end-to-end insert, undo, .mwbd-save/heropen |
| **G4.7.5** | Chat-flow + confirm-dialog payload (pagina/object-tellingen) + announce in chat. | GUI-acceptatie (zelfde discipline als G4.6.6) |
| **G4.7.6** | Scenario's §5 (incl. "extra pagina", "eenvoudiger maken" — latter vereist G2 read-back + evt. doc-diff), hardening, docs, GO-beoordeling. | full regression + GUI |

## 8. Teststrategie

- **Unit**: LessonPlan-validatie, sectie-selectie per niveau, item-spec conversie, layout-overflow (pagina-hoogte), verifier-integratie.
- **Integratie**: builder→spec→(gemockte)IPC payload; policy-levels; ConfirmationBroker binding; orchestrator max-5-stappen voor plan→build→place.
- **Webapp (JS)**: `whiteboard/app/test/`-patroon (bestaande test.html/test.js) — `insertLesson` paginering, undo per pagina, document_id-isolatie.
- **GUI-acceptatie**: echte dialog + whiteboard-document met N pagina's, .mwbd export/import roundtrip.
- **Privacy**: local_only-runwithout cloud-calls (bestaande consent-tests).
- **Performance**: plan+build <100ms deterministisch; IPC-payload <1MB voor ~10 pagina's; webapp-render acceptance op Book4 Edge.

## 9. Risico's & afhankelijkheden

| Risico | Mitigatie |
|---|---|
| IPC-uitbreiding vereist webapp-wijziging (JS) — außerhalb Python-toolchain | main.js is klein en getest; `insertExternal`-patroon is sjabloon; risk laag maar reëel |
| Read-back (`/__wb_state`) exposest doc-inhoud via localhost — privacy | Alleen metadata (namen/counts), geen object-text; localhost-only |
| Didactische kwaliteit is template-gedreven, geen „echte" lesontwerper | LessonPlan is expliciet template+context; LLM-tekst optioneel achter privacy-gates |
| Undo-bereik: pagina's als één document-commit vs per-pagina | Spec: één commit per les; `add_pages` op bestaand doc = eigen undo-deelbaar |
| `x²`-achtige unicode-expressies in user-requests (gezien bij G4.6-test) | extractor normalisatie als aparte fix in G4.7.x |
| Scope creep naar "eenvoudiger maken" (doc-mutatie + didactiek) | Expliciet fase-6; vereist read-back én diff-logica |

## 10. Conclusie

**GO voor G4.7.2** (lesstructuur-module, geen whiteboard-wijziging). De kritieke pad-afhankelijkheid is de **whiteboard-IPC-extensie** (G1/G2) — zonder die is multi-page levering onmogelijk; die zit in G4.7.4 en is de grootste technically-riskante stap. Alles daarbuiten is LOW-risk deterministische Python + bestaande componenten.

**Wacht op expliciete goedkeuring voor G4.7.2.**
