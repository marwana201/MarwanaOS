# UNIVERSAL COMPATIBILITY — FASE 4D.4
## Whiteboard data-integrity ontwerp, Connected retry-review & x64 CI-validatie

**Datum:** 2026-12-04 · **Machine:** Samsung Galaxy Book4 Edge (Snapdragon X Plus, ARM64, Win11)
**Status:** Audit/ontwerpfase — **geen productiecode gewijzigd**.
**Input:** 4A/4B/4C/4C.1/4D/4D.1/4D.2/4D.3-rapporten.

---

## 1. Executive summary

| Onderdeel | Uitkomst |
|---|---|
| **T-B3** origin-shift | **Ontwerp klaar** → `docs/WHITEBOARD_ORIGIN_STABILITY_DESIGN.md`. Aanbeveling: Optie A (vaste poort 47832 + single-instance + zichtbare degradatie i.p.v. port-0-host) als kleine fix; Optie C (virtuele stabiele origin via WebView2 host-mapping) als structureel einddoel met migratieplan. |
| **T-C2** Connected client | **Review klaar** → `docs/CONNECTED_CLIENT_RESILIENCE_REVIEW.md`. Geen bevestigde bug; fail-fast by design. Één RISICO: `client_key` per-call i.p.v. per-intentie → post-timeout resend kan chatbericht dupliceren. Minimale fix gespecificeerd (~20 regels, geen contractwijziging). |
| **T-X64** GitHub Actions | **BLOCKED.** Remote bestaat (`github.com/marwana201/MarwanaOS`) maar repository heeft **348 uncommitte bestanden** (usuario-WIP). Pushen vereist committen van niet-mijn werk — niet geautoriseerd. Geen CI-PASS geclaimd. |
| **T-B4** quota | **NIET GEMETEN** (ongewijzigd t.o.v. 4D.2/4D.3). Geen setItem-fout ≤7,5 MB; commit-batching verklaart leveldb-groei. Quota-grens remains onbekend; code-pad error→`state='error'` is CODE-VERIFIED. |

**Eindoordeel: GO MET VOORWAARDEN voor 4D.5** — mits (a) B-3-Optie-A fixapart wordt goedgekeurd, (b) C2-2 client_key-fix overwogen wordt, (c) x64-CI-validatie uitstaat tot pushbaar moment.

---

## 2. T-B3 — Solution space (samenvatting; detail in ontwerp-doc)

Geverifieerde feiten: host prefereert 47832, valt terug op port 0;
origin = `http://127.0.0.1:PORT`; UDF vast via `storage_path`;
localStorage origin-keyed. Productietrigger = port-0 bij bezette
47832 of tweeling-host → docs onzichtbaar (niet verwijderd — GEMETEN 4D.1).

| Optie | Kracht | Zwakte |
|---|---|---|
| **A** vaste poort + single-instance | klein, geen arch-wijziging, dekt enige aangetoonde trigger | 47832 permanent bezet → visible degrade (geen data-loss) |
| B config-voorkeurspoort | triviaal | mitigeert, lost niet op |
| **C** virtuele stabiele origin | échte structurele fix | WebView2-mapping via pywebview 6.x = **THEORETISCH**, vereist PoC + migratie |
| D export/import pad | gebruikersherstel | nieuwe endpoints+UI; complementair |

**Aanbeveling:** A nu (aparte fix-opdracht), C als fase-2 met PoC op
ARM64+x64-emulatie, D optioneel. Volledig migratieplan (10 stappen,
back-up vóór write, idempotent, single-flight,Classificatie intact/
deell./ontbr./vermoedelijk) in ontwerp-doc §4.

Testplan WB-M1..M8 gedefinieerd (bind-fail, twin-race, restart,
migratie dry-run/interrupt/idempotent, mapping-PoC, x64-herhaling).

---

## 3. T-C2 — Connected client retry-review (samenvatting)

- **By design:** geen HTTP-retries; 8s timeout; `OfflineError` fail-fast.
  Verdedigbaar — blind retry op mutaties is riskanter dan zichtbare fout.
- **SSE:** backoff 1→30s + polling-fallback; stream subscribe/unsubscribe
  lifecycle (user-WIP) multi-window-safe. GEMETEN in 4D.3.
- **Backend-kill:** 14/14 PASS (4D.3) — client herstelt zonder data-loss.
- **Risico C2-2 (enige met impact):** `chat_service.send` maakt per call
  `uuid4` client_key; backend-dedup `(conv, sender, client_key)` bestaat
  maar matcht nooit bij resend → duplicaat bij "timeout-maar-landed".
  Fix: key per composer-inhoud hergebruiken (~20 regels).
- **C2-3:** workspace-mutaties hebben geen idempotency-contract →
  aparte backend-beslissing; niet 1.0-blokkerend.

Details + classificatie in `docs/CONNECTED_CLIENT_RESILIENCE_REVIEW.md`.

---

## 4. T-X64 — GitHub Actions status

| Vereiste | Status |
|---|---|
| `whiteboard-x64-smoke.yml` | BESTAAND (`??` untracked) |
| `wb_host_smoke.py` | BESTAAND (`??` untracked) |
| `release.yml` smoke-step | BESTAAND (modified, uncommitted) |
| Lokaal ARM64 PASS / x64-emulatie PASS / arch-guard PASS | GEMETEN (4C.1) |
| Remote fetch/push | **BLOCKED** — 348 uncommitted bestanden (o.a. je tutorials-Phase-8, math_studio-WIP, release-pipeline-R5); pushen = committen van jouw WIP. Niet geautoriseerd. |

**Eerste echte CI-run: NIET GETEST.** Vereist: commit+push van de
workflow-bestanden (of squash van relevante subset). De smokeFaalt
visible bij ontbrekende WebView2 — geen stille degradatie.

---

## 5. T-B4 — Quota (ongewijzigd)

Geen nieuwe runtime-meting mogelijk zonder artificele quota-druk
(expliciet niet toegestaan). Status blijft: **quota-grens NIET GEMETEN**;
setItem-foutpad CODE-VERIFIED (`state='error'` zichtbaar); doc/index
split-failure kan orphan-doc geven (RISICO, laag frequentie). 7,5 MB
commit-batching ≠ bewijs van onbeperkte capaciteit.

---

## 6. Bugclassificatie (deze fase)

- **Bevestigde bugs:** geen nieuwe.
- **Vermoedelijke bugs:** C2-2 duplicaat-risk (mechanisme CODE-VERIFIED,
  server-side "landed"-race NIET runtime-gereproduceerd → blijft RISICO).
- **Opgeloste bugs:** geen (geen prodcode gewijzigd).
- **Regressies:** geen.
- **Bekende beperkingen:** C2-1 (geen retries, by design), C2-3 (geen
  workspace-idempotency), B-4 quota-onbekend, port-0-origin-shift (B-3,
  ontwerp gereed).
- **Onvoldoende onderzocht:** WebView2 `SetVirtualHostNameToFolderMapping`
  via pywebview 6.x (Optie C) — THEORETISCH tot PoC.

---

## 7. Risicomatrix → 1.0

| Risico | Ernst | Kans | Impact | Bewijs | Actie |
|---|---|---|---|---|---|
| Whiteboard origin-shift (port-0/tweeling) | **P1** | M | docs onzichtbaar (niet verloren) | GEMETEN | Optie-A fix (goedkeuring) |
| C2-2 chat-duplicaat bij timeout-resend | P3 | L | dubbel bericht | CODE-VERIFIED mechanisme | client_key-fix (goedkeuring) |
| B-4 quota-overschrijding | P2 | L | error-state, Mogelijke orphan-doc | CODE-VERIFIED pad; grens NIET GEMETEN | document-error UX-tests; geen arch-wijziging |
| x64-CI ongetest | P2 | M | release-gate kan falen op schone runner | BLOCKED | commit+push workflowbestanden |
| Multi-monitor Display Guard | P2 | M | layout op externe scherm | BLOCKED (1 display) | VM/CI of uitgesteld |
| WebView2-mapping Optie C | — | — | structurele fix | THEORETISCH | PoC-fase (apart) |

**Afwezig in matrix = geen open P0/P1-runtime-falen aangetoond** in
alle cumulatieve tests (260 app-cycli, 10+ wb-cycli, 12 mixed-iteraties,
14 resilience, crash-recovery — allemaal PASS).

---

## 8. Testdekking & ontbrekende tests

**Gedekt (GEMETEN):** lifecycle 26 apps ×10, whiteboard 10 cycli +
workload, mixed soak, crash-recovery, backend-kill, file-manager-fix,
smoke x64/ARM64 lokaal.

**Ontbreekt:**
- GitHub Actions x64-runner (BLOCKED op push)
- Quota-grens runtime (NIET GEMETEN)
- Optie-C mapping-PoC (ontwerp-fase)
- Display Guard multi-monitor (hardware-BLOCKED)
- C2-2 runtime-reproductie (kleine race; code-analyse volstaat voor fix)

---

## 9. Aanbevelingen / vervolg

1. **Goedkeuren Optie A** (vaste poort + single-instance + degrade-warning)
   als minimale B-3-fix → smallest diff, dekt aangetoonde trigger.
2. **Goedkeuren C2-2 fix** (client_key per intentie) — ~20 regels.
3. **Committen+pushen** van `.github/workflows/*` + `tools/wb_host_smoke.py`
   om eerste echte x64-CI-run te activeren (geen release).
4. **Fase 4D.5** (backup/restore/updater) kan starten — geen dependency
   op openstaande P1's; B-3/C2-2 lopen als aparte fix-tickets.
5. Optie C (virtuele origin) + Optie D (export/import) → apart
   design-fase na 1.0 of als 1.0.x-hardering.

---

## 10. Eindoordeel

**GO MET VOORWAARDEN voor Fase 4D.5.**

Voorwaarden:
- B-3: Optie-A fix apart geautoriseerd vóór 1.0-release (P1-datakluis,
  geen data-verlies — ernstseerlijk maar mitigeerbaar).
- T-X64: workflow-bestanden committen/pushen voor eerste CI-run;
  release-gate blijft FAIL-CLOSED tot die PASS is.
- C2-2: fix of expliciete "known limitation"-beslissing documenteren.
- Geen architectuur-/opslagwijzigingen zonder nieuwe goedkeuring —
  conform stopvoorwaarden.

*Einde Fase 4D.4. Wacht op beoordeling.*
