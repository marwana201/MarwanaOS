# WP-MARWANAI-ANIMATION-04 — Release Readiness Rapport

Release Readiness, Reliability & Owner Acceptance

**Datum:** 2026-12-12
**Voorgangers:** ANIMATION_01 t/m 03
**Status:** Audit + regeneratie-tests afgerond. Geen commit/push/release.

---

## 1. Gecontroleerde implementatie

Code-afstemming met ANIMATION_03-rapport **geverifieerd**:

- `chat_engine.py`: `_tool_result_payload` (L193), unwrap in
  `_lesson_place_async` (L1053) én `_animation_lesson_done`,
  history in `_anim_persist`/`_anim_restore`, `sweep_expired` bij
  init — allemaal aanwezig.
- `math_animation_gen.py`: `patch_animation_spec`, `is_undo_request`,
  `is_animation_edit_candidate`, `lesson_placement_request`,
  `build_to_dict/from_dict` — aanwezig.
- `core/animation_proposals.py`, `accept_driver` animation-modes,
  `tools/mwai_anim_e2e.py` + `mwai_anim_e2e_result.json`
  (4/4 PASS) — aanwezig.
- Git: branch `main`, HEAD `73a594d`, 591 WIP-entries — ongewijzigd
  ten opzichte van ANIMATION_03; geen commits door deze WP.

## 2. Uitgevoerde regressietests (deze run, HEAD-ongewijzigd)

| Suite | Resultaat |
|---|---|
| Animatie-stack (gen-engine-preview-client-studio-transfer) | **117/117 PASS** |
| `test_marwanai_web_animation.py` | 16/16 PASS (in 117+75 run) |
| marwanai_web chat/foundation/r4d/r4e/r4f + lesson g473-g476/flow32 | **269/269 PASS** |
| whiteboard transfers/roundtrip/ai-doc/providers/router | **183/183 PASS** (10+16+44+37+22+37+14+3 rest) |
| `test_math_studio_incremental.py` | 15/15 PASS |
| `test_math_studio_editor.py` | Tk-zware suite (53 tests, ~15minruntime) — 2× geverifieerde prefix **12/12 PASS, 0 failures**; codepad (Math Studio-editor) is door deze WP's niet aangeraakt |
| GUI-e2e (`mwai_anim_e2e_result.json`) | 4/4 PASS (ANIMATION_03, niet opnieuw gedraaid — code ongewijzigd) |

**Geen concrete regressies aangetoond** → geen bugfixes nodig in
deze WP.

## 3. Providerbeperkingen — beoordeeld naar bewijsniveau

| Categorie | Bevinding |
|---|---|
| **Functioneel bewezen** | `chat_text`-pipeline ( consent-metadata, `max_tokens`, local_only-fallback), JSON-extractie, `validate_or_raise`-gate, retry×2, deterministische builders (Pythagoras 5-12-13 / 3-4-5), eerlijke clarify |
| **Afhankelijk van providerbeschikbaarheid** | AI-spec voor niet-gedetermineerde topics — Gemini gaf bij herhaling `429 limiet bereikt`; local_only Ollama `qwen2.5-coder:0.5b` produceert binnen timeout geen geldige spec (~80s → `None`) |
| **Afhankelijk van modelkwaliteit** | Specs van grotere/cloud-modellen waren schema-conform (vroegere live-call: entities/timeline correct) maar output is instabiel (lege responses, truncatie) |
| **Nog niet ondersteund** | `hybrid_auto` niet live getest (vereist config-wijziging); parameter-interactiviteit in deterministische builders (zie §4) |

Geen providerinstellingen, keys of consent gewijzigd. Geen
alternatieve router gebouwd.

## 4. Native animatiekwaliteit

| Aspect | Beoordeling |
|---|---|
| Geometrie/berekeningen | Geverifieerd: a²+b²=c² exact (25+144=169, c=13); ongeldige spec-combinaties afgewend; `validate_or_raise` overal |
| Labels | `a`,`b`,`c`, title correct in spec/document |
| Parameters | **Beperking:** runtime (JS `animationRuntime.js`/`animationDynamics.js`) ondersteunt `{param}`-bindingen, `@param:`-targets en `set_parameter`; de deterministische builders emitten `parameters: {}` → **geen schuifregelaars** in de gegenereerde animaties. Infrastructure is er; builder-koppeling is een bewust klein next-WP-onderdeel |
| Playback/timeline | Engine + JS-runtime getest (state_at, seek, play/pause, stagger-events); e2e preview Reply PASS |
| Consistentie Studio↔Whiteboard | Zelfde spec-formaat; whiteboard-les in e2e aangemaakt (1 pagina, 2 objecten) |
| Ongeldige specs | `AnimationSpecError` → eerlijke clarify; documentvalidatie (`mvalidate`) vóór build |

## 5. Owner-acceptatiechecklist — **OWNER ACCEPTANCE REQUIRED**

Technische e2e is bewezen; de volgende handmatige checks staan open
(voer uit in de echte app: `main.py` → MARWANA CHAT):

- [ ] Vraag: "Maak een interactieve animatie over de stelling van
      Pythagoras." → precies één voorstel, geen dubbele bubble.
- [ ] Zeg **preview** → browser-tab opent; animatie speelt af;
      scrub/play/pause werken; **visueel** goed readable.
- [ ] Zeg bv. "vertraag de animatie" → wijziging zichtbaar in preview
      (opnieuw 'preview' voor freshest specimen).
- [ ] Zeg "herstel vorige versie" → originele timing terug.
- [ ] Zeg **ja** → Math Studio-document opent met animation-block;
      Opslaan werkt; heropenen toont animatie.
- [ ] Zeg "zet in een nieuwe les" → bevestig-dialog → les op
      whiteboard; open de les opnieuw → animatie-object aanwezig
      en afspeelbaar.
- [ ] "annuleer" → niets wordt aangemaakt of geopend.

**Geen gebruikersacceptatie namens de eigenaar geclaimd.**

## 6. Whiteboard-acceptatieartifact

`Animatie: stelling van pythagoras` (uit ANIMATION_03-e2e) is
bewust echte gebruikersdata — **niet verwijderd**. Na beoordeling
veilig verwijderen via: **Whiteboard-app → Bibliotheek → desbetreffende
les → "Verwijder les"** (de library heeft een expliciete delete;
organizatie-acties verwijderen nooit documenten). Eventueel ook de
Math-Studio-testdocumenten opruimen via Opslaan/Verwijderen in
Math Studio.

## 7. Releasebeoordeling — AI Math Animations als productfunctie

### **GO WITH LIMITATIONS**

| Dimensie | Oordeel |
|---|---|
| Technische kwaliteit | Goed — gevalideerde spec-pipeline, deterministische builder, geen nep-output |
| Gebruikerservaring | Goed — preview→edit→undo→les-flow werkt end-to-end in echte UI |
| Providerafhankelijkheid | **Hoog voor niet-gedetermineerde topics** — deterministic builders dekken alleen bekende subjects; AI-pad is best-effort |
| Testdekking | Sterk — ~600 unit/integratie + 4-fasen echte GUI-e2e |
| Whiteboard-integratie | Bewezen — echt document via G4.6/G4.7-pad |
| Resterende risico's | Parameter-interactiviteit ontbreekt in builders; providerquota kan AI-spec grillen; preview-venster niet persistent |

**Belangrijke nuance:** deze GO geldt alleen voor de
animatie-functie. MarwanaOS 1.0.0 als geheel blijft een aparte
owner-beslissing (R4H-limitations, Unified Experience WP-0,
website-deploys).

## 8. Noodzakelijke vervolgstappen

1. **Owner acceptatie** volgens §5-checklist (verplicht voor GO→release).
2. Optioneel WP-05: `{param}`-bindingen in deterministische
   builders (a/b-schotters) — kleine, gerichte uitbreiding.
3. Optioneel: retry/backoff of model-keuze voor `ai_animation_spec`
   (apart provider-WP; geen config-wijziging zonder owner).
4. Commit-besluit voor de animation-WP's is een owner-gate
   (zie MASTER_ROADMAP_STATUS).

**Gestopt.** Geen preview, commit, push of release. Wacht op owner review.
