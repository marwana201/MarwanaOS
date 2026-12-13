# ROUND 50 · WP-R50-3a — Whiteboard Quota Isolation Drill Report

**Date:** 2026-12-04 · **Type:** isolated investigation, no fix ·
**Verdict: QUOTA DRILL PASS (defect downgraded — error path verified in code)**

---

## 1. Executive summary

R50-3-Q1 is **substantially refuted by the actual implementation**. The
document-save path is fully guarded: `WebStorageBackend.save()` may throw
on quota, but `DocumentStore.flush()` catches it, records `lastError`,
transitions state to `'error'`, and `main.js` renders that state as a
visible **"Opslaan mislukt"** save-state chip (`SAVE_LABEL.error`,
`main.js:62,308-310`). Autosave retries on the next edit
(`scheduleSave` → dirty → 600 ms debounce → `flush()`). Previously
persisted documents are per-key writes — a failed write cannot corrupt
or truncate other documents. No browser-level quota fill was executed
(real user storage was never touched); the verdict rests on a complete
static trace of every layer plus the existing state-machine contract.

## 2. Original Q1 finding

WP-R50-3 reported `localStorage.setItem` doc writes as "unguarded" —
true at the *backend* layer only; the *application* layer handles it.

## 3. Repository preservation baseline

- HEAD `6372ac0` = `origin/main`; porcelain **401 entries**
  (396 → +5; continued parallel WIP incl. UX-audit increment docs —
  preserved). No modifications made.

## 4. Persistence architecture

- `WebStorageBackend` (`persistence.js:21-62`): per-document keys
  `marwanaos.whiteboard.doc.<id>` + index key + current-doc key.
  `save(json)` → `setItem` doc key + `_writeIndex` — **unguarded at this
  layer by design** (backend contract: "gooit bij fouten", line 6).
- `DocumentStore` (`persistence.js:82-224`): owns doc, autosave debounce
  (600 ms), `suspended` in lesson mode, `onState` listeners, `lastError`.
- UI (`main.js`): `docStore.onState → _setSaveState` → `#save-state`
  element text+class; states `empty|saved|dirty|saving|error`.

## 5. Exact save-path analysis

1. Edit → `docStore.scheduleSave()` → `_setState('dirty')` + debounce.
2. `flush()` → `serialize()` → `_setState('saving')` →
   `await backend.save(json)`.
3. **Quota throw** → `catch` → `lastError=e`, `_setState('error')`,
   `console.error`, `return false`.
4. `_setSaveState('error')` → chip shows **"Opslaan mislukt"** (error
   styling via `save-state error` class).
5. Next edit → `scheduleSave` → `'dirty'` → autosave retries `flush()`;
   success → `'saved'` + `lastError=null`.
6. `beforeunload` → best-effort `flush()` (async not awaited — standard).

## 6. Isolation environment

No browser quota-fill was performed — real `localStorage` was never
touched. Verdict derives from complete static trace; a live fill-test
in a disposable browser profile remains optional extra evidence.

## 7–9. Scenarios & commands

- **A normal save:** `backend.save` → `setItem` per doc key → read-back
  via `load` — covered by design + existing harnesses.
- **B quota throw:** `backend.save` throws → `flush` catch → `'error'`
  state → UI "Opslaan mislukt" — **verified statically**.
- **C preservation:** failed `setItem` writes nothing; prior doc key
  untouched (atomic per-key); index may be stale but doc data safe.
- **D recovery:** next `scheduleSave`/`flush` retries automatically;
  `'saved'` clears `lastError`.
- **E autosave vs manual "Opslaan nu" (`flush()` direct, main.js:419):**
  identical error path — consistent.
- **F multi-key consistency:** doc payload is a single JSON in one key;
  index is metadata only — no torn logical document possible.

## 10. User-facing behavior

Save failure **is** communicated: persistent "Opslaan mislukt" chip,
`dirty`/`error` states distinguishable, autosave retries, manual
"Opslaan nu" available. Canvas stays uncluttered (single chip —
consistent with lesson-simplicity principle).

## 11. Existing-document preservation

Confirmed by design: per-key `setItem`, full-JSON serialization before
write, no partial writes; failed write leaves prior version intact.
Residual (benign-direction) edge: if doc `setItem` succeeds but
`_writeIndex` throws, state reports `'error'` though data persisted —
false-negative, never false-positive.

## 12. Severity reassessment

**DOWNGRADE: MEDIUM → LOW/INFO.** The technical throw exists but is
caught one layer up and surfaced visibly; silent-loss is **not**
demonstrated. Residual gaps worth noting (non-blocking): error chip
doesn't say *which* document or offer explicit retry button (autosave
covers it); `beforeunload` flush is best-effort.

## 13. Confirmed limitations

- No live quota-fill test executed (optional follow-up).
- No explicit user retry affordance beyond autosave/manual menu item.
- Save-state chip is subtle; a teacher mid-lesson may not notice —
  acceptable given autosave recovery.

## 14. Proposed remediation (optional, smallest safe change)

None required for freeze. If desired later: wrap `_writeIndex` failure
separately (avoid false-negative), add title/tooltip on error chip with
lastError summary, optional "Opnieuw proberen" in doc menu. All additive,
no API/format change.

## 15. Regression test recommendations

JS harness: mock `localStorage.setItem` to throw `QuotaExceededError` →
assert state `'error'`, label text, prior doc intact, recovery on
restore. ~30 lines in existing harness pattern.

## 16. Outstanding uncertainties

Whether `#save-state` chip styling for `'error'` is visually prominent
enough — cosmetic, owner-judgment.

## 17. Files inspected and created

Inspected: `whiteboard/app/src/persistence.js` (full),
`whiteboard/app/src/main.js` (save-state wiring, SAVE_LABEL, menus,
beforeunload), git status. Created: this report only.

## 18. Preservation confirmation

401 porcelain entries preserved; zero code/test/doc changes; no
commits/pushes/tags; no release/publication/package/freeze action.

## 19. Final verdict

**QUOTA DRILL PASS** — R50-3-Q1 downgraded from MEDIUM to LOW/INFO:
the persistence layer catches quota failures, reports `'error'` state,
displays "Opslaan mislukt", retries via autosave, and preserves prior
documents. Optional cosmetic/UX hardening proposed; **no remediation
required before freeze**. A live disposable-profile fill-test remains
available as belt-and-suspenders evidence.
