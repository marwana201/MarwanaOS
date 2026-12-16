# B6-MS1 — Math Studio Testbaseline

**Datum:** 2026-12 (B6-MS1-uitvoering) · **Machine:** Samsung Galaxy Book4 Edge (ARM64, Windows 11)
**Doel:** feitelijke uitgangssituatie vastleggen vóór en na B6-MS1-wijzigingen.

---

## 1. Git-baseline (read-only inventarisatie)

| Item | Waarde |
|---|---|
| Branch | `main` |
| HEAD | `6372ac0` |
| Staged | 0 |
| Modified (tracked) | ~20–26 (waasa active user-edits; Tell fluctuates) |
| Untracked | ~92 (docs/release R22–R48, docs/roadmap, docs/ux_audit_1_0, experiments/, tools/_accept_*/, ad-hoc scripts, build/dist dirs) |
| Git-mutaties | **Geen** — alleen `status/diff/log`-_reads |

### Math Studio-relevante wijzigingen (vóór B6-MS1,=WIP uit Fasen 2.3–2.6)

- `M apps/math_studio.py` — editor, visualize-toegevoegd, DOC_ACTIONS (formules), `_export(engine=)`
- `M core/math_html.py` — gedeelde renderer, viz-SVG, header/footer, Edge-retry + cleanup
- `M tools/test_math_html.py` — 26 tests (layout/perf/fallback-matrix)
- `?? tools/_fase24_acceptance.py`, `?? tools/proto_*.html/pdf` — fase-artifacts

Overige modified/untracked (display_guard, lesson_controller, phase_v-shots,
backend-logs, docs/) = **andermans/andere-ronde WIP — niet aangeraakt**.

## 2. Testbaseline VÓÁR B6-MS1-wijzigingen

Commando (exact):

```
.venv/Scripts/python.exe -m pytest tools/test_math_html.py tools/test_math_formula.py tools/test_math_content_model.py tools/test_math_studio_editor.py tools/test_math_studio.py tools/test_math_visualizer_g45.py tools/test_math_verifier.py tools/test_math_stream_integration.py tools/test_math_intelligence_g45.py tools/test_math_vision.py tools/test_lesson_whiteboard_g474.py tools/test_lesson_math_context.py -q
```

Resultaat: **345 passed, 1 skipped in 169.62s**
- skip = `test_render_html_pdf_real` — headless Edge produceerde in deze
  sessie structureel geen PDF (46+ msedge-processen; exit 0, geen output).
  Test gated op RuntimeError → pytest.skip (omgevingskwestie, geen regressie).

## 3. Door B6-MS1 gevonden & verholpen defecten

| Defect | Ernst | Fix |
|---|---|---|
| `storage.read_json` vangt `UnicodeDecodeError` niet → non-UTF8 corrupt bestand crashte `load_documents` (UI-crash) | ** Hoog** | `core/storage.py`: `except (JSONDecodeError, UnicodeDecodeError)` |
| Corrupt JSON → `read_json`→`[]`→autosave overschrijft origineel zónder backup (`_backup_once` vuurde alleen bij migratie) | **Hoog** (dataverlies) | `core/math_studio.py`: `_backup_if_corrupt()` + non-list-tak voor álle non-list types |
| `draw_document_pdf` (Pillow) schreef direct naar eindpad → half PDF bij crash | Midden | temp + `os.replace` (atomic) |
| `render_html_pdf` kon bij timeout/Edge-fail deel-PDF achterlaten | Midden | cleanup van self-gecreëerd bestand; bestaand bestand nooit gewist |
| `_export` ving alleen `OSError` → unexpected rendererfout crashte UI | Midden | `except Exception` → understandable foutdialoog |

## 4. Toegevoegde tests

| Bestand | Toegevoegd | Dekking |
|---|---|---|
| `tools/test_math_export_flow.py` (**nieuw**, 16 tests) | echte `_export()`-flow | 4× DOC_ACTIONS, annuleren, Edge-succes, Edge→Pillow-fallback, double-failure, ongeldige renderer, atomiciteit, statuscommunicatie |
| `tools/test_math_studio_editor.py` (+18 tests) | `TestDocumentStorage` (9) + `TestAutosaveAndRetry` (3) + parametrized corrupt (6) | corrupt JSON (4 varianten), non-list top-level (5), empty file, sibling-corruptie, backup-behoud na save, question-bank, failed-save→dirty→retry, vorige-versie-behoud, geen .tmp-restanten |

## 5. Testbaseline NA B6-MS1

Commando (exact, zelfde suite + nieuwe bestanden):

```
.venv/Scripts/python.exe -m pytest tools/test_math_html.py tools/test_math_export_flow.py tools/test_math_formula.py tools/test_math_content_model.py tools/test_math_studio_editor.py tools/test_math_studio.py tools/test_math_visualizer_g45.py tools/test_math_verifier.py tools/test_math_stream_integration.py tools/test_math_intelligence_g45.py tools/test_math_vision.py tools/test_lesson_whiteboard_g474.py tools/test_lesson_math_context.py -q
```

Resultaat: **379 passed, 1 skipped in 178.74s**
(= 345 baseline + 34 nieuwe tests; skip = Edge-headless-omgeving, ongewijzigd)

`py_compile` op alle gewijzigde bestanden: OK.

### Extra fix buiten de purge scope, gedwongen door tests

- `tools/conftest.py`: session-scoped `tk_root`-fixture — twee GUI-testmodules
  met eigen `CTk()` botsten op Windows-Python (init.tcl na destroy). Zonder
  deze fix waren de nieuwe export-tests niet combineerbaar met de
  bestaande editor-tests in één pytest-run.
