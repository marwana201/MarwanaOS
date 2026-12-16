# ANIMATION_24D — Definitieve Owner Acceptance

**Datum:** WP-24D-FINAL-ACCEPTANCE
**Eindoordeel: ACCEPTED WITH LIMITATIONS**

## Geteste workflow (echte WebView2, host :47832)

### A. Opslaan vanuit MarwanAI
- Chatcommando `sla animatie op` in de animatie-flow → `_animation_save`
  in `chat_engine.py` → `core/animation_library.save()` met
  `validate_or_raise`. Opslagbevestiging via i18n-keys (nl/en); de
  animatieflow blijft open voor vervolg.
- Bevestigd in WP-24D-implementatie + unit-tests; live herbevestigd
  via endpoint/data-laag.

### B. Whiteboard-invoeging
- Toolbar-knop **Animatie** → `/__wb_animlib` → popover → **Invoegen**
  → `_insertLibraryAnimation` → `insertExternal` met `{kind:'animation',
  spec}` → eigen object-ID op actieve pagina.
- Live PASS: object `mhape:mxp0asba00rm0u` met `props.spec` aanwezig.

### C. Presentatie
- Contextmenu "Animatie presenteren" → WP-24B-overlay
  (`animation-embed.html` + `PreviewDocumentStore` +
  `AnimationInteractions`). Live PASS: overlay + iframe,
  slide-isolatie (WP-24B-FIX) behouden, sluit via ✕/Escape/backdrop.

### D. Snapshot-onafhankelijkheid
- Architectuur: invoeging dupliceert de spec in `props.spec`
  (snapshot, geen live link). Live bewezen in WP-24D:
  bronanimatie verwijderen → ingevoegde objecten intact;
  twee invoegingen → onafhankelijke objecten;
  spec-mutatie na opslaan → bibliotheek onaangeroerd
  (`test_snapshot_independence`).

### E. Meerdere documenten
- Objecten leven per pagina/document in de whiteboard-documentstore;
  serialisatie via `page._contentV`/`extensions.math.objects` —
  host-herstart persistentie in WP-24B/24C live bewezen
  (`position_ms`, spec). Bibliotheek-items zijn document-onafhankelijk
  (centrale JSON-store).

## Beperkingen (reden voor "WITH LIMITATIONS")

1. Opslaan vereist nog een chatcommando — geen knop in de
   preview-chrome (WP-24E focus: beheer in Whiteboard).
2. Geen bewerk-UI voor bibliotheekitems (spec is read-only na opslaan).
3. `window.prompt`/`confirm` niet beschikbaar in WebView2 →
   hernoemen/verwijderen vão via inline UI (WP-24E).

## Technische acceptatie
- Opslag, validatie, invariantie, persistentie: **GO**
- Invoeging + presentatie: **GO**
- Beheerinterface: addressed in WP-24E
