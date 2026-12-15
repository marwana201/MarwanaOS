# ANIMATION_16 — Teacher-Mind to Student-Understanding

**Status:** GO WITH LIMITATIONS — awaiting owner review
**Scope:** reasoning layer + verdiepte Pythagoras Areas-design.
Geen nieuwe engine, interactietypen of renderer-uitbreidingen.

---

## 1. Audit van de didactische architectuur

De WP-09-laag had `didactics` met goal/arc/interactions/
audience/modes/scenes/misconceptions/student_role/conclusion —
een *presentatie*-structuur. Wat ontbrak was de **interne
 denkstructuur**: waarom is dit design goed voor déze
leerlingvraag, welke denkstap is de hobbel, en hoe bewijs je
dat het inzicht is geland. `didactic_check` measure wel
oppervlakte-eigenschappen (scènes, tekst, beweging) maar niet
didactische diepgang.

## 2. Ontwerp van de reasoning layer

Nieuw veld `didactics.reasoning` — een expliciete
`teacher_intent`-structuur met 8 velden
(`REASONING_FIELDS`):

| Veld | Inhoud |
|---|---|
| `goal` | concreet leerdoel |
| `prerequisites` | verwachte voorkennis |
| `hard_step` | de moeilijkste denkstap |
| `abstract_relation` | het niet-direct-zichtbare verband |
| `visual_discovery` | welke visuele gebeurtenis het verband ontsluit |
| `student_reasoning` | verwachte leerlingredenering |
| `strategy` | didactische strategie/boog |
| `proof_of_understanding` | toetsbare bewijs van begrip |

Helper `_reasoning(**kw)` + `_didactics(..., reasoning=)`.
`didactic_check`_extended: ontbrekende/onvolledige reasoning
→ **warnings** (geen errors — het is een
kwaliteitslaag). Alle 6 catalogus-designs hebben nu een
volledige reasoning (geverifieerd: `missing=[]`, 0 warnings).

## 3. Vertaling abstract inzicht → zichtbare wiskunde

Toegepaste mapping per design:

- **Pythagoras (areas):** insight "a²+b²=c² is een
  EVENWICHT tussen oppervlakten" → gekleurde vlakken per
  vierkant + numerieke brug `{a2}+{b2}={c2}` + tweede
  parametrische example.
- **Gelijkvormig:** insight "vorm invariant, maat schaalt" →
  k-sweeps met alle markeringen live + opgave tot
  afwijking=0.
- **Oppervlakte/omtrek:** insight "kwadratisch vs. lineair" →
  h-sweep met live area/per-labels.
- **Functies:** insight "parameters ≠ grafiekpunten" →
  continue hertekening + punt-op-grafiek.

Technieken gebruikt (alle binnen renderer-mogelijkheden):
continue transformaties, comparaison van twee situations,
correspondentie (overeenkomstige markeringen), invarianten
(hoeken), voorspelling→resultaat, concreet→algemeen
(tweede voorbeeld). **Niet gebruikt** (onmogelijk): morph
van polygon-punten (blend interpoleert geen arrays),
ware dissectie/hergroepering van vlakken.

## 4. Pythagoras-proefonderwerp (verdiept)

`_pythagoras_areas` timeline extended (9s → 13.4s):

1. Driehoek + zijden (0s) — opbouw
2. Vierkanten: c² eerst als "doel", dan a²/b² met eigen kleur
3. **Nieuw:** `predict`-label "voorspel: welke vlakken zijn
   samen even groot?" (3s) — denkpauze vóór uitleg
4. Oppervlakte-labels a²/b²/c² (5.4s)
5. **Nieuw:** `sum`-label "{a2} + {b2} = {c2}" (6s) —
   numerieke brug van vlakken naar formule
6. Formule + highlight (6.6–7.8s)
7. `@param:a`-sweep en terug (WP-12, behouden)
8. **Nieuw:** `vb`-label + **tweede voorbeeld** —
   `@param:a`→6 én `@param:b`→8 tegelijk (9–10.6s): alle
   vlakken herschalen live naar 6-8-10; dan terug naar
   `@user` (10.8–12.4s). Dit bewijst dat a²+b²=c² geen
   toeval van 5-12-13 is.
9. Eind-highlight (12.6s)

Renderer-geschiktheid: alle nouveau-elementen zijn
bestaande types (label/formula + `@param:`-tweens) — geen
nieuwe engine nodig.

## 5. Leerlingperspectief-evaluatie (§8)

Gesimuleerde denkmodellen (uitdrukkelijk géén
leerlingonderzoek):

**Moment 3s (predict-label):** "Nog geen formules — ik moet
zelf bedenken welk vlak de som is." → ACTIVE recall.

**Moment 6s (sum-label):** "25 + 144 = 169 — de getallen
kloppen echt met de gekleurde vlakken." → numerieke
bevestiging.

**Moment 9–10.6s (tweede voorbeeld):** "WACHT — de driehoek
verandert maar de gekleurde vlakken blijven 'kloppen'." →
generalisatie-aha.

**Mogelijke afleiding:** de sim-`vb`-label is statisch;
bij aangepaste user-parameters (a=7,b=9) toont de tween
6-8-10 een andere passing dan de ingestelde waarden — de
"@user"-return corrigeert dit visueel, maar de
`tweede-voorbeeld`-boodschap is dan iets verwarrend.
Beperking vastgelegd.

## 6. Testresultaten

| Suite | Resultaat |
|---|---|
| WebView2 QA pythagoras (areas, MACHINE VERDIEPT) | **30/30** — 10 labels, 0 outside, 0 overlap, max cover 0.05 |
| Python animatie-tests (9 bestanden) | **152/152** |
| didactic_check alle designs | 0 errors, 0 warnings, reasoning compleet |
| js_harness | 4/4 (ongewijzigd — geen JS-wijzigingen) |

Fixes tijdens implementatie: tuple-trailing-comma bug in
klassiek-reasoning (`base["didactics"] = _didactics(...),`
→ 1-tuple), test-hardcode `duration==9000` → spec-onafhankelijk.

## 7. Resterende beperkingen

- Reasoning is **metadata** — het stuurt de pitch/validatie,
  maar de generator "denkt" er niet live mee; er is geen
  AI-gedreven redeneerlaag.
- Geen dissectie/hergroepering van vlakken (renderer-beperking,
  eerlijk gesignaleerd).
- `vb`-label is statisch; bij user-parameter-afwijkingen
  kan de "nieuwe driehoek"-boodschap misleiden ( mitigated
  door "@user"-return).
- EN-content ontbreekt (NL-only specs, zoals WP-15).
- Leerlingperspectief is gesimuleerd, geen empirisch
  onderzoek.

## 8. Eerlijk advies over de volgende stap

De reasoning layer maakt de didactische intentie **expliciet
en toetsbaar** — een echte stap van "presentatie" naar
"leerlingbegrip". De Pythagoras-verdieping voegt predictie,
numerieke brug en generalisatie toe zonder de rust te
verliezen. **GO WITH LIMITATIONS**: fase 1 is nog
inhoudelijk sterker, maar de ware
leerlingvalidatie (echte classroom-test) is een
menselijke stap die code niet kan vervangen.

Volgende logische stap (buiten scope): owner review →
fase 2 (interacties) of classroom-pilot.
