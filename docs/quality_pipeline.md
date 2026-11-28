# MARWANA AI — Quality Pipeline (Fase 5B, frozen)

Status: **GEVALIDEERD & BEVROREN**. Deterministische kern is de
stabiele productiebasis; AI-laag is optioneel en fout-tolerant.

## Architectuur

```
gebruikervraag → Ollama-antwoord → _maybe_quality_check (achtergrond-thread)
  → run_quality_pipeline(model, question, answer)
      1. _classify_answer_type → lesson_plan | worked_math | explanation | general
      2. Layer A: deterministic_math_check (exact, geen AI)
      3. _embedded_math_claims (alleen lesson_plan/worked_math/explanation)
      4. lesson_plan: _structure_check + didactic_rules_check
      5. lesson_plan: review_answer (AI, optioneel, 90s timeout)
      6. _synthesize_overall → overall_status/coverage/confidence/technical_ok
      7. improve_answer (max 1 ronde, 120s) → hercontrole → adoptie/afwijzing
  → QualityReport.to_dict() → msg["quality"] → chat_sessions.json
```

## Antwoordtypen

- `lesson_plan` — lesplan-structuur met didactische controles.
- `worked_math` — uit te werken wiskundeopdracht (incl. directe
  expressies: "Los 3x+5=2x-7 op.").
- `explanation` — didactische uitleg zonder opgave.
- `general` — overige vragen; **geen** didactische review.

## Deterministische controles

- **Wiskunde**: exacte rationele verificatie (`math_verifier`) +
  embedded claims (`=`, afgeleiden `f'(x)=` — die vereisen de
  functie-definitie in dezelfde tekst).
- **Structuur** (9 checks): doel, tijdsplanning (deduplicatie,
  samenvatting+detail), differentiatie (echte niveaus, niet alleen
  labels), evaluatie, begrippenoverlap e.a.
- **Didactische regels** (6 checks): doel-toetsbaarheid, evaluatie-
  match, tijdsrealiteit, activatie, instructie e.a.

## AI-review (optionaal)

- JSON-review met 8 criteria; `DidacticReview.ok` scheidt technische
  uitvoer van inhoudelijk oordeel. Timeout/ongeldige output →
  `ok:false` → **nooit** als inhoudelijke afkeuring.
- `_UNSUITABLE_*_MODELS`: technisch falende modellen worden overgeslagen
  i.p.v. herhaald te timeouten.

## Verbetering & adoptie

- Max 1 ronde. Hercontrole: deterministisch altijd; AI-review alleen
  als origineel review betrouwbaar was.
- **Claim-signature-gate**: elke incorrecte oorspronkelijke claim vereist
  een verified opvolger met dezelfde signatuur; verdwenen claim ≠ hersteld;
  nieuwe fout blokkeert adoptie.
- Adoptie alleen als niet slechter op alle assen én beter op ≥1.
- `improvement` record: `accepted` (tekst in `msg["variants"]`, geen
  duplicaat) / `rejected` (voorstel ≤12000 tekens, read-only preview,
  nooit variant) / `failed` (technisch, geen tekst).

## Opslag

`msg["quality"] = report.to_dict()` in `chat_sessions.json`.
`improved_text` wordt nooit gepersisteerd; varianten leven in
`variants`/`active_variant`. `from_dict` is volledig tolerant
(onbekende/ontbrekende/corrupte velden → defaults, geen crash).

## Fout- & annuleringsafhandeling

- Annulering: `cancel_event` bij nieuw bericht en bij sluiten →
  `error="Kwaliteitscontrole geannuleerd."`
- Timeout: review 90s, improve 120s — technische outcome, geen
  inhoudelijk oordeel.
- UI: alle widget-updates via `window.after(0, …)`; worker op
  daemon-thread; indicator via `_quality_running`.

## Vastgelegde garanties

1. De deterministische kern is gevalideerd (106 permanente tests).
2. AI-review en AI-verbetering zijn optioneel; live succes met de
   huidige ≤1.7B modellen is **niet aangetoond** (timeout- Paths zijn
   wel live getest en falen eerlijk).
3. Een technische AI-fout wordt nooit als inhoudelijk oordeel getoond.
4. Een niet-geverifieerde wiskundige bewering wordt nooit als correct
   gemarkeerd (`unsupported`/`not_checked` blijven eerlijk).
5. Een afgewezen verbetering vervangt nooit het origineel antwoord
   en is nooit via ‹ › selecteerbaar.

## Numerieke robuustheid (5B.9.1)

`from_dict`: `_num()`/`_int()` — onparseerbare coverage/confidence/
didactic_confidence/rounds → default 0, **zonder clamping**.
NaN/Infinity/nagative/>1 worden behouden (JSON kan NaN niet stores;
handmatige corruptie theoretisch). UI `_quality_report_model` heeft
eigen try/except + `if cov:`-guard: niet-numeriek → 0.0, NaN/inf →
weekt "nan%"/"inf%" (cosmetisch, geen crash). Geen reproduceerbaar
functioneel probleem gevonden → geen wijziging (freeze).

## Testen

`python tests/quality_pipeline/test_*.py` — 4 bestanden, 106 tests,
deterministisch, geen live Ollama vereist.
Live-artefacten: `tools/_tmp_fase5b91_*.png` (4 screenshots),
`tools/_tmp_fase5b9_live.json`.

## Toekomstige aandachtspunten (geregistreerd bij freeze, Fase 5B.10)

1. Veilige weergave van NaN, Infinity en percentages buiten 0–100%
   in het kwaliteitsrapport (momenteel cosmetisch: "nan%"/"inf%"/">100%").
2. Handmatige visuele inspectie van de vier Quality UI-screenshots
   in `tools/_tmp_fase5b91_*.png`.
3. Live validatie van AI-review en AI-verbetering met een krachtiger
   lokaal model (>3B); huidige ≤1.7B modellen halen de 90s/120s
timeouts niet.
