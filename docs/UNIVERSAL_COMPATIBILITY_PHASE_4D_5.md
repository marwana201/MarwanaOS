# UNIVERSAL COMPATIBILITY — FASE 4D.5
## Whiteboard Origin Stability (Optie A) & Connected client_key-deduplicatie (C2-2)

**Datum:** 2026-12-04 · **Machine:** Samsung Galaxy Book4 Edge (ARM64, Win11)
**Scope:** uitsluitend de twee goedgekeurde risico's. Geen architectuur-,
API-contract- of opslagwijzigingen. Geen commits/pushes.

---

## 1. Executive summary

| Onderdeel | Status |
|---|---|
| **B-3 Optie A** | **GEÏMPLEMENTEERD + GEVERIFIEERD** — port-0-fallback verwijderd uit productiepad; single-instance via host-probe; foreign-port → zichtbare degrade (browser-pad), geen stille lege origin. |
| **C2-2** | **GEÏMPLEMENTEERD + GETEST** — `client_key` per logische verzendactie; pending-reuse na mislukte send; backend-dedup `(conv, sender, client_key)` nu daadwerkelijk effectief. |
| Tests | 10/10 nieuwe regressietests PASS; smoke PASS; chat-tests PASS; live reuse-path GEMETEN. |
| x64-CI | nog steeds **BLOCKED** (onveranderde WIP, geen push geautoriseerd). |

**Gewijzigde bestanden (4):**
- `apps/whiteboard_window.py` — productiepad bindt uitsluitend 47832; conflict → `WBERR` + exit(2); argv-pad (tests) ongewijzigd.
- `apps/whiteboard.py` — `_wb_host_alive()` (JSON-list contract-check) + `_port_occupied()` + `_ensure_host`-logica: reuse eigen host / weigering bij foreign occupant.
- `core/connected/chat.py` — `send(..., client_key=None)`: optionele sleutel, default uuid4 (contract ongewijzigd).
- `ui/chat_window.py` — `_send_pending` + `_send_key_for()`: sleutel per (conv, inhoud)-intentie, reuse na fout, reset na succes.
- `tools/test_4d5_origin_dedup.py` — NIEUW, 10 tests.

---

## 2. B-3 — Oorzaakanalyse & implementatie

**Oorzaak (ongewijzigd t.o.v. 4D.4):** origin = `http://127.0.0.1:PORT`;
productie-host viel terug op port 0 bij bezette 47832 → andere origin →
documenten onzichtbaar (intact, onbereikbaar — GEMETEN 4D.1).

**Implementatie (Optie A):**
1. `whiteboard_window.main()`: candidates `[47832, 0]` → **alleen 47832**;
   `OSError` → `WBERR` op stderr + `sys.exit(2)` (geen WBPORT → parent
   detecteert mislukking). argv[1]-pad onaangeroerd (test-harness).
2. `_ensure_host()` prefight:
   - `_wb_host_alive(47832)` → GET `/__wb_pending`, **verifieert JSON-list
     body** (geen valse 200-positieven — test run ving dit op) →
     **hergebruik**: return 47832, geen spawn. Voorkomt tweeling-hosts
     én splitsing over origins.
   - `_port_occupied(47832)` (TCP OK, geen wb-contract) → `_warn` +
     `return None` → `open_whiteboard` valt terug op `_ensure_fallback`
     (browser-pad) — **zichtbaar degrade, geen stille lege pywebview-origin**.
   - Vrij → spawn; child bindt 47832 of exit(2) → fallback.

**Databehoud:** geen storage-/leveldb-wijziging; hergebruik-pad gebruikt
letterlijk dezelfde host+origin; foreign-occupant padComingraakt de
webview-UDF nooit. `shutdown_whiteboard` laat een hergebruikte fremde
host ongemoeid (`_proc` is None → early return).

**Live-verificatie (GEMETEN):**
- Productiepad zonder argv: `WBPORT 47832`, `/__wb_pending`→`[]`,
  `/app/index.html`→200, shutdown rc=0.
- Reuse-pad: met een échte draaiende host (pid 20296, owned door de
  user's MarwanaOS) → `_ensure_host()` → `47832`, log
  "bestaande host hergebruikt", **geen tweede spawn**.
- `wb_host_smoke.py` (argv-pad, ephemere poort) → **PASS** —
  co-existentie met live host op 47832 aangetoond.

**Niet live-getest (NIET GETEST):** foreign-occupant-conflict —
user's host bezet 47832, kon niet gelijktijdig simuleren; logica
unit-tested (monkeypatch) + child exit(2)-pad code-verified.

---

## 3. C2-2 — Oorzaakanalyse & implementatie

**Oorzaak:** `chat.send` genereerde `client_key=uuid4()` per call;
backend-dedup `(conv, sender, client_key)` matchte nooit bij resend
door client → duplicaat bij "timeout-maar-landed".

**Implementatie:**
- `ChatService.send(..., client_key=None)`: caller-supplied sleutel
  wint; default blijft uuid4 → **API-contract ongewijzigd**.
- `_Controller._send_pending` + `_send_key_for(cid, text)`:
  - Mislukte send (timeout/offline/backend-fout) → pending
    `(cid, text, key)` bewaard.
  - Resend met identieke (conv, inhoud) → **zelfde key** → backend-dedup
    absorbeert duplicaat.
  - Gewijzigde inhoud / andere conversatie / succes → **nieuwe key**
    (spec E/F: geen cross-contaminatie; pending is window-scoped,
    composer-inhoud is bij send al gewist — sig vastgelegd vóór clear).
- `_ask_ai`-pad ongewijzigd (gegenereerd antwoord = eigen intentie).

**Gedekt scenario's:** A (normaal), B (timeout-ná-verwerking → dedup),
C (timeout-vóór → zelfde key, één keer landed), D (nieuw bericht →
nieuwe key), E (gewijzigde inhoud → nieuwe key), F (conv-wissel →
nieuwe key). Backend-side dedup was reeds CODE-VERIFIED
(`uq_chat_msg_idem` unique constraint).

**Tests (GEMETEN, 10/10 PASS):**
- `_wb_host_alive` true/false (echte HTTP-servers), `_port_occupied`,
- `_ensure_host` reuse + foreign-refusal (Popen-spy: géén spawn),
- window-source regressie (geen `[47832, 0]`-candidates, WBERR+exit(2)),
- `send` key-forwarding + uuid-default,
- `_send_key_for` reuse/wijzigd/conv-wissel/succes-reset.

**Bestaande tests:** `test_chat_modular_m62` + `test_chat_formatting`
8/8 PASS; syntax-check alle 4 bestanden OK.

---

## 4. B-4 & x64-CI (ongewijzigd)

- **B-4 quota:** NIET GEMETEN (geen artificele quota-druk toegestaan);
  error-pad CODE-VERIFIED; geen arch-wijziging.
- **x64-CI:** BLOCKED — 348+ uncommitted WIP; geen commit/push
  geautoriseerd; geen CI-PASS geclaimd. Release-gate fail-closed.

---

## 5. Risico's & beperkingen (nieuw)

| # | Item | Klasse |
|---|---|---|
| R1 | Poort 47832 permanent bezet door Fremd proces → whiteboard degrade naar browser-pad (docs in webview-UDF onzichtbaar in browser) | **BEKENDE BEPERKING** — zelfde zichtbaarheid als voorheen, maar nu expliciet en zonder dataverlies; browser-pad is existing design |
| R2 | Race: poort wordt bezet tussen probe en bind → child exit(2) → fallback | **RISICO** laag —Logs+WBERR diagnostisch |
| R3 | Hergebruikte fremde host: shutdown van deze instantie stopt 'm niet | By design (owner-recht) |
| R4 | `_send_pending` overleeft geen window-rebuild; resend na heropen = nieuwe key | Acceptabel — server-dedup dekt alleenretry's binnen sessie; cross-restart resend blijft RISICO (klein) |
| R5 | Dual-bind via SO_REUSEADDR blijft theoretisch mogelijk als foreign occupant zélf SO_REUSEADDR zette én door race prefight passed | **RISICO** zeer klein — prefight dekt normale gevallen |

## 6. Eindoordeel

**B-3: OPGELOST** (Optie A, GEMETEN + unit) — origin is weer
voorspelbaar stabiel; enige productietrigger (port-0) weg.
**C2-2: OPGELOST** (CODE-VERIFIED mechanisme + unit-tests; backend-
dedup was reeds bewezen) — timeout-resend dupliceert niet meer.

**Rest voor 1.0:** x64-CI-run (BLOCKED op push), B-4 quota-grens
(NIET GEMETEN), multi-monitor (hardware-BLOCKED), Optie C/D als
aparte hardening. Geen open P0/P1-code-risico's uit 4D-fases.

*Einde Fase 4D.5. Wacht op beoordeling.*
