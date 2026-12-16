# WP-MARWANAI-ANIMATION-23F — Phase 2 Integrated Classroom Validation

Datum: 2026-12-15 · Status: **klaar voor owner-acceptance**
Scope: integrale kwaliteitscontrole van fase 2 (WP-22 t/m WP-23E).
Validatie- en afrondingsstap — geen nieuwe features. Wel één
gerichte reparatie gevonden en uitgevoerd (zie §9).

---

## 1. Integrale architectuurcontrole

Geteste samenhang van alle fase-2-componenten in de echte
WebView2-preview (middellijn-spec, 41 checks):

| Controle | Resultaat |
|---|---|
| Interacties.follow-up (construct → class_question → predict) | PASS — elk type vuurt op zijn `at_ms`, pauzeert, en laat de volgende correct toe |
| Vragen heractiveren bij navigatie | **Gedeeltelijk — zie §9.** Onbeantwoorde interacties refiren correct na terugseek; beantwoorde niet (by design) |
| Constructies/meetwaarden tijdens interacties | PASS — PA=PB=10.0 exact tijdens sleep, snap_exact behouden |
| Replay na meerdere interacties | PASS — stop → `built=0, resolved=0, fired=0`, construct refiret |
| Docenttempo | PASS — play/pause, class_question- Verder, Prev/Next, scene-chips, playhead |
| Klassikale vraag zonder invoer | PASS — panel met alleen "Verder ▸", geen keuzes |
| Visuele rust | PASS — 0 label-overlaps, 0 buiten canvas, ghost verwijderd (WP-23D) |

**Architectuur-bevindingen:**

- `interactions.update()` vuurt alleen tijdens *playende* playback —
  een seek of gepauzeerde sprong forceert nooit een stale panel
  (WP-23E-ontwerp, nu afgedekt door `dismissPanel`,
  zie §9).
- Refire-semantiek: `time < at_ms - 50` wist `fired` (heractivatie),
  maar `resolved` blijft — een beantwoord predict/class_question
  wordt binnen een sessie **niet** opnieuw gesteld. Only de
  volledige replay-reset (`stop` / play-op-einde) wist `resolved`.
  Dit is consistent met Teacher-Led Mode: de docent navigeert voor
  uitleg, niet om de klas dezelfde vraag te laten beantwoorden;
  een herhaling vraagt expliciet om Stop→Play.
- Choice-effect-seeks lopen via `hooks.seek` direct (niet via
  `command('seek')`) — feedback-panelen blijven bewust open.

## 2. Resultaten per interactietype

| Type | Tested pad | Resultaat |
|---|---|---|
| `drag` | gelijkvormig: `k: 1→0.79` live param | PASS |
| `predict` | gelijkvormig + middellijn: panel → antwoord → feedback → play hervat | PASS |
| `choice` | gelijkvormig: panel + klikbare keuzes | PASS |
| `construct` | middellijn: 5 stappen (M,Q,lijn,P,R), constraints+snap_exact, done→success_feedback | PASS |
| `class_question` | middellijn: pauze → panel (geen keuzes) → Verder → play hervat | PASS |
| `presentation.moments` | alle 7 designs declareren moments; prev/next scrubbend ertussen | PASS |
| Prev/Next + pauze/hervat + replay | middellijn: seek-dismiss + refire + resolved-no-refire + full reset | PASS |

## 3. Wiskundige validatie per referentieanimatie

| Animatie | Gevalideerd | Bewijs |
|---|---|---|
| **Loodrechte middellijn** | M exact midpoint (snap_exact → (10,0)); MQ exact 90° op AB;∀P op lijn PA=PB | WebView2: PA=PB=**10.0** exact tijdens sleep; pixel-QA: oranje lijn 397px, pink marker 16px direct na connect |
| **Pythagoras** | `c = √(a²+b²)` afgeleid; a²+b²=c² live | QA: a=3,b=4→c=5; a=8,b=15→c=17; a=6,b=8→c=10; formule "36+144=180" live |
| **Gelijkvormigheid** | `ap=k·p`, `bp=k·q`, c′/c=k afgeleid; ratio's constant | QA: derived params correct (k=0.6→ap=3.6,bp=4.8); predict/choice-flow |
| **Functies** | `y={a}·x+{b}`, `y={a}·x²+{b}` parametric curves | QA lineair + kwadratisch: canvas niet-blank, scenes/labels correct, Δy-label |
| **Oppervlakte/omtrek** | `area=w·h`, `per=2(w+h)` afgeleid | spec-gevalideerd (Python 212/212) |

## 4. WebView2-resultaten (echte preview, HeadlessEdge)

| Spec | Resultaat |
|---|---|
| loodrechte_middellijn | **41/41 PASS** (incl. 3 nieuwe WP-23F-checks) |
| pythagoras_klassiek | **30/30 PASS** |
| gelijkvormig_driehoeken | **23/23 PASS** |
| functie_lineair | **18/18 PASS** |
| functie_kwadratisch | **18/18 PASS** |
| construct-pixel-QA (middellijn) | **10/10 PASS** |

Screenshots/pixelbewijs in `tools/qa_artifacts/` — pixel-hits per
stap (orange=397 na connect, pink=16, teal/green meetlijnen) en
per-spec `*_final.png`. Geen JS-errors in enige run.

## 5. Replay- en navigatietests

- **Stop → Play** = `_fullReset()`: positie 0, parameters naar
  defaults, `interactions.reset()` (construct, resolved, fired,
  panels, extraEntities). WebView2-verified na volledige
  constructie + predict-antwoord.
- **Play op einde** = idem (`_maybeReplayReset`).
- **Prev/Next** = seek tussen `presentation.moments[].at_ms`.
- **Scene-chips** = seek naar scene-start (`pos=8000 at=8000` verified).
- **Playhead** = `command('seek')` → `seekHooks` → `dismissPanel()`.

## 6. Didactische beoordeling

| Animatie | Wisk. correct | Didactische opbouw | Klassikaal | Docentcontrole | Visuele rust | Interactie-doel | Begrip |
|---|---|---|---|---|---|---|---|
| Middellijn | ✓ exact | ✓ construct→vraag→ontdek→controle | ✓ class_question | ✓ Further/Prev/Next | ✓ 0 overlaps | ✓ elke ix heeft doel | ✓ PA=PB-driver |
| Pythagoras | ✓ c=√ | ✓ visual→text→visual | ✓ geen storende ix | ✓ geen auto-pauze | ✓ | n.v.t. (zuiver visual) | ✓ vierkant-opvulling |
| Gelijkvormig | ✓ k-ratio's | ✓ drag→predict→choice | ✓ Q&A didactisch | ✓ | ✓ | ✓ ontdekken→kiezen | ✓ ratio-blijft |
| Functies | ✓ parametric | ✓ visual→text→visual | ✓ | ✓ | ✓ | n.v.t. | ✓ Δy-verklaring |

Een technische PASS is hier **geen** didactisch bewijs — de
beoordeling hierboven is apart gemaakt op basis van de spec-inhoud
(prompts, moments, interactie-volgorde) én de gerenderde output.

## 7. Gerichte reparatie (1×, minimale scope)

**Gevonden:** bij een docente-initiated seek (playhead, Prev/Next,
scene-chip, host-seek) bleef een open predict/choice/
class_question-paneel visible staan op een moment dat het paneel
niet meer bijhoorde — op een digibord verwarrend.

**Fix (geen architectuurwijziging):**
- `animationInteractions.js`: `panelKind` (`qa`/`class`/`construct`)
  + `dismissPanel()` — sluit alleen transient panels.
- `animationPreviewApp.js`: `seekHooks[]` op de store; `command('seek')`
  triggert ze. Effect-seeks (`hooks.seek`) bypassen dit pad →
  choice-feedback blijft open.
- Construct-panel blijft bewust open (stap-gebonden, niet
  moment-gebonden).

**Regressietests:** JS-harness `dismissPanel`-suite (panelKind
qa/class gesloten, construct behouden, resolved intact) +
WebView2-checks: "teacher seek dismisses panel",
"unresolved predict refires after seek-back",
"resolved predict does not refire on navigation".

## 8. Bekende beperkingen

- **Resolved-interacties refiren niet** binnen een sessie bij
  navigatie (by design; volledige replay reset alles).
- **class_question op vaste `at_ms`** — geen adaptieve klasreactie.
- **Construct-panel overleeft een seek** (stap-gebonden).
- **AI-gegenereerde specs** (buiten de catalogus) zijn niet in deze
  WebView2-suite gedekt — de catalogus-dekking is wel compleet.
- **Prev/Next is moment-gebaseerd** — geen vrije milliseconde-seek
  via die knoppen (playhead kan dat wel).

## 9. Eventuele didactische verbeterpunten (niet gerepareerd)

- De middellijn-spec toont nog PA/PB- én RA/RB-meetwaarden
  tegelijkertijd na de constructie — didactisch verdedigbaar als
  moment-5-vergelijking, maar een nog rustiger variant zou RA/RB
  pas bij de predict tonen. Geen fout; keperskeuze gelaten.
- `pythagoras_areas` heeft twee `visual_text`-momenten — controle
  of de tweedetext-moment niet redundant is, is een owner-keuze.

## 10. Eindadvies

**GO** — alle fase-2-onderdelen werken integraal samen in de echte
WebView2-preview; één stale-panel-reparatie is gerichte en
testgedekt; wiskundige correctheid is pixel- en getalsgewijs
geverifieerd; de Teacher-Led Classroom Mode wordt door alle
specs correct ondersteund.

**Owner-testinstructie:** open de preview met de middellijn-spec,
loop de constructie → class_question (Verder ▸) → predict →
Prev/Next → Stop→Play. De animatie gedraagt zich als een
docent die tempo bepaalt; geen enkele interactie vereist een
individuele leerling.
