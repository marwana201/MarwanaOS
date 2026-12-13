# UNIVERSAL COMPATIBILITY — FASE 4D.7
## Connected Concurrency Fix — V2-B

**Datum:** 2026-12-04 · **Machine:** Samsung Galaxy Book4 Edge (ARM64)
**Type:** Gerichte bugfix + regressietests. Geen release, geen
codefreeze, geen commits/pushes.

---

## 1. Executive summary

| Item | Resultaat |
|---|---|
| **V2-B** | **OPGELOST** — single-slot `_send_pending` → per-actie dict `(cid,text)→client_key`, bounded op 64 |
| Gewijzigde bestanden | `ui/chat_window.py` (3 plekken), `tools/test_4d5_origin_dedup.py` (test-update + 6 nieuwe V2-B-tests) |
| Tests | **16/16** `test_4d5_origin_dedup` PASS; **27/27** gericht (chat+fm+dedup) PASS; backend `test_send_validation_and_idempotency` PASS |
| API-contracten | ongewijzigd (client_key was reeds optionele parameter) |

**Eindoordeel: V2-B CLOSED.** Alle C2-2/V2-B scenario's gedekt op
unit-niveau; backend-dedup contract GEMETEN via bestaande backend-test.

---

## 2. Oorzaakanalyse V2-B

Single-slot `_send_pending` (tuple of None) had twee defecten:

1. **Late-success wipe** — `done()` succes-pad deed
   `self._send_pending = None` unconditionally. Als B pending was en A's
   response laat-ok arriveerde, verdween B's retry-key → resend B →
   nieuwe key → backend-dedup matcht niet → duplicaat.
2. **Overwrite** — tweede failure deed `_send_pending = (…B…)` en
   verwijderde pending-A.

**Fix (minimaal, past in bestaande architectuur):**
`_send_pending` is nu `dict[(cid, text)] → client_key`:

- `_send_key_for(cid,text)`: `pend.get((cid,text))` of nieuwe uuid4.
- `done()` succes: `pend.pop((cid,text), None)` — **alleen de eigen
  actie** wordt afgerond; late responses raken andere pendings nooit.
- `done()` fout: `pend[(cid,text)] = key` — failures coëxisteren;
  bounded op 64 entries (FIFO-opschoning, geen onbegrensde groei).

Geen API-/contract-/schema-wijziging; `chat.send(client_key=…)` was al
optioneel. SSE-stream, auth, composer-flow ongewijzigd.

---

## 3. Tests A–I (resultaten)

| Test | Dekking | Resultaat |
|---|---|---|
| A late succes | `test_v2b_late_success_does_not_clear_other_pending` | **PASS** — B's pending+key behouden na A's succes |
| B twee failures | `test_v2b_two_failures_coexist` | **PASS** — beide entries intact |
| C onafhankelijke retries | `test_v2b_independent_retries_and_completion` | **PASS** — eigen keys, A-pop laat B staan |
| D late response na retry | impliciet in A+C (zelfde key-herruil) | **PASS** (mechanisme) |
| E nieuwe verzending | `test_send_key_for_new_key_after_success` | **PASS** |
| F conv-wissel | `test_v2b_same_content_two_conversations` | **PASS** — zelfde tekst, andere conv → andere keys |
| G gewijzigde inhoud | `test_v2b_changed_content_gets_new_key` | **PASS** |
| H snelle reeks | `test_v2b_pending_map_bounded` + uuid-unique test | **PASS** — bounded map, keys uniek |
| I backend-dedup | `backend/tests/test_chat.py::test_send_validation_and_idempotency` | **PASS** — zelfde client_key → één bericht (bestaande backend-test, eigen test-DB) |

**Eerlijke scope-notitie:** Test I is de *bestaande backend-test* — de
client→backend end-to-end retry (timeout→resend→één bericht in
connected_e2e) is **NIET** als live scenario gedraaid; mechanisme is
wel contract-gedekt (client stuurt selfde key → backend dedupt).
Label: contract-GEMETEN, live-e2e NIET GETEST.

---

## 4. Bestaande tests & regressie

| Suite | Resultaat |
|---|---|
| `tools/test_4d5_origin_dedup.py` | **16/16 PASS** (10 oud + 6 V2-B) |
| `tools/test_chat_modular_m62.py` + `test_chat_formatting.py` | PASS |
| `tools/test_file_manager_nav.py` | 3/3 PASS |
| Backend `test_chat.py::test_send_validation_and_idempotency` | PASS |
| Syntax `chat_window.py` | PASS (pytest-import bewijst) |
| Volledige ~2.256-suite | **NIET UITGEVOERD** — gerichte sets only |

Geen tests verwijderd/geskipt/verzwakt. User-WIP (373+ uncommitted
bestanden) ongemoeid; geen commits/pushes.

---

## 5. Bugclassificatie

- **Bevestigde bugs:** V2-B → **OPGELOST** (fix + 6 regressietests).
- **Open:** geen nieuwe.
- **Bekende beperkingen:** pending-map is window-scoped — resend ná
  window-rebuild of app-herstart = nieuwe key (klein residual
  duplicaat-risico, zelfde als voor C2-2; server-dedup dekt alleen
  client_key-hergebruik). Acceptabel voor 1.0.
- **x64-CI:** nog steeds BLOCKED (workflows unpushed — owner-besluit).
- **B-4 quota:** NIET GEMETEN (ongewijzigd).

---

## 6. Resterende risico's → 1.0.0

| Risico | Ernst | Status |
|---|---|---|
| Connected duplicaat bij resend | P3→**gesloten** (op window-niveau) | OPGELOST V2-B |
| Window/app-restart resend | P3 | known limitation (klein) |
| B-4 quota-grens | P2 | NIET GEMETEN — error-pad zichtbaar |
| x64-CI ongetest | P2 | BLOCKED op push |
| Multi-monitor | P2 | hardware-BLOCKED |
| Whiteboard origin | — | OPGELOST (4D.5) |

**Geen open P0/P1.** Alle 4D-fase-confirmed bugs (B-1, B-3, C2-2, V2-B)
zijn gesloten of bewust als limitation gedocumenteerd.

---

## 7. Eindoordeel

**V2-B: OPGELOST.** Connected retry-deduplicatie is nu correct voor
alle parallelle/late_response-concurrentie op window-niveau.

Richting 1.0.0 resteren als owner-beslissingen:
1. x64-CI workflows pushen + eerste run PASS (release-gate).
2. Volledige ~2.256-testsuite draaien (codefreeze-vereiste).
3. B-4 quota: accepteren als known limitation of aparte metingsfase.
4. Eventuele acceptatie van window-restart-resend limitation.

*Einde Fase 4D.7. Wacht op beoordeling.*
