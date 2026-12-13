# WP-MARWANAI-IPC-GUARD-01 — Math-Studio IPC payload validation

**Date:** 2026-12-12 · **Scope:** close the cosmetic edge-case
documented in `REIMAGINED_R4H_FINAL_ACCEPTANCE_CLOSURE_REPORT.md` §2/§9.3
— a malformed/empty loopback POST scheduled a blank Math Studio window.
Uncommitted; no commit/push/release.

## Change

`apps/marwanai_web/launcher.py` — `Handler.do_POST` now rejects any
payload whose `document` is not a JSON object with **HTTP 400**
(`{"ok":false,"error":"invalid_document"}`) *before* `app.after` is
scheduled. Valid documents are unaffected; the child product path
(`chat_engine` → `opener(wf.build.document)`) always sends a dict.

| Case before | After |
|---|---|
| `{}` / `{"document":null}` → blank "Nieuw werkblad" opens | 400, nothing scheduled |
| `{"document":"x"}` / list → swallowed internal failure | 400, nothing scheduled |
| `{"document":{...}}` → 200 + `app.after` open | unchanged |

## Tests

`tools/test_marwanai_web_r4f.py::test_tk_ipc_rejects_missing_or_invalid_document`
(new): 4 malformed payloads → 400 + zero scheduled callbacks; valid
document → 200 + exactly one scheduled open. Suite: **16/16 PASS**.

Full web-suite re-run (post-change, this session): foundation + chat +
R4d + R4e + R4f + `test_math_ai_document_integration` → **153/153 PASS**.

## Notes

- IPC dedup decision from R4h unchanged (engine-layer dedup is the
  designed boundary; this guard only rejects non-documents).
- `apps/marwanai_web/` remains uncommitted migration WIP — this fix
  rides on top; nothing else touched.
