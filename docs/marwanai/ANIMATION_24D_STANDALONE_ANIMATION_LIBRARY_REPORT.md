# ANIMATION_24D — Standalone Animation Library & Whiteboard Insertion

**Status: GO.**

## 1. Architectuur

Drie formeel gescheiden niveaus, zoals gevorderd:

1. **Bibliotheekbron** — `core/animation_library.py`: JSON-store `AI_LAB_DIR/animation_library.json`. Record per animatie: `{id, name, topic, spec, created, updated, version}`. De `spec` is de volledige gevalideerde `MarwanaMathAnimation`-spec (parameters, scenes, timeline, presentatiemomenten, interacties) — geen screenshot/video. Writes gaan via `validate_or_raise`; ongeldig spec wordt geweigerd.
2. **Ingevoegd object** — `MarwanaMathAnimation` in `extensions.math.objects` met `props.spec` als **snapshot** (gedupliceerde spec). Geen live link.
3. **Lesanimatie** — ongewijzigd onderdeel van `DesignedLesson` (WP-24C).

**Snapshot-keuze (gedocumenteerd):** invoeging kopieert de spec in het object. Voor- en nadelen:
- ✅ Object overleeft hernoemen/verwijderen van de bron; geen dangling references; previsie/rollback/onafhankelijkheid per object Alaartousand.
- ✅ Consistent met bestaande document-persistentie (spec in props, host-restart-proof).
- ⚠️ Latere bibliotheek-edits plantaard niet in bestaande objecten — docente kan object opnieuw invoegen of spec per object bewerken. Voorspelbaar en veilig; een live-link variant is eenmogelijke WP-24E maar riskeert breuk bij bron-verwijdering.

## 2. Opslag & bibliotheekfunctionaliteit

- Opslaan: chat-commando **"sla animatie op"** (`_ANIM_SAVE_RE` + `_animation_save` in `chat_engine`) — slaat `wf.build.spec` op met titel/onderwerp; de flow blijft open (preview/placeren/annuleren blijven mogelijk). i18n-key `marwanai.engine.anim_saved` (nl/en).
- Bibliotheek-API: `list_entries` (metadata-only, nieuwste eerst), `get` (volledige spec), `save` (create/update), `rename`, `delete`. Thread-safe met atomic write.
- Whiteboard-toegang: `GET /__wb_animlib` (lijst) en `?id=…` (volledige entry) in `whiteboard_window.py` — read-only, localhost, zelfde contract als andere `/__wb_*` endpoints.

## 3. Whiteboard-invoegworkflow

- Toolbar-knop **"Animatie"** (`#tb-animlib`) → popover met bibliotheekitems (naam + onderwerp). Lege staat heeft een eerlijke hint.
- Klik → `_insertLibraryAnimation(id)` → fetch spec → `insertExternal([{kind:'animation', x:48, y:120, w:560, h:340, spec}])` op de **actieve pagina** — zelfde conversie/commit-pad als les-items (`_convertExternalItems` → `createAnimationObject`), eigen object-ID, correct document + pagina.
- Daarna contextmenu → **"Animatie presenteren"** → volledige WP-24B-preview (ongewijzigd).

## 4. WebView2-bewijs (echte host :47832)

| Test | Resultaat |
|---|---|
| `al.save` + `list_entries` + `get` (spec 3 interacties) | PASS |
| rename/delete | PASS |
| `GET /__wb_animlib` + `?id=` | PASS |
| `_insertLibraryAnimation` → object met `props.spec` (fmt MarwanaMathAnimation) | PASS — `ins:1`, snapshot-spec volledig |
| `presentAnimation` op ingevoegd object | PASS — embed init, dur 12000 ms |
| **Bronanimatie verwijderen → objecten blijven** | PASS — 2 animatie-objecten intact na `al.delete` |
| Snapshot-onafhankelijkheid (caller-mutatie na save) | PASS (unittest) |

## 5. Tests

- `tools/test_animation_library_24d.py` (nieuw): **6/6 PASS**
- pytest-regressie 24a+24c+24d: **35/35 PASS**
- Bestaande suites onaangeroerd: preview-runtime, interacties, Teacher-Led, lesgeneratie, dia-isolatie.

## 6. Resterende beperkingen

1. Geen bewerk-UI voor bibliotheekitems (hernoemen/verwijderen kan alleen via API/chat-laag; whiteboard toont read-only lijst). WP-24E-kandidaat.
2. Geen "opslaan"-knop in de preview-pagina zelf — opslaan loopt via chat-commando in de flow.
3. Meerdere documenten/dia's: architectonisch gedekt (insert op active page, snapshot per object); live-tested op één document, twee objecten op pagina's.
4. Chat-save is alleen beschikbaar binnen een open animatie-flow (na "preview"/build) — geen standalone editor.

## 7. Eindoordeel

**GO.** Een docente kan een animatie maken, "sla animatie op" typen, de animatie later via Whiteboard → Animatie op iedere dia invoegen, en volledig presenteren — onafhankelijk van lessen en van de bibliotheekbron (snapshot-model).

## 8. Roadmap-vervolg (WP-24D §10)

De roadmap staat nu op: geaccepteerde preview (fase 2) → lesgeneratie (24A-C) → **animatiebibliotheek (24D)**. Logische volgende fase: **WP-24E — bibliotheekbeheer in de UI** (hernoemen/verwijderen/onderwerp-filteren in de whiteboard-popover of een MarwanAI-paneel) plus optioneel een "opslaan"-knop in de preview-chrome. Wacht op owner acceptance voor start.
