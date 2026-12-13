# MARWANAI REIMAGINED — R4c: Production Chat, Streaming & Intelligence Integration

**Status:** GOEDGEKEURD
**Eindoordeel:** **GO WITH LIMITATIONS**
**Datum:** 2026-07-17
**Scope:** `apps/marwanai_web/` (nieuwe `chat_engine.py`, uitgebreide `bridge.py`/`host.py`, `workspace.js`/`index.html`/`workspace.css`/`app.js`), `locales/{nl,en}.json`, `tools/test_marwanai_web_chat.py` (nieuw), `tools/test_marwanai_web_foundation.py` (bijgewerkt).

---

## 1. Samenvatting

De R4b-workspace converseert nu echt: `chat.send` start een headless
replica van de Tkinter-chatpijplijn (`apps/marwanai_web/chat_engine.py`)
die alle bestaande core-services hergebruikt — géén tweede
AI-architectuur. Streaming, annulering, consent, G4.6-toolbevestigingen
en de G4.7-lesworkflow lopen via Bridge Contract v1-events met
request-id-correlatie. Sessies worden in dezelfde
`core/chat_sessions`-opslag bewaard als de Tk-interfacem.

Getest op de echte ARM64-machine (Galaxy Book4 Edge): mock-AI én echte
Ollama-selftest — **alle checks PASS, 0 console errors**.

---

## 2. Service → bridge-mapping (auditresultaat)

| Bestaande service (Tk-bron) | Webbridge-equivalent | Status |
|---|---|---|
| `send()`/`poll()`/`finish()` in `conversation.py` | `ChatEngine._run`/`_stream_local`/`_finish_success` op daemon-thread; `stream_queue`+`window.after` → `bridge.emit` events | ✅ conforme replica |
| `ollama_chat_stream` (`core.ai_lab`) | zelfde functie, zelfde argumenten (model, history, full_message, cancel_event, diagnostics, mode, timeout=180, thinking_sink) | ✅ identiek |
| `_work_provider` + `router.stream` (`providers.py`, `core.ai_providers.router`) | `_stream_provider` — zelfde event-vertaling (chunk/think/status/fallback/done/error) | ✅ identiek |
| `plan_for_chat` + `_ask_cloud_consent` (G3.5) | zelfde `plan_for_chat`; consent via `consent.request`/`consent.respond` events i.p.v. CTkToplevel | ✅ gates identiek, UI gemedieerd |
| `chat_system_prompt`, `cloud_include_identity` | identiek overgenomen in `_stream_provider` | ✅ |
| `finish()` math-verifier voor Gemini | identiek in `_finish_success` (`verify_math_answer` + badge) | ✅ |
| `classify_social_intent` | identiek, vóór provider-routing | ✅ |
| slash commands (`commands.py`) | `_slash_reply` — zelfde commando's, mode uit `ai.last_mode` config | ✅ |
| G4.2 `analyze_request` + G4.5 `plan_for_message` | identiek, advisory; visualisatie-notitie + `open_whiteboard` bij "whiteboard"-keyword | ✅ |
| G4.6 `select_tools`/`execute_plan`/`ToolExecutor`/`summarize_results` | identiek; `on_confirm` → `tool.confirm.request`/`tool.confirm.respond` events | ✅ ConfirmationBroker Ongewijzigd |
| G4.7 `lesson_workflow` + `lesson_flow.py` | headless port `_lesson_step`/`_lesson_start_async`/`_lesson_place_async` inkl. `ai_spec_extract` + `ai_fill_content` | ✅ flow identiek |
| `_maybe_autotitle`/`_generate_model_title`/`_maybe_compact`/`_compact_worker` (`memory.py`) | port in engine; `window.after` → directe-thread apply + `session.updated` event | ✅ |
| `_retrieval_context` (vragenbank/lesmateriaal) | port in engine | ✅ |
| `_looks_like_correction` correctie-nudge | identiek | ✅ |
| `_worksheet_workflow_step` (B6-MS5) | **NIET geport** — documenterde beperking (§9) | ⚠ |
| attachments/vision (`_attached_files`, `prepare_images`) | **NIET in webcomposer** — documenterde beperking | ⚠ |
| `_maybe_quality_check` (Quality Engine) | niet geactiveerd in web-laag | ⚠ bewuste grens |
| `chat.regenerate`, `session.export/import`, `memory.*`, `provider.set_*`, `attachments.*`, `lesson.propose`, `worksheet.*`, `math.*`, `i18n.set`, `config.set` | blijven `OP_NOT_AVAILABLE` | ✅ honest gated |

**Wijzigingen aan core/existing code: nul.** `apps/marwana_chat.py` en
alle `core/*` onaangeroerd; de engine importeert dezelfde functies.

---

## 3. Architectuur

### 3.1 Request/stream-model

`chat.send` is **asynchroon**: de bridge-dispatch valideert, maakt desnodig
een sessie en retourneert direct `{accepted, request_id, session_id}`.
De pipeline draait op één daemon-thread per request (`mwai-chat`) en
 rapporteert uitsluitend via events:

```
stream.start → stream.status/chunk… → chat.message → stream.done
                                     ↘ stream.error / stream.cancelled
consent.request → consent.respond        (G3, mid-flight)
tool.confirm.request → tool.confirm.respond (G4.6, mid-flight)
session.updated                            (title/metadata changes)
```

Alle events dragen `request_id` (payload) + `session` (envelope) — de
frontend corréleert per request en negeert verouderde streams.

### 3.2 Annulering en opschoning

- `chat.cancel {request_id}` consults zowel de dispatch-registry als de
  nieuwe `_cancellers`-registry (streams leven langer dan hun dispatch).
- `cancel_all()` (window close) cancelled zowel requests als streams;
  `engine.shutdown()` als tweede vangnet. Geen `os._exit`.
- `session.delete` cancelled eerst een lopende generatie van díe sessie
  (`engine.cancel_session`).
- De single-generation-lock van Tk is behouden: een tweede `chat.send`
  terwijl er één loopt krijgt `{accepted:false, reason:"busy"}`.

### 3.3 Persistentie en foutsemantiek

- User+assistant-records worden **alleen** bij voltooide exchanges
  weggeschreven (`save_session`) — een geannuleerde/mislukte stream
  persistenteert niets (parity met `finish_stopped`/`finish_error`).
- Lokale responses (slash/social/lesstappen) persisteren per record via
  `_local_reply` met dezelfde `echo_user`-semantiek als Tk.
- Geen partieel antwoord wordt als definitief gepresenteerd.

### 3.4 Consent- en confirm-plumbing

- `bridge.register_waiter(key)` + `resolve_waiter` — single-use:
  de waiter wordt bij de eerste response geconsumeerd
  (tool-confirm-test bewijst tweedelig gebruik → `resolved:false`).
- Consent-timeout 120s → conservatief weigeren (headless-veilig); de
  Tk-dialog wacht modal. `remember=true` persistenteert
  `cloud_consent_persistent` in config — zelfde revocable gate als Tk.
- Tool-confirm-timeout 180s → weigeren; ConfirmationBroker bindt
  bovendien zelf aan request/args — dubbele protective laag.
- Id-namespace-isolatie: `consent-*` vs `tool-*` prefixes worden in de
  ops afgedwongen (cross-resolution unmöglich — getest).

---

## 4. G3 Hybrid Provider Architecture — bewijs

| Vereiste | Implementatie | Bewijs |
|---|---|---|
| `local_only` volledig lokaal | `plan_for_chat` returned `(None,False)` → local pad | `test_local_stream_events_and_persistence` |
| `hybrid_auto` consent/budget | ongewijzigde `plan_for_chat` + `router.stream` | `test_provider_stream_path` |
| `cloud_only` cloud-only | idem — router beslist, frontend nooit | core regressie 460 tests |
| `cloud_free_tier_only` | ongewijzigd in core; engine persisteert geen policy | code-inspectie + regressie |
| Geen betaalde calls/billing | geen provider-code aangeraakt; mocks only in tests | test suite |
| Geen API-keys in events | `test_events_never_leak_secrets` — blob-scan op alle events | PASS |
| Geen teacher-data naar cloud | consent-pad identiek; frontend kan consent niet 자체 omzeilen (waiter alleen via ops) | `test_consent_*` |
| Model discovery ≠ free-tier | ongewijzigd (core) | regressie |

Provider-metrics worden JSON-gesaneerd (`_safe_jsonable`) en in
`stream.done.diagnostics` meegestuurd (provider/model/tokens/fallback/
math_verifier/task_type/edu_context/tools) — counts en labels alleen.

---

## 5. MathLive-keten

- Composer: `<math-field>` met Inline/Display-toggle; LaTeX wordt als
  `$…$`/`$$…$$` op cursorpositie ingevoegd (ongewijzigd R4b).
- Antwoorden: `markdown.js` rendert `$…$`/`$$…$$` via MathLive-markup;
  streaming-chunks worden elke ~120ms als markdown geherseerd
  (geen O(n²) per chunk, caret blijft knipperen).
- Verificatie: alleen als de échte `verify_math_answer`/inline
  Math Verifier heeft gedraaid verschijnt `quality.verified`-badge —
  de frontend determines nooit zelf (engine zet `quality` op het
  gepersistede record; chat.messagecarried het door).
- Matrixen/sommaties/Griekse symbolen: MathLive-ondersteuning was al
  R4b-b demonstrated; streaming-LaTeX mid-chunk wordt correct bij
  `stream.done` definitief gerenderd.

---

## 6. G4/G4.6/G4.7 integratie

- **G4.2/G4.5:** `analyze_request` + `plan_for_message` advisory;
  visualisatie-notitie in `full_message`; `open_whiteboard` bij
  whiteboard-keyword (zelfde try/except-pariteit). Diagnostics in
  `stream.done`.
- **G4.6:** `select_tools` + `execute_plan` via `ToolExecutor`;
  muterende tools → `tool.confirm.request`-event (tool_id,
  permission_level, args) → `tool.confirm.respond`. Single-use op
  twee niveaus (waiter-consumptie + ConfirmationBroker).
  `summarize_results` → `[Systeemnotitie: …]` in de model-input —
  identiek.
- **G4.7:** headless port van `_lesson_workflow_step`:
  `is_request` → async `ai_spec_extract`→`lw.start`→`ai_fill` →
  `preview_message`; `classify` (cancel/confirm/edit/other);
  `apply_edit` met regenerate; confirm → `to_tool_request` →
  `executor.execute` (zelfde `whiteboard.add_lesson` L2-tool +
  confirmation) → `placement_message`. `is_expired` (TTL 1800s),
  status-invarianten (`placing` niet bewerkbaar), request-id
  regeneratie per spec-versie — alles via core, niets herschreven.
  Max 8 workflows, eviction != huidige sessie (pariteit).

---

## 7. Sessiebeheer

| Operatie | Bridge-op | Implementatie |
|---|---|---|
| Nieuw gesprek | `chat.send` zonder session | `new_session(persist=True)` |
| Bestaande hervatten | `session.list`/`session.get` | ongewijzigd R4b |
| Opslaan | `save_session` bij elke completed exchange | zelfde store/format |
| Titels | heuristiek + model-titel background | port van `_maybe_autotitle` |
| Compactie/digest | `_maybe_compact`/`_compact_worker` port | idem |
| Hernoemen | `session.rename` | reëel (validatie 1–100 tekens) |
| Pin | `session.pin` | reëel |
| Verwijderen | `session.delete` | reëel + cancel-actieve-gen |
| Selecteren | `session.select` | validatie + summary |
| Export/import, search beyond list | `session.export/import` | gated (R4d) |

`session.get` blijft read-only; `session.list` metadata-only.

---

## 8. Testresultaten

| Suite | Resultaat |
|---|---|
| `tools/test_marwanai_web_chat.py` (NIEUW, 22 tests) | **22/22 PASS** |
| `tools/test_marwanai_web_foundation.py` (bijgewerkt, 44) | **44/44 PASS** |
| `tools/test_marwana_chat.py` + provider-router | regressie PASS |
| G3/G4/G4.6/G4.7 core-regressie (12 suites) | **460/460 PASS** |
| ARM64 GUI selftest `--mock-ai` | **alle checks PASS, 0 JS-fouten** |
| ARM64 GUI selftest echt Ollama | **alle checks PASS, 0 JS-fouten** |

Nieuwe dekking: envelope-validatie, busy-lock, ordered chunks +
request-correlatie, cancel→geen persist, error→recover, provider-stream
(chunk/status/fallback/done + diagnostics), route-error, consent
roundtrip + remember-persist + decline, tool-confirm single-use +
deny, session CRUD + delete-cancels-gen, **volledige lesworkflow**
(preview→confirm→tool-confirm→placement), les-annulering,
event-hygiëne (geen secrets), payload-injectie-weersstand,
waiter-namespace-isolatie.

Selftest-details (echt Ollama): `chat_send_accepted`, `chat_cancel`,
`ui_send_started`, `stream_completed`, `assistant_persisted`,
`msg_count=2`, `ws_errors=[]` — de UI-sessie is na de test opgeruimd
(`session.delete`), geen testdata-resten.

---

## 9. Bekende beperkingen (eerlijk)

1. **Worksheet-workflow (B6-MS5)** is niet geporteerd — worksheet-
   verzoeken vallen terug op normale chat (Model antwoordt, geen
   preview/MathStudio-flow). Reden: flow is Tk-mixin zonder
   core-workflow-object en opent een native venster; portefeuille voor R4d.
2. **Attachments/vision** ontbreken in de webcomposer — geen
   bestandsupload of beeldinput; `images=None` in alle paden.
   `chat.send` negeert eventuele attachment-velden.
3. **`chat.regenerate`, `session.export/import`, `memory.*`,
   `provider.set_mode/model`, `attachments.*`, `quality.*`,
   `math.*`, `i18n.set`, `config.set`, `lesson.propose`** blijven gated.
4. **Session-wissel tijdens streaming:** events voor een niet-
   actieve sessie updaten de lijst maar de transcript-view van die
   sessie toont de in-flight exchange pas na `stream.done`
   (opgeslagen state is de bron; Tk toonde de gen-tail direct).
5. **Consent/tool-dialogen** zijn web-dialogen die via events de
   Python-waiter resolven — semantiek identiek, maar geen native
   modal; bij venstersluiting timeout→deny (conservatief).
6. **Lesworkflow AI-enhancements** (`ai_spec_extract`,
   `ai_fill_content`) draaien mee maar vallen bij elke fout terug op
   de deterministische pipeline — zelfde als Tk.
7. **Quality Engine** (`_maybe_quality_check`) is niet aangesloten —
   quality.report blijft gated; geen regression in core.
8. Providerkeuze-UI (Lokaal/Cloud/Automatisch + cloud-model-picker)
   ontbreekt nog in de web-UI; `provider.state` is read-only.
   `engine.prefer_cloud` bestaat maar heeft nog geen UI-schakelaar.
9. `chat.send`-respons `{accepted:false,reason:"busy"}` is een
   UI-toast; geen queue van follow-ups (pariteit met Tk die ook maar
   één generation tegelijk toestaat).

---

## 10. Gewijzigde/nieuwe bestanden

- **Nieuw:** `apps/marwanai_web/chat_engine.py` (~1300 regels)
- **Gewijzigd:** `apps/marwanai_web/bridge.py` (+waiters, cancellers,
  8 nieuwe ops), `host.py` (+engine-attach, `--mock-ai`, shutdown),
  `static/workspace.js` (send/stream/events/dialogen/selftest),
  `static/index.html` (+3 dialogen), `static/workspace.css`
  (stream-status/error/consent-note), `static/app.js` (i18n-fallback
  +16 keys×2), `locales/{nl,en}.json` (+16 keys),
  `tools/test_marwanai_web_foundation.py` (gate-lijst bijgewerkt),
  `tools/test_marwanai_web_chat.py` (nieuw).
- **Onaangeroerd:** `core/*`, `apps/marwana_chat*.py`, `ui/*`,
  feature-flag (`marwanai_ui_engine:"web"` default off), git.

---

## 11. Voorstel R4d

1. Worksheet-workflow headless port + MathStudio-open brug.
2. Attachments/vision in composer (`attachments.add` e.d.).
3. `chat.regenerate` + variants/reactions via bridge.
4. Provider/model-keuze UI (Lokaal/Cloud/Automatisch, cloud-picker,
   prefer-cloud) met `provider.set_mode`/`config.set` gates.
5. Session export/import + beyond `session.list`.
6. Quality Engine-aansluiting (`quality.get/report`) indien gewenst.
7. Eventuele cutover-beslissing (feature flag default) — expliciete
   goedkeuring vereist.

**Gestopt conform instructie — R4d wacht op expliciete goedkeuring.**
