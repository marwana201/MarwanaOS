# TEST_RESULTS — Increment 3.5 Phase H

Baseline:_increment 3.4 slot af met 16 new + 114 regressie green.
Increment 3.5 voegt 16 contract-tests toe en herschrijft de
UI-wiring-tests naar het nieuwe preview→deliver-contract.

## Nieuwe tests — `tools/test_math_whiteboard_transfer_35.py`

| Suite | Dekking | Resultaat |
|---|---|---|
| NormalizeItem | kinds-allowlist, ongeldige/dict-loze items → None, string-clamp 4000, NaN/inf-coords, pts-sanitatie, payload-vereiste per kind, extra-velden gedropt | ✅ |
| BuildPayload | leeg→ValueError, spec-structuur + `validate_lesson_spec`==[], paginering >380 items → 2 pagina's met "(2)"-naam, titel-clamp, alle 9 item-kinds | ✅ |
| PreviewSummary | counts, NL-kinds, include_answers, destination | ✅ |
| RequestId | uniek, `ms-`-prefix, ≤80 | ✅ |
| Deliver | delegeert spec+rid naar `deliver_lesson`, returnt ok-dict; exception → `{ok:False,error}` (nooit raise) | ✅ |

**16/16 green.**

## Gewijzigde tests — `tools/test_math_whiteboard_roundtrip.py`

`TestBestaandeIntegratie` overgezet van `/__wb_insert`-mock naar
`mwt.deliver`-mock + **echte** preview-dialog-interactie
(`_confirm_wb` klikt VERSTUUR; nieuwe `test_wb_preview_cancel_sends_nothing`
deckt annuleren). Assertions strengthened: spec_version=="1.0",
request_id aanwezig, items over pagina's plat.

**44/44 green** (was 43 + 1 nieuwe cancel-test).

## Regressie-suites

| Suite | Resultaat |
|---|---|
| test_math_studio_editor + math_content_model + math_formula + lesson_whiteboard_g474 + lesson_workflow_g475 + g476 | **246 passed, 1 failed** — `test_duplicate_request_id_queues_once` = **flaky socket-timeout**; in isolatie **groen** (1.38s). Pre-existing flake in test-fixture, niet gerelateerd aan 3.5-wijzigingen (IPC-server-code onaangeroerd). |
| test_classroom_home_34 (3.4) | 16/16 green (eerder gedraaid, ongewijzigd pad) |
| test_presentation_mode (3.3) | 23/23 green (eerder gedraaid) |

## Eerlijk

- **GUI-cross-app flow niet live getest** — dialog+deliver werkt in
  Tk-tests met gemockte IPC-grens; echte whiteboard-insert is via de
  bestaande,Separately geteste `insertLesson`-paden gedekt
  (`lesson-ipc-test.js`, `_b6ms4` acceptance).
- De flaky g474-test is **gedocumenteerd, niet gefixt** (buiten scope;
  fout zit in de test's eigen HTTP-server-harness).
