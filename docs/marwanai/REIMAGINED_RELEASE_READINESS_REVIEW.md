# MARWANAI REIMAGINED — RELEASE READINESS REVIEW

**Type:** Onafhankelijke audit & releaseadvies (WP-MARWANAI-RELEASE-READINESS-01)
**Datum:** 2026-12-11 · **Hardware-referentie:** Galaxy Book4 Edge ARM64
**Status:** Review only — geen nieuwe fase, geen codewijzigingen,
geen commits/pushes/tags/releases.

---

## 1. Executive summary

De MarwanAI Reimagined-route (R4a→R4h) is/kernel droplets afgelegd
metconsistent, op echte ARM64-hardware geverifieerd bewijs. De
nieuwe WebView2-workspace is functioneel compleet voor de
V1_SCOPE-criteria (lokale Ollama-chat, NL/EN, modelkeuze,
context/limits, eerlijke offline/foutafhandeling), de migratie naar
web-als-standaard met Tk-fallback is end-to-end bewezen, en de
kritiekste nieuwe pad — worksheet → Math Studio over de
procesgrens — is live getest incl. fout- en race-paden.

**Eindoordeel in één zin:** MarwanAI is technisch en functioneel
release-**kandidaat** voor opname in MarwanaOS 1.0.0, met expliciet
documenteerde, kleine en unmanaged risico's — de vier
afzonderlijke uitspraken staan in §12.

---

## 2. Scope en gebruikte bewijsstukken

**Primaire rapporten (allemaal in repo, herlezen/gecontroleerd):**
`REIMAGINED_R1` (UX/architectuur-audit), `R2` (WebView2+MathLive
spike, GO op hardware), `R3` (design system), `R4a`–`R4h`
(implementatie t/m final acceptance closure), `docs/release/
V1_SCOPE.md` (owner-ratified baseline).

**Actueel hers played bewijs (deze review):**
- `git status`: 580 entries (424 ?? / 155 M / 1 D) — consistente
  WIP-toestand, geen 신규 onverklaard verlies.
- Web-suites herhaald: **116/116 PASS**.
- `test_math_ai_document_integration`: **37/37 PASS** (R4h-fix).
- Brede regressie (R4h, 657s): **2516 passed / 10 failed / 2 skipped**.
- GUI e2e (`tools/r4g_e2e_result.json`): **9/9 PASS** — worksheet,
  cancel, ipc_fail, ipc_edge, multi, double, spam, walkthrough,
  fallback.
- Mock-AI selftest: alle checks PASS. Echte Ollama selftest:
  stream-timeout **MODEL-DEPENDENT** (bewijs §7).
- Code-herverificatie: `bridge.py` envelope-validatie/op-allowlist,
  `host.py`/`launcher.py` loopback-only binding, attachment
  allowlist/caps, IPC-endpoint `127.0.0.1`-only.

---

## 3. Actuele repository- en Git-status

- 580 WIP-entries; consistent met de gerapporteerde toestand
  (~578→580 door R4h-documenten/harness).
- **Opmerking:** `apps/marwana_ai.py` staat als **D (deleted)** in de
  working tree. Geen enkele Python-file importeert de module meer
  (gecontroleerd) — de-functionaliteit leeft in `marwana_chat`.
  Dit is WIP-opschoning buiten R4h; **owner moet bevestigen dat de
  verwijdering bewust is** voor freeze (het is een tracked file —
  verwijdering is omkeerbaar via git).
- Geen commits/pushes/tag/releases uitgevoerd; alle WIP behouden.

---

## 4. Functionele volledigheid

| Capability | Status | Bewijs |
|---|---|---|
| Chat + streaming | **WERKT** | R4c-engine + selftests + walkthrough chat_done PASS |
| Sessies / wisselen / beheer | **WERKT** | session.* ops live; create/select/rename/delete/pin/export |
| Regenerate / varianten / copy / export | **WERKT** | chat.regenerate/variant PASS in selftests; export markdown (formaatkeuze via ops, niet UI) |
| Attachments + vision | **WERKT** | R4d: add/remove/list/pick/preview, image-thumbnails, allowlist |
| Worksheet B6-MS5 → Math Studio | **WERKT** | R4g+R4h echte GUI-e2e, doc-inhoud gevalideerd |
| Research & Library | **WERKT (beperkt)** | catalog/search/readme/releases/action — sober maar functioneel |
| Providerkeuze + cloud-consent | **WERKT** | provider.state/set_mode/set_model/discover_models; consent.respond single-use |
| Cancel / foutafhandeling / herstel | **WERKT** | busy-gate, ws_open_failed met documentbehoud, IPC-fail PASS |
| Tkinter-fallback | **WERKT** | marwanai_ui_engine="tk" + auto-fallback + notify + cooldown |
| `session.import`, `math.*`, `quality.*`, `memory.*`, `lesson.*`, `i18n.set`, `config.set` | **Bewust unavailable** | `_CONTRACT_OPS` gated → OP_NOT_AVAILABLE (contract-eerlijk) |

**Ontbrekend (echte gaps, niet gated):**(format-keuze UI bij
export), thumbnail voor historische attachments, lesworkflow
worksheet-variant in web (les-flow zelf is Tk-side; de web-chat
valt terug op normale chat voor lesverzoeken — zelfde als R4c-notitie,
impact: Docent gebruikt les-flow via Tk of MathStudio-direct).

---

## 5. Architectuur en stabiliteit

- **Subprocess-host:** pywebview eist main thread (empirisch bewezen
  R4f) → child-proces met `MWAIPORT`/`MWAIREADY`-handshake; correct.
- **Launcher-state-machine** CONFIG→PREF→COOLDOWN→RUNTIME→SPAWN→
  HANDSHAKE→OK met foutcodes, Job-Object kill-on-close, per-proces
  anti-loop-cooldown: getest (15 launcher-tests + live fallback).
- **Bridge:** envelope-validatie (versie/id/op/payload/session),
  op-allowlist, request-correlatie per request_id, cancel-target
  validatie, idempotente cancel, events met seq — solide.
- **Math Studio IPC:** loopback POST → `app.after` → echte
  CTkToplevel; foutpad conservar document (retry Mogelijk).
- **Shutdown/orphans:** Job Object + `_stop_tk_ipc` + daemon-threads;
  0 orphan-processen over alle R4g/R4h-cycli.
- **Races:** busy-gate blokkeert concurrent sends (spam-test PASS);
  session-switch tijdens stream correct gecorreleerd (selftest PASS).
- **Dataverlies:** geen aangetoond pad; IPC-fouten en generatiefouten
  zijn expliiet en documentbehoudend.

**Eindoordeel architectuur:** stabiel, past in bestaand
Whiteboard-patroon, geen parallelle opslagarchitectuur.

---

## 6. Security en privacy

| Aspect | Beoordeling |
|---|---|
| Bridge-payloadvalidatie | **GOED** — strikte envelope + payload-type + lengtecaps (id/op/session/text) |
| Onbekende/gated ops | **GOED** — allowlist; contract-ops geven OP_NOT_AVAILABLE |
| Foutlek | **GOED** — generieke error-envelopes; `str(exc)[:200]` begrensd |
| Netwerkblootstelling | **GOED** — alle servers binden `127.0.0.1:0` (OS-poort); geen 0.0.0.0 |
| Math Studio IPC | **Let op (laag)** — endpoint accepteert elke lokale POST; geen auth. Impact: alleen lokale processes; malformed → blank-open (cosmetisch) of 500. Acceptabel voor desktop-app; documenteer. |
| Attachments | **GOED** — extensie-allowlist, `is_file`, max 10, text-cap 512KB, image-only preview ≤800KB data-URL |
| Consent | **GOED** — consent.respond single-use waiter, remember alleen bij granted, conservatieve timeout→deny |
| Persistentie | Sessies in bestaande `core.chat_sessions`-opslag; geen duplicatie |
| Logging | Geen found sensitive-data logging in de nieuwe laag (engine gebruikt core-loggers) |
| WebView2→Python trustsgrens | js_api is enige pad; frontend nooit trusted (bridge valideert alles) |

**Geen onbedoelde externe netwerkblootstelling aangetoond.**

---

## 7. Providers en lokaal AI-gebruik

- `provider_mode` exact behouden: **`local_only`** (gewijzigd noch
  hersteld — R4h-set/reset was identiek).
- `local_only` / `hybrid_auto` / `cloud_only` draaien via bestaande
  core-providerresolutie; consent-gates intact (cloud vereist
  consent.respond).
- **EOS-timeout qwen2.5-coder:0.5b (Potato Mode): MODEL-DEPENDENT**
  — bewezen: tokens streamen correct (~28 tok/s) maar model geeft
  geen EOS bij lange requests; stream.done valt buiten het
  selftest-venster. **Geen defect in de WebView-laag.**
- **UX-duidelijkheid:** de web-UI toont provider-pill +
  streaming-status; bij een non-terminating lokale model ziet de
  gebruiker doorlopende stream zonder done — cancel werkt
  (selftest chat_cancel PASS). Er is **geen** expliciete
  "model is traag/terminate niet"-indicator — kleine UX-leemte,
  geen blocker (Tk had hetzelfde gedrag).
- Grotere Ollama-modellen of cloud-mode merken het fenomeen niet.

---

## 8. UX, toegankelijkheid en i18n

- Donkere standaard + licht thema: selftest `token_bg_dark/light` PASS.
- NL/EN-pariteit: 2406 keys per taal (R4f), `i18n_dom` PASS.
- Keyboard-a11y: sessierijen role=button + Enter/Space (R4e),
  `session_a11y` PASS.
- Markdown+LaTeX: mid-zin inline-math bug definitief opgelost
  (R4e), `inline_math_mid_sentence`/`literal_m_tokens_safe`/
  `math_source_dialog` PASS.
- Foutmeldingen: understandable + actionable ("document is niet
  verloren — vraag het opnieuw aan").
- MarwanaOS-identiteit: eigen tokens, geen generieke chatbot-look.
- **Tk-interop:** interfacevoorkeur in Instellingen → Marwan Chat;
  wissel vereist herstart (duidelijk gemeld); fallback conserveert
  alles.

**Beoordeling:** de nieuwe interface kan als standaardervaring
functioneren zonder de Tk-interactie te breken — Tk is onaangeroerd
en selecteerbaar.

---

## 9. Performance en platform

| Meetpunt | Waarde | Bron |
|---|---|---|
| Koude spawn (launcher→READY) | ~6.2s | R4f ARM64 |
| Warme spawn | 4.1s / 2.2s | R4f |
| Mock selftest | ~6-8s, 52 checks | R4e/R4h |
| Echte Ollama selftest | ~140s (model-afhankelijk) | R4e/R4h |
| Engine-stress | 40 iter, RSS +15.8MB, 0 waiters | R4g |
| Subprocess-cycli | 4×, 0 orphans | R4g/R4h |
| Shutdown | exit 0, geen `os._exit`-route | R4b/R4e |

**Distributievoorwaarden:**
- **HARD:** WebView2 Runtime (Windows 11 inbox; bij afwezigheid →
  automatische Tk-fallback, bewezen). pywebview + Python-runtime
  zitten in de frozen build.
- **OPTIONEEL:** Ollama-installatie + model voor AI-functionaliteit;
  zonder Ollama elijke offline/foutstates (local_only).
- ARM64 native; x64-emulation ongetest (V1_SCOPE-known limitation).

---

## 10. Testresultaten en regressies

| Suite | Resultaat |
|---|---|
| Web-suites (foundation/chat/R4d/R4e/R4f) | **116/116 PASS** |
| math_ai_document_integration | **37/37 PASS** |
| GUI e2e Math Studio (9 fases) | **9/9 PASS** |
| Mock selftest | **alles PASS** |
| Echte Ollama selftest | stream-cascade MODEL-DEPENDENT |
| Brede regressie | **2516 passed / 10 failed / 2 skipped** |
| Orphans | **0** |

### De 10 resterende failures — classificatie

| Test | Fout | Classificatie | marwanai_web-onafhankelijk? |
|---|---|---|---|
| 9× `test_ai_hardening_m64::TestAsyncLessonPlacement` | `KeyError: 'sess-1'` in `_lesson_wf_map` direct na `_lesson_workflow_step` | **Stale test-verwachting (zeer waarschijnlijk)** — zelfde G8.x async-contract-drift als de 5 worksheet-tests die in R4h test-side werden hersteld; `_FakeWindow.after` queued callbacks maar tests pumpen niet voor de assert. Productpad wordt door GUI-selftests gedekt. **Niet als opgelost gemarkeerd** — vereist dedicated test-update. | Ja — file importeert `marwanai_web` niet (gecontroleerd) |
| 1× `test_math_html::test_gen_spec_precedence_over_slope_graph` | `<svg`-count 2 vs 1 | **Waarschijnlijk klein productdefect** in HTML-export visualisatie-precedence (gen_spec + slope_intercept renderen beide); of verouderde test — vereist investigatie. Laag severity (export-cosmetiek). | Ja — file importeert `marwanai_web` niet |

Bewijs voor independencie: geen van beide testfiles refereert aan
`marwanai_web`; de failures reproduceren in pure Tk/core-context.

---

## 11. Risicoregister

| # | Risico | Ernst | Impact | Waarschijnlijkheid | Workaround | Advies |
|---|---|---|---|---|---|---|
| R1 | 9× m64 lesworkflow-tests falen (stale async) | Laag | Test-suite niet groen; mogelijk maskeert echt les-flow-probleem | Hoger | Les-flow via Tk werkt (selftests); test-update-plan | **Documenteren** + apart test-WP (niet release-blocker) |
| R2 | math_html svg-duplicatie | Laag | Cosmetic in HTML-export | Midden | Handmatig export-check | **Onderzoeken** (klein) — niet blocker |
| R3 | qwen2.5-coder:0.5b non-terminating streams | Laag | User ziet oneindige stream bij Potato Mode | Midden (model-keuze dependent) | Groter model / cloud / cancel | **Documenteren** als bekende model-beperking |
| R4 | Empty/malformed IPC POST → blank MathStudio | Laag | Cosmetic blank venster | Laag (handmatig only) | geen | **Accepteren** + documenteren |
| R5 | IPC-endpoint geen auth (loopback) | Laag | Lokale process kan MathStudio openen | Laag | firewall/localhost-only | **Accepteren** voor desktop-scope |
| R6 | `apps/marwana_ai.py` deleted (uncommitted) | Middel | Onomkeerbare-verkoop? (tracked → omkeerbaar) | — | git restore | **Owner bevestigen** dat verwijdering bewust is |
| R7 | Walkthrough bridge-niveau, geen mens-klikken | Laag | Residual UX-risico | Laag | optionele handmatige session | **Ownerbesluit:** extra handmatige test ja/nee |
| R8 | WebView2 admin-rechten/eerste-run prompts ongetest | Laag | Installatie-edge cases | Laag | Tk-fallback | **Accepteren** (V1_SCOPE standing) |
| R9 | x64-emulation ongetest | Laag | Niet-doelplatform | — | ARM64 native | **Accepteren** (V1_SCOPE known limitation) |
| R10 | Export-formaat niet via UI | Laag | UX-bebeperking | — | ops beschikbaar | **Documenteren** |
| R11 | Geen thumbnail historische attachments | Laag | UX-bebeperking | — | pending-only thumbnails | **Documenteren** |
| R12 | Quality Engine niet in web-laag | — | Bevroren scope | — | Tk-pad | **Accepteren** (protectie) |
| R13 | Cooldown per-proces (geen persistente cooldown) | Laag | Na mislukte start: herstart nodig | Laag | herstart MarwanaOS | **Accepteren** (anti-loop by design) |

**Geen BLOCKER-ernstige risico's gevonden.**

---

## 12. Vier afzonderlijke releasebeoordelingen

### 1. MarwanAI functionele gereedheid — **GO WITH LIMITATIONS**
Volledigheid voor V1_SCOPE is aangetoond (chat/streaming/sessies/
regen/attachments/worksheet-R&L/provider/consent/fallback). Limitations:
R1-R5, R10-R13 (allemaal laag, unmanaged of documented).

### 2. Opname in MarwanaOS 1.0.0 — **GO WITH LIMITATIONS**
Past binnen scope ("local Ollama chat, NL/EN, modelkeuze,
context/limits, honest offline/error"). De WebView2-UI is een
implementatie-detail; functionaliteit is provider-onafhankelijk
via dezelfde core-services. Limitations: owner moet R6
(marwana_ai.py-deletie) bevestigen + R7 (handmatige test optioneel).

### 3. Distributiegereedheid — **GO WITH LIMITATIONS**
Harde voorwaarde (WebView2 Runtime) heeft automatische
graceful-degradatie naar Tk — bewezen. Geen nieuwe
installatie-/signing-/dependency-wijziging nodig; pywebview staat
al in de build. Limitations: x64-emulation ongetest (buiten
scope), admin-prompt edge cases.

### 4. Algemene MarwanaOS 1.0.0-release — **NOT ASSESSED**
Deze audit beoordeelt alleen MarwanAI. De 10 Tk-regressies zijn
**MarwanaOS-brede** test-suite failures die ook in niet-MarwanAI-
context reproduceren; of zij de OS-release blokkeren is een
**eigenaar-/release-workstream-besluit**, geen MarwanAI-bevinding.
Overige release-workstreams (updater, Connected, Display Guard, RM)
hebben hun eigen gates.

---

## 13. Owner decision checklist

Te nemen besluiten:

1. **Accepteer je de 10 unmanaged Tk-regressies als pre-existing
   issues** (9 probable-stale m64 + 1 math_html), of wil je eerst
   een dedicated test-fix-WP?
2. **Bevestig de `apps/marwana_ai.py`-verwijdering** als bewuste
   WIP-opschoning (of draai hem terug)?
3. **Standaard-ervaring:** WebView2 als default (huidige
   implementatie) + Tk-selecteerbaar — accordering?
4. **Handmatige UX-acceptatie:** wil je zelf een korte
   walkthrough-session doen, of volstaat bridge-niveau-bewijs?
5. **Bekende beperkingen** (R3 EOS-timeout, R4 blank-open, R10-R11
   UX-gaps): accorderen als release-note items?
6. **Opname-besluit:** MarwanAI in 1.0.0 — ja/nee/conditional?
7. **math_html svg-duplicatie:** nu klein onderzoeken of als
   gekend issue meenemen?

---

## 14. Aanbevolen vervolgstappen

1. Owner doorloopt §13-checklist.
2. (Optioneel, klein) math_html svg-duplicatie investigeren —
   30-min test.
3. (Optioneel, apart WP) de 9 m64-tests dezelfde async-fix geven
   als de worksheet-tests — restores suite-groen.
4. Release-note draft: MarwanAI-web als nieuwe standaard +
   Tk-fallback + bekende beperkingen.
5. Geen further development tot owner-goedkeuring.

---

## 15. Definitief technisch advies

**MarwanAI Reimagined is technisch en functioneel gereed voor
opname in MarwanaOS 1.0.0 als GO WITH LIMITATIONS**, onder de
expliciete voorwaarde dat de owner de §13-besluiten neemt. De
nieuwe interface is aantoonbaar end-to-end op de doelhardware,
de fallback is conserved en getest, en er zijn geen
BLOCKER-ernstige bevindingen. De 10 Tk-regressies en de
model-afhankelijke Ollama-beperking zijn unmanaged, klein en
transparant gedocumenteerd.

**Stop na deze review — wacht op ownerbeoordeling.**
