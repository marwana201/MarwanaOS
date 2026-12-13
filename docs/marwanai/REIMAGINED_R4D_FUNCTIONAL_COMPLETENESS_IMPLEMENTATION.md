# MARWANAI REIMAGINED — R4d: Functional Completeness & Workflow Integration

**Status:** Implemented — awaiting review
**Date:** 2026-12-11
**Scope:** Remaining chat capabilities, teacher workflows and Research &
Library integration for the WebView2 workspace, on top of R4a foundation,
R4b workspace and R4c AI integration.
**Verdict:** **GO WITH LIMITATIONS** — all R4d acceptance criteria met or
explicitly gated with evidence; limitations listed in §10.

---

## 1. Dependency- en paritymatrix (audit)

Bronnen: R3/R4a/R4b/R4c-rapporten, `chat_engine.py`, `bridge.py`,
Tk-pipeline (`apps/marwana_chat_parts/conversation.py::send`),
`worksheet_flow.py`, `attachments.py`, `providers.py`, `commands.py`,
`core/ai_lab.py`, git-geschiedenis van `apps/marwana_ai.py`.

| Capability | Tk-bron | Web-port | Status |
|---|---|---|---|
| Send-pipeline volgorde | `conversation.py::send` | `chat_engine._run` | Identiek (zie §4) |
| Slash-commando's | `commands.py` | `_slash_reply` | Identiek |
| Regenerate | `commands._regenerate_last` + `finish` variants | `regenerate()` + `_finish_success` | Identiek incl. variants |
| Variant-navigatie | `reactions._switch_variant` | `set_variant()` + UI | Identiek |
| Export | `chat_sessions.export_session_advanced` | `session.export` op | Identiek |
| Attachments (tekst) | `attachments.py` mixin | `attachments.*` ops + `_build_attachment_context` | Identiek |
| Vision | `send()` image-pad | `_run` stap 10 (ai_vision + ai_model_router) | Identiek |
| Worksheet B6-MS5 | `worksheet_flow.py` mixin | `_worksheet_step` (deelt regexen/dataclass) | Identiek, geen duplicatie |
| Lesworkflow G4.7 | `_lesson_workflow_step` | `_lesson_step` (R4c) | Identiek |
| Providerkeuze | `providers._on_provider_pick` | `provider.set_mode/set_model/discover_models` | Identiek |
| Lab read-only | `marwana_ai.py` (git) | `lab.catalog/host_profile/ollama_status` (R4b) | Identiek |
| Lab search/readme/releases | `marwana_ai.py` (git) | `lab.search/readme/releases` async | Nieuw, zelfde services |
| Lab approve/stage | `marwana_ai.py` + `ai_lab` | `lab.action` + `lab.confirm.request` round-trip | Idem + extra confirm-laag |
| Quality Engine | — | — | **Bevroren, onaangeroerd** |

## 2. Gewijzigde/nieuwe bestanden

- `apps/marwanai_web/chat_engine.py` — attachments/vision, worksheet-flow,
  regenerate+variants, Tk-volgorde, `_wait_for_idle`-deadlockfix.
- `apps/marwanai_web/bridge.py` — 15 nieuwe ops + file-picker + lab/
  provider/discover/event-routing.
- `apps/marwanai_web/host.py` — `app`-passthrough, native file-picker,
  selftest-brede poll-window (30s→240s).
- `apps/marwanai_web/static/index.html` — attach-bar, provider-segmenten,
  cloud-model-select, lab-zoekbalk, `dlg-rltext`, `dlg-labconfirm`.
- `apps/marwanai_web/static/workspace.js` — attachments-state,
  sessiewissel-streamrouting, variant-nav, error-kaart+retry,
  provider-settings, lab-acties, selftest-uitbreiding.
- `apps/marwanai_web/static/app.js` + `workspace.css` — i18n FALLBACK,
  componentstijlen.
- `locales/nl.json`, `locales/en.json` — 43 nieuwe `marwanai_f.*`-keys per taal.
- `tools/test_marwanai_web_r4d.py` — 24 nieuwe tests.
- `tools/test_marwanai_web_foundation.py` — gated-op-lijsten bijgewerkt
  (oplive-gegane ops verplaatst).

`core/*` is **niet** gewijzigd in deze fase (bestaande lokale
modificaties zijn onaangeroerd).

## 3. Sessiewisseling tijdens streaming (vereiste §3)

- Events dragen `request_id` én `session`; `state.streams` is een Map
  keyed op request_id; `streamFor()` matcht eerst op request_id, dan op
  session+in-flight.
- `selectSession()`/`newChat()` roepen `reattachStreams()` aan: streams
  van andere sessies blijven in de Map lopen maar renderen niet in de
  zichtbare transcript; bij terugkeer herattach het anchor-element.
- `session.delete` annuleert eerst de in-flight generation van die sessie
  (`engine.cancel_session`) — geen zombie-streams.
- Optimistische user-bubble wordt bij cancel/error verwijderd (Tk
  tail-clear parity); mislukt een regen, wordt de gepopte exchange
  verbatim hersteld (`regen_tail` in `_finish_cleanup`).

**Bewijs (ARM64 GUI, beide modes):** `js_switch_during_stream`,
`js_no_bleed_into_B`, `js_stream_done_after_return`,
`js_switch_persisted_once` — allen PASS met echte Ollama én mock.

## 4. Pipeline parity (vereiste §9)

`_run()` volgorde is identiek aan Tk `send()`:

1. `stream.start` event
2. slash-commando's (`_slash_reply`, zelfde commando-set)
3. G4.7 lesworkflow (`_lesson_step`)
4. **B6-MS5 worksheet-workflow** (`_worksheet_step`) — zelfde
   `is_request`/`_CONFIRM_RE`/`_CANCEL_RE`/TTL=1800s/`_WorksheetFlow`
   uit `worksheet_flow.py`; alleen UI-bound delen geport
   (`window.after` → thread, `_handle_local_response` → `_local_reply`)
5. sessie-snapshot: clean history + digest-aware model history
6. context-prefix: attachment-context + retrieval-context
   (vraagbank + library.json), correctie-nudge
7. mode-label (regen `mode_override`)
8. G4.2 intel + G4.5 math plan/visualisatie (advisory)
9. G4.6 tools (`select_tools`/`execute_plan`/`on_confirm` →
   `_confirm_tool`, ConfirmationBroker single-use)
10. **vision-pad** (R4d): `prepare_images` → `ai_model_router.route` →
    cloud-vision alleen via bestaande provider-plan + consent;
    `local_only` kan nooit cloud vision selecteren
11. social intent (wordt overgeslagen bij image-attachments — Tk parity)
12. G3.5 provider routing (`plan_for_chat`, consent-lambda,
    `plan_involves_cloud`)
13. stream: provider (`router.stream`) of lokaal (`ollama_chat_stream`)
14. `_finish_success`: math-verify badge (cloud), variants,
    diagnostics-merge, persist, autotitle, compaction

**Bewust afwijkend:** worksheet-`open_math_studio` krijgt `self._app`
(None in headless selftest → bedrade foutpad getest); Tk's
`_pending_variants`-stash is vervangend door `regen_tail`-snapshot
+`pending_variants` op `_Gen` (zelfde semantiek, veiliger bij busy-race).

**Geverifieerde parity-tests:** `test_parity_worksheet_uses_tk_regexes`
(selfde functiemembers), `test_parity_attachment_constants_shared`
(`ui.chat_display` allowlist), `test_parity_provider_choices_match_chat_bridge`,
`test_parity_no_second_storage_format`.

## 5. Regenerate en chatacties (§4)

- `chat.regenerate {session, mode?}`: pop trailing assistant-records +
  user-record → snapshots als `variants` → normale pipeline herhaalt
  met `model_message_override` (attachment-context wordt identiek
  meegezonden) → `_finish_success` voegt nieuwe answer toe als
  `active_variant`.
- Busy vóór mutatie checked; tweezijdige busy-check met verbatim
  restore; falen herstelt `regen_tail` — nooit data-loss.
- `chat.variant {session, index}`: clamp + persist + `session.updated`.
- UI: regenerate/retry/copy/export per assistant-bericht; error-kaart is
  persistent (overleeft anchor-cleanup) met retry-knop; variant-nav
  `‹ n/m ›`.
- `session.export {id, format}` → `export_session_advanced` naar
  `~/Documents/MarwanaOS`; test bewijst geen `api_key/bearer/sk-/password`
  in exports.

## 6. Attachments en vision (§5)

- `attachments.pick` → native `create_file_dialog` (multi-select,
  expliciete extensies-lijst); `attachments.add` valideert existencia,
  extensie (`SUPPORTED_FILE_TYPES ∪ IMAGE_EXTENSIONS`), max 10;
  `attachments.list/remove` voor chips in de attach-bar.
- Send consumeert pending attachments → `user_record.attachments` +
  `model_message` (regen-safe); tekst-bestanden als fenced context
  (`MAX_TOTAL_ATTACHMENT_CHARS`), vision-beelden via `prepare_images`.
- Vision-routering identiek aan Tk: `ai_model_router.route` → fallback
  cloud-vision via `vision_cloud_possible(config)` → anders
  `PROVIDER_OFFLINE`/`ATTACHMENT` retryable errors. Geen provider-code
  gewijzigd; consent loopt via `plan_for_chat(ask_consent)`.
- `session.create/select` ruimen pending attachments op (Tk parity).

## 7. Worksheet-workflow B6-MS5 (§6)

- Volledige port: request-detectie → async AI-spec-extractie
  (`ase.extract_worksheet_spec`) met deterministische
  `mdg.build_worksheet`-fallback → preview via `mdg.preview_text` →
  `_CONFIRM_RE` opent `apps.math_studio.open_math_studio(app,
  document=build.document)` → status `opened`; `_CANCEL_RE`/
  TTL(1800s)/max-8-flows identiek.
- **Geen generator-duplicatie** — zelfde module, zelfde dataclass.
- Bevestiging vereist vóór openen; er wordt niets automatisch opgeslagen.

## 8. Providerkeuze-UI (§7)

- Settings-dialog: gesegmenteerde Lokaal/Automatisch/Cloud,
  cloud-model-select (verborgen onder Lokaal — `cloud_picker_visible`),
  "Ontdek cloudmodellen" (expliciete actie → `provider.models`-event),
  read-only consent/free-tier-statusregel.
- `provider.set_mode` → `chat_bridge.apply_provider_choice` +
  `save_config` (identiek aan Tk `_on_provider_pick`);
  `provider.set_model` → `ai_catalog.cloud_model_choice` (display→api);
  `provider.discover_models` → `GeminiProvider().list_models()` async,
  caps in config zoals Tk lazy-fetch.
- Invarianten intact: `cloud_free_tier_only`, geen API-sleutels naar de
  frontend (alleen display-namen), DPAPI-ongewijzigd, geen automatische
  consent. Model-discovery is geen Free-Tier-bewijs (docstring + code
  ongewijzigd).

## 9. Research & Library (§8)

- Read-only (R4b) + nieuw: `lab.search` (GitHub, persisted candidates),
  `lab.readme`, `lab.releases` — async via `lab.result`-events,
  resultaatdialoog `dlg-rltext`.
- Mutations: `lab.action {approve|unapprove|stage}` → **altijd**
  `lab.confirm.request`-round-trip (120s waiter, single-use) →
  `lab.confirm.respond` → pas dan `ai_lab.approve_candidate` /
  `stage_download` (manifest-only, PermissionError-gate intact).
- `stage` vereist `source_url` http(s); frontend stuurt `candidate.url`.
- Onderscheid in UI: search/approve/reject labels + "Alleen-lezen"-status.

## 10. Bug gevonden en opgelost

**`_wait_for_idle` deadlock** (`chat_engine.py`): de helper hield
`self._lock` vast tijdens `time.sleep`-polling. Wanneer de
autotitle/compaction-worker de lock won, blokkeerde `_finish_cleanup`
(is same lock nodig) tot de 180s-timeout — engine bleef "busy", volgende
send werd rejected. Fix: lock per poll-cyclus vast/reset. Effect: test
suite van ~184s → 3.5s; reële UX-blokkade weg.

## 11. Testresultaten

| Suite | Resultaat |
|---|---|
| `test_marwanai_web_r4d.py` (nieuw) | **24/24 PASS** |
| `test_marwanai_web_foundation.py` | 44/44 PASS (2 tests herzien voor live ops) |
| `test_marwanai_web_chat.py` (R4c) | 22/22 PASS |
| **Totaal web-suites** | **90/90 PASS** |
| Core/AI-regressie (chat, lesson, provider, tool, vision, routing, consent, intent, lab) | **1114/1114 PASS** |
| ARM64 GUI selftest `--mock-ai` | **alle 43 checks PASS, 0 console errors** |
| ARM64 GUI selftest **echt Ollama** | **alle 43 checks PASS, 0 console errors** |

GUI-bewijs(R4d-specifiek, beide modes): attachments-list, provider
choice+picker, attach-bar/provider-segment DOM, sessiewissel tijdens
echte stream (geen bleed, persisted once), regenerate→variants
(single exchange), session.export.

## 12. Bekende beperkingen

- `attachments.pick` opent een native dialog — kan in headless/selftest
  niet geautomatiseerd worden (pytest dekking via `attachments.add`).
- Geen thumbnail-preview voor images (alleen chips met bestandsnaam);
  "preview waar passend" is bewust beperkt.
- `provider.set_model` met display "— geen —" wordt als api-naam
  doorgeschoven (`cloud_model_choice`-gedrag, Tk parity).
- Lab-UI is functioneel maar sober (statusregel i.p.v. Titanium-achtige
  detailweergave); `lab.action`-bevestiging is tekst+knoppen, geen
  verrijkt detailpaneel.
- `session.export` schrijft naar `~/Documents/MarwanaOS` (bestaand
  `export_session_advanced`-gedrag); geen(format-keuze in UI — menu
  biedt markdown default).
- WebView2-teardown BLEEF de bekende ~60s-tail vertonen bij
  window-destroy in deze run — inclusief shutdown is exit code 0 en
  geen orphan windows; de `daemon=True`-watchdog-fix uit R4b voorkomt
  de selftest-timer-variant van dit probleem.
- `chat.send`-payload accepteert geen `mode`-override (alleen regen);
  Tk's mode-keuze per bericht is UI-side config — niet per request.

## 13. Voorstel R4e

- Math-containers definitief aan MathLive koppelen + verificatiebadges
  in transcript (R4b-debt).
- Lab-detailweergave (readme/release-rendering, stage-status).
- Attachment-thumbnails + sleepstand-bevestigingsdialoog verrijken.
- Cutover-beslissing (Tk vs web) — opschonen van dode bridge-ops.
- Prestatietest grote transcripten (R3-benchmarks herhalen).

**Gestopt conform instructie — R4e wacht op expliciete goedkeuring.**
