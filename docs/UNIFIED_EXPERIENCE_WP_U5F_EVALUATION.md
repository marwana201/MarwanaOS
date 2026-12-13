# WP-U-5F — Teaching Library Focus Pane Evaluation

**Date:** 2026-12-12 · **Status:** evaluation only — no code written · **Verdict: GO WITH LIMITATIONS**

Teaching Library is technically pane-suitable — it is the simplest app audited so far (227 lines, no autosave/threads/dirty-state, no WebView, no preview surface) — but it carries three pre-existing defects that must be fixed in the implementation WP, plus one cross-cutting i18n risk that is **currently breaking the app at HEAD**.

## 1. Architectuuraudit

`apps/teaching_library.py` (227 regels, single `CTkToplevel`, `register_window(window, "LES MATERIAAL")`):

- **Opslag:** `library.json` — list van `{name, path, category, favorite, notes}`. Geen IDs; records worden als dict-objecten in lambdas doorgegeven.
- **Writes:** `persist()` → synchron `write_json("library.json", records)` — **whole-list write** vanuit geheugen (zelfde clobbering-primitief als Lesson Planner pre-5D). Write-paden: `toggle_favorite`, `remove_record`, `edit_record.save`, `add_material`.
- **Lezen:** `read_json` eenmalig bij open; geen reload thereafter → pane↔window tonenander elkaars mutaties pas na heropenen.
- **UI:** title_bar + header (search, OptionMenu categorie, fav-only checkbox, "+Materiaal", "+Categorie") + één scrollbare records-lijst. Records = rijen met naam/meta + Open/Fav/Edit/Delete.
- **Dialogen:** `filedialog.askopenfilenames(parent=window)` (al gescoped), `messagebox.*(parent=window)`, `edit_record` → eigen `CTkToplevel(window)` + `transient(window)`, `CTkInputDialog` (geen parent-param — valt terug op root).
- **Bestanden openen:** `os.startfile(path)` → extern programma; geen preview/WebView in-app.
- **Deep links:** geen `kind`/`target_id`-semantiek; search-engine material-resultaten openen ofwel het bestand direct (`open_path`) of launchen de app **ongerefereerd**. Route ontbreekt in `_ROUTES` → default route (untargeted window-reuse via `_app_id`-tag).
- **Overige consumers van `library.json`:** `core/search_engine.py` (materialen zoeken), `apps/marwanai_web/chat_engine.py`, `apps/marwana_chat_parts/attachments.py` (beide read-only), `apps/teacher_workspace.py` (`open_teaching_library(app)` — signatuur-compatibel).
- **Thema:** design-constanten (`BG`, `PANEL`, …) als module-imports — **geen `resolve()`-shadowing** → light theme werken waarschijnlijk niet (zelfde defect als Notes pre-5B). Donker is de huidige referentie.
- **Keyboard/focus:** geen eigen keyboard-machinerie; search-entry Naturally. Geen autosave → geen dirty-state nodig.

## 2. Pane-geschiktheid

| Vereiste | Beoordeling |
|---|---|
| Bouw in `container=` | **Ja** — entire UI is frame-children; geen toplevel-afhankelijkheid behalve dialogen (fixbaar via `winfo_toplevel()`). |
| Compacte layout ~460px | **Met aanpassing** — header-rij is te vol (search + 150px OptionMenu + checkbox + 2 knoppen). Records-rijen passen (info expand + 4 kleine knoppen). |
| Functioneel zonder verlies | **Ja** —-open via os.startfile, edit via dialog, categoriseren — alles past in pane; geen functie vereist per se een groot venster. |
| Pane↔window veilig | **Na reconcile-fix** — writes moeten reload-before-write worden (zie §3). |
| Geen extra architectuur | **Ja** — past exact in het WP-U-5B-contract (`container=`, `_surface_reload`, route `pane_supported`, builder in `_BUILDERS`). |

## 3. Dataveiligheid

- **Geen dirty-state nodig** — alle mutaties persisteren direct in dialog/actie; er is geen "onopgeslagen formulier". `_pane_flush` kan achterwege blijven (FocusPane gebruikt `getattr` → optioneel).
- **Whole-list clobbering is reëel** — pane en window (en Quick- mutations via andere surfaces) kunnen elkaars records stilzwijgend verwijderen, omdat `persist()` de volledige lijst schrijft.
- **Record-identiteit:** records hebben geen id, maar **`path` is de stabiele sleutel** (alle records ontstaan via `add_material` met path; naam/categorie/notes/favorite zijn bewerkbaar). Records zonder path (legacy) vallen terug op name+category-fingerprint. `_reconcile_*`-helpers uit Lesson Planner zijn het patroon; hier keyed op path i.p.v. index — eenvoudiger, want acties zijn record-specifiek, niet index-specifiek.
- **`records.remove(record)`** is equaltity-gebaseerd — bij reload-reconcile replace door fingerprint-match; dupes (zelfde pad twice toegevoegd — `add_material` dedupliceert niet) devemgvuld conservatief treatment krijgen (eerste match, identiek aan huidig gedrag).
- **`_surface_reload`** — records herbouwen + `render()`; view-state (zoekterm, categorie, fav-filter) reset — acceptabel, documenteren.

## 4. UX-voorstel

- **Pane-header:** `teaching_library.title` + standaard ✕/↗ (_focus_pane chrome, gratis).
- **Compacte header (pane-mode):** twee rijen — rij 1: search (full width) + "+Materiaal"; rij 2: categorie-OptionMenu (vernsmald ~110px) + fav-checkbox + "+Categorie". Geen functies verwijderen.
- **Records:** ongewijzigde rijen; evt. meta-regel inkorten in compact.
- **Detail/bewerken:** ongewijzigde edit-dialog (wordt `CTkToplevel(w.winfo_toplevel())` + `transient`).
- **Window-only candidates:** none strictly — `os.startfile` opent toch al extern. Optioneel: "Open map"-actie later.

## 5. Besluit: **GO WITH LIMITATIONS**

**Limiting factors:**
1. **Hele-app i18n ontbreekt op HEAD** — alle 25 `tr()`-keys (incl. `teaching_library.*`, `tl.*`, `a11y.*`) ontbreken in `locales/*.json` → `tr()` valt terug op title-case-key strings én **breekt de categorie-filter** (§6.2). De app is mid-i18n-migratie (gebruiker-WIP) — implementatie moet coorden.
2. **Theme** — resolve()-shadowing vereist voor light mode (donker = huidige referentie).
3. **Geen stabiele IDs** — reconcile keyed op `path`-fingerprint; regel zonder path is zeldzaam maar mogelijk.
4. **View-state reset** bij rebuild-on-focus (zoekterm/filter).
5. **`CTkInputDialog`** kan niet geparent worden — dialog verschijnt los (root-transient); cosmetisch.

**Geen NO-GO-factoren:** geen WebView, geen preview-surface, geen threads, geen autoclaim op bestandsmonitoring.

## 6. Pre-existente defecten (vastgesteld, niet door mij geïntroduceerd)

1. **`visible_records()` categoriefilter is op HEAD stuk** — `state["category"]` is literal `"Alle"`, vergeleken met `tr("tl.cat_all")`. Zolang `tl.cat_all` missing is → title-case fallback `"Tl Cat All"` ≠ `"Alle"` → **elke record wordt gefilterd → library toont altijd empty-state**. Fix: letterlijke sentinel (`"__all__"`) of consistente tr()-vergelijking — pertence in de i18n-WP of de pane-implementatie.
2. **`add_category` persistenteert de categorie niet** — categorienamen leven alleen afgeleid van records; een lege custom categorie verdwijnt bij heropenen. Pre-existing, documenteer.
3. **`add_material` dedupliceert niet** — hetzelfde bestand kan dubbel in de lijst.
4. **`records.remove(record)` equaltity-match** — zie §3.

## 7. i18n-/locale-risico (belangrijk, actueel)

Tijdens deze evaluatie (±17:20) zijn `locales/nl.json` en `locales/en.json` teruggezet naar HEAD-inhoud (1164 keys): de ~1700 keys tellende **uncommitted i18n-WIP is verloren gegaan** — inclusief de WP-U-5A/B/E-sleutels (`focus_pane.*`, `pane.*`), WP-U-5D (`lesson_planner.conflict_body`) en Track-B (`connected.org_*`, `no_conversations_yet`-fix). `core/i18n.py` (de rewrite) is wél behouden als `M`. Gevolg: `tr()` valt voor alle missing keys terug op title-case — **functioneel, maar degraded**; de pane-chrome en app-teksten tonen_engelse fallback-strings. Vermoedelijke oorzaak: OneDrive-sync of de lopende i18n-workstream. **Actie voor owner:** i18n-WIP herstellen/verenigen vóór de Teaching Library-implementatie; anders komt er weer een-mini migratie-conflict.

## 8. Benodigde wijzigingen (implementatie-WP, niet nu)

1. `open_teaching_library(app, *, container=None, compact=None)` — zelfde patroon als lesson_planner; `is_pane` split voor toplevel/register_window.
2. `resolve()`-shadowing van alle design-constanten in de builder.
3. Dialog-parents → `w.winfo_toplevel()` (`edit_record` toplevel+transient, `askopenfilenames`, `messagebox.*`).
4. Compacte header-layout in pane-mode (2 rijen).
5. `_reconcile_*`-helpers keyed op path-fingerprint voor `toggle_favorite`/`remove_record`/`edit_record.save`/`add_material` + `_on_conflict` (resync+warn, geen dataverlies).
6. `_surface_reload` (records+render herbouwen); geen `_pane_flush` nodig.
7. Route: `AppRoute(app_id="Teaching Library", window_key="LES MATERIAAL", pane_supported=True)` in `_ROUTES`.
8. `focus_pane._BUILDERS["Teaching Library"]` + `_TITLES` (`teaching_library.title`).
9. Window→pane ⧉-knop (zelfde patroon).
10. i18n-coordinatie: keys bestaand uit de i18n-workstream; `tl.cat_all`-sentinel fix.

## 9. Phaseschema (voorgesteld)

- **Fase 1 (foundation, ~1 WP):** container-builder + theme + dialog-parents + compacte header + reconcile-helpers + tests (headless + real-Tk smoke). Geen registrarie.
- **Fase 2 (activatie, ~1 WP):** route + builder + window→pane knop + E2E (pane↔window, search/filter, add/edit/delete/fav, deep-link-vrij) + screenshots dark/light + report.

## 10. Acceptatietests (voor implementatie)

- Pane openen via `activate_app(surface="pane")` + taskbar-toggle; window-pada ongewijzigd.
- Zoeken/filteren/favorieten in pane; record open (`os.startfile` mock).
- Add/edit/delete/fav vanuit pane én window → geen cross-surface dataverlies (reconcile-tests: path-match, ontbrekende path, muteerde fingerprint → conflict-warn).
- Rebuild-on-focus herlaadt records; window-reuse roept `_surface_reload`.
- Dark/light visueel; NL/EN via i18n-workstream (geen nieuwe keys in deze WP adding buiten `focus_pane.*`-bestaande).
- Bestaande regressies: teacher_workspace-open, search material-results, marwanai/attachments readers (read-only, onaangeroerd).

## 11. Git-status en WIP

HEAD `73a594d`, `origin/main` `7eedca7` — 14 unpushed ongewijzigd. Working tree **660 WIP-items** — gestegen door de i18n-/whiteboard-workstreams. `apps/teaching_library.py` zelf is `M` (i18n-migratie-WIP — onaangeroerd). **Let op:** de locale-revert (§7) is een actief WIP-conflict dat alle pane-apps aangaat — eigen WP/owner-beslissing vereist. Geen code gewijzigd, geen staging/commit.

**Stop — awaiting owner review.**
