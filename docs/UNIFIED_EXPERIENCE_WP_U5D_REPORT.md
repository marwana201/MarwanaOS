# WP-U-5D — Lesson Planner Pane Foundation

**Date:** 2026-12-12 · **Status:** delivered, uncommitted · **Scope:** foundation only — **no `pane_supported` registration, no `surface="pane"` activation for Lesson Planner**

## 1. Samenvatting — GO

De Lesson Planner is nu aantoonbaar klaar voor een Focus Pane-integratie in een volgende werkpakket, terwijl de zelfstandige applicatie ongewijzigd blijft. De drie risicoklassen uit WP-U-5C (whole-list write-clobbering, pane-breedte, dialog-parent/thema) zijn alle adresserd met gerichte, additive wijzigingen.

## 2. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `apps/lesson_planner.py` | Volledige refactor naar container-builder + reconcile-laag + dirty/lifecycle hooks (192 → ~405 regels). Gebruiker-WIP (scrollable formuliervolgorde) behouden. |
| `locales/en.json`, `locales/nl.json` | 1 nieuwe sleutel: `lesson_planner.conflict_body` (pariteit EN/NL geverifieerd). |
| `test/test_lesson_planner_pane_foundation.py` | Nieuw — 13 headless tests. |

Geen andere code aangeraakt. `app_registry.py`, `app_navigation.py`, `ui/focus_pane.py` ongewijzigd — Lesson Planner is **niet** geregistreerd als pane-app.

## 3. Opslagstrategie en conflictbehandeling

**Probleem (WP-U-5C §2):** `write_json("lessons.json", lessons)` schreef de volledige lijst uit een mogelijk verouderd geheugen — pane↔window-saves konden elkaars lessen stilzwijgend verwijderen.

**Oplossing — module-level reconcile helpers** (`apps/lesson_planner.py:29-88`):

- `_reconcile_save(disk, index, baseline_key, item)` — nieuwe lessen (`index=None`) appenden altijd veilig; bestaande lessen vereisen de index+content-guard.
- `_reconcile_remove` / `_reconcile_duplicate` — zelfde guard; duplicate kloont van disk (laatst gepersisteerde staat), niet uit geheugen.
- `_verify_index` — de les op `index` in de verse disk-lijst moet content-identiek zijn aan de baseline (`_lesson_key` = fingerprint van de 5 bewerkbare velden) die de formulier laadde. Anders `LessonConflict`.
- `_fresh_disk()` — elke actie herleest `lessons.json`; de in-memory lijst wordt nooit vertrouwd voor writes.
- `_on_conflict()` — gecontroleerde abort: lokale lijst resynct met disk, selectie/baseline droppen (volgende save appende veilig als nieuwe les), `render()`, gelokaliseerde `showwarning` met `parent=w.winfo_toplevel()`. **De formulierekst blijft staan** — dirty blijft gezet zodat close-flush de tekst als nieuwe les bewaart. Geen dataverlies, geen verkeerde-les-wijziging.
- `_write_or_warn` — mislukte `write_json` waarschuwt en laat lokale state ongemoeid.

Opslagcontract (`lessons.json`, list van `{title,date,goals,phases,notes}`) **ongewijzigd**. Geen threads, geen nieuwe abstractielaag — writes blijven synchron op de UI-thread zoals voorheen.

**Bewuste afweging:** index-addressering is inherent fragiel (pre-existing, gedeeld met deep links en teacher-workspace). De guard detecteert drift en breekt af in plaats van de verkeerde les te wijzigen; een stabiele-ID-migratie blijft een optionele fase-3 (uitdrukkelijk buiten scope per WP-U-5D §8).

## 4. Container-builderarchitectuur

`open_lesson_planner(app, lesson_index=None, *, container=None, sidebar_width=None)`:

- `container=None` → identiek aan voorheen: `CTkToplevel`, `register_window(w, "LESPLANNER")`, titel/geometrie/minsize, `WM_DELETE_WINDOW`-protocol.
- `container=<frame>` → volledige UI in het frame; geen toplevel, geen window-registratie, geen chrome. Return-waarde is het container-widget zelf.
- Geen reparenting, geen tweede registry/opslaglaag. Alle bestaande callers (`app_registry`, `search_actions`, `teacher_workspace` ×3) blijven compatibel — `lesson_index` is nog steeds de tweede positionele parameter.
- `sidebar_width` — compacte pane-layout: pane default **140px** (was 250), window default **250px** ongewijzigd. Override mogelijk voor toekomstige hosts.

## 5. Dirty-state en lifecycle

- `state["dirty"]` — gezet door `<KeyRelease>` + `<<Paste>>`/`<<Cut>>` op alle 5 velden (zelfde patroon als Notes; programmatic load/clear vuurt deze events niet).
- `state["baseline"]` — deepcopy van de geladen les; fuel voor de reconcile-guard.
- `_pane_flush()` (alleen container-mode) — persist onopgeslagen formulierekst via `save()`; semantiek van handmatig Save ongewijzigd, geen autosave toegevoegd.
- `_on_close()` (window-mode) — `_flush()` + `destroy()`: slopen met onopgeslagen tekst verliest die niet langer stilzwijgend (bugfix bovenop bestaand gedrag).
- `_surface_reload()` — rebuild-on-focus hook: bij dirty → `False` (typing nooit clobberen); clean → disk herbouwen, list resyncen, selectie herbewaard indien index nog geldig, anders `clear()`. Return `True` als er iets herladen is.
- De hooks satisfying het WP-U-5B pane-contract; FocusPane-host roept `_pane_flush` voor destroy (patroon identiek aan Notes).

## 6. Compacte layout

Pane (~460px): sidebar 140px + `padx=18` → ~280px voor het formulier; de bestaande scrollable `main`-frame (gebruiker-WIP) maakt alle velden bereikbaar. Geen functies verwijderd; geen collapse-toggle nodig in fase 1 (WP-U-5C §5).

## 7. Dialog- en thema-aanpassingen

- `export_txt` → `filedialog.asksaveasfilename(parent=w.winfo_toplevel(), ...)` — hersteld in pane-mode (was impliciet root-gebonden).
- `_write_or_warn` / `_on_conflict` → `messagebox.showwarning(..., parent=w.winfo_toplevel())`.
- Theme: alle content-surfaces (`BG`, `BG_DEEPEST`, `PANEL*`, `BORDER`, `TEXT`, `MUTED`) shadowed via `resolve()` — dark identiek aan legacy constants, light werkt nu op **beide** surfaces. `ACCENT` ongewijzigd (thema-onafhankelijk accent).
- i18n: volledig `tr()`-gedreven; 1 nieuwe sleutel met EN/NL pariteit.

## 8. Testresultaten

- `test/test_lesson_planner_pane_foundation.py` — **13/13 PASS**: reconcile save/remove/duplicate (cross-surface save, delete na insert-shift → abort, stale baseline → abort, append-safe, deepcopy-clone), `_lesson_key`/`_verify_index` guards, `LessonConflict` paths, dirty-vlag, `_pane_flush`/`_surface_reload` presence + dirty-blocks-reload, container vs window builder, sidebar_width 140/250, i18n parity.
- Real-Tk smoke (`u5d_smoke.py`, temporary script) — **11/11 PASS**: window opent + hooks, container-build + hooks + 140px sidebar, flush persist dirty edit, reload pakt externe write, dirty blokkeert reload.
- Regressies: `test_app_navigation` + `test_unified_launcher` + `test_focus_pane_notes` + nieuwe suite — **84/84 PASS**. Geen bestaande Lesson Planner-testbestanden aanwezig in `test/` (tools/-WIP tests onaangeroerd).
- Gebruikers-WIP (`tools/test_lesson_*.py`, scrollable-frame) onaangetast.

## 9. Resterende beperkingen

1. **Index-addressering** — drift wordt gedetecteerd en afgebroken, maar een "verplaatste" les is niet te herleiden; stabiele IDs = optionele fase 3.
2. **`_surface_reload` selectiedrift** — na externe insert/delete kan `selected["index"]` op een andere les wijzen; `load(index)` laadt dan die les (consistente rebuild-on-focus-semantiek, geen dataverlies).
3. **Conflict-dialoog in `_flush`** — bij close met driftende disk kan een messagebox verschijnen tijdens destroy-sequence; gecontroleerd maar visueel abrupt (zelde edge).
4. **Geen pane-registratie** — `activate_app(surface="pane")` valt voor Lesson Planner terug op window-path tot WP-U-5E dat expliciet inschakelt.

## 10. Git-status en WIP-bescherming

- Branch `main`, HEAD `73a594d`, `origin/main` `7eedca7` — 14 unpushed commits ongewijzigd.
- Working tree: **635 WIP-items** (was ~630; delta = deze WP-bestanden + doorlopende 사용자-WIP). Alle pre-existing WIP behouden, inclusief gelijktijdige edits aan `apps/file_manager.py`, `lesson_planner.py`-scroll, `backend/.../viewer.js`.
- Geen staging, commit, push, fetch, tag of release uitgevoerd.

## 11. Volgende stap (eist owner-go)

**WP-U-5E (voorgesteld):** `pane_supported`-registratie + route + FocusPane-UX-verificatie (deep link `lesson_index`-drift-explicit maken, transitions pane↔window, screenshots dark/light). Pas na owner-go.
