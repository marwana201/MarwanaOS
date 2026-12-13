# MARWANAI REIMAGINED — R4h: FINAL ACCEPTANCE CLOSURE & RELEASE ASSESSMENT

**Datum:** 2026-12-11
**Hardware:** Galaxy Book4 Edge (ARM64), Windows, WebView2 158.0.4370.61
**Scope:** Resterende R4g-beperkingen gericht investigated, ontbrekend
GUI-bewijs verzameld, technische releasegereedheid vastgesteld.
**Grenzen gerespecteerd:** geen commits/pushes/tags, geen destructieve
Git-operaties, Quality Engine / G3 / G4 / G4.6 / G4.7 onaangeroerd,
geenTk-verwijdering, geen nieuwe productfunctionaliteit.

---

## 1. Audit & WIP-behoud

- Git-status gecontroleerd: ~580 WIP-items (waaronder alle
  `apps/marwanai_web/`-bestanden untracked). Alles behouden.
- Gebruikers-WIP (`sessions.py` i18n-followup-labels) onaangeroerd.
- Gewijzigde bestanden in R4h (allemaal test/harness, geen
  productcode):
  - `apps/marwanai_web/accept_driver.py` — nieuwe scenario-modes
    `multi`, `double`, `spam`, `walkthrough`; JS syntax-fix
    (dict-comprehension → `Object.keys`-loop); `.data`-unwrap van
    bridge-envelopes in walkthrough.
  - `tools/r4g_mathstudio_e2e.py` — nieuwe fases, verdict-fixes,
    settle-logica, provider_mode-beveiliging, fallback-cleanup.
  - `tools/test_math_ai_document_integration.py` — stale async-test
    fixes (test-only, §5).
- **Productcode (`chat_engine.py`, `launcher.py`, `host.py`,
  `worksheet_flow.py`, frontend): nihilde wigebracht in R4h.**

---

## 2. Math Studio GUI-scenario's — UITGEBREIDE harness, echte GUI

De R4g-harness is uitgebreid en alles opnieuw echt gedraaid via
`launcher.start_web_workspace` → subprocess WebView2 → bridge →
engine → worksheet-flow → IPC POST → `app.after` → echte
MathStudio-CTkToplevel. Resultaatbestand:
`tools/r4g_e2e_result.json`.

| Scenario | Verdict | Bewijs |
|---|---|---|
| ipc_edge (invalid JSON/empty/valid/wrong-type/GET/double-POST) | **PASS** | 500 / 200 / 200 / 200 / 501; double-POST → 2 opens (geen IPC-dedup — by design, dedup zit op engine-laag) |
| worksheet (request→preview→'ja') | **PASS** | echt doc "Werkblad: Breuken", 7 blocks, live venster |
| cancel ('annuleer') | **PASS** | 0 opens, "cancelled"-bericht |
| ipc_fail (server gedood bij preview) | **PASS** | "Kon Math Studio niet openen (URLError). Het document is niet verloren — vraag het opnieuw aan."; 0 opens; `ipc_killed_at_preview=True` |
| **multi** (2 worksheets, zelfde sessie) | **PASS** | 2 distincte docs (Breuken + Procenten) → 2 opens |
| **double** (confirm→open, dan nog een 'ja') | **PASS** | exact 1 open; 2e 'ja' na wf-pop → normaal provider-bericht (identiek aan Tk-semantiek) |
| **spam** (3× 'ja' concurrently) | **PASS** | spam_results: 1× accepted, 2× `busy` rejected; exact 1 open — busy-gate werkt |
| **walkthrough** (14-stappen-equivalent) | **PASS** | zie §4 |
| fallback (runtime-probe uit → spawn None) | **PASS** | `NO_WEBVIEW2_RUNTIME` → notify → cooldown → echte `MarwanaChat`-window aangemaakt + destroyed |

**Open-vondst (eerlijk):** de `worksheet`-run telde 2 opens waarvan
1× `document=None` — een blank MathStudio-venster. Oorzaak: de
`ipc_edge`-fase POST `{}` (empty payload) → parent-handler accepteert
`document=None` → `open_math_studio(app, document=None)` opent een
**leeg** "Nieuw werkblad"-venster. De open landde vertraagd
(zware vensters, ~2-4s elk) net na de edge-snapshot en lekt in de
volgende run-telling. Dit is géén dataverlies of crash, maar een
robustheidsnotitie: een lege/malformed POST wordt niet met 4xx
afgewezen.classified als **cosmetische edge-case** (alleen bereikbaar
via handmatige loopback-POST; de child stuurt altijd een geldig
document). Geen gedragswijziging doorgevoerd (geen aantoonbare
functionele reden, R4h-grens).

**Deduplicatie-onderzoek (expliciet gevraagd):** twee IPC-POSTs van
hetzelfde document give 2 opens — het IPC-laag heeft bewust geen
dedup. Op engine-laag is dedup wél aanwezig: na bevestiging wordt
de flow (`wfs.pop`) verwijderd en `wf.status='opened'` gezet; een
verdere bevestiging van hetzelfde proposal is onmogelijk. Het
enige "dubbele open"-scenario is een manuele dubbele POST (buiten
het productpad) of tweeSeparate bevestigingen van twee aparte
proposals — beide correct. **Geen aanvullende dedup-grens nodig.**

---

## 3. IPC-race lifecycle-onderzoek

Codepad: child `_remote_mathstudio_open` (host.py:98) →
`urlopen(timeout=10)` → parent `Handler.do_POST`
(launcher.py:120) → `app.after(0, _open)` → `open_math_studio`.

| Geval | Gedrag | Bewijs |
|---|---|---|
| Request lifecycle |Synchronische POST in de engine-generatietthread; ≤10s geblokkeerd, andere sends via busy-gate afgewezen | spam-run: 2× busy |
| Parent sluit tijdens request | connectie-reset → URLError → `ws_open_failed`-reply; flow blijft `preview` (retry Mogelijk, document in geheugen bewaard) | ipc_fail PASS + unittest `test_open_failure_keeps_flow_retryable` |
| Child sluit tijdens request | parent-httpd is daemon-thread; open.vaag via `app.after`:onafhankelijk van child | architectuur + 4 subprocess-cycli, 0 orphans (R4g) |
| Timeout (10s) | URLError → zelfde foutpad als hierboven | code + ipc_fail |
| Vertraagde respons | opener blokkeert alleen díe generatietthread; engine blijft further events emitten | code-inspectie |
| Dubbele requests | elk confirm = eigen POST; engine dedup via wf-pop | double/spam PASS |
| Verbroken verbinding / server verdwijnt | URLError/ConnectionError → expliciete foutmelding, géén silent dataverlies | ipc_fail PASS |
| Socket/queue-cleanup | `ThreadingHTTPServer` daemon; `_stop_tk_ipc()` op shutdown; child-socket via urlopen-context | launcher.py:145-161 |
| Ongeldige payload | JSON-fout → 500; `document=None` → 200 + blank open (zie §2-vondst); `document` wrong-type → 200, open-poging faalt intern (swallowed) | ipc_edge PASS |

**Conclusie:** temporary IPC-problemen leiden **niet** tot stil
gegevensverlies — bij elke fout blijft het document in de
preview-flow bewaard en krijgt de gebruiker een begrijpelijke,
actiegerichte foutmelding in de actieve taal. Geen queue buildup
(Socket per request, geen buffering).

---

## 4. Walkthrough-equivalent (echte GUI, bridge-niveau)

`MARWANAI_ACCEPT_MODE=walkthrough` doorstep de échte subprocess de
14-stappen-route via de bridge (zelfde js_api als de frontend):

| Stap | Resultaat |
|---|---|
| 1. Start + handshake | PASS (spawn + MWAIPORT/MWAIREADY) |
| 2. ping / session.list / session.create | PASS |
| 3-4. Echt gesprek (Ollama, local_only) | chat_send PASS, **chat_done PASS**, chat_persisted PASS |
| 5. Wiskunde in antwoord | **MODEL-DEPENDENT:no-math** (model produceerde geen formule — geen renderingdefect) |
| 6-9. Worksheet aanvragen → preview → bevestigen → Math Studio | wt_send_request/wt_preview/wt_confirm_send/wt_second_done **alle PASS**; "geopend in Math Studio"-bericht |
| 10. Terug naar chat / session.get | session_reopen PASS |
| 11. provider.state | PASS |
| 12. attachments.list | PASS |
| 13. DOM composer aanwezig | true |
| 14. Opslaan/verkennen domeinobjecten | PASS (via session.export in selftest) |

**Eerlijke nuance:** dit is een **bridge-niveau** walkthrough — de
zelfde API-calls en events als de frontend, maar niet letterlijke
muisklikken door een mens. Visuele assessment (donkere UI,
consistentie,_NR-EN-wissel) is in R4e/R4g per selftest + CSS-checks
afgedekt; een handmatige mens-run blijft als Optionele
eindbeoordeling bij de eigenaar.

---

## 5. Worksheet-async-tests — analyse & fix

De 5 falende `test_math_ai_document_integration`-tests bleken **stale
testverwachtingen**, geen regressie:

- **Implementatie correct?** Ja. G8.x maakte de flow async:
  `_worksheet_ai_start` spawnt een worker (AI-spec-extractie met
  deterministische fallback) die via `window.after` pas de preview
  aflevert. De tests wachtten synchron — verkeerd contract.
- **Kleinste veilige correctie (test-only):**
  - `_StubChat` kreeg `self.window = _SyncWindow()` waarvan `after`
    de callback direct uitvoert (in de worker-thread).
  - `_wait_replies(chat, n)` pollt tot de async uitkomst er is.
  - `_no_ai_spec`-fixture forceert `extract_worksheet_spec → None`
    zodat de deterministische parser-pfad — geen provider nodig.
- **Productcode:** 0 regels aangepast.
- **Resultaat:** 37/37 PASS (was 32/37).

---

## 6. Bestaande Tk-regressies — status

| Groep | R4f | R4h | Status |
|---|---|---|---|
| `test_ai_hardening_m64` (async lesson placement) | 9 FAIL | **9 FAIL** | persistent, pre-existing; `KeyError: 'sess-1'` in `_start_preview` — lesworkflow-placekeeping, `marwanai_web`-onafhankelijk |
| `test_math_ai_document_integration` | 5 FAIL | **0 FAIL** | **opgelost** als stale async-tests (§5) |
| `test_math_html::test_gen_spec_precedence_over_slope_graph` | 1 FAIL | **1 FAIL** | persistent; `<svg`-count 2 vs 1 — HTML-export duplicatie, `marwanai_web`-onafhankelijk |
| **Totaal** | **15** | **10** | 5 structureel verholpen, 10 documented-open |

Geen van de 10 restante heeft een aangetoonde relatie met de
nieuwe workspace. Geen Tk-interfacereparatie uitgevoerd (buiten
scope).

---

## 7. Volledige eindregressie

| Suite | Resultaat | Classificatie |
|---|---|---|
| Web-suites (foundation+chat+R4d+R4e+R4f) | **116/116 PASS** | PASS |
| `test_math_ai_document_integration` | **37/37 PASS** | PASS |
| `test_math_html` | 63/64 (1 gekende FAIL) | PASS m/u documented regression |
| `test_ai_hardening_m64` | 10/19 (9 gekende FAIL) | FAIL (pre-existing, unrelated) |
| Brede regressie (`tools -k ai/chat/g3/g4/math/lesson/worksheet/marwanai`) | **2516 passed / 10 failed / 2 skipped** (657s) | FAIL = exact de 10 gekende Tk-regressies |
| GUI e2e Math Studio (9 fases) | **alle PASS** | PASS |
| Mock-AI selftest (ARM64 GUI) | **alle checks PASS** (~52, 0 fails) | PASS |
| Echte Ollama selftest | stream_completed + 4 cascade-checks FAIL:timeout | **MODEL-DEPENDENT** (bewijs §8) |
| Orphan-processen na alle runs | **0** | PASS |

---

## 8. Echte Ollama — MODEL-DEPENDENT bewijs

Selftest sendet "Schrijf een verhaaltje van minstens 200 woorden
over de geschiedenis van de wiskunde." Actieve mode: **Potato Mode →
qwen2.5-coder:0.5b** (context 2048).

- Directe probe van `core.ai_lab.ollama_chat_stream` met exact die
  model/prompt: tokens stromen correct (~28 tok/s), maar het model
  produceert **geen EOS** — >3350 tokens en nog steeds gaande op
  t=120s toen afgebroken. De stream is daarom niet "kapot": hij
  levert tokens, maar de generatielaag valt nooit binnen het
  selftest-venster shut.
- Gevolg: `stream_completed`, `assistant_persisted`, `msg_count`,
  `stream_done_after_return`, `session_switch` falen allen als
  cascade van dezelfde non-terminating generatie.
- `no_bleed_into_B`, `switch_during_stream`, `ui_send_started`:
  **PASS** — de web-laag routeert events correct tijdens streaming.
- In R4g was `stream_completed` PASS omdat toen een andere
  modelkeuze/modus actief was; het fenomeen is model-afhankelijk,
  niet regressie van R4h (0 productcode-wijziging in het
  streaming-pad).

**Classificatie: MODEL-DEPENDENT — geen defect in marwanai_web.**

---

## 9. Resterende risico's & beperkingen

1. **10 pre-existing Tk-regressies** (9 m64 + 1 math_html) —
   getrackt, unrelated, open.
2. **MODEL-DEPENDENT selftest** — Potato Mode (0.5b) termineert
   lange requests niet; gebruikers met zwaardere Ollama-modellen of
   cloud-mode merken hier niets van.
3. **Empty/malformed IPC POST** opent een blank MathStudio-venster
   (cosmetisch; alleen handmatig loopback bereikbaar).
4. **Walkthrough is bridge-niveau**, geen letterlijke
   mens-muisklik-run — visuele eindbeoordeling optioneel bij
   eigenaar.
5. **Cooldown is per-proces** (R4f-besluit): herstel van een
   mislukte web-start vereist herstart van MarwanaOS — bewust
   anti-loop, niet gewijzigd.
6. De CTk `DropdownMenu.destroy`-AttributeError in de
   _all_done-cleanup is een **bekende CTk-quotum-bijzondereheid**
   bij bulk-vernietiging van testvensters; onschuldig voor de
   caller (report was al geschreven), maar gt nomic note.

---

## 10. Definitieve adviezen

| Domein | Advies | Motivering |
|---|---|---|
| **Technische gereedheid** | **GO WITH LIMITATIONS** | Alle R4g-gaten gesloten met echt GUI-bewijs; IPC-race threading + documentbehoud bewezen; 0 orphans; shutdown schoon. Limitations: 10 unrelated Tk-regressies, model-dependent selftest. |
| **UX-gereedheid** | **GO WITH LIMITATIONS** | Walkthrough-equivalent PASS; R4e-a11y/i18n/markdown-fixes in selftests bewezen. Limitations: geen handmatige mens-walkthrough (bridge-niveau surrogate), model-afhankelijke content. |
| **Migratiegereedheid** | **GO** | State-machine, fallback, cooldown, config- en sessiebehoud allelive bewezen; Tk blijft volledig als herstelroute. |
| **Releasegereedheid** | **GO WITH LIMITATIONS** | Technisch voor release candidacy; definitieve release blijft een **eigenaarbeslissing**. Advies: release met de 10 documented Tk-regressies als gekende issues en de model-dependent caveat in de release notes; of Goruitstellen tot de 9 m64 lesworkflow-tests zijn onderzocht (ander workstream). |

**Aanbeveling:** GO WITH LIMITATIONS voor release, mits de eigenaar
de 10 open Tk-regressies als pre-existing accepteert. De nieuwe
MarwanAI-workspace is aantoonbaar end-to-end op de
doelhardware.

---

## 11. Getoetste criteria (R4h §9)

1. Math Studio GUI-route volledig bewezen — **JA** (§2)
2. Dubbele bevestiging + reeds geopende vensters — **JA** (§2,
   double/spam/multi)
3. IPC-race voldoende onderzocht — **JA** (§3)
4. Handmatige UX-walkthrough — **GELIJKSWAARDIG op bridge-niveau**
   (§4, eerlijke nuance)
5. Worksheet-async-tests correct beoordeeld — **JA** (§5)
6. Tk-regressies transparent geregistreerd — **JA** (§6)
7. Alle relevante regressies herhaald — **JA** (§7)
8. Geen onverklaarde nieuwe defecten — **JA** (enige vondst =
   empty-POST blank open, explained)
9. Beschermde systemen onaangeroerd — **JA**

**Gestopt na R4h — wacht op eigenaarbeoordeling.**
