# WP-U-5G — Teaching Library Focus Pane Integration

**Date:** 2026-12-13 · **Status:** implemented, tested, uncommitted ·
**Verdict:** complete per WP-U-5F evaluation (GO WITH LIMITATIONS —
all in-scope items delivered)

Teaching Library is now the third pane-capable app (after Notes
WP-U-5A/5B and Lesson Planner WP-U-5D/5E). The standalone window path
is unchanged; the Focus Pane is an additional presentation surface on
the same `library.json` store.

## 1. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `apps/teaching_library.py` | Volledige pane-ready rewrite (412 ln): `container=`/`compact=` params, `resolve()` theme-shadowing, `winfo_toplevel()` dialog-parents, compacte 2-rij headers, path-keyed reload-before-write reconcile, `_surface_reload`, window→pane ⧉-knop, `CAT_ALL`-sentinel |
| `core/app_navigation.py` | Route `"Teaching Library"`: `window_key="LES MATERIAAL"`, `pane_supported=True` (untargeted only — geen deep-link kinds) |
| `ui/focus_pane.py` | `_build_teaching_library` + `_BUILDERS`/`_TITLES` entries |
| `locales/en.json`, `locales/nl.json` | +`teaching_library.conflict_body` (en+nl); catalogs now **2895 keys each**, parity intact. Working-tree diff vs HEAD =exactly +15 keys/file: conflict_body + 14 `whiteboard.geo.*` (parallel user WIP, preserved untouched) |
| `test/test_teaching_library_pane.py` | **Nieuw** — 26 headless tests |
| `test/test_focus_pane_notes.py` | 2 stale assertions bijgewerkt (TL was hardcoded als niet-pane-capable) |

Geen andere bestanden aangeraakt. Gebruiker-WIP (GeoGebra/whiteboard,
i18n-restauratie) onaangeroerd.

## 2. Implementatie per WP-eis

- **`container=`/`compact=`:** `open_teaching_library(app, *,
  container=None, compact=None)` — pane modus bouwt in de host-frame:
  geen toplevel, geen `register_window`, geen window-chrome.
  `compact` default = pane mode; window krijgt de klassieke layout.
- **Compacte header:** pane = 2 rijen (rij1: search + "+ Materiaal";
  rij2: categorie-menu ~110px + fav-checkbox + "+ Categorie").
  Window = origineleSingle-rij layout behouden.
- **Thema:** alle surface/text/border-constanten via `resolve()`
  geshadowed (dark identiek aan legacy, light = shared light ramp).
  `ACCENT`/status-kleuren theme-onafhankelijk.
- **Dialogen:** `top = w.winfo_toplevel()` — `filedialog`,
  `messagebox.*`, edit-`CTkToplevel` + `transient` en `CTkInputDialog`
  valen nu correct binnen het pane-venster.
- **Opslag/reconcile:** elke write (`toggle_favorite`,
  `remove_record`, `edit_record.save`, `add_material`) gaat via
  `_commit()`: frische `read_json` → reconcile → `write_json` →
  `records[:] = disk` → `render()`. Identiteit = `_fingerprint()`:
  `("path", path)` als path bestaat (nooit bewerkbaar), anders
  `("namecat", name, category)` voor legacy/pathloze records.
  `add_material` is append-only (altijd conflict-vrij).
- **Conflict:** `LibraryConflict("record_missing")` → `_on_conflict()`:
  resync vanaf disk + `render()` + `messagebox` met
  `teaching_library.conflict_body`. Geen silent dataverlies.
- **Geen `_pane_flush`:** de app heeft geen dirty-state/autosave —
  alle mutaties persisteren direct. FocusPane's `getattr`-optie dekt
  dit. `_surface_reload` herlaadt records en rendert opnieuw
  (view-state zoals zoekterm/filter blijft — evaluatie-documenteerde
  afwijking van "reset", beter UX).
- **Navigatie:** `activate_app(..., surface="pane")` → `pane.show()`
  → builder → `open_teaching_library(container=host)`. Pane→window via
  pane-chrome ↗ (`_open_in_window` → `activate_app` window-pad).
  Window→pane via ⧉-knop in title_bar (alleen window-modus, alleen
  als `app.desktop.focus_pane` bestaat). `record_recent` loopt via
  het generieke activate_app-pad. `register_window(w, "LES
  MATERIAAL")` dekt window-reuse voor pre-tagging-vensters.
- **Categoriefilterbug (§5):** `state["category"]` gebruikt nu de
  sentinel `CAT_ALL = "__all__""` — taal-onafhankelijk. De OptionMenu
  toont `tr("tl.cat_all")` ("All"/"Alle") als display-label;
  `_cat_select` mapt label→sentinel of raw categorie-naam. Filter
  vergelijkt tegen raw data (`record["category"] or "Overig"`),
  nooit tegen vertaalde tekst. Bug is structureel opgelost, NL+EN
  getest.

## 3. Testresultaten

| Suite | Resultaat |
|---|---|
| `test/test_teaching_library_pane.py` (nieuw) | **26/26 PASS** — fingerprints, reconcile toggle/remove/edit, conflicts, sentinel, builder-contract, route/registry, commit-flow |
| Real-Tk smoke (NL, dark) | **18/18 PASS** — pane activatie, beide records, categoriefilter NL, cross-surface toggle met preserved window-add, `_surface_reload`, pane→window, window→pane-knop, window-reuse |
| Real-Tk smoke (EN, light) | **18/18 PASS** — idem, EN labels ("All", "OPEN") |
| `test/` volledige suite | **368/368 PASS** (14.2s) |
| Aangepaste stale tests | `test_focus_pane_notes.py` 2 assertions (TL was hardcoded niet-pane-capable) |

Coverage highlights: reload-before-write is op store-niveau
getest (concurrent add + toggle → beide records blijven, favorite
geflipt); filter is in beide talen via de echte OptionMenu-command
pad getest; light theme buildt zonder errors en `resolve()` levert
de light ramp.

## 4. Bekende beperkingen & resterende aandachtspunten

- **Hardcoded literals (pre-existing, niet door deze WP
  geïntroduceerd):** "+ Materiaal"/"+ Categorie"-knoppen,
  "Bibliotheek"-sectionlabel en "Nieuw…"/DEFAULT_CATEGORIES zijn
  Nederlandstalige data/labels — in EN-mode zichtbaar Nederlands.
  Evaluatie-documenteerd; verdient een kleine follow-up-i18n-WP.
- **Custom categorieën** blijven session-gderived van records
  (`categories` bij build-time opgebouwd); een lege custom categorie
  verdwijnt bij heropenen — pre-existing, documenteer.
- **`add_material` dedupliceert niet** — hetzelfde pad kan dubbel;
  reconcile is er expliciet op berekend (eerste match).
- **`_surface_reload` behoudt view-state** (zoekterm, categorie,
  fav-filter) — bewust beter dan evaluatie-assumptie; records zelf
  zijn frisch.
- **View-state bij pane-rebuild** (app-wissel) reset volledig —
  FocusPane-contract.
- **`CTkInputDialog`** kan niet geparent worden — verschijnt root-
  transient (cosmetisch, pre-existing).
- **Deep links:** Teaching Library heeft geen `kind`/`target_id`-
  semantiek (search-resultaten openen ofwel bestand direct, ofwel
  app unargeted) — route is untargeted-only, consistent.

## 5. Git & WIP

HEAD `6679d38` (na i18n-commits `a8112f2`+`6679d38`),
`origin/main` `7eedca7`. Geen commits/staging/push in deze WP.
Alle ~680 WIP-items behouden; GeoGebra/whiteboard- en parallelle
i18n-WIP onaangeroerd. `locales/*.json` : alleen de
`conflict_body`-key (vervalt onder de i18n-restauratiecommit die
die keys coordineren moet — zie I18N_COMMIT_01 rapport).

## 6. Advies voor de volgende stap

1. **Owner review** van deze WP + i18n-follow-up voor de
   hardcoded TL-literals ("+ Materiaal", "Bibliotheek", "Nieuw…").
2. **Commit-WP** voor Unified Experience U-1a→U-5G (gecumulative,
   crafted-patch staging vereist — greatest debt in repo).
3. Resterende pane-kandidaten per WP-U-4: Math Toolbox (φ-B),
   Hybrid (Classroom Timer, Calendar); Dedicated blijven dedicated
   (D1).
