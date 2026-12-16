# ANIMATION_24E — Library Management UI

**Eindoordeel: GO**

## Ontwerpkeuzes

- **Centraal punt blijft `core/animation_library.py`** — JSON-store met
  atomische writes (tmp + os.replace), `validate_or_raise` bij elke
  save, unieke `animlib_*`-IDs. Geen schema-wijziging; 100% compatibel
  met bestaande records.
- **Snapshot-model behouden** — elke beheeractie (hernoemen,
  verwijderen, preview, invoegen) raakt `props.spec` van ingevoegde
  objecten nooit. Verwijderen vereist inline bevestiging die dit
  expliciet vermeldt.
- **Geen native dialogs** — `window.prompt`/`confirm` werken niet
  betrouwbaar in WebView2; hernoimen en verwijderen zijn inline
  componenten in het popover (Enter/Esc/Annuleer ondersteund).
- **Zelfde preview-runtime** — "Voorbeeld" opent de WP-24B-overlay met
  de bibliotheekspec (`presentAnimation(null, spec)`); `o=null` pad
  slaat position-sync over. Geen tweede viewer.
- **Rustige UI** — popover onder de toolbar, zoekveld +
  onderwerp-dropdown, compacte rijen met 4 acties. Bestaande
  MarwanaOS-stijl (donker glas, accent #568DD1-context, Segoe UI).

## Gewijzigde/nieuwe files

- `apps/whiteboard_window.py` — `POST /__wb_animlib`
  (`{action: rename|delete, id, name}`); GET ongewijzigd.
- `whiteboard/app/src/main.js` — `_openAnimLibrary` herschreven als
  beheerinterface; nieuwe `_animLibAction`, `_animLibPreview`,
  `_animLibRenameRow`, `_animLibDeleteRow`, `_animLibRender`-logica;
  `presentAnimation(id, specOverride)` voor spec-only preview;
  `.animlib-row` / `.animlib-btns` classes; `_toast` voor feedback.
- `tools/_accept_24e.py` — GUI-acceptatiescript (11 checks).

## WebView2-resultaten (`tools/_accept_24e.py`, echte host)

| Check | Resultaat |
|---|---|
| Bibliotheek opent met items (3 seeds) | PASS |
| Zoeken op naam filtert | PASS |
| Topic-filter (algebra vs meetkunde) | PASS |
| Voorbeeld opent volledige preview-overlay + iframe | PASS |
| Preview sluit correct | PASS |
| Hernoemen inline (input + OK) | PASS |
| Verwijderen annuleren toont confirm, herstelt rij | PASS |
| Verwijderen bevestigen (2→1, "Middellijn demo" blijft) | PASS |
| Invoegen maakt object met `props.spec` | PASS |
| Geïntegreerde presentatie opent op ingevoegd object | PASS |
| Meerdere documenten | architectonisch gedekt (per-pagina snapshots); 24D-live bewezen |

Handmatig herbevestigd na test-timing-fout: UI-delete via "Ja,
verwijderen" → POST `{ok:true}` → rij verdwijnt, bestand geüpdatet.

## Opslagintegriteit

- POST alleen `rename`/`delete`; spec zelf nooit via endpoint
  muteerbaar (alleen `save()` via chat-engine, gevalideerd).
- MISLUKTE bewerking degradeert netjes (`{ok:false}`), bestaande
  data blijft staan (atomische writes).
- Meerdere items met zelfde onderwerpnaam: filter is exacte match op
  `topic`, geen uniciteitsvereiste — gedekt door testdata
  (2× meetkunde).

## Regressietests

- `pytest tools/test_animation_library_24d.py
  tools/test_math_lesson_24c.py` → **16/16 PASS**
- WP-24B/24B-FIX/24C functionaliteit onaangeroerd (preview-runtime,
  slide-isolatie, lesgeneratie).

## Resterende beperkingen

- Geen spec-bewerking na opslaan (read-only bibliotheekbron).
- Geen dubbele-animatie-vergelijking/thumbnail in de lijst.
- Beheer alleen in Whiteboard — MarwanAI zelf heeft nog geen
  bibliotheekscherm.
