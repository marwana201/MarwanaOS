# WP-MARWANAI-ANIMATION-02 — Integratierapport

Native Animation Integration, Lesson Workflow & Conversational Editing

**Datum:** 2026-12-12
**Voorganger:** WP-MARWANAI-ANIMATION-01 (`ANIMATION_01_INTEGRATION_REPORT.md`)
**Status:** Implementatie + tests afgerond. Geen commit/push/release.

---

## 1. Architectuuranalyse

### Bewezen implementatie (uitgevoerd en getest)

| Onderdeel | Locatie | Status |
|---|---|---|
| Animatie-intent + spec-bouw | `core/math_animation_gen.py` | Berekend + getest |
| Preview→bevestig-flow | `chat_engine._animation_step` | Berekend + getest |
| Math-Studio-document met animation-block | `mag.build_animation` → `build_document` | Berekend + document-validatie |
| Geïsoleerde preview (token-auth) | `MathAnimationPreviewClient` | Bestaat + tests |
| **G4.7-lesplaatsing** | `mag.lesson_placement_request` → `whiteboard.add_lesson` via G4.6-executor | Nieuw — zie §2 |
| **Conversations patches** | `mag.patch_animation_spec` + `is_animation_edit_candidate` | Nieuw — zie §4 |
| **Durable proposal-store** | `core/animation_proposals.py` (nieuw) | Nieuw — zie §6 |
| AI-spec extractie | `mag.ai_animation_spec` → `ai_spec_extract.chat_text` | extended; zie §5 |

### Architectuurbesissing (gerapporteerd, geen tweede workflow)

De lesplaatsing hergebruikt **exact** het bestaande pad:
`whiteboard.add_lesson` tool → `ToolRequest` → `_get_tool_executor()`
(G4.6-executor met confirm/audit) → `lesson_workflow.placement_message`.
Er is géén tweede lesworkflow en géén parallel documentmodel. De
adapter is `lesson_placement_request()`: één klein apparaat dat een
`AnimationBuild` omzet naar een gevalideerde `lesson_spec` met
`items: [{kind:"text"},{kind:"animation"}]`.

`core/lesson_whiteboard.validate_lesson_spec` is **minimaal uitgebreid**:
`"animation"` toegevoegd aan de toegestane item-kinds (was al de
native whiteboard-itemsoort via `whiteboard_bridge.document_to_items`).
Geen andere G4/G4.6/G4.7-code gewijzigd.

## 2. G4.7-integratie

Flow in `_animation_step` (chat_engine.py ~1282-1428):

1. Gebruiker: "Ik wil een animatie van Pythagoras…" → `_animation_ai_start`
   (async build, token-publish, latest-wins).
2. Preview-bericht getoond; open `_AnimFlow` met `status="preview"`.
3. Gebruiker: **"Zet in een nieuwe les"** → `_ANIM_LESSON_RE` →
   `_animation_place_lesson`.
4. `lesson_placement_request` bouwt `whiteboard.add_lesson` args;
   `validate_lesson_spec` moet slagen (test: `[]` problems,
   items `["text","animation"]`).
5. `status="placing"` → async worker → executor.execute met
   `on_confirm` (bestaande consent-flow) → `_animation_lesson_done`.
6. Succes = `ok && document_id` → `wf.status="done"`, flow forgotten,
   proposal verwijderd, `lesson_workflow.placement_message` reply.
   Mislukking → status terug naar `preview`, eerlijke error-tekst.

**Bescherming:**
- Geen document bij annuleren/mislukking (`_anim_forget` + geen executor-call).
- Bestaande lessen worden nooit aangeraakt — `add_lesson` maakt een
  *nieuw* document met stabiele `request_id` (idempotent).
- Dubbele bevestiging: `status=="placing"` blokkeert confirm én
  cancel met eigen melding; `status=="done"` blokkeert alles.
- `test_lesson_workflow_g475/g476`, `test_lesson_whiteboard_g474`,
  `test_lesson_content_g473` — alle PASS (geen regressie).

## 3. Math Studio-integratie

Ongewijzigd t.o.v. ANIMATION_01: `ja` opent `wf.build.document`
via `open_math_studio` (of `deps["mathstudio_open"]`-hook). Document
bevat `format: MarwanaMathStudio` + animation-block;(ID's en
instellingen blijven in `spec.scene.entities` / `timeline`).
`tools/test_math_studio*.py` — PASS.

## 4. Conversational editing

`core/math_animation_gen.py`:

- `is_animation_edit_candidate(msg)` — pre-filter zodat willekeurige
  chat de patcher nooit bereikt.
- `patch_animation_spec(spec, msg)` — **deterministische patch-functies**
  op de spec (geen rebuild):
  - `_pythagoras_sides` — "verander zijde a naar 6" → recompute b/c;
    ongeldige combinaties (a=3,b=12 → geen rationale driehoek) →
    `AnimationSpecError`, spec blijft ongemoeid.
  - `_patch_duration` — "vertraag", "duurt 8 seconden", "20% groter"
    (factor-bug 0.20→1.20 hersteld), "2x zo snel".
  - `_patch_color` — "verander de kleur van de vierkanten" →
    `_COLOR_MAP` (nl/en), target-filter `_TARGET_RE`.
  - `_patch_stagger` — "laat de vierkanten één voor één verschijnen" →
    timeline herschreven met offsets, entity-id's behouden.
  - `_patch_loop` — "herhaal oneindig" → `loop: true`.
- `is_undo_request` + `wf.history` (cap 8) → "herstel vorige versie".
- `rebuild_document(build, new_spec)` — herbouwt alleen document
  uit gepatchte spec; ongewijzigde entities/posities/parameters
  blijven identiek (patches muteren spec-dicts in-place op
  expresa-doelen).
- `_animation_edit` in engine: bij succes `anim_edited` + preview-
  tekst; bij `AnimationSpecError` eerlijke tekst; bij andere fout
  `anim_build_failed`. History-push vóór rebuild is conservatief
  veilig: bij rebuild-fout blijft `wf.build` de oude build en
  staat de pre-patch-build extra in history — undo werkt dan op de
  pre-edit staat. Getest.

## 5. Echte providerresultaten

**Bug gevonden en hersteld** in `core/ai_spec_extract.chat_text`:

1. `ProviderRequest(max_output_tokens=…)` → TypeError (param heet
   `max_tokens`) — de functie returnde **altijd** `None`. Elke
   AI-spec-extractie (animations én G4.7-lesextractie) was dood.
2. `plan_for_chat` returnt `None` bij `provider_mode=local_only` →
   chat_text had geen local fallback.
3. Cloud-consent: provider gate eist `metadata["cloud_consent"]`;
   chat_text discardde de consent uit `plan_for_chat`.

Fix (klein, gericht): `max_tokens`, local_only-fallback via
`router.plan_request(cloud_consent=False)`, en
`metadata={"cloud_consent": consent}`. Geen providerconfig
gewijzigd; `provider_mode=cloud_only` ongewijzigd.

**Live-test (echt Gemini 3.6 Flash, user's config):**
- `chat_text("Antwoord: OK")` → `'OK'` (1.9s). ✅
- `ai_animation_spec` met echte NL-prompts → provider produceert
  valide JSON-shape (getest: xmlns-kubus spec met entities/timeline),
  maar **instabiel**: ~50% van de calls levert lege string of
  getrunceerde JSON (max_tokens/timeout). Met 1 retry
  (`for _attempt in range(2)`) nog niet betrouwbaar genoeg voor
  niet-Pythagoras-topics.
- **EerlijkeSlotsom:** AI-spec-pad is mechanisch correct
  (prompt→JSON→`validate_or_raise`→clarify-fallback), maar de
  real-world betrouwbaarheid hangt af van de provider. Deterministische
  builders (Pythagoras e.d.) dekken de referentiecase; alle andere
  topics clarificeren eerlijk i.p.v. nep-resultaat. Geen nep-afbeelding,
  geen verzonnen links — consistent met §7 van het WP.

## 6. Previewstatus en herstel

**Nieuw:** `core/animation_proposals.py` — JSON-store in
`AI_LAB_DIR/animation_proposals.json`, TTL 1800s, atomic write met
retry (Windows `os.replace`-race).

- `_anim_persist` bij elke flow-overgang (build, edit, undo).
- `_anim_restore` bij flow-commando's zonder open flow → herstelt
  `_AnimFlow` uit store (request_id nieuw, `created` teruggezet).
- `_anim_forget` bij confirm/cancel/plaatsing/expiry — geen dubbelen.
- `sweep_expired()` bij engine-init (net toegevoegd) + lazy expiry
  in `_anim_restore`.
- **Geen document zonder bevestiging** — de store bevat spec +
  document-dict, geen apart document of whiteboard-items.

Limiet: restore dekt *MarwanAI-herstart* en *sessiehervatting*;
de preview-HTML zelf is niet persistent (opENT fresh bij 'preview').

## 7. Pythagoras end-to-end

Getest in `test_math_animation_gen.py` (59 tests) + shell-verify:

- **5-12-13:** spec_entities 7, `a²+b²=25+144=169`, `c=13`;
  geometry gevalideerd; labels `a`,`b`,`c` correct.
- **3-4-5:** idem, c=5.
- **Ongeldige combo** (a=3,b=12 via patch) → `AnimationSpecError`,
  spec onaangeroerd.
- `animation_lesson_payload` → `validate_lesson_spec` → `[]` problems,
  items `['text','animation']`; `math_whiteboard_transfer` roundtrip OK.

## 8. Gewijzigde bestanden (deze WP)

| Bestand | Wijziging |
|---|---|
| `core/math_animation_gen.py` | +`patch_animation_spec`, `rebuild_document`, `is_animation_edit_candidate`, `is_undo_request`, `lesson_placement_request`, `animation_lesson_payload`, `build_to_dict/from_dict`; AI-retry |
| `core/ai_spec_extract.py` | `chat_text` bugfix (max_tokens, local_only, consent-metadata) |
| `core/animation_proposals.py` | **nieuw** — durable proposal-store |
| `core/lesson_whiteboard.py` | `"animation"` in allowed item-kinds |
| `apps/marwanai_web/chat_engine.py` | `_AnimFlow.history/status`, `_anim_persist/forget/restore`, `_animation_edit`, `_animation_place_lesson`, `_animation_lesson_done`, lesson/edit/undo branches, sweep bij init |
| `tools/test_math_animation_gen.py` | 59 tests |
| `tools/test_marwanai_web_animation.py` | 13 tests (edit/undo/lesson/persist) |
| locale `nl.json`/`en.json` | `anim_edited`, `anim_undone`, `anim_undo_empty`, `anim_placing_busy`, `anim_placing_cant_cancel`, `anim_opened_cant_cancel`, `lesson_placing` |

## 9. Testresultaten

| Suite | Resultaat |
|---|---|
| `test_math_animation_gen.py` | **59/59 PASS** |
| `test_marwanai_web_animation.py` | **13/13 PASS** |
| Animatie-stack (engine/preview/client/transfer/studio) | **114/114 PASS** (incl. bovengenoemde) |
| G4.7 + marwanai_web + studio + whiteboard | **339/339 PASS** |
| Provider/router (`g32`,`g33`,`ai_model_router`,`math_ai_document_integration`) | **110/110 PASS** |
| **Totaal** | **563 tests PASS, 0 FAIL** |

Let op: `test_math_animation_gen.py`+`test_marwanai_web_animation.py`
draaien in 4.4s samen (72 tests); de 114/339/110 runs hierboven zijn
de volledige regressie-sets.

## 10. Resterende beperkingen

1. **AI-spec provider-instabiliteit** — ~50% flaky responsen bij
   niet-deterministische topics; retry helpt partially. Deterministische
   builders + eerlijke clarify dekken dit.
2. Preview-HTML niet persistent na procesrestart (opent fresh).
3. `wf.history` = in-memory per flow; na restart is undo-history
   verloren (spec zelf blijft via proposal-store).
4. Conversational-edit dekt de vertaalde patch-set (duration/loop/
   stagger/color/size/Pythagoras-zijden); exotische requests vallen
   terug op `anim_modify_hint`.
5. Geen GUI/e2e-run van de volledige keten (WebView2) in deze WP —
   alle bewijzen zijn unit/integratie-tests + provider-smoke.

## 11. Advies volgende fase

1. **E2e-preview** (na owner-go): "Pythagoras→preview→zet in nieuwe
   les" in echte WebView2, incl. Math-Studio-open en heropenen van de
   les.
2. Provider: overweeg retry/backoff in `chat_text` zelf (i.p.v. per-
   call-site) of model-keuze voor spec-extractie (kleiner/resp.
   model) — apart WP-voorstel.
3. Optioneel: undo-history in proposal-store meesturen (kleine
   payload-toevoeging).
4. `ai_spec_extract.chat_text`-fix is gedeeld met G4.7-lesextractie —
   die profiteert automatisch; worth een regel in het G4.7-rapport.

**Gestopt.** Geen commit, geen preview, geen release. Wacht op eigenaar.
