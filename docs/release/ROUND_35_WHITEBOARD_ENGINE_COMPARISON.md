# ROUND 35 — WHITEBOARD ENGINE COMPARISON & PORT DECISION

**Date:** 2026-12-02 · **Type:** analyse only — geen wijzigingen
**Branches:** `release/beta-4` @ `c281d98` (publieke beta.4) vs `main` @ `50d62bb` (RC14)

---

## 1. Architectuur

| | Public beta.4 | main (RC14) |
|---|---|---|
| Stack | Pure Python + Tkinter/customtkinter, single-process | pywebview + vanilla JS (`whiteboard/app`, ~4,1 MB, 125 files) + eigen `MarwanaOS-Whiteboard.exe` |
| Kern | `apps/whiteboard_shell_v2.py` (2.654 regels) + `core/whiteboard/` (21 Python-modules) | `apps/whiteboard_window.py` (host/IPC) + `core/whiteboard_bridge.py` + JS-laag |
| Documentformaat | Eigen JSON-formaat (`core/whiteboard/persistence.py`) | Eigen JSON-formaat (`whiteboard/app/src/persistence.js` + `archive.js`) — **incompatibel met beta.4** |
| Tests | 6 Python-testbestanden | ~28 JS-testbestanden + 7 quickdraw-testbestanden + packaged smoke |

## 2. Functionaliteitsmatrix

| Functionaliteit | beta.4 | main | Betere implementatie | Port nodig? | Risico |
|---|---|---|---|---|---|
| Freehand pen / highlighter / eraser | ✅ StrokeObject + tools | ✅ quickdraw-engine + tools | **main** (volwassener engine) | Nee | — |
| Basis-shapes (lijn, cirkel, driehoek…) | ✅ `models/` | ✅ `OBJECT_TYPES` + freehand-polygon | **main** (meer types: ray, vector, coordinatenpunt, numberline) | Nee | — |
| **Dynamische constructie-meetkunde** (midpoint, middelloodrechte, parallellijn die meebewegen met ankerpunten via `GeometryDependencyGraph`+`GeometrySolver`) | ✅ uniek | ❌ objecten zijn statisch Placement; `recomputeDerived` herberekent alleen weergave-eigenschappen | — | **JA — enige echte gap** | Gemiddeld (rebuild in JS, niet port) |
| Statische meetkundige objecten | ✅ | ✅ | main | Nee | — |
| Stap-voor-stap algebra/oplossingen | ✅ `AlgebraEngine` | ✅ `core/algebra_engine.py` — **byte-identiek bestand** + `solve_inequality`; gebruikt door math_studio & marwana_chat | **main** (equivalent + meer) | Nee | — |
| Functieplotten | ✅ FunctionPlotObject | ✅ `func.js` (compileFunc/funcRuns/funcRoots) | main | Nee | — |
| Wiskunde-invoer | ⚠️ `SafeFunctionParser` (tekst) | ✅ **MathLive** WYSIWYG (`formula.js`, `formulaEditor.js`) | **main** (veel beter) | Nee | — |
| PDF-import | ❌ | ✅ `pdf/import.js` + `images.js` | main | Nee | — |
| Export | ❌ (geen PDF/PNG/SVG gevonden) | ✅ `export.js` | main | Nee | — |
| Pagina's / sidebar / thumbnails | ✅ Pages-sidebar | ✅ `sidebar.js` + `thumbnails.js` | gelijkwaardig | Nee | — |
| Zoom / pan viewport | ✅ ViewportController | ✅ math-transform/viewport | gelijkwaardig | Nee | — |
| Selectie & objectmanipulatie | ✅ SelectionManager | ✅ `selection.js` + unified-select tests | main (beter getest) | Nee | — |
| Persistentie / autosave / backup / migratie / recovery | ✅ `persistence.py` (DocumentStatus, autosave, backup, migrate, recoverable-autosave) | ✅ `persistence.js` + `archive.js` + archive-compat-tests | gelijkwaardig (andere formaten) | Nee | — |
| Lesmodus / IPC-inserts | ❌ (standalone shell) | ✅ `lesson.js` + `/__wb_lesson` IPC (G4.7.4) | **main** | Nee | — |
| Snap/schmagneten | ❌ | ✅ `snap.js`, `snap-bridge.js`, snap-tests | main | Nee | — |
| Integratie met desktop / Teacher Workspace | limited | ✅ window-manager-registratie, insert-pipeline | main | Nee | — |

## 3. Architectuur- en compatibiliteitsbeoordeling

- **Geen mechanische port mogelijk**: beta-4's engine is Python+Tkinter; main's whiteboard is JS in een aparte exe. De `core/whiteboard/`-modules kunnen niet in de JS-laag „druipen" — het Python-deel van main's whiteboard is alleen een IPC-host.
- **`algebra_engine.py` is identiek** — het "unique" oplos-gedeelte bestaat op main al, integrado en uitgebreid (ongelijkheden, chat/math_studio-koppeling).
- **GeometrySolver is de enige substantieel ontbrekende capability**: anker-gebaseerde parametrische constructies (sleep je eenpunt, dan volgt de middelloodrechte). Main's objecten zijn statisch — een segment istnieert uit zijn eigen punten, niet uit verwijzingen naar andere objecten.
- **Documentformaten incompatibel** — public-beta.4-whiteboard-bestanden openen niet in main's whiteboard. Dit is reeds zo in RC14; beta.5-notities dienen dit te vermelden.
- **Testdekking**: main's whiteboard is significant beter getest (JS-testmatrix + quickdraw + packaged smoke).

## 4. Aanbeveling: **B — alleen specifieke ontbrekende onderdelen "porteren"**

Conform het ownerscriterium: exactly één capability is aantoonbaar waardevol én ontbreekt én is niet beter geïmplementeerd — **dynamische constructie-meetkunde**.

Toch is dit strikt genomen **geen port maar een rebuild**: de functionaliteit (anchor-id's + dependency graph + solver voor midpoint/perpendicular/parallel/bisector/line-constructions) moet in `whiteboard/app/src/math/` (JS) worden her Creamtimeegal equivalent worden geïmplementeerd. De Python-bron (`geometry_solver.py`, `GeometryDependencyGraph`, ~300 regels) dient als functionele spec.

**Scope (alleen dit):**
- `objects.js`: anker-referenties op objecten (parent_ids) + `OBJECT_TYPES` uitbreiden met constructie-types
- `recomputeDerived` uitbreiden tot dependency-propagatie bij drag
- `snap.js`/`interact.js`: constructie-tools in de insert-library
- Tests: JS pendant van `test_whiteboard_*` Historie/gedrag

**Expliciet NIET porteren:** de hele Tkinter-shell, `core/whiteboard/`-engine, persistence-laag, renderer, viewport — alles<arrays al  af op main of overbodig.

**Timing-keuze:** deze rebuild is een feature van(meanbare) omvang. Voor beta.5 kan hij (a) als scope-item worden opgenomen (vertraagt release, vereist nieuwe tests), of (b) als gedefinieerde post-beta.5-enhancement worden ingepland terwijl beta.5 de rest van het whiteboard-voordeel directe meeneemt. Het releaseblocker is de updater-hardening (R34), niet de whiteboard.

**Rest van beta.4-whiteboard: geen port nodig** — alles is op main aanwezig, equivalent, of superieur (MathLive, PDF, export, quickdraw, lesson-IPC, algebra-engine identiek).

## 5. Risico's

| Risico | Ernst | Notitie |
|---|---|---|
| Documentformatenー compatibiliteit | Middel | Reeds infeest in RC14; notes vermelden |
| JS-rebuild dynamische meetkunde buggy | Middel | Vereist eigen testmatrix vóór ship |
| Scope-creep beta.5 | Middel | Feature strikt isoleren of deferren |
