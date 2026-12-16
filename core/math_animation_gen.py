"""ANIMATION_01 — natuurlijke taal → native MarwanaMathAnimation.

Spiegel van ``core.math_document_gen`` voor animaties: detecteert
en building een animatie-verzoek om in een **MarwanaMathAnimation**-
specificatie (schema v1, ``core.math_animation``), valideert die
altijd via ``validate_or_raise`` en zet hem in een gewoon
Math-Studio-document (``blank_document`` + ``animation_block``) —
hetzelfde documentmodel dat de editor, ``load_documents`` en de
whiteboard-overdracht al understands.

Grenzen (eerlijk, geen capability-fabricatie):

* De AI wordt **uitsluitend** gebruikt om een spec-JSON voor een
  onrecognized onderwerp voor te stellen; elke spec gaat door
  ``validate_or_raise`` en elke builder is deterministisch waar de
  wiskunde controleerbaar is (Pythagoras 5-12-13 is exact).
* Python-code, externe afbeeldingen of verzonnen links zijn
  **nooit** een animatie-resultaat — die paden bestaan hier niet.
* Een request zonder herkenbaar onderwerp levert een eerlijke
  clarify-reactie op, geen nep-resultaat.
* "Les met animatie" wordt een Math-Studio-document met
  animatieblok — de whiteboard-les-content (``lesson_content``)
  kent (nog) geen animation-item; dat wordt niet geveinsd.
"""
from __future__ import annotations

import math
import re
import uuid
from dataclasses import dataclass, field

from core.math_animation import (FORMAT, SCHEMA_VERSION,
                                 validate_or_raise)
from core.math_animation_studio import animation_block

GENERATOR_VERSION = "math_animation_gen/1"


class AnimationSpecError(ValueError):
    """Clarify-/path where no honest animation can be produced."""


@dataclass(frozen=True)
class AnimationBuild:
    spec: dict
    document: dict
    title: str
    topic: str
    duration_ms: int
    entity_count: int
    provenance: dict = field(default_factory=dict)


# ---------------------------------------------------------------------
# Intent detectie — generiek, geen exacte-zin-afhankelijkheid
# ---------------------------------------------------------------------

_ANIM_NOUN_RE = re.compile(
    r"\b(animaties?|animations?|animeer\w*|animate\w*|animated)\b",
    re.IGNORECASE)
# animatie-achtig zonder het zelfstandig naamwoord
_ANIM_HINT_RE = re.compile(
    r"\b(dynamisch\w*|bewee?g\w*|mov\w+|motion|schuifregelaar\w*|"
    r"glijdende?\s+(knop|regelaar)|interactieve?\s+(uitleg|"
    r"visualisatie|grafiek|demo|simulatie|voorstelling))\b",
    re.IGNORECASE)
_VERB_RE = re.compile(
    r"\b(maak\w*|create\w*|genereer\w*|toon\w*|laat\b[^.]{0,40}"
    r"\b(?:zien|tonen|bekijken)|visualiseer\w*|zet\w*|voeg\w*|"
    r"build\w*|make\w*|show\w*|give\w*|wil\w*|zou\s+willen|"
    r"demo\w*|simuleer\w*|teken\w*|animateer\w*)\b", re.IGNORECASE)

# Deictische visualisatie-vragen ("Visualiseer deze wiskunde") zonder
# concretiserend object — die horen in de animatie-flow (eerlijke
# clarify of AI-spec), niet in een model-omweg. Concrete
# "visualiseer de grafiek van …" blijft bij de verified
# wiskunde-visualisatielaag.
_DEICTIC_VIZ_RE = re.compile(
    r"\bvisualiseer\w*\b[^.]{0,50}\b(?:deze|dit|de\s+wiskunde|"
    r"deze\s+wiskunde)\b", re.IGNORECASE)

# "animatie in/als/naar een (nieuwe) les" of "les met animatie" —
# dit zijn container-verzoeken, geen les-OVER-animatie Designing.
_EMBED_RE = re.compile(
    r"\b(?:in|op|voor|als|naar)\s+(?:(?:een|het|mijn|nieuwe|deze|"
    r"dat)\s+)*les(?:document|je)?\b"
    r"|\bl(?:es|esdocument|esje)\s+met\s+(?:(?:een|deze|de)\s+)?"
    r"animatie"
    r"|\banimatie\w*\s+(?:in|op|voor|als)\s+(?:(?:een|het|mijn|"
    r"nieuwe)\s+)*les\b", re.IGNORECASE)


def _lesson_design_without_embed(message: str) -> bool:
    """True als dit een les-ONTWERP is ("les over animatie") en het
    animatie-verzoek niet als insluitsel is geformuleerd."""
    try:
        from core.lesson_workflow import is_request as _is_lesson
        if not _is_lesson(message):
            return False
    except Exception:
        return False
    return _EMBED_RE.search(message or "") is None


# ANIMATION_08A — 'bedenk zelf …' / 'verzin iets origineels': de
# docente geeft MarwanAI expliciet de artistieke vrijheid.
_SELF_IDEA_RE = re.compile(
    r"\b(bedenk|bedenkt|bedenk\s+zelf|verzin|verrast\w*|origineel\w*|"
    r"creatief\w*|interessant\w*|verrassend\w*|self[-\s]?idea|"
    r"surprise\s+me|bedenkt\s+zelf)\b", re.IGNORECASE)

# 'Maak een ANDERE/nieuwe variant' → roteert de design-keuze.
_VARIANT_RE = re.compile(
    r"\b(ander\w+|opnieuw|variant|verrast\w*|iets\s+anders|"
    r"nog\s+een\s+keer|verscheiend\w*|afwisselend\w*)\b",
    re.IGNORECASE)

# WP-09 — vage self-idea-'topics' die géén echt onderwerp
# constraints bevatten; "over iets wiskundigs" mag de
# zelf-keuze niet blokkeren, "over functies" wél.
_GENERIC_SELF_TOPIC_RE = re.compile(
    r"^(iets\b.*|wiskunde\w*|een\w*\s+onderwerp\w*|"
    r"wat\s+dan\s+ook|anything\b.*|something\b.*|whatever\b.*)",
    re.IGNORECASE)


def is_animation_request(message: str) -> bool:
    """True bij een concreet native-animatieverzoek.

    Vangt de NL/EN-formuleringen op zonder van één exacte zin af te
    hangen; sluit les-ontwerpen over animatie uit."""
    low = (message or "").strip()
    if not low:
        return False
    if _lesson_design_without_embed(low):
        return False
    noun = bool(_ANIM_NOUN_RE.search(low))
    hint = bool(_ANIM_HINT_RE.search(low))
    deictic = bool(_DEICTIC_VIZ_RE.search(low))
    self_idea = bool(_SELF_IDEA_RE.search(low))
    if not (noun or hint or deictic or self_idea):
        return False
    # met een animatie-naamwoord is het verzoek al duidelijk;
    # zonder naamwoord zijn expliciete signalen + een maker-werkwoord
    # vereist
    if noun:
        return True
    if _VERB_RE.search(low) and _ANIM_HINT_RE.search(low):
        return True
    # ANIMATION_08A: 'bedenk zelf een animatie' zonder expliciet
    # animatie-naamwoord — wel animatie-hint of deictische visualisatie
    # vereist, anders is 'bedenk een grap' geen animatieverzoek.
    if self_idea and (hint or deictic or _VERB_RE.search(low)
                      or _TOPIC_RE.search(low)):
        return True
    return bool(_DEICTIC_VIZ_RE.search(low))


def wants_lesson_container(message: str) -> bool:
    """True als de gebruiker de animatie in een les-document wil —
    de documenttitel krijgt dan een 'Les:'-prefix."""
    return _EMBED_RE.search(message or "") is not None


# ---------------------------------------------------------------------
# Topic-extractie
# ---------------------------------------------------------------------

_TOPIC_RE = re.compile(
    r"\b(?:over|van|bij|rond|topic|about)\s+"
    r"(.+?)(?=\s+(?:voor|aan|met|in|op|gedurende|tijdens|"
    r"aansluitend|en\s+zet|en\s+maak)\b|[,.;!?]|\s*$)",
    re.IGNORECASE)

_FILLER_TAIL_RE = re.compile(
    r"\s+(?:als|in|op|voor)\s+(?:een\s+|het\s+|mijn\s+)?les\b.*$",
    re.IGNORECASE)


def extract_topic(message: str) -> str | None:
    """Korte onderwerpfrase uit 'animatie over X' — ``None`` als
    geen concreet onderwerp/herkenning is."""
    m = _TOPIC_RE.search(_norm(message))
    if not m:
        return None
    text = re.sub(r"\s+", " ", m.group(1)).strip(" ,.;:!?")
    text = _FILLER_TAIL_RE.sub("", text).strip(" ,.;:!?")
    text = re.sub(r"^(?:een|de|het|mijn)\s+", "", text)
    return text[:60] if 2 <= len(text) <= 60 else None


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _topic_key(topic: str | None, message: str) -> str | None:
    """Canonical builder-sleutel uit topic of volledige message."""
    hay = _norm(f"{topic or ''} {message}")
    if re.search(r"pythagor", hay):
        return "pythagoras"
    if re.search(r"eenheidscirkel|unit circle", hay):
        return "eenheidscirkel"
    return None


# ---------------------------------------------------------------------
# Deterministische spec-builders
# ---------------------------------------------------------------------

def _label(eid: str, text: str, x: float, y: float,
           *, visible: bool = False, kind: str = "label") -> dict:
    return {"id": eid, "type": kind, "position": {"x": x, "y": y},
            "expression": text, "visible": visible,
            "style": {"color": "#dbeafe", "fontSize": 14}}


def _poly(eid: str, points: list, *, visible: bool = False,
          filled: bool = True) -> dict:
    return {"id": eid, "type": "polygon",
            "points": [{"x": p[0], "y": p[1]} for p in points],
            "visible": visible,
            "style": {"fill": "#60a5fa" if filled else "none",
                      "opacity": 0.16 if filled else 1.0,
                      "lineWidth": 2}}


def _seg(eid: str, a: tuple, b: tuple, *, visible: bool = False,
         width: float = 2.5) -> dict:
    return {"id": eid, "type": "segment",
            "points": [{"x": a[0], "y": a[1]}, {"x": b[0], "y": b[1]}],
            "visible": visible,
            "style": {"color": "#e5eef8", "lineWidth": width}}


def _fmt_num(v: float) -> str:
    return f"{v:g}"


# ANIMATION_05 — parametrische Pythagoras-spec.
#
# a en b zijn echte parameters (schuifregelaars); c, c², a² en b²
# zijn afgeleide parameters via ``expr`` — de runtime herberekent
# ze automatisch bij elke wijziging. Alle coördinaten gebruiken
# "{expr}"-bindings zodat geometrie, labels en vierkanten live
# meebewegen zonder regeneratie.
_PYTHAGORAS_PARAM_LIMIT = 20.0


def _pyth_num(v: float) -> float | int:
    """Hele getallen als int (strakke tests/JSON), breuken als float."""
    f = float(v)
    return int(f) if f.is_integer() else round(f, 4)


def _pythagoras_spec(a: float = 5, b: float = 12) -> dict:
    """Rechthoekige driehoek metzijdes a, b en hypotenusa c plus
    vierkanten op de drie zijden — parametrisch (ANIMATION_05).

    Geometry: O=(0,0), A=(0,a) (rechte hoek bij O), B=(b,0).
    Het vierkant op de hypotenusa gebruikt de offset (a, b): de
    genormaliseerde normaal op c ter lengte c is (a/c, b/c), dus
    n·c = (a, b). Coördinaten zijn "{expr}"-bindings; de runtime
    evalueert ze met de parameterwaarden."""
    try:
        a_f, b_f = float(a), float(b)
    except (TypeError, ValueError):
        raise AnimationSpecError("zijden a en b moeten getallen zijn.")
    if not (1.0 <= a_f <= _PYTHAGORAS_PARAM_LIMIT
            and 1.0 <= b_f <= _PYTHAGORAS_PARAM_LIMIT):
        raise AnimationSpecError(
            f"zijden moeten tussen 1 en {_PYTHAGORAS_PARAM_LIMIT:g} "
            "liggen.")
    a, b = _pyth_num(a_f), _pyth_num(b_f)
    c_exact = math.sqrt(a_f * a_f + b_f * b_f)
    c = _pyth_num(round(c_exact, 2))
    a2, b2 = _pyth_num(a_f * a_f), _pyth_num(b_f * b_f)
    c2 = _pyth_num(a_f * a_f + b_f * b_f)
    A, B = (0, "{a}"), ("{b}", 0)
    # vierkant op c: A, B, B+(a,b), A+(a,b)
    sq_c_pts = [A, B, ("{a+b}", "{b}"), ("{a}", "{a+b}")]
    entities = [
        _poly("tri", [(0, 0), A, B], filled=False),
        _seg("side_a", (0, 0), A, width=3.0),
        _seg("side_b", (0, 0), B, width=3.0),
        _seg("side_c", A, B, width=3.5),
        _poly("sq_a", [(0, 0), ("{-a}", 0), ("{-a}", "{a}"),
                       (0, "{a}")]),
        _poly("sq_b", [(0, 0), ("{b}", 0), ("{b}", "{-b}"),
                       (0, "{-b}")]),
        _poly("sq_c", sq_c_pts),
    ]
    # Labels: posities zijn "{expr}"-bindings (cf. oude centroid-
    # benadering), teksten interpoleert {name}-parameters live.
    entities += [
        _label("lab_a", "a = {a}", "{-a/2-1.5}", "{a/2}",
               visible=False),
        _label("lab_b", "b = {b}", "{b/2}", "{-b/2-2}",
               visible=False),
        _label("lab_c", "c = {c}", "{(a+2*b)/2+1}", "{b/2+2}",
               visible=False),
        _label("area_a", "a² = {a2}", "{-a/2}", "{a/2}"),
        _label("area_b", "b² = {b2}", "{b/2}", "{-b/2}"),
        _label("area_c", "c² = {c2}",
               "{(a+b)/2+0.35*a}", "{(a+b)/2+0.35*b}"),
        _label("formula",
               "a² + b² = c²  →  {a2} + {b2} = {c2}",
               "{0.35*b}", "{a+b+6}", kind="formula"),
    ]
    duration = 9000
    timeline = [
        {"at_ms": 0, "action": "show", "target": "tri"},
        {"at_ms": 0, "action": "show", "target": "side_a"},
        {"at_ms": 0, "action": "show", "target": "side_b"},
        {"at_ms": 0, "action": "show", "target": "side_c"},
        {"at_ms": 1500, "action": "show", "target": "sq_a"},
        {"at_ms": 1500, "action": "show", "target": "sq_b"},
        {"at_ms": 3000, "action": "show", "target": "sq_c"},
        {"at_ms": 4500, "action": "show", "target": "lab_a"},
        {"at_ms": 4500, "action": "show", "target": "lab_b"},
        {"at_ms": 4500, "action": "show", "target": "lab_c"},
        {"at_ms": 4500, "action": "show", "target": "area_a"},
        {"at_ms": 4500, "action": "show", "target": "area_b"},
        {"at_ms": 4500, "action": "show", "target": "area_c"},
        {"at_ms": 6000, "action": "show", "target": "formula"},
        {"at_ms": 7500, "action": "highlight", "target": "sq_c"},
        {"at_ms": 7500, "action": "highlight", "target": "formula"},
    ]
    # Vaste camera-bounds over het volledige parameterbereik
    # a,b ∈ [1,20]: x van -a (vierkant op a) tot a+b (vierkant op c),
    # y idem plus formule-label. Geen bbox-afleiding — coördinaten
    # zijn bindings, geen literalen.
    return {
        "format": FORMAT, "schema_version": SCHEMA_VERSION,
        "id": "anim_" + uuid.uuid4().hex,
        "title_key": "math_animation.pythagoras",
        "duration_ms": duration, "loop": False,
        "scene": {
            "coordinate_system": {
                "xmin": -24, "xmax": 44, "ymin": -24, "ymax": 50},
            "parameters": {
                "a": {"min": 1, "max": _PYTHAGORAS_PARAM_LIMIT,
                      "value": a, "step": 0.5},
                "b": {"min": 1, "max": _PYTHAGORAS_PARAM_LIMIT,
                      "value": b, "step": 0.5},
                "c": {"min": 0, "max": 30, "value": c, "step": 0.01,
                      "expr": "sqrt(a*a+b*b)"},
                "a2": {"min": 0, "max": 400, "value": a2, "step": 0.25,
                       "expr": "a*a"},
                "b2": {"min": 0, "max": 400, "value": b2, "step": 0.25,
                       "expr": "b*b"},
                "c2": {"min": 0, "max": 800, "value": c2, "step": 0.25,
                       "expr": "a*a+b*b"},
            },
            "entities": entities,
        },
        "timeline": timeline,
        "math": {"topic": "pythagoras", "a": a, "b": b, "c": c,
                 "a_squared": a2, "b_squared": b2,
                 "c_squared": c2,
                 "c_exact": bool(c_exact.is_integer()),
                 "identity": "a² + b² = c²"},
        "provenance": {"source": "manual"},
    }


_BUILDERS = {"pythagoras": _pythagoras_spec}


# ---------------------------------------------------------------------
# AI-spec extractie (best-effort; deterministisch waar mogelijk)
# ---------------------------------------------------------------------

_AI_SPEC_PROMPT = """\
Geef een MarwanaMathAnimation-specificatie als JSON-object voor de
volgende educatieve animatie-request. Antwoord ALLEEN met JSON.

Vereiste velden:
- "format": "MarwanaMathAnimation"
- "schema_version": 1
- "id": "anim_<willekeurige hex>"
- "title_key": "math_animation.<kort>"
- "duration_ms": 4000-30000
- "loop": false
- "scene": {"coordinate_system": {"xmin":..,"xmax":..,"ymin":..,"ymax":..},
            "parameters": {},
            "entities": [{"id","type","position"|"points","visible":false,...}]}
- "timeline": [{"at_ms","action","target",...}] met actions
  show/hide/highlight; targets moeten entity-id's zijn.
  Echte beweging (WP-12): gebruik "set"/"morph" met
  "duration_ms" + "interpolation" (linear|ease_in|ease_out|
  ease_in_out) op entity's, of target "@param:<naam>" om een
  parameter continu te tweenen — alle '{expr}'-bindings
  herberekenen dan live. "to" kan {"value": "@user"} zijn om
  terug te keren naar de ingestelde parameterwaarde.
- "math": {}, "provenance": {"source": "local_ai"}
- "didactics" (optioneel maar aanbevolen, NL): {"goal": "leerdoel",
  "conclusion": "afsluitende conclusie", "audience": "doelgroep",
  "modes": ["demonstratie"|"ontdekking"|"begeleid"|"toepassing"],
  "student_role": "wat de leerling doet", "arc": ["fase", ...],
  "interactions": ["interactie", ...],
  "misconceptions": ["verwachte denkfout", ...],
  "theories": ["cognitive_load"|"multimedia"|"variation"|"scaffolding"|
               "retrieval"],
  "scenes": [{"title","at_ms","role","stage"}]}. Vul alleen in wat
  de animatie werkelijk doet — verzin geen scenes of interacties
  die de spec niet ondersteunt.
- "didactics.reasoning" (intern, NL): {"goal", "prerequisites",
  "hard_step", "abstract_relation", "visual_discovery",
  "student_reasoning", "strategy", "proof_of_understanding"} —
  denk NA over wat een leerling moet ontdekken voordat je de
  scenes ontwerpt.
- "didactics.outcome" (WP-19/20, NL): {"weten": [...],
  "begrijpen": [...], "toepassen": [...], "claimed_level":
  "weten"|"begrijpen"|"toepassen"} — claimed_level mag ALLEEN
  het hoogste niveau dat de spec structureel draagt;
  "toepassen" vereist een transfer-vraag én bewerkbare
  parameters of "@user"-returns.
- "didactics.student_view": {"sees", "discovers", "question",
  "better_after"} — wat de leerling ziet, ontdekt, welke
  vraag beantwoordt hij na afloop, wat kan hij beter.
- "didactics.route": {"startpunt", "leerprobleem", "ontdekking",
  "verklaring", "verankering", "toepassing", "eindconclusie"}.
- "didactics.assessment": {"herkenning": [...], "redenering":
  [...], "transfer": [...]} — transfer-vragen gebruiken een
  NIEUWE situatie of andere getallen dan de animatie.
- Per scene in didactics.scenes: "learning_purpose",
  "student_question", "expected_discovery", "visual_evidence",
  "takeaway" — de animatie moet die ontdekking echt zichtbaar
  maken.
- "presentation" (WP-23D, optioneel maar aanbevolen):
  {"default": "visual"|"visual_text"|"visual_qa"|"visual_explain",
  "moments": [{"at_ms","mode","note"}], "rationale": "..."} —
  kies per leermoment de KLEINSTE communicatielaag die het
  doel ondersteunt: visual-only als het beeld volstaat,
  visual_text voor bevestigende labels/conclusie,
  visual_qa alleen als er echt een denk- of keuzevraag is
  (predict/choice/construct), visual_explain voor een
  bondsredenering die beeld niet kan dragen. Geen tekst die
  alleen beschrijft wat de animatie al laat zien.
-Interacties (WP-22/23E): "drag" (param-besturing), "construct"
  (stapsgewijze meting met constraints), "predict"/"choice"
  (individuele invoer op het scherm), en "class_question"
  (KLASSIKALE vraag: de docent vraagt mondeling, de animatie
  pauzeert tot de docent verdergaat — geen keuzes). Kies
  class_question voor klassikale presentaties; predict/choice
  alleen als individuele/beperkte invoer didactisch nodig is.

Didactische ontwerpregels (WP-17 — evidence-informed):
- Beperk gelijktijdig zichtbare tekst: één korte titel/labels
  per scène; formules pas als de visuele relatie betekenis
  heeft (Mayer: visualisatie draagt de uitleg).
- Bouw op via Bruner-stadia: scenes krijgen "stage" uit
  {"concreet","verkennen","schematich","abstract","zelfstandig"}.
- Retrieval practice: bouw ten minste één denkprikkel in —
  een kort label als "Denk na: ..." of "Voorspel: ..." dat
  vóór de uitleg verschijnt (en mag worden verborgen).
- Variation: waar mogelijk twee parametrische voorbeelden
  (@param:-set events) i.p.v. één statische figuur.
- Ieder timeline-moment heeft één didactische functie;
  herhaal geen informatie in tekst, labels én formules.

Entity-types: point, segment, line, circle, polygon, curve, label,
formula, vector, area, axes, arrow, plane. Gebruik voor tekst de
"expression"-parameter (geen "text"-veld). Alle coordinaten eindig
en binnen ±1000000. timeline-events: at_ms stijgend, <= duration_ms.

Houd het simpel: 4-14 entities, 4-20 timeline-events.

Verzoek:
\"\"\"{message}\"\"\"
"""

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def ai_animation_spec(message: str, *, chat_fn=None) -> dict | None:
    """Best-effort AI-spec; ``None`` bij elke fout of ongeldige
    spec. Deterministische builders gaan hier altijd vóór."""
    try:
        if chat_fn is None:
            from core import ai_spec_extract as ase
            chat_fn = ase.chat_text
        prompt = _AI_SPEC_PROMPT.replace(
            "{message}", (message or "")[:3000])
        raw = None
        # Providers kunnen incidenteel leeg/time-out answers geven;
        # één retry is cheapest robuustheid zonder de caller te laden.
        for _attempt in range(2):
            raw = chat_fn(prompt, timeout=30.0,
                          max_output_tokens=2500, temperature=0.1)
            if raw:
                break
        if not raw:
            return None
        import json as _json

        def _parse_and_gate(raw_text, prompt_text):
            m = _JSON_RE.search(raw_text or "")
            if not m:
                return None, None, None
            spec = _json.loads(m.group(0))
            clean = validate_or_raise(spec)
            clean.setdefault("provenance", {})["source"] = "local_ai"
            clean = validate_or_raise(clean)
            from core import math_animation_designs as _d
            dscore = _d.didactic_score(clean)
            clean["provenance"]["didactic_score"] = dscore["score"]
            clean["provenance"]["didactic_label"] = dscore["label"]
            # WP-20: de leeruitkomst-gate geldt voor AI-specs net
            # zo hard als voor catalogus-designs — een hoge
            # didactic_score mag een ontbrekend of overdreven
            # leerdoel nooit verbergen.
            og = _d.outcome_gate(clean)
            clean["provenance"]["outcome_gate"] = {
                "ok": og["ok"],
                "errors": list(og["errors"])[:4],
                "warnings": list(og["warnings"])[:4],
                "honest_level": og.get("honest_level")}
            return clean, dscore, og

        clean, dscore, og = _parse_and_gate(raw, prompt)
        if clean is None or dscore is None:
            return None
        # WP-18 §5 / WP-20 — kritische self-review: een matige
        # spec én een spec die de leeruitkomst-gate niet haalt
        # krijgen EXACT één gerichte verbeterpoging met feedback
        # over de zwakke punten. Geen eindeloze cycli; de
        # fallback is de gevalideerde spec zelf of None.
        gate_failed = og is not None and not og["ok"]
        if (40 <= dscore["score"] < 70) or gate_failed:
            weak = [r[1:] for r in dscore["rationale"]
                    if r.startswith("-")][:4]
            if gate_failed:
                weak += ["leeruitkomst-gate: " + e
                         for e in og["errors"][:3]]
            critique = (
                "\n\nJe vorige spec scoorde didactisch matig "
                f"({dscore['score']}/100"
                + (" en haalde de leeruitkomst-gate niet"
                   if gate_failed else "")
                + "). Zwakke punten: "
                + "; ".join(weak)
                + ". Verbeter: echte parametrische beweging "
                  "(@param:-set met duration_ms), ten minste één "
                  "denkprikkel-label, scene-stadia "
                  "(concreet→zelfstandig), een learning_outcome "
                  "met eerlijke claimed_level, een volledige "
                  "A–G-route en minimale tekst. "
                  "Antwoord opnieuw ALLEEN met JSON.")
            try:
                raw2 = chat_fn(prompt + critique, timeout=30.0,
                               max_output_tokens=2500,
                               temperature=0.1)
            except Exception:
                raw2 = None
            clean2, dscore2, og2 = _parse_and_gate(raw2, prompt)
            if clean2 is not None and dscore2 is not None:
                better = dscore2["score"] > dscore["score"]
                if gate_failed and og2 is not None and og2["ok"]:
                    better = better or dscore2["score"] >= 40
                if better:
                    clean2["provenance"]["self_review"] = (
                        f"verbeterd van {dscore['score']} naar "
                        f"{dscore2['score']} na self-critique")
                    clean, dscore, og = clean2, dscore2, og2
        # definitieve acceptatie: score én leeruitkomst-gate.
        if dscore["score"] < 40 or (
                og is not None and not og["ok"]):
            return None
        return clean
    except Exception:
        return None


def build_spec(message: str, *, allow_ai: bool = True) -> dict:
    """Determineer of bouw een gevalideerde spec.

    Raises ``AnimationSpecError`` met een eerlijke clarify-tekst als
    geen.subject/topic is te destilleren — nooit een nep-resultaat."""
    topic = extract_topic(message)
    key = _topic_key(topic, message)
    # ANIMATION_08A: didactische ontwerpCatalogus vóór de
    # eenmalige builders en de AI-laag — 'andere/variant' roteert.
    from core import math_animation_designs as designs
    variant = (designs.bump_variant(key)
               if _VARIANT_RE.search(message or "") else 0)
    design = designs.choose_design(key, topic, message,
                                   variant=variant)
    if design is not None:
        return validate_or_raise(design.builder())
    if key in _BUILDERS:
        return validate_or_raise(_BUILDERS[key]())
    # 'bedenk zelf …' zónder expliciet onderwerp → zelfstandig
    # concept kiezen; een verduidelijkingsvraag is hier NIET de
    # standaardreactie. WP-09 onderwerpstrouw: als er WEL een
    # topic is ("bedenk zelf iets over functies") mag de
    # self-idea-pool dat onderwerp NIET negeren — dan wint de
    # AI-laag of de eerlijke clarify.
    if _SELF_IDEA_RE.search(message or "") \
            and key is None \
            and (not topic
                 or _GENERIC_SELF_TOPIC_RE.match(topic or "")):
        concept = designs.self_concept(message)
        if concept is not None:
            return validate_or_raise(concept.builder())
    if allow_ai:
        spec = ai_animation_spec(message)
        if spec is not None:
            return spec
    raise AnimationSpecError(
        "Ik kan een native animatie maken, maar heb een onderwerp "
        "nodig — bijvoorbeeld 'een animatie over de stelling van "
        "Pythagoras'. Zeg het onderwerp en ik bouw de animatie als "
        "echt MarwanaOS-object (geen plaatje of code-omweg).")


# ---------------------------------------------------------------------
# Document + preview
# ---------------------------------------------------------------------

def _intro_block(title: str, topic: str) -> dict:
    return {
        "id": uuid.uuid4().hex,
        "type": "text", "role": "instruction",
        "content": {"format": "inline", "segments": [
            {"t": "text", "v":
             f"Les/animatie over {topic or title}. De animatie "
             "hieronder is een native MarwanaMathAnimation — "
             "afspeelbaar en bewerkbaar in Math Studio."}]},
        "points": 0,
        "provenance": {"origin": "marwanai",
                       "generator": "core.math_animation_gen"},
    }


def build_animation(message: str, *, allow_ai: bool = True,
                    ) -> AnimationBuild:
    """Volledige build: spec → gevalideerd document + preview-data."""
    from core.math_studio import blank_document
    from core.math_content import validate as mvalidate

    spec = build_spec(message, allow_ai=allow_ai)
    # ANIMATION_08A: designs/dragen een NL-weergavenaam — die wint
    # van de ruwe 'over X'-extractie (mooie titels, geen mismatch
    # bij zelfbedachte concepten).
    topic = ((spec.get("math") or {}).get("topic_nl")
             or extract_topic(message))
    title = ("Les: " + topic) if wants_lesson_container(message) \
        else (f"Animatie: {topic}" if topic else "Animatie")
    doc = blank_document()
    doc["title"] = title
    doc["subtitle"] = "Native animatie (MarwanaMathAnimation)"
    doc["kind"] = "worksheet"
    doc["blocks"] = [_intro_block(title, topic or ""),
                     animation_block(spec, title=title)]
    meta = dict(doc.get("meta") or {})
    meta.update({"origin": "marwanai",
                 "generator": "core.math_animation_gen",
                 "generator_version": GENERATOR_VERSION,
                 "request": (message or "")[:200] or None,
                 "animation_spec_id": spec["id"]})
    doc["meta"] = meta
    hard = [i for i in mvalidate.validate_document(doc)
            if getattr(i, "severity", "") == "error"]
    if hard:
        raise AnimationSpecError(
            "Het animatie-document kon niet worden gevalideerd: "
            + "; ".join(str(i.message) for i in hard[:3]))
    warnings = tuple(
        i.message for i in mvalidate.validate_document(doc)
        if getattr(i, "severity", "") == "warning")[:10]
    build = AnimationBuild(
        spec=spec, document=doc, title=title,
        topic=topic or spec.get("title_key", "animatie"),
        duration_ms=spec["duration_ms"],
        entity_count=len(spec["scene"]["entities"]),
        provenance={"warnings": warnings})
    return build


def preview_text(build: AnimationBuild) -> str:
    """Compact chatoverzicht van een animatie-voorstel."""
    secs = round(build.duration_ms / 1000, 1)
    lines = [
        f"ANIMATIEVOORSTEL — {build.title}",
        f"Native MarwanaMathAnimation · {build.entity_count} "
        f"objecten · {secs}s" + (" · doorlopend" if build.spec["loop"]
                                 else ""),
        "Wat je krijgt: een écht animatieblok in een nieuw "
        "Math-Studio-document — af te spelen, te scrubben en te "
        "bewerken (geen afbeelding of code).",
    ]
    if build.topic:
        lines.append(f"Onderwerp: {build.topic}")
    did = (build.spec or {}).get("didactics") or {}
    # WP-19 §4 — leerbelofte in leerlingentaal, vóór de
    # presentatielaag: wat je leert, wat je ontdekt, wat je
    # na afloop zelf kunt.
    try:
        from core import math_animation_designs as _loe
        lo = _loe.learning_outcome(build.spec)
        sv = did.get("student_view") or {}
        promise_bits = []
        if sv.get("discovers"):
            promise_bits.append(
                f"Je ontdekt: {sv['discovers']}")
        if sv.get("better_after"):
            promise_bits.append(
                f"Na afloop kun je: {sv['better_after']}")
        if sv.get("question"):
            promise_bits.append(
                f"Centrale vraag: {sv['question']}")
        if lo.get("toepassen"):
            promise_bits.append(
                "Je oefent: " + "; ".join(
                    str(t) for t in lo["toepassen"][:2]))
        if promise_bits:
            lines.append("Leerbelofte — " + " · ".join(
                promise_bits))
        if lo.get("honest_level"):
            lines.append(
                f"Niveau: {lo['honest_level']}"
                + (" (ondersteund door deze animatie)"
                   if not lo.get("overclaim") else ""))
    except Exception:
        pass
    # ANIMATION_08A: didactische pitch — wat de animatie laat zien,
    # hoe ze zich ontwikkelt en welke interactie er is. Geen
    # technis che samenvatting met alleen aantallen.
    goal = did.get("goal")
    if goal:
        lines.append(f"Leerdoel: {goal}")
    aud = did.get("audience")
    if aud:
        lines.append(f"Doelgroep: {aud}")
    modes = did.get("modes") or []
    if modes:
        lines.append("Werkvorm: " + ", ".join(str(m) for m in modes))
    arc = did.get("arc") or []
    if arc:
        lines.append("Verloop: " + " → ".join(str(s) for s in arc))
    scenes = did.get("scenes") or []
    if scenes:
        lines.append("Scènes: " + " · ".join(
            f"{s.get('phase', '')} {s.get('title', '')}".strip()
            for s in scenes if isinstance(s, dict)))
    inter = did.get("interactions") or []
    if inter:
        lines.append("Interactie: " + "; ".join(str(s) for s in inter))
    # WP-19: ``student_role`` staat niet meer apart in de pitch —
    # de Leerbelofte dekt dezelfde informatie in leerlingentaal.
    concl = did.get("conclusion")
    if concl:
        lines.append(f"Conclusie: {concl}")
    # WP-09/WP-17: didactische check + evidence-informed score —
    # eerlijke labels i.p.v. "volledig didactisch uitgewerkt"
    # claimen. Een technische PASS is geen didactische PAS.
    try:
        from core import math_animation_designs as _d
        rep = _d.didactic_report(build.spec)
        dsc = _d.didactic_score(build.spec)
        lines.append(f"Didactische score: {dsc['score']}/100 "
                     f"({dsc['label']})")
        trev = _d.teacher_review(build.spec)
        lines.append(f"Docentbeoordeling: {trev['total']}/100 "
                     f"({trev['verdict']})")
        og = _d.outcome_gate(build.spec)
        if not og["ok"]:
            lines.append("Leeruitkomst-gate: ONVOLLEDIG — "
                         + "; ".join(og["errors"][:3]))
        elif og["warnings"]:
            lines.append("Leeruitkomst-gate: "
                         + "; ".join(og["warnings"][:3]))
        # WP-21 — eerlijke driedeling: wat is nagerekend,
        # wat is alleen gecontroleerd, wat is niet te bewijzen.
        mchk = og.get("math") or {}
        n_proven = len(mchk.get("proven") or [])
        n_unver = len(mchk.get("unverifiable") or [])
        if mchk.get("errors"):
            lines.append("Wiskundige check: FOUT — "
                         + "; ".join(mchk["errors"][:2]))
        elif n_proven or n_unver:
            lines.append(
                f"Wiskundige check: {n_proven} onderdeel(en) "
                f"nagerekend; {n_unver} tekstclaim(s) niet "
                "machinaal te bewijzen")
        if rep.get("errors"):
            lines.append("Didactische check: ONVOLLEDIG — "
                         + "; ".join(rep["errors"]))
        elif rep.get("warnings"):
            lines.append("Didactische check: "
                         + "; ".join(rep["warnings"]))
    except Exception:
        pass
    lines.append(
        "Zeg **ja** of **open in math studio** om het document te "
        "openen (daar pas je het daarna aan), **preview** voor een "
        "afspeelbare preview, **zet in een nieuwe les** voor een "
        "whiteboard-les, pas het aan, of **annuleer**.")
    return "\n".join(lines)


# ---------------------------------------------------------------------
# ANIMATION_02 — whiteboard-les payload (G4.7 pad)
# ---------------------------------------------------------------------

def animation_lesson_payload(build: AnimationBuild,
                             target_document_id: str | None = None
                             ) -> dict:
    """AnimationBuild → ``/__wb_lesson``-payload voor
    ``whiteboard.add_lesson`` — hetzelfde contract als de
    G4.7-lesworkflow (insertLesson → nieuw document).

    De animatie is een native ``kind:"animation"``-item; tekst
    Around de padding. Altijd gevalideerd via
    ``math_whiteboard_transfer.build_lesson_payload`` +
    ``lesson_whiteboard.validate_lesson_spec`` — bij problemen een
    ``AnimationSpecError``, nooit een half document."""
    from core import math_whiteboard_transfer as mwt

    intro = (f"Animatie: {build.title}\n"
             "Een native MarwanaMathAnimation — afspeelbaar en "
             "bewerkbaar op het whiteboard.")
    items = [
        {"kind": "text", "x": 48.0, "y": 40.0, "text": intro,
         "size": 16.0, "color": "#D7E3EE"},
        {"kind": "animation", "x": 48.0, "y": 110.0,
         "width": 560.0, "height": 340.0, "spec": build.spec},
    ]
    try:
        spec = mwt.build_lesson_payload(
            build.title or "Animatie", items,
            page_name=(build.title or "Animatie")[:80])
    except ValueError as e:
        raise AnimationSpecError(
            f"De lespayload kon niet worden opgebouwd: {e}")
    # ANIMATION_08: optionele bestaande-les-target — de webapp voegt
    # de pagina's dan toe aan dat document i.p.v. een nieuw document.
    if target_document_id:
        spec["target_document_id"] = str(target_document_id)[:80]
    return spec


def lesson_placement_request(build: AnimationBuild,
                             target_document_id: str | None = None
                             ) -> dict:
    """ToolRequest-argumenten voor ``whiteboard.add_lesson`` met
    stabiele request_id (idempotent conform G4.6/G4.7).
    ``target_document_id`` richt de plaatsing op een bestaande les."""
    rid = "animles-" + uuid.uuid4().hex[:12]
    return {"tool_id": "whiteboard.add_lesson",
            "arguments": {"lesson_spec": animation_lesson_payload(
                              build, target_document_id),
                          "request_id": rid},
            "request_id": rid}


# ---------------------------------------------------------------------
# ANIMATION_02 — conversational editing (spec-patch, geen rebuild)
# ---------------------------------------------------------------------

_COLOR_MAP = {
    "rood": "#ef4444", "red": "#ef4444",
    "blauw": "#3b82f6", "blue": "#3b82f6",
    "groen": "#22c55e", "green": "#22c55e",
    "geel": "#eab308", "yellow": "#eab308",
    "paars": "#a855f7", "purple": "#a855f7",
    "oranje": "#f97316", "orange": "#f97316",
    "cyaan": "#06b6d4", "cyan": "#06b6d4",
    "roze": "#ec4899", "pink": "#ec4899",
    "wit": "#f8fafc", "white": "#f8fafc",
    "zwart": "#0f172a", "black": "#0f172a",
}
_COLOR_RE = re.compile(
    r"\b(?:kleur|color)\b[^.]{0,40}?\b(" + "|".join(_COLOR_MAP) +
    r")\b", re.IGNORECASE)
_TARGET_RE = re.compile(
    r"\b(vierkanten?|squares?|driehoek|triangle?|zijden?|sides?|"
    r"labels?|formule|formula|alles|alles|alle\s+objecten|"
    r"objecten)\b", re.IGNORECASE)

_DURATION_RES = [
    re.compile(r"\bvertraag\w*\b", re.I),
    re.compile(r"\bversnel\w*\b", re.I),
    re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(?:x|keer|times)\s+"
               r"(?:zo\s+)?(?:snel|sneller|langzamer|traag)\b", re.I),
    re.compile(r"\bduurt?\s+(\d+(?:[.,]\d+)?)\s*(?:seconden?|sec|s)\b",
               re.I),
    re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(?:seconden?|sec)\s+lang\b",
               re.I),
]
_LOOP_RE = re.compile(
    r"\b(herhaal\w*|oneindig\s+herhalen|loop\w*|speel\s+op\s+"
    r"herhaling|repeat)\b", re.I)
_STAGGER_RE = re.compile(
    r"\b(een\s+voor\s+een|achter elkaar|stagger\w*|"
    r"na\s+elkaar)\b[^.]{0,50}\b(verschijn\w*|tonen|"
    r"verschijn laten|laten\s+verschijn\w*)\b|"
    r"\b(vierkanten?|squares?)\b[^.]{0,40}"
    r"\b(een\s+voor\s+een|achter elkaar)\b", re.I)
_SIDE_RE = re.compile(
    r"\b(?:verander|wijzig|pas\s+aan|maak|zet|wordt?)\b[^.]{0,30}?"
    r"\b([ab])\b[^.]{0,15}?(?:naar|op|=|wordt|is)?\s*"
    r"(\d{1,3}(?:[.,]\d+)?)\b",
    re.IGNORECASE)
_SCALE_RE = re.compile(
    r"\b(\d{1,3})\s*%?\s*(groter|groter\s+worden|kleiner|"
    r"bigger|smaller|schalen?)\b", re.IGNORECASE)
_UNDO_RE = re.compile(
    r"^\s*(?:herstel\w*|undo|vorige\s+versie|terug\s+zetten|"
    r"ongedaan\s+maken)\b", re.IGNORECASE)


def is_undo_request(message: str) -> bool:
    return bool(_UNDO_RE.match(message or ""))


# Snelle pre-filter: alleen berichten die er uitzien als een
# animatie-bewerking mogen de patcherAssemblage voeden — willekeurige
# chat blijft bij de gewone pipeline.
_EDIT_CANDIDATE_RE = re.compile(
    r"\b(vertraag\w*|versnel\w*|duurt?\b|herhaal\w*|loop\b|"
    r"een\s+voor\s+een|achter\s+elkaar|stagger\w*|"
    r"verander\w*\s+(?:de\s+|het\s+|deze\s+)?(?:kleur|animatie|"
    r"spec|driehoek|vierkant|zijden?|labels?|formule)|"
    r"pas\s+(?:de\s+|het\s+|deze\s+)?(?:animatie\s+)?"
    r"(?:het\s+|de\s+)?(?:aan|bij)|"
    r"wijzig\w*|maak\s+(?:de\s+|het\s+)?\w*\s+"
    r"(?:\d{1,3}\s*%?\s*)?(?:groter|kleiner)|"
    r"(?:groter|kleiner)\s+worden|"
    r"(?:verander|wijzig|zet|wordt?|maak)\b[^.]{0,30}?\b[ab]\b|"
    r"\b[ab]\s*[=:]\s*\d{1,3}\b|"
    r"adjust\w*|modify|change\s+the|"
    r"color\b|colour\b|"
    r"\d{1,3}\s*%?\s+(?:groter|kleiner|bigger|smaller))\b",
    re.IGNORECASE)


def is_animation_edit_candidate(message: str) -> bool:
    """True als het bericht plausibel een spec-wijziging is — de
    Workflow consult dezeVoorgaand de patcher; de patcher zelf
    beslist definitief (en weigert ongeldig elegant)."""
    return bool(_EDIT_CANDIDATE_RE.search(message or ""))


# Verwijst het bericht naar een al bestaande animatie ("deze
# animatie", "hem", "de visualisatie")? Dergelijke berichten zijn
# flow-commando's, geen nieuw generatieverzoek — belangrijk als er
# al een open voorstel is.
_EXISTING_RE = re.compile(
    r"\b(deze|dit|de|het|mijn|bestaande|huidige|vorige)\s+"
    r"(?:animatie|visualisatie|voorstelling|demo|spec)\b|"
    r"\b(?:hem|haar|die)\s+(?:even|sneller|langzamer|anders|"
    r"groter|kleiner|rood|blauw|groen)\b|"
    r"\b(?:pas|verander|wijzig|versnel|vertraag|bekijk|toon|"
    r"speel|herhaal|pas\s+aan)\b[^.]{0,25}\b(?:hem|haar|de\s+"
    r"animatie|deze|dit|de\s+visualisatie)\b",
    re.IGNORECASE)


def references_existing_animation(message: str) -> bool:
    return bool(_EXISTING_RE.search(message or ""))


def _clone_spec(spec: dict) -> dict:
    import copy as _copy
    return _copy.deepcopy(spec)


def _scale_coords(value, f: float):
    if isinstance(value, dict):
        return {k: _scale_coords(v, f) for k, v in value.items()}
    if isinstance(value, list):
        return [_scale_coords(v, f) for v in value]
    return value


def _entity_targets(spec: dict, pattern: str) -> list[dict]:
    import re as _re
    rx = _re.compile(pattern, _re.IGNORECASE)
    return [e for e in spec["scene"]["entities"]
            if rx.search(str(e.get("id", "")))]


def _set_color(entities: list[dict], color: str) -> int:
    n = 0
    for e in entities:
        style = e.setdefault("style", {})
        if isinstance(style, dict):
            style["color"] = color
            n += 1
    return n


def _patch_duration(spec: dict, message: str) -> str | None:
    low = message or ""
    dur = spec.get("duration_ms")
    if not isinstance(dur, (int, float)) or dur <= 0:
        return None
    new = None
    note = ""
    m = re.search(r"\bduurt?\s+(\d+(?:[.,]\d+)?)\s*"
                  r"(?:seconden?|sec|s)\b", low, re.I) or \
        re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:seconden?|sec)\s+"
                  r"lang\b", low, re.I)
    if m:
        new = int(float(m.group(1).replace(",", ".")) * 1000)
        note = f"Duur zet op {new // 1000} seconden."
    else:
        m = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:x|keer|times)\s+"
                      r"(?:zo\s+)?(snel|sneller|langzamer|traag)\b",
                      low, re.I)
        if m:
            f = float(m.group(1).replace(",", "."))
            faster = m.group(2).lower().startswith(("snel", "fast"))
            new = int(dur * (f if faster else 1.0 / f))
            note = (f"Tempo {'verhoogd' if faster else 'verlaagd'} "
                    f"met factor {f:g}.")
        elif re.search(r"\bvertraag\w*|\b(langzamer|traag)\b",
                       low, re.I):
            new = int(dur * 1.5)
            note = "Animatie vertraagd (1.5×)."
        elif re.search(r"\bversnel\w*|\b(sneller|snel)\b", low, re.I):
            new = int(dur / 1.5)
            note = "Animatie versnell (÷1.5)."
    if new is None or new == dur:
        return None
    new = max(500, min(120000, new))
    scale = new / dur
    spec["duration_ms"] = new
    for ev in spec.get("timeline") or []:
        if isinstance(ev.get("at_ms"), (int, float)):
            ev["at_ms"] = int(round(ev["at_ms"] * scale))
            if ev["at_ms"] > new:
                ev["at_ms"] = new
    return note


def _patch_loop(spec: dict) -> str:
    spec["loop"] = not bool(spec.get("loop"))
    return ("Animatie herhaalt nu." if spec["loop"]
            else "Herhaling uit — de animatie stopt aan het einde.")


def _patch_color(spec: dict, message: str) -> str | None:
    m = _COLOR_RE.search(message or "")
    if not m:
        return None
    color = _COLOR_MAP[m.group(1).lower()]
    low = _norm(message)
    tm = _TARGET_RE.search(low)
    target = tm.group(1).lower() if tm else "alles"
    if target.startswith("vierkant") or target.startswith("square"):
        ents = _entity_targets(spec, r"^sq_")
        label = "vierkanten"
    elif target.startswith("driehoek") or target.startswith("triangle"):
        ents = _entity_targets(spec, r"^(tri|side_)")
        label = "driehoek en zijden"
    elif target.startswith("label"):
        ents = _entity_targets(spec, r"^lab_")
        label = "labels"
    elif target.startswith("formule") or target.startswith("formula"):
        ents = _entity_targets(spec, r"^formula$")
        label = "formule"
    elif target.startswith("zijden") or target.startswith("side"):
        ents = _entity_targets(spec, r"^side_")
        label = "zijden"
    else:
        ents = [e for e in spec["scene"]["entities"]
                if isinstance(e.get("style"), dict)]
        label = "alle objecten"
    n = _set_color(ents, color)
    if not n:
        return None
    return f"Kleur van de {label} gewijzigd naar {m.group(1).lower()}."


def _patch_pythagoras_sides(spec: dict, message: str) -> str | None:
    """'verander zijde a naar 6' / 'a=6' / 'b wordt 8' — ANIMATION_05:
    werkt de parameterwaarden van de parametrische spec bij; de
    afgeleide parameters (c, a², b², c²) en mathmetadata worden
    consistent herberekend. Entities, id's, timeline en
    ongewijzigde objecten blijven exact behouden."""
    mathmeta = spec.get("math") or {}
    params = (spec.get("scene") or {}).get("parameters") or {}
    if mathmeta.get("topic") != "pythagoras" \
            or "a" not in params or "b" not in params:
        return None
    found = _SIDE_RE.findall(message or "")
    # extra toewijzingen zonder herhaald trigger-werkwoord:
    # 'a naar 3 en b naar 4'
    for side, num in re.findall(
            r"\b([ab])\s*(?:naar|op|=|wordt|is)\s*"
            r"(\d{1,3}(?:[.,]\d+)?)\b",
            message or "", re.IGNORECASE):
        if (side.lower(), num) not in [(s.lower(), n)
                                       for s, n in found]:
            found.append((side, num))
    if not found:
        return None

    def _num(raw: str) -> float:
        return float(raw.replace(",", "."))

    a_new = b_new = None
    for side, num in found:
        v = _num(num)
        if side.lower() == "a":
            a_new = v
        else:
            b_new = v
    a = a_new if a_new is not None else float(params["a"]["value"])
    b = b_new if b_new is not None else float(params["b"]["value"])
    for name, v in (("a", a), ("b", b)):
        d = params[name]
        if not (float(d["min"]) <= v <= float(d["max"])):
            raise AnimationSpecError(
                f"zijde {name}={v:g} valt buiten het parameterbereik "
                f"[{d['min']:g}, {d['max']:g}].")
    if a == params["a"]["value"] and b == params["b"]["value"]:
        return None

    # Consequente herberekening — identiek aan de runtime-exprs.
    c_exact = math.sqrt(a * a + b * b)
    c = round(c_exact, 2)
    derived = {"c": c, "a2": a * a, "b2": b * b,
               "c2": a * a + b * b}
    params["a"]["value"] = _pyth_num(a)
    params["b"]["value"] = _pyth_num(b)
    for name, v in derived.items():
        if name in params:
            params[name]["value"] = _pyth_num(round(v, 4))
    mathmeta.update({"a": _pyth_num(a), "b": _pyth_num(b),
                 "c": _pyth_num(c), "a_squared": _pyth_num(a * a),
                 "b_squared": _pyth_num(b * b),
                 "c_squared": _pyth_num(a * a + b * b),
                 "c_exact": bool(c_exact.is_integer())})
    exact = ("exact" if c_exact.is_integer()
             else f"afgeleid c={c:g}")
    return (f"Zijden aangepast: a={_pyth_num(a):g}, "
            f"b={_pyth_num(b):g} → c={_pyth_num(c):g} ({exact}).")


def _patch_stagger(spec: dict) -> str:
    """Timeline: sq_a, sq_b, sq_c na elkaar tonen (1s steps)."""
    timeline = spec.get("timeline") or []
    order = ["sq_a", "sq_b", "sq_c"]
    base = 1500
    step = 1200
    changed = False
    for i, tid in enumerate(order):
        for ev in timeline:
            if ev.get("target") == tid and ev.get("action") == "show":
                ev["at_ms"] = base + i * step
                changed = True
    if changed:
        # labels/formule opschuiven mee
        for ev in timeline:
            if ev.get("action") == "show" and ev.get("target") in (
                    "lab_a", "lab_b", "lab_c", "area_a", "area_b",
                    "area_c", "formula"):
                ev["at_ms"] = max(ev["at_ms"], base + 3 * step)
        spec["duration_ms"] = max(spec["duration_ms"],
                                  base + 3 * step + 3000)
        return ("Vierkanten verschijnen nu één voor één "
                "(sq_a → sq_b → sq_c).")
    return ""


def _patch_scale(spec: dict, message: str) -> str | None:
    m = _SCALE_RE.search(message or "")
    if not m:
        return None
    pct = int(m.group(1))
    bigger = m.group(2).lower().startswith(("groter", "bigger"))
    # '20% groter' → 1.2× ; '20% kleiner' → 0.8×
    f = (1.0 + pct / 100.0) if bigger else max(0.05, 1.0 - pct / 100.0)
    if not (0.2 <= f <= 5.0):
        return None
    scene = spec.get("scene") or {}
    cs = scene.get("coordinate_system") or {}
    # ANIMATION_05: bij parametrische specs schalen de parameters
    # (min/max/value); bindings erven de schaal automatisch.
    # Afgeleide parameters (expr) schalen via hun expressie mee —
    # hun min/max moet wel meegroeien zodat de clamp niet knijpt.
    params = scene.get("parameters") or {}
    clamped = False
    if params:
        # ANIMATION_05: parametrische specs schalen via de
        # parameterwaarden; min/max/step (slider-bereik) blijven
        # bewust ثابت — alleen values dentrox de clamp verschuiven.
        for d in params.values():
            if not isinstance(d, dict) or d.get("expr"):
                continue
            if isinstance(d.get("value"), (int, float)):
                v = d["value"] * f
                lo, hi = float(d.get("min", v)), float(d.get("max", v))
                nv = min(max(v, lo), hi)
                if nv != v:
                    clamped = True
                d["value"] = round(nv, 4)
        # Afgeleide parameters: value exact herberekenen via expr
        # (a²/b² schalen kwadratisch, c lineair — geen f-factor).
        from core.math_animation_engine import eval_parameter_expr
        for _ in range(4):
            changed = False
            for name, d in params.items():
                expr = d.get("expr") if isinstance(d, dict) else None
                if not expr:
                    continue
                scope = {n: p["value"] for n, p in params.items()
                         if isinstance(p, dict)
                         and isinstance(p.get("value"), (int, float))}
                v = eval_parameter_expr(expr, scope)
                if v is not None and abs(
                        d["value"] - round(v, 4)) > 1e-9:
                    d["value"] = round(v, 4)
                    changed = True
            if not changed:
                break
    # schaal alle numerieke coördinaten én camera-bounds;
    # "{binding}"-strings blijven onaangeroerd (leven van params)
    for e in scene.get("entities") or []:
        if "points" in e:
            for p in e["points"]:
                for k in ("x", "y"):
                    if isinstance(p.get(k), (int, float)):
                        p[k] = round(p[k] * f, 3)
        if "position" in e:
            for k in ("x", "y"):
                if isinstance(e["position"].get(k), (int, float)):
                    e["position"][k] = round(e["position"][k] * f, 3)
    # camera-bounds schalen alleen voor niet-parametrische specs;
    # parametrische bounds dekken het volledige sliderbereik en
    # mogen niet krimpen (entities zouden buiten beeld vallen)
    if not params:
        for k in ("xmin", "xmax", "ymin", "ymax"):
            if k in cs:
                cs[k] = round(cs[k] * f, 2)
    note = (f"Animatie {'vergroot' if bigger else 'verkleind'} "
            f"met factor {f:.2f}.")
    if clamped:
        note += (" Parameterwaarden zijn binnen hun bereik "
                 "afgekap.")
    return note


_PATCH_ORDER = (
    ("duration", lambda s, m: _patch_duration(s, m)),
    ("loop", lambda s, m: _patch_loop(s) if _LOOP_RE.search(m) else None),
    ("color", lambda s, m: _patch_color(s, m)),
    ("pythagoras_sides", lambda s, m: _patch_pythagoras_sides(s, m)),
    ("stagger", lambda s, m: _patch_stagger(s) if _STAGGER_RE.search(m) else ""),
    ("scale", lambda s, m: _patch_scale(s, m)),
)

_SUPPORTED_EDITS = (
    "ondersteund: 'vertraag/versnel de animatie', 'duurt N seconden', "
    "'herhaal', 'verander kleur van de vierkanten/labels', 'verander "
    "zijde a naar 6' (Pythagoras), 'laat de vierkanten één voor "
    "één verschijnen', 'maak X% groter/kleiner', 'herstel vorige'")


def patch_animation_spec(spec: dict, message: str) -> tuple[dict, str]:
    """Gerichte spec-mutatie o.b.v. natuurlijke taal.

    Patch — nooit een volledige rebuild: entity-id's, ongewijzigde
    objecten, parameters en timeline blijven behouden. Retourneert
    (nieuwe_spec, note). Werpt ``AnimationSpecError`` bij ongeldige
    of niet-heroekende requests — de input-spec blijft onaangeroerd.
    """
    work = _clone_spec(spec)
    notes = []
    matched = False
    for _name, fn in _PATCH_ORDER:
        try:
            out = fn(work, message or "")
        except AnimationSpecError:
            raise
        except Exception:
            out = None
        if out is None:
            continue
        matched = True
        if out:
            notes.append(out)
    if not matched or not notes:
        raise AnimationSpecError(
            "Die animatie-aanpassing wordt (nog) niet ondersteund. "
            + _SUPPORTED_EDITS)
    # ANIMATION_08A: timeline-patches kunnen at_ms-waarden herschrijven
    # (stagger) — de validator eist niet-dalende volgorde, dus stabiel
    # sorteren vóór validatie. Gebeurt ALTJD: ook.design-timelines
    # zijn niet per definitie gesorteerd.
    tl = work.get("timeline")
    if isinstance(tl, list):
        tl.sort(key=lambda e: (e.get("at_ms", 0)
                               if isinstance(e, dict) else 0))
    try:
        clean = validate_or_raise(work)
    except Exception as e:
        raise AnimationSpecError(
            f"De aanpassing zou een ongeldige spec opleveren "
            f"({type(e).__name__}); de animatie is ongewijzigd.")
    clean.setdefault("provenance", {})["edited"] = True
    return clean, " ".join(notes)


def rebuild_document(build: AnimationBuild,
                     spec: dict | None = None) -> AnimationBuild:
    """Nieuwe AnimationBuild rond een (eventueel gepatchte) spec —
    hergebruikt intro + animation-block + documentvalidatie."""
    from core.math_studio import blank_document
    from core.math_content import validate as mvalidate

    spec = validate_or_raise(spec or build.spec)
    title = build.title
    topic = build.topic
    doc = blank_document()
    doc["title"] = title
    doc["subtitle"] = "Native animatie (MarwanaMathAnimation)"
    doc["kind"] = "worksheet"
    doc["blocks"] = [_intro_block(title, topic or ""),
                     animation_block(spec, title=title)]
    meta = dict(doc.get("meta") or {})
    meta.update({"origin": "marwanai",
                 "generator": "core.math_animation_gen",
                 "generator_version": GENERATOR_VERSION,
                 "animation_spec_id": spec["id"]})
    doc["meta"] = meta
    hard = [i for i in mvalidate.validate_document(doc)
            if getattr(i, "severity", "") == "error"]
    if hard:
        raise AnimationSpecError(
            "Het aangepaste animatie-document kon niet worden "
            "gevalideerd: " + "; ".join(str(i.message)
                                       for i in hard[:3]))
    return AnimationBuild(
        spec=spec, document=doc, title=title, topic=topic,
        duration_ms=spec["duration_ms"],
        entity_count=len(spec["scene"]["entities"]),
        provenance={"warnings": tuple(
            i.message for i in mvalidate.validate_document(doc)
            if getattr(i, "severity", "") == "warning")[:10],
            "edited": True})


# ---------------------------------------------------------------------
# ANIMATION_02 — serialisatie voor preview-persistentie
# ---------------------------------------------------------------------

def build_to_dict(build: AnimationBuild) -> dict:
    return {
        "spec": build.spec,
        "document": build.document,
        "title": build.title,
        "topic": build.topic,
        "duration_ms": build.duration_ms,
        "entity_count": build.entity_count,
        "provenance": build.provenance,
    }


def build_from_dict(data: dict) -> AnimationBuild | None:
    try:
        spec = validate_or_raise(data.get("spec"))
        return AnimationBuild(
            spec=spec,
            document=data.get("document") or {},
            title=str(data.get("title") or "Animatie"),
            topic=str(data.get("topic") or ""),
            duration_ms=int(data.get("duration_ms")
                            or spec.get("duration_ms") or 0),
            entity_count=int(data.get("entity_count")
                             or len(spec["scene"]["entities"])),
            provenance=dict(data.get("provenance") or {}))
    except Exception:
        return None


__all__ = [
    "AnimationBuild", "AnimationSpecError", "GENERATOR_VERSION",
    "is_animation_request", "wants_lesson_container",
    "extract_topic", "build_spec", "ai_animation_spec",
    "build_animation", "preview_text",
    "animation_lesson_payload", "lesson_placement_request",
    "patch_animation_spec", "is_undo_request", "rebuild_document",
    "build_to_dict", "build_from_dict",
]
