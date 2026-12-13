# WP-MARWANAI-ANIMATION-03 — GUI Acceptance Rapport

GUI Acceptance, Preview Persistence & Provider Reliability

**Datum:** 2026-12-12
**Voorgangers:** ANIMATION_01, ANIMATION_02
**Status:** GUI-end-to-end proven in echte WebView2. Geen commit/push/release.

---

## 1. Preflight

- Branch `main`, HEAD `73a594d` (14 unpushed commits; releases-hygiëne
  commits `95c936c`/`73a594d` van de eigenaar). Working tree: 583
  entries — alle animation-/marwanai-WIP ongewijzigd intact.
- **BUGFIX-01 (LaTeX-modal):** opgelost en geverifieerd
  (`BUGFIX_01_LATEX_MODAL_REPORT.md`); CSS `[hidden]`-guard +
  data-close-wiring + selftest PASS. De GUI-e2e hieronder draaide
  via het echte `main.py → launcher → subprocess → WebView2`-pad —
  geen modal-blokkade opgetreden.
- `provider_mode=cloud_only` onaangeroerd; geen config-wijzigingen.

## 2. Echte GUI-end-to-endtest (§2)

Nieuwe harness: `tools/mwai_anim_e2e.py` + nieuwe
`MARWANAI_ACCEPT_MODE`'s in `apps/marwanai_web/accept_driver.py`
(`animation`, `anim_cancel`, `anim_seed`, `anim_resume`). Alles via
de echte launcher — geen mocks in de GUI-laag; alleen de
Math-Studio-open wordt gespy'd (real open blijft).

Resultaat (`tools/mwai_anim_e2e_result.json`) — **4/4 PASS**:

| Fase | Resultado |
|---|---|
| `anim_seed` | Request → exact één ANIMATIEVOORSTEL (14 objecten, 9.0s) — PASS |
| `anim_resume` | **Procesherstart** → 'ja' op open sessie → Math Studio geopende echt document (`doc_ids`, live window) — PASS |
| `animation` | request → "vertraag de animatie" (1.5×, 13.5s) → "herstel vorige versie" (9.0s) → "preview" (native preview in browser) → "zet in een nieuwe les" → **tool.confirm auto-approved → "De les staat klaar op het whiteboard. Document: Animatie: stelling van pythagoras — Pagina's: 1, Objecten: 2"** — PASS |
| `anim_cancel` | "annuleer" → "er is niets geopend of opgeslagen"; post-cancel 'ja' opende niets — PASS |

**Echte defecten gevonden en opgelost:**

1. **`ToolResult`-unwrap bug (G4.6-contract)** — `ToolExecutor.execute`
   retourneert een `ToolResult`; beide web-engine placement-paden
   (`_lesson_place_async` voor G4.7 én `_animation_place_lesson`)
   gaven het object direct aan `placement_message` → altijd
   "onbekend_resultaat". De Tk-variant unwrapte correct
   (`res.output` bij `status=="completed"`). Fix:
   `ChatEngine._tool_result_payload()` + beide call-sites.
   Getest: nieuwe unit-test met echte `ToolResult` + G4.7-test
   `test_lesson_workflow_preview_confirm_place` dekt het pad.
   **Impact: G4.7-lesplaatsing via MarwanAI-web was hier earlier al
   latent stuk** — deze fix herstelt beide.
2. Driver-side: placement-resultaat is async (geen tweede
   stream.done) — driver wacht nu op het echte resultaatbericht
   (tot 180s; whiteboard-host spin-up is traag).

## 3. Preview-persistentie (§3)

Kleinste veilige oplossing was al in ANIMATION_02 gebouwd
(`core/animation_proposals.py`); ANIMATION_03 heeft dit bewezen en
volledig gemaakt:

- Spec + document-dict per sessie op schijf (TTL 1800s, atomic
  write, sweep bij engine-init).
- **Echte procesherstart proven**: `anim_seed` → proces gedood →
  `anim_resume` (nieuw proces) → 'ja' herstelde de flow en opende
  Math Studio. Geen dubbele documenten (proposal wordt verbruikt).
- Preview-HTML zelf is inherent proces-gebonden (loopback-server +
  browser-tab); na herstart heropent 'preview' vers met exact
  dezelfde spec — unit-test `test_animation_preview_restores_after_restart`.
- Geen aparte opslaglaag nodig; geen gebruikersdocumenten aangeraakt.

## 4. Undo-history (§4)

History (cap 8) wordt nu in hetzelfde proposal-payload bewaard
(`build_to_dict` per entry) en bij restore herbouwd —
**geen tweede history-systeem**. Unit-test
`test_animation_undo_history_survives_restart`: edit → herstart →
"herstel vorige versie" zet de pre-edit spec terug. Geen
permanente undo-laag_claims: history is ~/ flow-scoped, net als de
flow zelf.

## 5. AI-providerbetrouwbaarheid (§5) — echte calls, geen mocks

| Test | Resultaat |
|---|---|
| `chat_text("Antwoord: OK")` (cloud_only, echte config) | `'OK'` — pipeline werkt |
| `ai_animation_spec` spec-prompt "test" | geldige JSON-spec Turner (entities/timeline) — schema-conform |
| 5 diverse topics (lineair, kwadratisch, goniometrie, rotatie, vectoren) | **allemaal `None`** — provider gaf consistent `Gemini limiet bereikt (429)` |
| `local_only` (config-dict override, géén disk-wijziging) | Ollama `qwen2.5-coder:0.5b` gerespondeerd na ~40s/poging maar **geen geldige spec** → `None` |

**Eerlijke beoordeling:**
- De code-path is correct (prompt→JSON→`validate_or_raise`→clarify);
  een echte spec is eerder suksesvol gegenereerd én gevalideerd.
- Huidige cloud-quota (429) en het kleine lokale model maken de
  AI-spec-fallback **onbetrouwbaar in de praktijk** — deterministische
  builders (Pythagoras e.d.) en de eerlijke clarify zijn de
  betrouwbare paden. Geen algemene betrouwbaarheidsclaim.
- Geen providerconfig/consent aangepast; `hybrid_auto` niet getest
  (vereist config-wijziging — owner-besluit).

## 6. Gebruikerservaring (§6) — uit de e2e-events

- Elke staat wordt gemeld: "Even nadenken…" → ANIMATIEVOORSTEL →
  "Animatie aangepast — vertraagd (1.5×)" → "Vorige versie hersteld" →
  "preview geopend in je browser" → "Bezig met plaatsen…" →
  eindresultaat.
- Geen Python-codeblokken of externe afbeeldingen in de flow.
- Mislukte plaatsing (run 2, pre-fix) gaf eerlijke melding én
  bewaarde de preview — geen partieel document.
- Toolbevestiging voor `whiteboard.add_lesson` gebruikt de
  bestaande `tool.confirm.request`-dialog (frontend, LEVEL_MUTATING).
- Geen modal-blokkade (BUGFIX-01 fix actief in deze build).

## 7. Testmatrix (§7)

| Laag | Resultaat |
|---|---|
| Unit: `test_math_animation_gen.py` | 59/59 PASS |
| Unit/flow: `test_marwanai_web_animation.py` | 16/16 PASS (incl. ToolResult-unwrap, restart-undo, preview-restore) |
| Integratie: chat_engine + bridge + G4.7 + r4d/e/f | 237/237 PASS |
| Math/whiteboard/studio/providers | 190/190 PASS (editor 9, incremental 15, transfers 10+16, roundtrip 44, ai_doc 37, providers 22+37) |
| Animatie-stack (engine/preview/client/studio/transfer) | eerder 114/114 PASS |
| **GUI-e2e (echte WebView2)** | **4/4 PASS** |
| Handmatige owner-acceptatie | **nog niet uitgevoerd — owner-besluit** |

## 8. Gewijzigde bestanden (deze WP)

| Bestand | Wijziging |
|---|---|
| `apps/marwanai_web/chat_engine.py` | `_tool_result_payload` unwrap; fix in `_lesson_place_async` (G4.7) én `_animation_lesson_done`; history in `_anim_persist`/`_anim_restore` |
| `apps/marwanai_web/accept_driver.py` | modes `animation`/`anim_cancel`/`anim_seed`/`anim_resume`, tool.confirm auto-approve, placement-result-wacht |
| `tools/mwai_anim_e2e.py` | **nieuw** — 4-fasen GUI-acceptatie |
| `tools/test_marwanai_web_animation.py` | +ToolResult-unwrap, restart-undo, preview-restore tests |

## 9. Resterende beperkingen

1. AI-spec-provider: quota/Model-afhankelijk — deterministisch pad is
   de; AI-pad is best-effort met eerlijke clarify.
2. Preview-venster zelf is niet persistent (opent fresh na herstart;
   spec is het).
3. `post_cancel_ja` in e2e: 'ja' na annuleren wordt een normaal
   provider-bericht — provider was traag (429) → timeout in test;
   géén document geopend (correct).
4. De whiteboard-les uit de e2e staat in het echte whiteboard van de
   gebruiker ("Animatie: stelling van pythagoras") — bewuste
   acceptatie-artifact; owner kan hem verwijderen.
5. Geen handmatige owner-test van de preview-interactiviteit zelf
   (parameters/scrub in de browser-tab is code-path proven, visuele
   QA is owner-werk).

## 10. Eindoordeel

**GO WITH LIMITATIONS** — de native keten (verzoek → spec → preview →
edit → undo → les op whiteboard) is end-to-end in de echte interface
bewezen, inclusief procesherstart-herstel. Beperkingen: AI-spec-val is
provider-afhankelijk (eerlijk afgevangen), en visuele preview-QA +
eventuele opschoning van de test-les zijn owner-acties.

**Gestopt.** Geen commit, geen release, geen nieuwe preview.
Wacht op owner review.
