"""ANIMATION_08A — didactische ontwerpCatalogus voor native animaties.

Laag boven ``core.math_animation_gen``: elke ``Design`` is een
volledig andere didactische invulling van (meestal) dezelfde
wiskunde — eigen entity-set, eigen timeline-boog, eigen parameters
en een NL-``pitch`` die in het ANIMATIEVOORSTEL wordt uitgeschreven.

De generator kiest hier pas ná intent/topic-detectie; de builders
zelf zijn deterministisch en leveren gevalideerde specs via
``core.math_animation.validate_or_raise`` — geen vrije JS/AI-code.
"""
from __future__ import annotations

import hashlib
import re
import uuid

from core import math_animation_gen as mag
from core.math_animation import validate_or_raise

_FORMAT = mag.FORMAT
_VERSION = mag.SCHEMA_VERSION


def _spec(base: dict, *, design: str, topic_nl: str,
          didactics: dict, math_extra: dict | None = None) -> dict:
    """Standaard spec-velden + didactische metadata voor de pitch."""
    spec = dict(base)
    spec["didactics"] = didactics
    math = dict(spec.get("math") or {})
    math["design"] = design
    math["topic_nl"] = topic_nl
    if math_extra:
        math.update(math_extra)
    spec["math"] = math
    spec["provenance"] = {"source": "manual"}
    return validate_or_raise(spec)


# WP-16 — Teacher-to-Student reasoning layer. Geen tekst voor de
# leerling, maar de interne denkstructuur waarmee het design
# gekozen en getoetst wordt: wat moet de leerling begrijpen,
# wat is de moeilijkste stap, welke misvatting ligt op de loer
# en hoe bewijs je begrip achteraf?
REASONING_FIELDS = (
    "goal",                    # leerdoel (concreet)
    "prerequisites",           # verwachte voorkennis
    "hard_step",               # de moeilijkste denkstap
    "abstract_relation",       # het niet-direct-zichtbare verband
    "visual_discovery",        # welke visuele gebeurtenis het
                                # verband ONTSLUIT
    "student_reasoning",       # verwachte leerlingredenering
    "strategy",                # didactische strategie/boog
    "proof_of_understanding",  # hoe het inzicht getoetst wordt
)


def _reasoning(**kw) -> dict:
    """``REASONING_FIELDS`` met defaults — ontbrekende velden
    blijven zichtbaar als lege string voor ``didactic_check``."""
    return {k: str(kw.get(k) or "") for k in REASONING_FIELDS}


# WP-19 — Learning Outcome Engine: drie cognitieve niveaus.
# Een animatie mag nooit "alles" claimen; de claim moet door de
# spec worden ondersteund (zie ``outcome_gate``).
LO_LEVELS = ("weten", "begrijpen", "toepassen")

# Leerroute-stappen (A–G) — geen starre volgorde, maar wel de
# volledige route die een onderwerp kan doorlopen.
ROUTE_STEPS = ("startpunt", "leerprobleem", "ontdekking",
               "verklaring", "verankering", "toepassing",
               "eindconclusie")

# Scene-velden die een scène didactisch FUNCTIONEEL maken —
# zonder deze is een scène "alleen mooi" (WP-19 §5).
LO_SCENE_FIELDS = ("learning_purpose", "student_question",
                   "expected_discovery", "visual_evidence",
                   "takeaway")


def _outcome(weten=None, begrijpen=None, toepassen=None,
             level=None) -> dict:
    """``learning_outcome``: wat de leerling moet —
    uitgesplitst in de drie niveaus plus een eerlijke
    ``claimed_level`` (hoogste niveau dat de spec echt
    ondersteunt). ``None``-lijsten worden lege lijsten."""
    return {
        "weten": [str(x) for x in (weten or [])],
        "begrijpen": [str(x) for x in (begrijpen or [])],
        "toepassen": [str(x) for x in (toepassen or [])],
        "claimed_level": str(level or ""),
    }


def _student_view(sees=None, discovers=None, question=None,
                  better_after=None) -> dict:
    """Leerlingperspectief — wat de leerling ziet en
    ontdekt, los van de docentformulering."""
    return {
        "sees": str(sees or ""),
        "discovers": str(discovers or ""),
        "question": str(question or ""),
        "better_after": str(better_after or ""),
    }


def _route(**kw) -> dict:
    """Leerroute A–G als {stap: tekst}; ontbrekende stappen
    blijven leeg en tellen mee in de outcome-gate."""
    return {k: str(kw.get(k) or "") for k in ROUTE_STEPS}


def _didactics(goal: str, arc: list[str], interactions: list[str],
               audience: str = "vmbo/havo onderbouw", *,
               modes=None, scenes=None, misconceptions=None,
               student_role: str = "", conclusion: str = "",
               checks=None, reasoning=None, theories=None,
               assessment=None, outcome=None, student_view=None,
               route=None) -> dict:
    """Didactische metadata — presenter + validatiebron.

    Didactische ontwerplaag (WP-09): naast goal/arc/interactions/
    audience structureert dit werkvormen (``modes``), scènerollen
    (``scenes``), gekende misconcepties, de rol van de leerling en
    de afsluitende ``conclusion``. ``didactic_check`` leest deze
    velden en scheidt harde fouten van kwaliteitswaarschuwingen.
    """
    # WP-17: elke scène krijgt een Bruner-stage (concreet →
    # verkennen → schematich → abstract → zelfstandig), gelijk
    #matig verdeeld over de archivorm — de didactische opbouw
    # is zó zichtbaar te toetsen.
    raw_scenes = [dict(s) for s in (scenes or [])]
    n = len(raw_scenes)
    for i, s in enumerate(raw_scenes):
        if "stage" not in s:
            idx = (round(i * (len(SCAFFOLD_STAGES) - 1)
                         / max(1, n - 1)) if n > 1 else 0)
            s["stage"] = SCAFFOLD_STAGES[idx]
    return {"goal": goal, "arc": arc, "interactions": interactions,
            "audience": audience,
            "modes": list(modes or []),
            "scenes": raw_scenes,
            "misconceptions": list(misconceptions or []),
            "student_role": student_role or "",
            "conclusion": conclusion or "",
            "reasoning": dict(reasoning or {}),
            "theories": [t for t in (theories or [])
                         if t in THEORY_RULES],
            "assessment": dict(assessment or {}),
            "outcome": dict(outcome or {}),
            "student_view": dict(student_view or {}),
            "route": dict(route or {}),
            "checks": dict(checks or {})}


# WP-23D — Intelligent Visual Communication. Declaratief
# presentatiemodel: per animatie (en optioneel per moment) de
# kleinste communicatielaag die het leerdoel ondersteunt.
PRESENTATION_MODES = ("visual", "visual_text", "visual_qa",
                      "visual_explain")


def _presentation(default: str, moments: list | None = None,
                  rationale: str = "") -> dict:
    """``presentation``-specveld: ``default``-modus plus optionele
    ``moments`` [{"at_ms","mode","note"}] voor per-leermoment
    verfijning. ``rationale``-documenteert waarom deze vorm."""
    out = {"default": default}
    if rationale:
        out["rationale"] = rationale
    if moments:
        out["moments"] = [dict(m) for m in moments]
    return out


def presentation_check(spec: dict) -> dict:
    """Semantische controles op het presentation-model —
    structurele validatie gebeurt in ``validate_animation_spec``.

    Waarschuwingen (nooit errors): een Q&A-moment zonder
    interactie, een explanation-moment zonder dragende
    tekst/laagal, of een volledig visuele claim terwijl de spec
    tekst heavyweight is.
    """
    warnings: list[str] = []
    pres = (spec or {}).get("presentation")
    if not isinstance(pres, dict):
        return {"ok": True, "warnings": [], "declared": False}
    interactions = [i for i in
                    ((spec or {}).get("interactions") or [])
                    if isinstance(i, dict)]
    i_times = [i.get("at_ms") for i in interactions
               if isinstance(i.get("at_ms"), (int, float))]
    entities = ((spec or {}).get("scene", {}) or {}).get(
        "entities") or []
    text_ents = [e for e in entities if isinstance(e, dict)
                 and e.get("type") in {"label", "formula"}]
    moments = [m for m in (pres.get("moments") or [])
               if isinstance(m, dict)]
    for m in moments:
        mode = m.get("mode")
        at = m.get("at_ms")
        if mode == "visual_qa" and i_times:
            near = any(abs(at - t) <= 800 for t in i_times) \
                if isinstance(at, (int, float)) else False
            if not near:
                warnings.append(
                    f"visual_qa-moment @{at} ms zonder "
                    "interactie in de buurt")
        elif mode == "visual_qa" and not i_times:
            warnings.append(
                "visual_qa gedeclareerd maar spec heeft geen "
                "interacties")
    if pres.get("default") == "visual" and not moments \
            and len(text_ents) > 8:
        warnings.append(
            "default 'visual' terwijl de spec "
            f"{len(text_ents)} tekstobjecten bevat — is de "
            "tekst nodig?")
    return {"ok": not warnings, "warnings": warnings,
            "declared": True,
            "default": pres.get("default"),
            "modes": sorted({m.get("mode") for m in moments
                             if m.get("mode")} | (
                {pres.get("default")}
                if pres.get("default") else set()))}


# WP-17 — onderwijskundige theorie → concrete ontwerpregels.
# Geen decoratieve namen: elke regel is hier operationeel en
# wordt afgedwongen via didactic_score()/didactic_check().
THEORY_RULES = {
    # A. Cognitive Load Theory (Sweller): één didactische
    # functie per moment; irrelevante info weglaten; complexiteit
    # stapsgewijs.
    "cognitive_load": [
        "ieder timeline-moment heeft één didactische functie",
        "text/entities-dichtheid is begrensd (peak_text_load)",
        "complexiteit bouwt op via scaffolding-stadia"],
    # B. Multimedia Learning (Mayer): visualisatie draagt de
    # uitleg; samenhorenden amen (contiguity); signalling.
    "multimedia": [
        "formula/label verschijnt pas als de visuele relatie "
        "betekenis heeft",
        "bij elkaar horende symbolen en figuren gelijktijdig",
        "labels kort en functioneel (text-density check)"],
    # C. Variation Theory (Marton):Invariant zichtbaar maken;
    # één eigenschap tegelijk variëren; tegenvoorbeelden.
    "variation": [
        "tweede parametrische exemplo bewijst algemenenheid",
        "invarianten (hoeken, vorm) blijven zichtbaar tijdens "
        "param-sweeps",
        "contrast/verwachting→resultaat beats"],
    # D. Constructivistisch Scaffolden (Bruner): concreet →
    # verkennend → schematisch → abstract → zelfstandig.
    "scaffolding": [
        "scenes doorlopen SCAFFOLD_STAGES in volgorde",
        "geen directe sprong figuur→formule"],
    # E. Retrieval Practice / Self-Explanation: voorspellen
    # vóór tonen; denkpauzes; controlevraag aan het eind.
    "retrieval": [
        "predict/denk-labels of expliciete denkopdrachten",
        "student_role + proof_of_understanding gedefinieerd"],
}

# Bruner-scaffolding: stations die een scène doorloopt.
SCAFFOLD_STAGES = ("concreet", "verkennen", "schematich",
                   "abstract", "zelfstandig")

# Werkvormen — een animatie kan er meerdere combineren.
MODE_DEMONSTRATIE = "demonstratie"
MODE_ONTDEKKING = "ontdekking"
MODE_BEGELEID = "begeleid"
MODE_TOEPASSING = "toepassing"


def didactic_check(spec: dict) -> dict:
    """Didactische kwaliteitscontrole van een animatiespecificatie.

    Onderscheidt HARDE fouten (``errors`` — spec is onbruikbaar of
    tegenstrijdig) van Kwaliteitswaarschuwingen (``warnings`` — de
    animatie werkt maar de didactische uitwerking is mager).
    Gebruikt door de preview-pitch om eerlijk te melden wat er
    ontbreekt; nooit "volledig didactisch uitgewerkt" claimen
    zonder deze check.
    """
    errors: list[str] = []
    warnings: list[str] = []
    did = (spec or {}).get("didactics") or {}
    if not isinstance(did, dict):
        did = {}
    entities = (spec or {}).get("scene", {}).get("entities") or []
    timeline = (spec or {}).get("timeline") or []
    params = (spec or {}).get("scene", {}).get("parameters") or {}

    if not did.get("goal"):
        errors.append("geen leerdoel gedefinieerd")
    if not entities:
        errors.append("geen scene-entities")
    if not timeline:
        errors.append("lege timeline")
    times = [e.get("at_ms") for e in timeline if isinstance(e, dict)]
    times = [t for t in times if isinstance(t, (int, float))]
    if times and times != sorted(times):
        errors.append("timeline niet chronologisch")
    if len(timeline) < 3:
        warnings.append("zeer korte leerlijn (minder dan 3 beats)")
    if not did.get("conclusion"):
        warnings.append("geen expliciete afsluitende conclusie")
    if not did.get("scenes") and not did.get("arc"):
        warnings.append("geen scèneopbouw of leerlijn beschreven")
    if not did.get("misconceptions"):
        warnings.append("geengekende misconcepties vastgelegd")
    editable = any(
        isinstance(d, dict)
        and not (isinstance(d.get("expr"), str) and d["expr"].strip())
        for d in params.values())
    # WP-23: drag/construct-interacties zijn ook 'echte'
    # student-interactiviteit — geen params vereist.
    manip_interactive = any(
        isinstance(i, dict)
        and i.get("type") in ("drag", "construct")
        for i in (spec.get("interactions") or []))
    modes = set(did.get("modes") or [])
    if not editable and not manip_interactive:
        if modes & {MODE_ONTDEKKING, MODE_BEGELEID, MODE_TOEPASSING}:
            warnings.append(
                "werkvorm vereist interactie maar er zijn geen "
                "bewerkbare parameters")
        else:
            warnings.append("geen student-interactie (alleen "
                            "demonstratie)")
    # WP-12 — visuele-animatiekwaliteit: een tijdlijn van alleen
    # show/hide/highlight is een slideshow, geen animatie. Echte
    # beweging = getweenede entities (move/morph/set/camera met
    # duration) of @param:-events met duration_ms.
    def _motion(e):
        if not isinstance(e, dict) or not (e.get("duration_ms") or 0):
            return False
        tgt = str(e.get("target") or "")
        return (tgt.startswith("@param:")
                or e.get("action") in {"move", "morph", "set",
                                       "camera"})
    if timeline and not any(_motion(e) for e in timeline) \
            and not manip_interactive:
        warnings.append(
            "geen doorlopende beweging — alleen een "
            "zichtbaarheidstijdlijn (slideshow-achtig)")
    # WP-12 — tekstkwaliteit: tekst is auxiliar, niet de animatie.
    text_ents = [e for e in entities
                 if isinstance(e, dict)
                 and e.get("type") in {"label", "formula"}]
    text_chars = 0
    long_text = []
    for e in text_ents:
        txt = str(e.get("expression") or e.get("text_key") or "")
        text_chars += len(txt)
        if len(txt) > 120:
            long_text.append(str(e.get("id") or "?"))
    if len(text_ents) > 20:
        warnings.append(f"zeer veel tekstobjecten ({len(text_ents)})")
    if text_chars > 600:
        warnings.append(f"hoge tekstdichtheid ({text_chars} tekens)")
    if long_text:
        warnings.append("lange tekstlabels: "
                        + ", ".join(long_text[:4]))
    # WP-16 — teacher-reasoning diepgang: de interne
    # denkstructuur moet de moeilijkste stap, de abstracte
    # relatie en het bewijs van begrip vastleggen. Ontbrekende
    # velden zijn kwaliteitswaarschuwingen, geen harde fouten.
    reasoning = did.get("reasoning")
    if not isinstance(reasoning, dict) or not reasoning:
        warnings.append("geen teacher-reasoning-structuur "
                        "(didactic_reasoning)")
    else:
        missing = [f for f in REASONING_FIELDS
                   if not str(reasoning.get(f) or "").strip()]
        if missing:
            warnings.append("onvolledige teacher-reasoning: "
                            + ", ".join(missing[:5]))
        if not str(reasoning.get("proof_of_understanding")
                   or "").strip():
            warnings.append("geen toetsbare preuve van begrip "
                            "gedefinieerd")
    # WP-17 — operationele theorie-dekking: theories zijn
    # tags die CLAIMEN welke ontwerpregels zijn toegepast;
    # check dat de claims kloppen met de scene-stadia en dat
    # er geen onzin-tags zijn.
    theories = did.get("theories") or []
    unknown = [t for t in theories if t not in THEORY_RULES]
    if unknown:
        warnings.append("onbekende didactische theorie-tags: "
                        + ", ".join(str(t) for t in unknown[:4]))
    if not theories:
        warnings.append("geen onderwijskundige theories "
                        "gekoppeld aan het ontwerp")
    stages = {str(s.get("stage")) for s in
              (did.get("scenes") or []) if isinstance(s, dict)}
    stages.discard("")
    bad_stages = stages - set(SCAFFOLD_STAGES)
    if bad_stages:
        warnings.append("onbekende scene-stadia: "
                        + ", ".join(sorted(bad_stages)))
    # piek-tekstbelasting over de tijdlijn (niet alleen totaal)
    load = peak_text_load(spec)
    if load["peak_chars"] > 700 or load["peak_entities"] > 30:
        warnings.append(
            f"piek-tekstbelasting te hoog "
            f"({load['peak_entities']} objecten/"
            f"{load['peak_chars']} tekens)")
    # WP-23D: presentation-keuzes semantisch toetsen.
    warnings.extend(presentation_check(spec)["warnings"])
    return {"errors": errors, "warnings": warnings,
            "ok": not errors}


def didactic_report(spec: dict) -> dict:
    """``didactic_check`` verrijkt met de ruwe didactische velden —
    voor de preview-pitch en latere presentatielaag."""
    rep = didactic_check(spec)
    did = (spec or {}).get("didactics") or {}
    rep["goal"] = did.get("goal") or ""
    rep["audience"] = did.get("audience") or ""
    rep["modes"] = list(did.get("modes") or [])
    rep["scenes"] = list(did.get("scenes") or [])
    rep["student_role"] = did.get("student_role") or ""
    rep["conclusion"] = did.get("conclusion") or ""
    rep["misconceptions"] = list(did.get("misconceptions") or [])
    rep["presentation"] = presentation_check(spec)
    return rep


# ---------------------------------------------------------------------
# WP-17 — evidence-informed didactische score + tekstbelasting
# ---------------------------------------------------------------------

_TEXT_TYPES = {"label", "formula"}


def peak_text_load(spec: dict) -> dict:
    """Simuleer de zichtbaarheidstijdlijn en bepaal de piek-
    tekstbelasting: hoeveel label/formula-objecten (en tekens)
    simultaneous op één moment zichtbaar.

    ``show``/``hide``-events togglen ``visible``; entities met
    ``visible: true`` tellen vanaf t=0. Highlight/events zonder
    visible-wijziging worden genegeerd.
    """
    spec = spec or {}
    entities = (spec.get("scene", {}).get("entities") or [])
    timeline = spec.get("timeline") or []
    by_id = {e.get("id"): e for e in entities
             if isinstance(e, dict) and e.get("id")}
    visible = {eid for eid, e in by_id.items()
               if e.get("visible") is not False
               and e.get("type") in _TEXT_TYPES}
    # alleen tekst-objecten meetellen
    text_ids = {eid for eid, e in by_id.items()
                if e.get("type") in _TEXT_TYPES}
    visible &= text_ids
    times = sorted({0} | {int(e.get("at_ms", 0))
                          for e in timeline
                          if isinstance(e, dict)
                          and e.get("action") in {"show", "hide"}})
    peak_e, peak_c = 0, 0
    curve = []
    for t in times:
        for e in timeline:
            if not isinstance(e, dict):
                continue
            if e.get("at_ms") != t:
                continue
            if e.get("action") == "show" and e.get("target") in by_id:
                if e["target"] in text_ids:
                    visible.add(e["target"])
            elif e.get("action") == "hide" and e.get("target") in by_id:
                visible.discard(e["target"])
        chars = sum(len(str(by_id[i].get("expression")
                            or by_id[i].get("text_key") or ""))
                    for i in visible)
        peak_e = max(peak_e, len(visible))
        peak_c = max(peak_c, chars)
        curve.append((t, len(visible), chars))
    return {"peak_entities": peak_e, "peak_chars": peak_c,
            "curve": curve}


def didactic_score(spec: dict) -> dict:
    """Evidence-informed didactische beoordeling (WP-17).

    Rubric over de tien controles uit de WP-17-opdracht; elke
    criterium levert punten + een rationale-string. Technische
    validiteit is al gewaarborgd door ``validate_or_raise`` —
    hier telt de DIDACTISCHE kwaliteit.
    """
    spec = spec or {}
    rep = didactic_check(spec)
    did = spec.get("didactics") or {}
    reasoning = did.get("reasoning") or {}
    load = peak_text_load(spec)
    timeline = spec.get("timeline") or []
    params = (spec.get("scene", {}).get("parameters") or {})
    scenes = did.get("scenes") or []
    rationale: list[str] = []
    score = 0

    def add(pts, ok, label):
        nonlocal score
        score += pts if ok else 0
        rationale.append(("+" if ok else "-") + label)

    add(10, bool(did.get("goal")),
        "leerdoel concreet geformuleerd")
    add(5, bool(str(reasoning.get("prerequisites") or "")
                .strip()),
        "voorkennis vastgelegd")
    hard_ok = bool(str(reasoning.get("hard_step") or "")
                   .strip()) and any(
        (e.get("duration_ms") or 0) > 0 for e in timeline
        if isinstance(e, dict))
    add(10, hard_ok,
        "moeilijkste denkstap wordt door beweging sichtbar")
    add(10, bool(str(reasoning.get("visual_discovery") or "")
                 .strip())
        and bool(str(reasoning.get("abstract_relation") or "")
                 .strip()),
        "abstracte relatie ↔ visuele discoverd")
    # actieve verwerking: denk-labels, predict-tekst of
    # hotspots in arc/student_role
    think_words = ("voorspel", "denk", "opdracht", "vraag", "waarom",
                   "hoe ", " wat ", "welke", "sleep", "probeer",
                   "bereken", "let op", "notice")
    active = any(
        any(w in str(e.get("expression") or "").lower()
            for w in think_words)
        for e in (spec.get("scene", {}).get("entities") or [])
        if isinstance(e, dict) and e.get("type") in _TEXT_TYPES)
    active = active or any(
        any(w in str(s.get("title", "")).lower()
            + str(s.get("role", "")).lower()
            for w in ("voorspel", "opdracht", "denk"))
        for s in scenes if isinstance(s, dict))
    # WP-22: gestructureerde interacties (drag/predict/choice)
    # tellen als actieve verwerking — een sleepbare constructie
    # is meer dan een slider.
    active = active or bool(
        [i for i in (spec.get("interactions") or [])
         if isinstance(i, dict)])
    add(10, active, "actieve verwerking (voorspel/denk/opdracht)")
    add(10, bool(did.get("misconceptions")),
        "misconceptions adressiert")
    # transfer: ≥2 parametrische tweens of ≥2 scene-phases met
    # 'toepassing'-modus
    tweens = sum(1 for e in timeline
                 if isinstance(e, dict)
                 and str(e.get("target") or "").startswith("@param:")
                 and (e.get("duration_ms") or 0) > 0)
    transfer = tweens >= 2 or "toepassing" in set(did.get("modes") or [])
    add(10, transfer, "transfer/variatie (param-sweeps of modes)")
    # tekstbelasting: piek gelijktijdig zichtbare tekst. Tekens
    # zijn de primaire maat (inhoudvolume); objecten tellen
    # micro-labels (puntletters e.d.) mee maar wegen lichtere —
    # 13 piepkleine correspondeerlabels zijn didactisch dragend,
    # 13 lange zinnen niet.
    if (load["peak_chars"] <= 400
            and load["peak_entities"] <= 20):
        add(10, True, "tekstbelasting binnen cognitieve limiet")
    elif (load["peak_chars"] <= 700
          and load["peak_entities"] <= 30):
        add(5, True, "tekstbelasting matig (waarschuwing)")
    else:
        add(0, False, "TEKST OVLAD — piek "
                      f"{load['peak_entities']} objecten/"
                      f"{load['peak_chars']} tekens")
    add(5, bool(did.get("conclusion")),
        "conclusie aanwezig")
    stages = {str(s.get("stage")) for s in scenes
              if isinstance(s, dict) and s.get("stage")}
    add(10, len(stages) >= 3,
        "scaffolding-stadia doorlopen (concreet→zelfstandig)")
    # wiskundige correctheid: spec is gevalideerd — formules
    # zijn param-gebonden; scoreer baseline + flag als reasoning
    #sonsistentie mist
    add(10, rep["ok"], "spec gevalideerd (wiskundige baseline)")

    score = max(0, min(100, score))
    label = ("goed" if score >= 80
             else "matig" if score >= 60 else "onvoldoende")
    return {"score": score, "label": label, "rationale": rationale,
            "errors": rep["errors"], "warnings": rep["warnings"],
            "text_load": load, "ok": rep["ok"]}


# ---------------------------------------------------------------------
# Design 1 — Pythagoras "oppervlakte-bewijs" (variant van de klassieker)
# ---------------------------------------------------------------------

def _pythagoras_areas(a: float = 5, b: float = 12) -> dict:
    """Zelfde geometrie als de klassieker, andere lesboog: het
    vierkant op de schuine hypotenusa verschijnt EERST als 'het
    doel', daarna vult elk klein vierkant zijn oppervlakte in
    eigen kleur, en pas aan het eind volgt de formule. Visueel
    onderscheid: gevulde coloured vlakken i.p.v. contouren."""
    base = mag._pythagoras_spec(a=a, b=b)
    scene = base["scene"]
    ents = {e["id"]: e for e in scene["entities"]}
    # kleur vlakken: a² groen, b² blauw, c² amber — locale/onafhankelijk
    fills = {"sq_a": ("#34d399", 0.30), "sq_b": ("#60a5fa", 0.30),
             "sq_c": ("#fbbf24", 0.26)}
    for eid, (col, op) in fills.items():
        st = ents[eid].setdefault("style", {})
        st["fill"] = col
        st["opacity"] = op
    # WP-16: numerieke brug + tweede voorbeeld — de stap van
    # 'vlakken opvullen' naar 'som van oppervlakten' wordt
    # expliciet gemaakt vóór de formule.
    ents_list = list(scene["entities"])
    ents_list.append(mag._label(
        "sum", "{a2} + {b2} = {c2}", "{0.35*b}", "{a+b+4.2}",
        kind="formula"))
    ents_list.append(mag._label(
        "predict", "voorspel: welke vlakken zijn samen "
        "even groot?", "{0.35*b}", "{a+b+7.2}"))
    ents_list.append(mag._label(
        "vb", "zelfde verband — nieuwe driehoek",
        "{b+5}", "{a/2}", kind="label"))
    scene["entities"] = ents_list
    # goal-first boog: driehoek → c²-contour → a²/b² opvulling →
    # predicting → numerieke som → Area-sweep → tweede voorbeeld
    # → formules. WP-12: @param:a-sweeps laten de
    # driehoek en alle vierkanten continu groeien en krimpen —
    # de verhoudingen a²+b²=c² bewegen mee.
    a0 = float(base["scene"]["parameters"]["a"]["value"])
    b0 = float(base["scene"]["parameters"]["b"]["value"])
    a_to = a0 + 4.0 if a0 + 4.0 <= 20.0 else max(1.0, a0 - 4.0)
    # tweede voorbeeld: een andere 6-8-10-driehoek dan
    # terug naar de gebruiker-waarde — 'zelfde verband' bewijst
    # dat het geen toeval van 5-12-13 is
    ex_a, ex_b = 6.0, 8.0
    timeline = [
        {"at_ms": 0, "action": "show", "target": "tri"},
        {"at_ms": 0, "action": "show", "target": "side_a"},
        {"at_ms": 0, "action": "show", "target": "side_b"},
        {"at_ms": 0, "action": "show", "target": "side_c"},
        {"at_ms": 1200, "action": "show", "target": "sq_c"},
        {"at_ms": 2400, "action": "show", "target": "sq_a"},
        {"at_ms": 2400, "action": "show", "target": "sq_b"},
        {"at_ms": 3000, "action": "show", "target": "predict"},
        {"at_ms": 3600, "action": "highlight", "target": "sq_a"},
        {"at_ms": 4200, "action": "highlight", "target": "sq_b"},
        {"at_ms": 4800, "action": "highlight", "target": "sq_c"},
        {"at_ms": 5400, "action": "show", "target": "lab_a"},
        {"at_ms": 5400, "action": "show", "target": "lab_b"},
        {"at_ms": 5400, "action": "show", "target": "lab_c"},
        {"at_ms": 5400, "action": "show", "target": "area_a"},
        {"at_ms": 5400, "action": "show", "target": "area_b"},
        {"at_ms": 5400, "action": "show", "target": "area_c"},
        {"at_ms": 6000, "action": "show", "target": "sum"},
        {"at_ms": 6600, "action": "show", "target": "formula"},
        {"at_ms": 7800, "action": "highlight", "target": "formula"},
        {"at_ms": 7800, "action": "highlight", "target": "sq_c"},
        # WP-12 beweging: a groeit, alle vlakken schalen mee,
        # daarna terug naar de beginwaarde
        {"at_ms": 3200, "action": "set", "target": "@param:a",
         "to": {"value": mag._pyth_num(a_to)}, "duration_ms": 2200,
         "interpolation": "ease_in_out"},
        {"at_ms": 5600, "action": "set", "target": "@param:a",
         "to": {"value": "@user"}, "duration_ms": 2200,
         "interpolation": "ease_in_out"},
        # WP-16 — tweede voorbeeld: a én b tegelijk naar
        # (6,8); alle vlakken en labels herschalen live, daarna
        # terug naar "@user". Bewijst dat a²+b²=c² algemener is
        # dan één 5-12-13-driehoek.
        {"at_ms": 8600, "action": "show", "target": "vb"},
        {"at_ms": 9000, "action": "set", "target": "@param:a",
         "to": {"value": mag._pyth_num(ex_a)}, "duration_ms": 1600,
         "interpolation": "ease_in_out"},
        {"at_ms": 9000, "action": "set", "target": "@param:b",
         "to": {"value": mag._pyth_num(ex_b)}, "duration_ms": 1600,
         "interpolation": "ease_in_out"},
        {"at_ms": 10800, "action": "set", "target": "@param:a",
         "to": {"value": "@user"}, "duration_ms": 1600,
         "interpolation": "ease_in_out"},
        {"at_ms": 10800, "action": "set", "target": "@param:b",
         "to": {"value": "@user"}, "duration_ms": 1600,
         "interpolation": "ease_in_out"},
        {"at_ms": 12600, "action": "highlight", "target": "formula"},
        {"at_ms": 12600, "action": "highlight", "target": "sq_c"},
    ]
    base["timeline"] = sorted(timeline, key=lambda e: e["at_ms"])
    base["duration_ms"] = 13400
    # WP-23D: de vlakken zijn dragend — tekst alleen voor de
    # strikt noodzakelijke labels en de essensiële formule.
    base["presentation"] = _presentation(
        "visual_text",
        moments=[
            {"at_ms": 0, "mode": "visual",
             "note": "driehoek en vierkanten verschijnen — "
                     "beeld draagt de opbouw"},
            {"at_ms": 3000, "mode": "visual_text",
             "note": "oppervlakte-labels + a²+b²=c² — tekst "
                     "alleen waar de relatie niet uit het beeld "
                     "volgt"},
            {"at_ms": 12000, "mode": "visual_text",
             "note": "slotconclusie in twee korte regels"}],
        rationale="oppervlakken zijn direct zichtbaar; "
                  "formule en conclusie pas als de visuele "
                  "relatie staat")
    return _spec(
        base, design="pythagoras_areas",
        topic_nl="stelling van Pythagoras",
        didactics=_didactics(
            "Zien dat de twee kleine vierkante samen precies even "
            "groot zijn als het vierkant op de schuine zijde.",
            ["rechthoekige driehoek met gelabelde zijden",
             "vierkant op de schuine zijde verschijnt als doel",
             "kleine vierkanten vullen elk een eigen gekleurd "
             "oppervlak",
             "oppervlaktevergelijking a² + b² = c²",
             "formule als slotakkoord"],
            ["sleep a of b — de gekleurde vlakken en labels "
             "herberekenen live"],
            modes=[MODE_DEMONSTRATIE, MODE_ONTDEKKING],
            scenes=[
                {"title": "Driehoek", "at_ms": 0,
                 "role": "probleemintroductie",
                 "learning_purpose": "de rechthoekige driehoek als "
                 "uitgangspunt erkennen",
                 "student_question": "Welke drie zijden zie je?",
                 "expected_discovery": "a en b zijn de "
                 "rechthoekszijden, c de schuine",
                 "visual_evidence": "drie gelabelde zijden",
                 "takeaway": "er zijn drie zijden om uit te "
                 "werken"},
                {"title": "Vierkanten", "at_ms": 1200,
                 "role": "visuele verkenning",
                 "learning_purpose": "oppervlakte als meetbare "
                 "grootheid introduceren",
                 "student_question": "Welk vierkant is het "
                 "grootst?",
                 "expected_discovery": "het vierkant op c lijkt "
                 "groter dan de andere twee samen",
                 "visual_evidence": "drie gekleurde vlakken die "
                 "oplichten",
                 "takeaway": "oppervlakte, niet lengte, is hier "
                 "belangrijk"},
                {"title": "Oppervlaktevergelijking", "at_ms": 3600,
                 "role": "evidentie voor de stelling",
                 "learning_purpose": "de kernrelatie zichtbaar "
                 "maken vóór de formule",
                 "student_question": "Voorspel: welke vlakken "
                 "zijn samen even groot?",
                 "expected_discovery": "a² + b² = c² als "
                 "vlaksom, niet als zijdesom",
                 "visual_evidence": "gekleurde vlakken + "
                 "numerieke brug {a2}+{b2}={c2}",
                 "takeaway": "de twee kleine vlakken samen zijn "
                 "het grote vlak"},
                {"title": "Formule", "at_ms": 6600,
                 "role": "conclusie",
                 "learning_purpose": "de visuele ontdekking "
                 "verankeren in symbolen",
                 "student_question": "Hoe schrijf je dat "
                 "verband op?",
                 "expected_discovery": "a²+b²=c² is de naam van "
                 "wat je net zag",
                 "visual_evidence": "formule + tweedevergelijking "
                 "6-8-10",
                 "takeaway": "a²+b²=c² geldt voor élke "
                 "rechthoekige driehoek"}],
            misconceptions=[
                "leerlingen kijken alleen naar de zijden, niet "
                "naar de oppervlakte",
                "a² + b² = c wordt verward met a + b = c"],
            student_role="Voorspellen welk vierkant het grootst "
                         "blijft als je a of b verandert.",
            conclusion="In een rechthoekige driehoek geldt "
                       "a² + b² = c²: de oppervlakte van de twee "
                       "kleine vierkanten samen is precies even "
                       "groot als die van het vierkant op de "
                       "schuine zijde.",
            checks={"interactive_params": 2, "conclusion": True},
            reasoning=_reasoning(
                goal="Ontdekken dat de som van de oppervlakten "
                     "van de vierkanten op a en b gelijk is aan "
                     "de oppervlakte van het vierkant op c.",
                prerequisites="Kennen van de rechthoekige "
                              "driehoek, zijden a/b/c en het "
                              "oppervlaktebegrip van een vierkant.",
                hard_step="De sprong van lengtes (a,b,c) naar "
                          "oppervlakten (a²,b²,c²): leerlingen "
                          "vergelijken eerst zijden, pas later "
                          "vlakken.",
                abstract_relation="a² + b² = c² als EVENWICHT "
                                  "tussen oppervlakteën, niet "
                                  "als lengterelatie.",
                visual_discovery="Twee gekleurde vlakken (a²+b²) "
                                 "samen dekkend het derde (c²); "
                                 "numerieke som {a2}+{b2}={c2} "
                                 "als brug naar de formule; "
                                 "tweede voorbeeld 6-8-10 "
                                 "beweest algemenenheid.",
                student_reasoning="Eerst 'c is de langste "
                                  "zijde', dan verrassen de "
                                  "oppervlaktegetallen; risico: "
                                  "a+b=c verwarren met "
                                  "a²+b²=c².",
                strategy="Doel-eerst (c²-contour) → vlakken "
                         "per kleur → predicting-etiket → "
                         "numerieke som → formule → "
                         "parametrische a-sweep → "
                         "tweede voorbeeld → terug naar "
                         "gebruikerswaarden.",
                proof_of_understanding="Leerling voorspelt "
                                       "6-8-10 uitkomst "
                                       "(36+64=100) en "
                                       "verifieert via "
                                       "sliders."),
            outcome=_outcome(
                weten=["de symbolen a, b, c in a²+b²=c²"],
                begrijpen=["de vlakken op a en b samen zijn even "
                           "groot als het vlak op c",
                           "elk vlak is de oppervlakte van de "
                           "bijbehorende zij in het kwadraat"],
                toepassen=["c berekenen bij een nieuwe "
                           "rechthoekige driehoek",
                           "voorspellen welke vlakken samengaan "
                           "als a of b verandert"],
                level="toepassen"),
            student_view=_student_view(
                sees="een driehoek met drie gekleurde vlakken die "
                     "meegroeien",
                discovers="de twee kleine vlakken samen zijn "
                          "precies het grote vlak",
                question="welke vlakken zijn samen even "
                         "groot?",
                better_after="ik kan c berekenen en weet dat "
                             "a+b=c fout is"),
            route=_route(
                startpunt="de rechthoekige driehoek en het "
                          "idee van een vierkant op een zijde",
                leerprobleem="hoe verhouden de drie "
                             "oppervlakken zich?",
                ontdekking="a²+b²=c² als vlaksom",
                verklaring="elk vlak is de zijbe 'in het "
                           "kwadraat' van dat vlak",
                verankering="formule en area-labels leven "
                            "mee met a en b",
                toepassing="tweede voorbeeld 6-8-10 en "
                           "self-check 'miss → 0'",
                eindconclusie="a²+b²=c² voor élke "
                              "rechthoekige driehoek"),
            theories=["variation","multimedia","scaffolding","retrieval","cognitive_load"],
            assessment={
                "herkenning": [
                    {"type": "herkenning",
                     "question": "Welk gekleurde vlak hoort bij a², "
                                 "welk bij b² en welk bij c²?"},
                    {"type": "herkenning",
                     "question": "Welke symbolen in a²+b²=c² komen "
                                 "overeen met de drie zijden?"}],
                "redenering": [
                    {"type": "redenering",
                     "question": "Als a én b allebei verdubbelen, "
                                 "wat gebeurt er met elk vlak — "
                                 "en klopt dat met de formule?",
                     "hint": "denk in tweetallen van lengtes"}],
                "transfer": [
                    {"type": "transfer",
                     "question": "Nieuwe driehoek met a=6, b=8: "
                                 "voorspel c en welke vlakken "
                                 "samengaan."}]}),
        math_extra={"variant": "area_proof"})


def _pythagoras_klassiek(a: float = 5, b: float = 12) -> dict:
    """De proven klassieker (ANIMATION-05) als eigen design —
    bruikbaar als variant naast het oppervlakte-bewijs.
    WP-12: @param:a-sweeps — driehoek en vierkanten groeien en
    krimpen continu terwijl de formules live herberekenen."""
    base = mag._pythagoras_spec(a=a, b=b)
    a0 = float(base["scene"]["parameters"]["a"]["value"])
    b0 = float(base["scene"]["parameters"]["b"]["value"])
    a_to = a0 + 4.0 if a0 + 4.0 <= 20.0 else max(1.0, a0 - 4.0)
    b_to = b0 + 4.0 if b0 + 4.0 <= 20.0 else max(1.0, b0 - 4.0)
    # WP-18: ook b sweepen — variation-theory eist dat de
    # invariant (a²+b²=c²) in TWEE dimensies is.ballast
    base["scene"]["entities"] = list(base["scene"]["entities"]) + [
        mag._label("think", "Denk na: hoe verhouden a², b² "
                   "en c² zich?", "{0.5*b}", "{a+b+7.0}")]
    base["timeline"] = sorted(
        base["timeline"] + [
            {"at_ms": 3400, "action": "set", "target": "@param:a",
             "to": {"value": mag._pyth_num(a_to)},
             "duration_ms": 2000, "interpolation": "ease_in_out"},
            {"at_ms": 4700, "action": "show", "target": "think"},
            {"at_ms": 5800, "action": "set", "target": "@param:a",
             "to": {"value": "@user"}, "duration_ms": 2000,
             "interpolation": "ease_in_out"},
            {"at_ms": 6000, "action": "hide", "target": "think"},
            # tweede dimensie: b groeit — de driehoek en alle
            # vierkanten schalen opnieuw mee
            {"at_ms": 6400, "action": "set", "target": "@param:b",
             "to": {"value": mag._pyth_num(b_to)},
             "duration_ms": 1800, "interpolation": "ease_in_out"},
            {"at_ms": 8300, "action": "set", "target": "@param:b",
             "to": {"value": "@user"}, "duration_ms": 1400,
             "interpolation": "ease_in_out"},
            {"at_ms": 9500, "action": "highlight", "target": "sq_c"},
            {"at_ms": 9500, "action": "highlight", "target": "formula"},
        ], key=lambda e: e["at_ms"])
    base["duration_ms"] = max(int(base.get("duration_ms") or 0),
                              9900)
    # WP-23D: stap-voor-stap visuele opbouw; tekst pas bij de
    # formule en de slotgedachte.
    base["presentation"] = _presentation(
        "visual_text",
        moments=[
            {"at_ms": 0, "mode": "visual",
             "note": "figuur en vierkanten — beeld alleen"},
            {"at_ms": 4700, "mode": "visual_text",
             "note": "a²+b²=c² verschijnt als de vlakken het "
                     "al visueel bewijzen"},
            {"at_ms": 8300, "mode": "visual",
             "note": "parameter-return: de leerlingen zien de "
                     "relatie versatile"}],
        rationale="de stelling is een visueelfeit; de formule "
                  "bevestigt wat de vlakken al tonen")
    base["didactics"] = _didactics(
        "De stelling van Pythagoras stap voor stap opbouwen en de "
        "relatie a² + b² = c² levend houden.",
        ["rechthoekige driehoek met zijden a, b en c",
         "vierkanten op alle drie de zijden",
         "formule en area-labels live gekoppeld aan a en b"],
        ["sleep a of b — driehoek, vierkanten, labels en formule "
         "veranderen direct"],
        modes=[MODE_DEMONSTRATIE, MODE_ONTDEKKING],
        scenes=[
            {"title": "Constructie", "at_ms": 0,
             "role": "probleemintroductie",
             "learning_purpose": "de driehoek en zijn zijden "
             "herkenbaar maken",
             "student_question": "welke zijden zijn a, b en c?",
             "expected_discovery": "c is de schuine zijde",
             "visual_evidence": "gelabelde rechthoekige driehoek",
             "takeaway": "er zijn twee rechthoekszijden en "
             "één schuine"},
            {"title": "Vierkanten", "at_ms": 1500,
             "role": "visuele verkenning",
             "learning_purpose": "oppervlakte visualiseren op "
             "elke zijde",
             "student_question": "hoe groot is elk vierkant "
             "werkelijk?",
             "expected_discovery": "elk vierkant is de zij in "
             "het kwadraat",
             "visual_evidence": "drie vierkanten + a²/b²/c²-"
             "labels",
             "takeaway": "oppervlakte = zij × zij"},
            {"title": "Relatie a²+b²=c²", "at_ms": 4500,
             "role": "evidentie",
             "learning_purpose": "de verwachte verbanden laten "
             "voorspellen",
             "student_question": "denk na: hoe verhouden "
             "a², b² en c² zich?",
             "expected_discovery": "de twee kleine bij "
             "elkaar zijn het grote",
             "visual_evidence": "area-labels + sweeps in a én b",
             "takeaway": "de som van de twee kleine is de "
             "grote"},
            {"title": "Formule", "at_ms": 6000,
             "role": "conclusie",
             "learning_purpose": "symbolische verankering",
             "student_question": "hoe schrijf je het verband "
             "op?",
             "expected_discovery": "a²+b²=c² is de naam van "
             "wat je net zag",
             "visual_evidence": "formule-highlight + "
             "param-sweeps",
             "takeaway": "geldt voor élke rechthoekige "
             "driehoek"}],
        misconceptions=[
            "a + b = c in plaats van a² + b² = c²",
            "c als vrije parameter i.p.v. afgeleid"],
        student_role="De zijden zelf instellen en het verband "
                     "tussen zijden en vierkanten observeren.",
        conclusion="Voor elke rechthoekige driehoek met "
                   "rechthoekszijden a en b en schuine zijde c "
                   "geldt a² + b² = c².",
        checks={"interactive_params": 2, "conclusion": True},
        reasoning=_reasoning(
            goal="De stelling van Pythagoras stap voor stap "
                 "opbouwen en levend houden als rijpe relatie.",
            prerequisites="Kennen van de rechthoekige driehoek "
                          "en basisprincipes van meetkunde.",
            hard_step="c is niet vrij instelbaar maar afgeleid "
                      "van a en b — het inzicht is dat de "
                      "hypotenusa geometrisch vastligt.",
            abstract_relation="c = √(a²+b²): de hypotenusa is "
                              "de wortel van de som van de "
                              "kwadraten, niet de som zelf.",
            visual_discovery="Driehoek en vierkanten schalen "
                             "live mee met a- en b-sweeps; "
                             "formule herberekent per frame.",
            student_reasoning="Verwacht dat een grotere a "
                              "automatisch een grotere c "
                              "geeft; a+b=c-denkfout.",
            strategy="Klassieke opbouw (constructie → "
                     "vierkanten → formule) plus "
                     "parametrische sweep als variatie.",
            proof_of_understanding="Instellen van a=6, b=8 "
                                   "moet c=10 geven; de "
                                   "leerling dient de uitkomst "
                                   "zelf te voorspellen."),
            outcome=_outcome(
                weten=["de rol van a, b en c in de driehoek"],
                begrijpen=["a²+b²=c² als oppervlakteverband, "
                           "niet als lengtesom"],
                toepassen=["c bepalen bij nieuwe zijden",
                           "het verband op een tweede "
                           "driehoek controleren"],
                level="toepassen"),
            student_view=_student_view(
                sees="driehoek, vierkanten en een formule die "
                     "mee-beweegt",
                discovers="de vlakken op a en b samen zijn c²",
                question="waarom is a+b=c fout?",
                better_after="ik zie dat de formules bij de "
                             "vlakken horen"),
            route=_route(
                startpunt="de rechthoekige driehoek",
                leerprobleem="welke regel geldt voor de "
                             "oppervlakken?",
                ontdekking="a²+b²=c² via de drie vlakken",
                verklaring="oppervlakte = zij in het kwadraat",
                verankering="formule verschijnt ná het "
                            "vlak-bewijs",
                toepassing="eigen a/b instellen en uitkomst "
                           "voorspellen",
                eindconclusie="a²+b²=c² voor élke "
                              "rechthoekige driehoek"),
            theories=["scaffolding", "multimedia",
                      "cognitive_load", "retrieval"],
            assessment={
                "herkenning": [
                    {"type": "herkenning",
                     "question": "Welk vierkant hoort bij welke "
                                 "zijde — en waarom staat c² "
                                 "op de schuine zijde?"},
                    {"type": "herkenning",
                     "question": "Welke rol speelt c in de "
                                 "formule a²+b²=c²?"}],
                "redenering": [
                    {"type": "redenering",
                     "question": "Waarom is a+b=c fout — gebruik "
                                 "de drie vlakken om dat te "
                                 "verklaren.",
                     "hint": "oppervlakten, niet lengtes"}],
                "transfer": [
                    {"type": "transfer",
                     "question": "Driehoek met a=9, b=12: bereken "
                                 "c en controleer met de "
                                 "vlakken."}]})
    math = dict(base.get("math") or {})
    math["design"] = "pythagoras_klassiek"
    math["topic_nl"] = "stelling van Pythagoras"
    math["variant"] = "classic"
    base["math"] = math
    return validate_or_raise(base)


# ---------------------------------------------------------------------
# Design 2 — gelijkvormige driehoeken (schaal-factor k)
# ---------------------------------------------------------------------

def _gelijkvormig(k: float = 0.6, p: float = 6.0,
                  q: float = 8.0) -> dict:
    """Gelijkvormige driehoeken — didactisch referentieontwerp.

    Scènes: A intro twee driehoeken · B gelijke hoeken (met
    hoek-markeringen) · C @param:k-sweeps — de kleine driehoek
    krimpt en groeit continu met alle marks live · D verhoudingen
    · E ontbrekende factor zelf vinden · F conclusie. Eén korte
    denkprikkel vóór de sweep (WP-12: visual-first).
    Overeenkomstige zijden/hoeken/punten delen paarkleuren. Alle getoonde
    waarden komen uit afgeleide parameters — tekst-interpolatie
    accepteert alleen ``{param}``-namen (WP-11 bugfix)."""
    p_f, q_f, k_f = float(p), float(q), float(k)
    if not (0.3 <= k_f <= 1.0 and 2 <= p_f <= 15 and 2 <= q_f <= 15):
        raise mag.AnimationSpecError(
            "geldig bereik: 0.3 ≤ k ≤ 1, 2 ≤ p,q ≤ 15")
    p_n, q_n = mag._pyth_num(p_f), mag._pyth_num(q_f)
    k_n = mag._pyth_num(k_f)
    # Overeenkomstige zijden per paar dezelfde kleur:
    # a-paar (verticale rechthoekszijde) blauw, b-paar
    # (horizontal) violet, c-paar (schuine) amber.
    C_A, C_B, C_C = "#38bdf8", "#a78bfa", "#fbbf24"
    # Overeenkomstige hoekpunten/hoeken: eigen pasteltinten.
    C_VA, C_VB, C_VC = "#93c5fd", "#d8b4fe", "#fde68a"
    # groot: C=(0,0) A=(0,p) B=(q,0); klein:
    # C′=(q+5,0) A′=(q+5,k*p) B′=(q+5+k*q,0)
    ox = "{q+5}"
    ents = [
        mag._poly("tri_big", [(0, 0), (0, "{p}"), ("{q}", 0)],
                  filled=False),
        mag._seg("big_a", (0, 0), (0, "{p}"), width=3.0),
        mag._seg("big_b", (0, 0), ("{q}", 0), width=3.0),
        mag._seg("big_c", (0, "{p}"), ("{q}", 0), width=3.5),
        mag._poly("tri_small",
                  [(ox, 0), (ox, "{k*p}"),
                   ("{q+5+k*q}", 0)], filled=False),
        mag._seg("sml_a", (ox, 0), (ox, "{k*p}"), width=2.5),
        mag._seg("sml_b", (ox, 0), ("{q+5+k*q}", 0), width=2.5),
        mag._seg("sml_c", (ox, "{k*p}"), ("{q+5+k*q}", 0),
                 width=2.8),
    ]
    _seg_colors = {"big_a": C_A, "sml_a": C_A,
                   "big_b": C_B, "sml_b": C_B,
                   "big_c": C_C, "sml_c": C_C}
    for e in ents:
        col = _seg_colors.get(e["id"])
        if col:
            e["style"]["color"] = col
    # --- hoek-markeringen (WP-11B) ---------------------------------
    # Rechthoek C/C′: vierkantje (standaard notatie).
    # A en B: driedelige boog-benadering met parameter-expressies
    # (de hoeken zijn identiek voor beide driehoeken omdat de
    # driehoeken gelijkvormig zijn — θ hangt alleen van p/q af).
    R = "0.55"
    L = "sqrt(p*p+q*q)"
    sqC = mag._poly("sqC", [(0, 0), (0.4, 0), (0.4, 0.4),
                            (0, 0.4)], filled=False)
    sqC["style"]["lineWidth"] = 1.5
    sqC["style"]["color"] = C_VC
    sqCp = mag._poly("sqCp", [("{q+5}", 0), ("{q+5.4}", 0),
                              ("{q+5.4}", 0.4), ("{q+5}", 0.4)],
                     filled=False)
    sqCp["style"]["lineWidth"] = 1.5
    sqCp["style"]["color"] = C_VC

    def _arc(name, pts_colors, width):
        out = []
        for i, (a, b) in enumerate(pts_colors):
            seg = mag._seg(f"{name}{i+1}", a, b, width=width)
            out.append(seg)
        return out

    # boog bij A=(0,p): stralen naar C (recht omlaag) en B.
    # θ van -π/2 tot atan(-p/q); constante straal R.
    thA = "(-1.5707963+(atan(0-p/q)+1.5707963)"
    arcA = _arc("arcA", [
        ((0, "{p-0.55}"),
         ("{%s*cos%s/3)}" % (R, thA),
          "{p+%s*sin%s/3)}" % (R, thA))),
        (("{%s*cos%s/3)}" % (R, thA),
          "{p+%s*sin%s/3)}" % (R, thA)),
         ("{%s*cos%s*2/3)}" % (R, thA),
          "{p+%s*sin%s*2/3)}" % (R, thA))),
        (("{%s*cos%s*2/3)}" % (R, thA),
          "{p+%s*sin%s*2/3)}" % (R, thA)),
         ("{%s*q/%s}" % (R, L), "{p-%s*p/%s}" % (R, L))),
    ], 1.4)
    # boog bij B=(q,0): stralen naar C (links) en A.
    # θ van π tot π-atan(p/q).
    arcB = _arc("arcB", [
        (("{q-0.55}", 0),
         ("{q-%s*cos(atan(p/q)/3)}" % R,
          "{%s*sin(atan(p/q)/3)}" % R)),
        (("{q-%s*cos(atan(p/q)/3)}" % R,
          "{%s*sin(atan(p/q)/3)}" % R),
         ("{q-%s*cos(atan(p/q)*2/3)}" % R,
          "{%s*sin(atan(p/q)*2/3)}" % R)),
        (("{q-%s*cos(atan(p/q)*2/3)}" % R,
          "{%s*sin(atan(p/q)*2/3)}" % R),
         ("{q-%s*q/%s}" % (R, L), "{%s*p/%s}" % (R, L))),
    ], 1.4)
    # kleine driehoek: identieke hoeken → zelfde θ-expressies,
    # offset naar (q+5) resp. k-schaling.
    arcAp = _arc("arcAp", [
        (("{q+5}", "{k*p-0.55}"),
         ("{q+5+%s*cos%s/3)}" % (R, thA),
          "{k*p+%s*sin%s/3)}" % (R, thA))),
        (("{q+5+%s*cos%s/3)}" % (R, thA),
          "{k*p+%s*sin%s/3)}" % (R, thA)),
         ("{q+5+%s*cos%s*2/3)}" % (R, thA),
          "{k*p+%s*sin%s*2/3)}" % (R, thA))),
        (("{q+5+%s*cos%s*2/3)}" % (R, thA),
          "{k*p+%s*sin%s*2/3)}" % (R, thA)),
         ("{q+5+%s*q/%s}" % (R, L),
          "{k*p-%s*p/%s}" % (R, L))),
    ], 1.2)
    arcBp = _arc("arcBp", [
        (("{q+5+k*q-0.55}", 0),
         ("{q+5+k*q-%s*cos(atan(p/q)/3)}" % R,
          "{%s*sin(atan(p/q)/3)}" % R)),
        (("{q+5+k*q-%s*cos(atan(p/q)/3)}" % R,
          "{%s*sin(atan(p/q)/3)}" % R),
         ("{q+5+k*q-%s*cos(atan(p/q)*2/3)}" % R,
          "{%s*sin(atan(p/q)*2/3)}" % R)),
        (("{q+5+k*q-%s*cos(atan(p/q)*2/3)}" % R,
          "{%s*sin(atan(p/q)*2/3)}" % R),
         ("{q+5+k*q-%s*q/%s}" % (R, L),
          "{%s*p/%s}" % (R, L))),
    ], 1.2)
    for e in arcA + arcAp:
        e["style"]["color"] = C_VA
    for e in arcB + arcBp:
        e["style"]["color"] = C_VB
    ents += [sqC, sqCp] + arcA + arcB + arcAp + arcBp
    # --- labels ----------------------------------------------------
    ents += [
        mag._label("vA", "A", "{-1.7}", "{p+0.8}"),
        mag._label("vB", "B", "{q+0.8}", "{-1.0}"),
        mag._label("vC", "C", "{-1.6}", "{-1.1}"),
        mag._label("vAp", "A′", "{q+3.3}", "{k*p+0.8}"),
        mag._label("vBp", "B′", "{q+5+k*q+0.8}", "{-1.0}"),
        mag._label("vCp", "C′", "{q+3.3}", "{-1.1}"),
    ]
    for e in ents:
        vid = e["id"]
        if vid in ("vA", "vAp"):
            e["style"]["color"] = C_VA
        elif vid in ("vB", "vBp"):
            e["style"]["color"] = C_VB
        elif vid in ("vC", "vCp"):
            e["style"]["color"] = C_VC
    # WP-22 — sleepbare top A′ van de kleine driehoek: punt + ring
    # als direct-manipulatie-handvat. De drag-interactie stuurt
    # parameter k in delta-modus met scale "1/p" — de vertex
    # volgt de pointer exact (Δ(k·p) = Δy) en clamp blijft
    # parametrisch veilig.
    ents += [
        {"id": "sml_apex", "type": "point",
         "position": {"x": "{q+5}", "y": "{k*p}"},
         "visible": False,
         "style": {"color": "#fbbf24"}},
        {"id": "sml_apex_ring", "type": "circle",
         "position": {"x": "{q+5}", "y": "{k*p}"},
         "radius": 0.55, "visible": False,
         "style": {"color": "#fbbf24", "lineWidth": 2.0,
                   "opacity": 0.9}},
    ]
    # Scène D — zijdenlengtes + verhoudingen. Alle getoonde
    # composieten als afgeleide parameters (text-binding
    # accepteert alleen {naam}).
    ents += [
        mag._label("len_a", "a = {p}", "{-3.6}", "{p/2}",
                   kind="formula"),
        mag._label("len_ap", "a′ = {ap}", "{q+1.3}", "{ap/2}",
                   kind="formula"),
        mag._label("len_b", "b = {q}", "{q/2}", "{-2.4}",
                   kind="formula"),
        mag._label("len_bp", "b′ = {bp}", "{q+5+bp/2}",
                   "{-2.4}", kind="formula"),
        mag._label("len_c", "c = {c_big}", "{q/2+1.4}",
                   "{p/2+1.4}", kind="formula"),
        mag._label("len_cp", "c′ = {c_sml}",
                   "{q+5+k*q/2}", "{k*p/2+1.2}",
                   kind="formula"),
        mag._label("ratio_all", "a′/a = b′/b = c′/c = {k}",
                   "{q/2}", "{-5.6}", kind="formula"),
    ]
    # Scène E — opdracht + één korte denkprikkel (WP-12:
    # tekstminimalisatie; de beweging vertelt het verhaal).
    ents += [
        mag._label("think1",
                   "Denk na: welke zijden schalen mee?",
                   "{q/2}", "{-6.9}"),
        mag._label("opd", "Opdracht: k → b′ = {target}",
                   "{q+5+bp/2}", "{k*p+3.4}"),
        mag._label("miss", "afwijking: {miss}",
                   "{q+2}", "{-8.0}", kind="formula"),
        mag._label("formula",
                   "Gelijkvormig ⇔ gelijke hoeken én "
                   "zijden verhouden als k",
                   "{q/2}", "{-11.4}", kind="formula"),
    ]
    # WP-12 visual-first: de @param:k-sweeps zijn het didactisch
    # hoofdmoment — de kleine driehoek krimpt en groeit continu
    # terwijl álle hoekmarkeringen, labels en verhoudingen live
    # herberekenen. Geen tekstpresentatie maar een zichtbaar
    # verschijnsel.
    timeline = [
        # A — intro: beide driehoeken direct zichtbaar
        {"at_ms": 0, "action": "show", "target": "tri_big"},
        {"at_ms": 0, "action": "show", "target": "big_a"},
        {"at_ms": 0, "action": "show", "target": "big_b"},
        {"at_ms": 0, "action": "show", "target": "big_c"},
        {"at_ms": 0, "action": "show", "target": "tri_small"},
        {"at_ms": 0, "action": "show", "target": "sml_a"},
        {"at_ms": 0, "action": "show", "target": "sml_b"},
        {"at_ms": 0, "action": "show", "target": "sml_c"},
        # B — gelijke hoeken: marks staan er nog tijdens de sweep
        {"at_ms": 1100, "action": "show", "target": "vA"},
        {"at_ms": 1100, "action": "show", "target": "vB"},
        {"at_ms": 1100, "action": "show", "target": "vC"},
        {"at_ms": 1100, "action": "show", "target": "sqC"},
        {"at_ms": 1100, "action": "show", "target": "arcA1"},
        {"at_ms": 1100, "action": "show", "target": "arcA2"},
        {"at_ms": 1100, "action": "show", "target": "arcA3"},
        {"at_ms": 1100, "action": "show", "target": "arcB1"},
        {"at_ms": 1100, "action": "show", "target": "arcB2"},
        {"at_ms": 1100, "action": "show", "target": "arcB3"},
        {"at_ms": 1400, "action": "show", "target": "vAp"},
        {"at_ms": 1400, "action": "show", "target": "vBp"},
        {"at_ms": 1400, "action": "show", "target": "vCp"},
        {"at_ms": 1400, "action": "show", "target": "sqCp"},
        {"at_ms": 1400, "action": "show", "target": "arcAp1"},
        {"at_ms": 1400, "action": "show", "target": "arcAp2"},
        {"at_ms": 1400, "action": "show", "target": "arcAp3"},
        {"at_ms": 1400, "action": "show", "target": "arcBp1"},
        {"at_ms": 1400, "action": "show", "target": "arcBp2"},
        {"at_ms": 1400, "action": "show", "target": "arcBp3"},
        {"at_ms": 2300, "action": "highlight", "target": "tri_big"},
        {"at_ms": 2300, "action": "highlight", "target": "tri_small"},
        # denkpauze: voorspel wat er gebeurt — sweep pas daarna
        {"at_ms": 2600, "action": "show", "target": "think1"},
        # WP-22: sleep-handvat verschijnt samen met de denkprikkel
        {"at_ms": 2600, "action": "show", "target": "sml_apex"},
        {"at_ms": 2600, "action": "show", "target": "sml_apex_ring"},
        # C — VERANDEREN: k krimpt, dan groeit — continu
        {"at_ms": 3600, "action": "set", "target": "@param:k",
         "to": {"value": 0.35}, "duration_ms": 1100,
         "interpolation": "ease_in_out"},
        {"at_ms": 4800, "action": "set", "target": "@param:k",
         "to": {"value": 0.92}, "duration_ms": 2600,
         "interpolation": "ease_in_out"},
        # terug naar de ingestelde waarde — playback laat de
        # gebruiker-parameter nooit overschrijven
        {"at_ms": 7600, "action": "set", "target": "@param:k",
         "to": {"value": "@user"}, "duration_ms": 1400,
         "interpolation": "ease_in_out"},
        # D — verband: verhoudingen blijven = k (live gelabeld);
        # denkprikkel heeft zijn rol gehad — opruimen
        {"at_ms": 7800, "action": "hide", "target": "think1"},
        {"at_ms": 7800, "action": "show", "target": "ratio_all"},
        {"at_ms": 7800, "action": "show", "target": "len_a"},
        {"at_ms": 7800, "action": "show", "target": "len_ap"},
        {"at_ms": 8100, "action": "show", "target": "len_b"},
        {"at_ms": 8100, "action": "show", "target": "len_bp"},
        {"at_ms": 8400, "action": "show", "target": "len_c"},
        {"at_ms": 8400, "action": "show", "target": "len_cp"},
        # E — zelf onderzoeken: k staat op 0.92, doel is 0.55
        # (deel-labels hebben hun.didactische rol gehad —
        # opruimen vóór deytoepassing)
        {"at_ms": 10200, "action": "hide", "target": "len_a"},
        {"at_ms": 10200, "action": "hide", "target": "len_ap"},
        {"at_ms": 10200, "action": "hide", "target": "len_b"},
        {"at_ms": 10200, "action": "hide", "target": "len_bp"},
        {"at_ms": 10200, "action": "hide", "target": "len_c"},
        {"at_ms": 10200, "action": "hide", "target": "len_cp"},
        {"at_ms": 10200, "action": "show", "target": "opd"},
        {"at_ms": 10200, "action": "show", "target": "miss"},
        {"at_ms": 10200, "action": "highlight", "target": "sml_b"},
        # F — conclusie; opleidingslabels opruimen (WP-17
        # tekstbelasting: piek gelijktijdige tekst beperken)
        {"at_ms": 11800, "action": "hide", "target": "opd"},
        {"at_ms": 11800, "action": "hide", "target": "miss"},
        {"at_ms": 11800, "action": "hide", "target": "ratio_all"},
        {"at_ms": 11800, "action": "show", "target": "formula"},
        {"at_ms": 12600, "action": "highlight", "target": "formula"},
        {"at_ms": 12600, "action": "highlight", "target": "tri_big"},
        {"at_ms": 12600, "action": "highlight", "target": "tri_small"},
    ]
    # WP-22 — gestructureerde interacties (declaratief; preview-
    # laag). Drie types met elk een eigen didactische functie:
    # directe manipulatie, voorspelling met feedback, en
    # strategiekeuze met referentie-antwood.
    interactions = [
        {"id": "drag_apex", "type": "drag", "target": "sml_apex",
         "param": "k", "axis": "y", "mode": "delta",
         "scale": "1/p", "at_ms": 2600,
         "purpose": "Directe manipulatie van de schaalfactor: de "
                    "leerling verandert de kleine driehoek met "
                    "de hand i.p.v. met een slider.",
         "student_action": "Sleep punt A′ van de kleine driehoek "
                           "omhoog of omlaag; de hele driehoek "
                           "herbouwt live.",
         "expected_discovery": "Als A′ omhoog gaat, groeien álle "
                               "zijden van de kleine driehoek "
                               "evenredig — niet alleen de "
                               "hoogte.",
         "feedback_strategy": "Continue visuele feedback: "
                              "hoekmarkeringen, labels en de "
                              "verhoudingen herberekenen live; "
                              "parameter-clamp voorkomt "
                              "ongeldige constructies.",
         "success_criteria": "De leerling verandert k door te "
                             "slepen en zietImmediate dat de "
                             "overeenkomstige zijden meeschalen.",
         "common_misconceptions": "Dat alleen de hoogte verandert; "
                                  "de synchronisatie van boogjes "
                                  "en zijkanten weerlegt dat "
                                  "direct."},
        {"id": "predict_ratios", "type": "predict", "at_ms": 9300,
         "prompt": "Voorspel: de kleine driehoek krimpt (k "
                   "wordt kleiner). Wat gebeurt er met "
                   "a′/a, b′/b en c′/c?",
         "purpose": "Voorspellende.denken afdwingen vóór de "
                    "verklaring: de invariant 'alle verhoudingen "
                    "zijn gelijk' versus de misconceptie 'de "
                    "verhoudingen blijven constant'.",
         "student_action": "Kies de predicting over het "
                           "gedrag van de drie verhoudingen.",
         "expected_discovery": "De drie verhoudingen zijn "
                               "allemaal k — ze dalen samen "
                               "maar blijven onderling gelijk.",
         "feedback_strategy": "Elke keuze krijgt eigen "
                              "feedback die de misconceptie "
                              "benoemt; de animatie hervat "
                              "na het antwoord.",
         "success_criteria": "De leerling kiest 'alle drie "
                             "kleiner maar onderling gelijk'.",
         "common_misconceptions": "'Verhoudingen blijven gelijk' "
                                  "wordt verward met 'verhoudingen "
                                  "blijven constant'.",
         "choices": [
             {"id": "c_grow", "correct": True,
              "label": "Ze worden alle drie kleiner, maar "
                       "blijven onderling gelijk",
              "feedback": "Klopt — de drie verhoudingen zijn "
                          "allemaal k. Ze dalen samen, maar "
                          "zijn nooit verschillend."},
             {"id": "c_same",
              "label": "Ze blijven precies even groot als nu",
              "feedback": "Niet helemaal — de verhoudingen "
                          "zijn wél gelijk aan elkaar, maar hun "
                          "grootte is k en die verandert wél "
                          "mee."},
             {"id": "c_one",
              "label": "Alleen a′/a verandert, de rest blijft",
              "feedback": "Kijk goed: álle drie verhoudingen "
                          "zijn gelijk aan k — ze veranderen "
                          "dus samen."}]},
        {"id": "choice_strategy", "type": "choice",
         "at_ms": 10350,
         "prompt": "Opdracht: maak 'afwijking' 0. Welke aanpak "
                   "kies je?",
         "purpose": "Strategiekeuze met een fout-optie die "
                    "leerzame feedback geeft: de leerling "
                    "koppelt de doelgrootheid (miss) aan de "
                    "juiste parameter.",
         "student_action": "Kies hoe je de opdracht aanpakt.",
         "expected_discovery": "miss hangt af van k (en q) — "
                               "p verandert de grote driehoek "
                               "en helpt niet.",
         "feedback_strategy": "Foute keuzes krijgen feedback "
                              "die uitlegt WAAROM ze niet "
                              "werken; de juiste strategie "
                              "leidt naar de sleep-opdracht.",
         "success_criteria": "De leerling kiest 'sleep A′' en "
                             "maakt miss 0 door te slepen.",
         "common_misconceptions": "Dat elke parameter de "
                                  "afwijking kan beeinflussen; "
                                  "miss = |k·q − 0.55·q| hangt "
                                  "alleen van k af.",
         "choices": [
             {"id": "s_drag", "correct": True,
              "label": "Sleep A′ tot miss = 0",
              "feedback": "Goede strategie — je stuurt de "
                          "kleine driehoek rechtstreeks met "
                          "de hand."},
             {"id": "s_p",
              "label": "Sleep p (de grote driehoek) aan",
              "feedback": "p verandert de grote driehoek; "
                          "miss hangt af van k — sleep A′."},
             {"id": "s_wait",
              "label": "Wacht tot de animatie het zelf doet",
              "feedback": "De animatie is hier gepauzeerd; "
                          "jij bepaalt k."}]},
    ]
    base = {
        "format": _FORMAT, "schema_version": _VERSION,
        "id": "anim_" + uuid.uuid4().hex,
        "title_key": "math_animation.gelijkvormig",
        "duration_ms": 13200, "loop": False,
        "scene": {
            "coordinate_system": {
                "xmin": -7, "xmax": 44, "ymin": -13, "ymax": 21},
            "parameters": {
                "k": {"min": 0.3, "max": 1.0, "value": k_n,
                      "step": 0.01},
                "p": {"min": 2, "max": 15, "value": p_n, "step": 0.5},
                "q": {"min": 2, "max": 15, "value": q_n, "step": 0.5},
                # afgeleid — getoond in labels, niet bewerkbaar
                "ap": {"min": 0.05, "max": 15,
                       "value": mag._pyth_num(k_f * p_f),
                       "step": 0.05, "expr": "k*p"},
                "bp": {"min": 0.05, "max": 15,
                       "value": mag._pyth_num(k_f * q_f),
                       "step": 0.05, "expr": "k*q"},
                "c_big": {"min": 0, "max": 25,
                          "value": mag._pyth_num(
                              (p_f * p_f + q_f * q_f) ** 0.5),
                          "step": 0.05,
                          "expr": "sqrt(p*p+q*q)"},
                "c_sml": {"min": 0, "max": 25,
                          "value": mag._pyth_num(
                              k_f * (p_f * p_f + q_f * q_f) ** 0.5),
                          "step": 0.05,
                          "expr": "k*sqrt(p*p+q*q)"},
                "target": {"min": 0, "max": 15,
                           "value": mag._pyth_num(0.55 * q_f),
                           "step": 0.05, "expr": "0.55*q"},
                "miss": {"min": 0, "max": 15,
                         "value": mag._pyth_num(
                             abs(k_f * q_f - 0.55 * q_f)),
                         "step": 0.01, "expr": "abs(k*q-target)"},
            },
            "entities": ents,
        },
        "timeline": timeline,
        "interactions": interactions,
        "math": {"topic": "gelijkvormig", "k": k_n, "p": p_n,
                 "q": q_n, "identity": "a′/a = b′/b = c′/c = k"},
        # WP-23D: drie fases — beeld, active manipulatie
        # (drag = visuele Q&A), denkvraag over de uitkomst.
        "presentation": _presentation(
            "visual_qa",
            moments=[
                {"at_ms": 0, "mode": "visual",
                 "note": "twee driehoeken + lengtes — beeld "
                         "alleen"},
                {"at_ms": 2600, "mode": "visual_qa",
                 "note": "drag van k: leerling verandert de "
                         "figuur en voorspelt"},
                {"at_ms": 9300, "mode": "visual_qa",
                 "note": "predict over de lengtesverhouding"},
                {"at_ms": 10350, "mode": "visual_qa",
                 "note": "keuzevraag ter verankering"}],
            rationale="gelijkvormigheid is een doen- en "
                      "voorspel-activiteit; tekst blijft "
                      "beperkt tot zijdenlabels en één "
                      "verhoudingsregel"),
    }
    return _spec(
        base, design="gelijkvormig_driehoeken",
        topic_nl="gelijkvormige driehoeken",
        didactics=_didactics(
            "Ontdekken dat gelijkvormige driehoeken gelijke "
            "hoeken hebben en dat álle overeenkomstige zijden "
            "met dezelfde factor k schalen.",
            ["A · twee driehoeken naast elkaar",
             "B · gelijke hoeken, punten en markeringen",
             "C · denkpauze + schaalfactor k",
             "D · zijdenlengtes en verhoudingen = k",
             "E · opdracht: ontbrekende factor zelf vinden",
             "F · definitie van gelijkvormigheid"],
            ["sleep A′ (of k, p, q) — beide driehoeken, labels en "
             "verhoudingen herberekenen live",
             "voorspel wat er met de verhoudingen gebeurt en "
             "krijg feedback op je keuze",
             "kies een strategie voor de opdracht en sleep A′ "
             "tot 'afwijking' 0 wordt"],
            audience="havo 3 / vmbo-t",
            modes=[MODE_DEMONSTRATIE, MODE_ONTDEKKING,
                   MODE_BEGELEID, MODE_TOEPASSING],
            scenes=[
                {"title": "Introductie", "phase": "A", "at_ms": 0,
                 "role": "twee driehoeken visueel introduceren",
                 "learning_purpose": "twee vergelijkbare "
                 "figuren als startpunt",
                 "student_question": "zien deze twee er "
                 "hetzelfde uit?",
                 "expected_discovery": "ze hebben dezelfde "
                 "vorm, andere grootte",
                 "visual_evidence": "twee driehoeken + "
                 "overeenkomende markeringen",
                 "takeaway": "gelijkvormig = zelfde vorm, "
                 "andere maat"},
                {"title": "Gelijke hoeken", "phase": "B",
                 "at_ms": 1100,
                 "role": "overeenkomstige hoeken en punten "
                         "herkenbaar maken",
                 "learning_purpose": "de invariant bepalen",
                 "student_question": "welke hoeken zijn "
                 "gelijk?",
                 "expected_discovery": "overeenkomstige hoeken "
                 "zijn altijd gelijk",
                 "visual_evidence": "arc-markeringen op "
                 "overeenkomende hoeken",
                 "takeaway": "hoeken veranderen NIET bij "
                 "schalen"},
                {"title": "Schaalfactor", "phase": "C",
                 "at_ms": 3600,
                 "role": "k krimpt en groeit continu; alle "
                         "markeringen blijven correct",
                 "learning_purpose": "één factor die alles "
                 "stuurt zichtbaar maken",
                 "student_question": "wat gebeurt er als "
                 "de kleine driehoek groeit?",
                 "expected_discovery": "alle zijden schalen "
                 "met dezelfde k",
                 "visual_evidence": "k-sweeps met live "
                 "zijklabels",
                 "takeaway": "k is de uniforme schaal"},
                {"title": "Verhoudingen", "phase": "D",
                 "at_ms": 7800,
                 "role": "a′/a = b′/b = c′/c = k aantonen",
                 "learning_purpose": "de abstracte regel uit "
                 "de beweging halen",
                 "student_question": "welke verhoudingen "
                 "blijven gelijk?",
                 "expected_discovery": "a′/a = b′/b = c′/c = k",
                 "visual_evidence": "gelijknamige lengtes + "
                 "ratio_all-label",
                 "takeaway": "alle verhoudingen zijn k"},
                {"title": "Zelf toepassen", "phase": "E",
                 "at_ms": 10200,
                 "role": "opdracht: miss → 0 door k te "
                         "instellen",
                 "learning_purpose": "begrip toetsen via "
                 "self-check",
                 "student_question": "welke k maakt de "
                 "driehoeken precies gelijkvormig?",
                 "expected_discovery": "miss→0 als k correct "
                 "is",
                 "visual_evidence": "opd- en miss-labels",
                 "takeaway": "ik kan k zelf bepalen"},
                {"title": "Conclusie", "phase": "F",
                 "at_ms": 11800,
                 "role": "definitie van gelijkvormigheid "
                         "vastleggen",
                 "learning_purpose": "ontdekking verankeren "
                 "in de definitie",
                 "student_question": "wanneer zijn twee "
                 "driehoeken gelijkvormig?",
                 "expected_discovery": "gelijkvormig ⇔ gelijke "
                 "hoeken én zijden in verhouding k",
                 "visual_evidence": "formule-highlight",
                 "takeaway": "de twee criteria samen"}],
            misconceptions=[
                "alleen de langste zijde bepaalt de vorm — "
                "leerlingen moeten álle zijden controleren",
                "'verkleinen' wordt als 'korter maken' gezien "
                "i.p.v. uniform schalen",
                "de verhouding k wordt verward met een verschil "
                "of procentuele afronding"],
            student_role="Voorspellen hoe de kleine driehoek "
                         "verandert als k verandert (twee "
                         "denk-pauzes); bij de opdracht k zelf "
                         "instellen tot de afwijking 0 is; "
                         "verhoudingen in een eigen driehoek "
                         "nakijken.",
            conclusion="Twee driehoeken zijn gelijkvormig "
                       "⇔ overeenkomstige hoeken gelijk zijn "
                       "én overeenkomstige zijden dezelfde "
                       "verhouding k hebben.",
            checks={"interactive_params": 3,
                    "derived_params": 6, "conclusion": True,
                    "think_pauses": 2},
            reasoning=_reasoning(
                goal="Ontdekken dat gelijkvormigheid betekent: "
                     "overeenkomstige hoeken gelijk én "
                     "overeenkomstige zijden in dezelfde "
                     "verhouding k.",
                prerequisites="Kennen van driehoeken, hoeken "
                              "en zijden; breukverhoudingen.",
                hard_step="Vorm én maat tegelijk coordineren: "
                          "leerlingen zien vaak alleen de "
                          "schaling en missen dat de hoeken "
                          "onveranderd blijven.",
                abstract_relation="Alle overeenkomstige "
                                  "grootheden schalen met "
                                  "dezelfde factor k; hoeken "
                                  "blijven INVARIANT.",
                visual_discovery="K-sweeps waarbij álle "
                                 "markeringen, zijden en "
                                 "verhoudingen live meebewegen; "
                                 "opdracht om k zelf in te "
                                 "stellen tot de afwijking 0 "
                                 "is.",
                student_reasoning=" Verwacht dat een grotere k "
                                  "alleen de grote driehoek "
                                  "groter maakt; de "
                                  "hoekinvariantie is de aha.",
                strategy="Intro → visuele gelijkenis → "
                         "k-sweeps (krimpen/groeien) → "
                         "verhoudingen live → denk-pauze → "
                         "zelfopdracht → conclusie.",
                proof_of_understanding="Leerling stelt k in tot "
                                       "afwijking 0 en "
                                       "controleert de "
                                       "verhoudingen in een "
                                       "eigen driehoek."),
            outcome=_outcome(
                weten=["de begrippen gelijkvormig, schaalfactor "
                       "k, overeenkomstige zijden"],
                begrijpen=["gelijkvormig ⇔ gelijke hoeken én "
                           "alle verhoudingen = k",
                           "hoeken zijn invariant onder "
                           "schaling"],
                toepassen=["ontbrekende zijde bepalen in een "
                           "nieuwe driehoek",
                           "k instellen tot miss = 0"],
                level="toepassen"),
            student_view=_student_view(
                sees="twee driehoeken waarvan de kleine "
                     "live meeschaalt",
                discovers="alle zijden schalen met dezelfde k "
                          "en de hoeken blijven gelijk",
                question="welke zijden horen bij elkaar?",
                better_after="ik kan een ontbrekende zijde "
                             "uitrekenen met de verhouding"),
            route=_route(
                startpunt="twee driehoeken die er "
                          "gelijk uitzien",
                leerprobleem="zijn ze echt gelijkvormig en "
                             "hoe weet ik dat?",
                ontdekking="één factor k stuurt alle "
                           "lengtes; hoeken invariant",
                verklaring="overeenkomstige zijden hebben "
                           "dezelfde verhouding",
                verankering="ratio_all + definitie met "
                            "twee criteria",
                toepassing="opdracht: miss→0 door k in te "
                           "stellen",
                eindconclusie="gelijkvormig ⇔ gelijke hoeken "
                              "én verhoudingen k"),
            theories=["variation","scaffolding","retrieval","cognitive_load"],
            assessment={
                "herkenning": [
                    {"type": "herkenning",
                     "question": "Welke zijden van de kleine "
                                 "driehoek horen bij a, b en c "
                                 "van de grote?"},
                    {"type": "herkenning",
                     "question": "Wat blijft gelijk als de "
                                 "kleine driehoek groeit?"}],
                "redenering": [
                    {"type": "redenering",
                     "question": "Waarom verandert a′/a niet "
                                 "als k van 0,6 naar 0,9 gaat?",
                     "hint": "alle lengtes schalen met dezelfde k"}],
                "transfer": [
                    {"type": "transfer",
                     "question": "Grote driehoek 10-14-18, kleine "
                                 "is exact de helft — hoe lang "
                                 "is de ontbrekende zijde?"}]}),
        math_extra={"variant": "scale_factor"})
# ---------------------------------------------------------------------
# Design 3 — oppervlakte vs. omtrek (rechthoek)
# ---------------------------------------------------------------------

def _oppervlakte_rechthoek(w: float = 6.0, h: float = 4.0) -> dict:
    """Rechthoek w×h: sleeps je de hoogte, dan groeit de oppervlakte
    kwadratisch terwijl de omtrek lineair toeneemt — de kerninzicht
    'meer rand ≠ meer vlakte'."""
    w_f, h_f = float(w), float(h)
    if not (1 <= w_f <= 15 and 1 <= h_f <= 15):
        raise mag.AnimationSpecError("zijden moeten tussen 1 en 15 "
                                     "liggen.")
    w_n, h_n = mag._pyth_num(w_f), mag._pyth_num(h_f)
    area = mag._pyth_num(w_f * h_f)
    per = mag._pyth_num(2 * w_f + 2 * h_f)
    ents = [
        mag._poly("rect", [(0, 0), ("{w}", 0), ("{w}", "{h}"),
                           (0, "{h}")], filled=True),
        mag._seg("side_w", (0, 0), ("{w}", 0), width=3.0),
        mag._seg("side_h", (0, 0), (0, "{h}"), width=3.0),
    ]
    ents[0]["style"]["fill"] = "#60a5fa"
    ents[0]["style"]["opacity"] = 0.25
    ents += [
        mag._label("lab_w", "b = {w}", "{w/2}", "{-1.6}"),
        mag._label("lab_h", "h = {h}", "{-1.8}", "{h/2}"),
        mag._label("area", "oppervlakte = {area}",
                   "{w/2}", "{h/2}", kind="formula"),
        mag._label("per", "omtrek = {per}",
                   "{w+4}", "{h/2}", kind="formula"),
        mag._label("lesson",
                   "dubbele h → dubbele omtrek, maar 4× oppervlakte",
                   "{w/2}", "{h+3.5}"),
        # WP-17 retrieval-practice: denkprikkel vóór de h-sweep
        mag._label("think", "Denk na: wat doet h met oppervlakte "
                   "en omtrek?", "{w+4}", "{h+6.5}"),
    ]
    # WP-12: @param:h-sweeps — de rechthoek groeit en krimpt
    # continu terwijl oppervlakte (kwadratisch) en omtrek
    # (lineair) live meetellen.
    h0 = h_f
    h_to = h0 + 4.0 if h0 + 4.0 <= 15.0 else max(1.0, h0 - 4.0)
    timeline = [
        {"at_ms": 0, "action": "show", "target": "rect"},
        {"at_ms": 0, "action": "show", "target": "side_w"},
        {"at_ms": 0, "action": "show", "target": "side_h"},
        {"at_ms": 2000, "action": "show", "target": "lab_w"},
        {"at_ms": 2000, "action": "show", "target": "lab_h"},
        {"at_ms": 3200, "action": "show", "target": "area"},
        {"at_ms": 3200, "action": "show", "target": "per"},
        {"at_ms": 3300, "action": "show", "target": "think"},
        {"at_ms": 4800, "action": "show", "target": "lesson"},
        {"at_ms": 4800, "action": "hide", "target": "think"},
        # beweging: h groeit, dan terug — area/per live
        {"at_ms": 3400, "action": "set", "target": "@param:h",
         "to": {"value": mag._pyth_num(h_to)}, "duration_ms": 1800,
         "interpolation": "ease_in_out"},
        {"at_ms": 5600, "action": "set", "target": "@param:h",
         "to": {"value": "@user"}, "duration_ms": 1800,
         "interpolation": "ease_in_out"},
        {"at_ms": 7800, "action": "highlight", "target": "area"},
        {"at_ms": 7800, "action": "highlight", "target": "rect"},
    ]
    timeline.sort(key=lambda e: e["at_ms"])
    base = {
        "format": _FORMAT, "schema_version": _VERSION,
        "id": "anim_" + uuid.uuid4().hex,
        "title_key": "math_animation.oppervlakte_rechthoek",
        "duration_ms": 8600, "loop": False,
        "scene": {
            "coordinate_system": {
                "xmin": -8, "xmax": 26, "ymin": -6, "ymax": 22},
            "parameters": {
                "w": {"min": 1, "max": 15, "value": w_n, "step": 0.5},
                "h": {"min": 1, "max": 15, "value": h_n, "step": 0.5},
                "area": {"min": 1, "max": 225, "value": area,
                         "step": 0.25, "expr": "w*h"},
                "per": {"min": 4, "max": 60, "value": per,
                        "step": 0.5, "expr": "2*w+2*h"},
            },
            "entities": ents,
        },
        "timeline": timeline,
        "math": {"topic": "oppervlakte_rechthoek", "w": w_n,
                 "h": h_n, "area": area, "perimeter": per,
                 "identity": "O = w·h; P = 2(w+h)"},
        # WP-23D: twee grootheden in beeld vergelijken; de
        # formules O=w·h en P=2(w+h) zijn hier de les, dus
        # visual_text i.p.v. visual-only.
        "presentation": _presentation(
            "visual_text",
            moments=[
                {"at_ms": 0, "mode": "visual",
                 "note": "rechthoek grows — contrastoppervlakte "
                         "vs omtrek is direct zichtbaar"},
                {"at_ms": 3200, "mode": "visual_text",
                 "note": "formules alleen als de kwadratische "
                         "vs lineaire groei niet meer "
                         "uit het beeld afleidbaar is"}],
            rationale="het kerninzicht — oppervlakte groeit "
                      "kwadratisch, omtrek lineair — is "
                      "zichtbaar; de formules benoemen pas "
                      "wat het beeld al laat zien"),
    }
    return _spec(
        base, design="oppervlakte_vs_omtrek",
        topic_nl="oppervlakte en omtrek",
        didactics=_didactics(
            "Onderscheiden dat oppervlakte kwadratisch en omtrek "
            "lineair meeschaalt met de zijden.",
            ["gevulde rechthoek met zijden w en h",
             "live oppervlakte- en omtrek-labels",
             "lesregel: dubbele h → dubbele omtrek maar 4× "
             "oppervlakte"],
            ["sleep w of h — oppervlakte en omtrek herberekenen "
             "direct"],
            modes=[MODE_DEMONSTRATIE, MODE_ONTDEKKING,
                   MODE_TOEPASSING],
            scenes=[
                {"title": "Rechthoek", "at_ms": 0,
                 "role": "probleemintroductie",
                 "learning_purpose": "twee grootheden aan één "
                 "figuur koppelen",
                 "student_question": "wat is dit figuur — "
                 "hoeveel rand en hoeveel vlakte?",
                 "expected_discovery": "rand (omtrek) en "
                 "vlakte (oppervlakte) zijn twee verschillende "
                 "dingen",
                 "visual_evidence": "rechthoek + zijden "
                 "gelabeld",
                 "takeaway": "één figuur, twee grootheden"},
                {"title": "Groei meten", "at_ms": 3200,
                 "role": "kwadratisch vs. lineair interviewing",
                 "learning_purpose": "de respons van beide "
                 "grootheden op h-stijging vergelijken",
                 "student_question": "denk na: wat doet h met "
                 "oppervlakte en omtrek?",
                 "expected_discovery": "omtrek verdubbelt, "
                 "oppervlakte wordt 4×",
                 "visual_evidence": "h-sweep met live "
                 "area/per-labels",
                 "takeaway": "oppervlakte groeit kwadratisch, "
                 "omtrek lineair"},
                {"title": "Regel eenproeven", "at_ms": 4800,
                 "role": "eigen voorbeelden nakijken",
                 "learning_purpose": "de regel als eigenwet "
                 "vastleggen",
                 "student_question": "geldt dit ook als je "
                 "zelf een h kiest?",
                 "expected_discovery": "dubbele h → dubbele "
                 "omtrek, 4× oppervlakte",
                 "visual_evidence": "les-regel label",
                 "takeaway": "meer rand ≠ meer vlakte"}],
            misconceptions=[
                "meer omtrek betekent automatisch meer "
                "oppervlakte",
                "oppervlakte en omtrek worden verwisseld"],
            student_role="Zelf zijden kiezen en de "
                         "oppervlakte/omtrek-verhouding "
                         "voorspellen vóór de labels "
                         "verschijnen.",
            conclusion="Oppervlaktegroei is kwadratisch in de "
                       "zijden; omtrekgroei is lineair — gelijke "
                       "randlengte zegt niets over gelijke "
                       "vlakte.",
            checks={"interactive_params": 2, "conclusion": True},
            reasoning=_reasoning(
                goal="Onderscheiden dat oppervlakte kwadratisch "
                     "en omtrek lineair meeschaalt met de "
                     "zijden.",
                prerequisites="Kennen van rechthoek, "
                              "oppervlakte en omtrek.",
                hard_step="De exponent storing: "
                          "oppervlakte schaalt met het "
                          "KWADRAAT van de schaal, niet "
                          "lineair mee.",
                abstract_relation="O = w·h groeit kwadratisch "
                                  "in de schaalfactor; "
                                  "P = 2(w+h) lineair.",
                visual_discovery="h-sweeps waarbij het "
                                 "gevulde vlak meetbaar "
                                 "groter wordt terwijl de "
                                 "rand maar lineair toeneemt; "
                                 "live area/per-labels "
                                 "tellen mee.",
                student_reasoning="Verwacht 'dubbele h → "
                                  "dubbele oppervlakte'; de "
                                  "4×-uitkomst verrast.",
                strategy="Rechthoek → live.labels → "
                         "h-sweep → terug → lesregel.",
                proof_of_understanding="Voorspellen van "
                                       "oppervlakte bij "
                                       "h→2h (4×) en "
                                       "omtrek (2×)."),
            outcome=_outcome(
                weten=["de begrippen oppervlakte en omtrek"],
                begrijpen=["oppervlakte schaalt kwadratisch, "
                           "omtrek lineair met de zijden"],
                toepassen=["nieuwe opp/omtrek voorspellen bij "
                           "verdubbeling van een zijde"],
                level="toepassen"),
            student_view=_student_view(
                sees="een rechthoek waarvan de hoogte groeit "
                     "terwijl de rand meeloopt",
                discovers="vlakte groeit much sneller dan rand",
                question="wat gebeurt er als ik de hoogte "
                         "verdubbel?",
                better_after="ik weet dat 2× h ≠ 2× "
                             "oppervlakte"),
            route=_route(
                startpunt="een rechthoek met zijden w en h",
                leerprobleem="groeien oppervlakte en omtrek "
                             "hetzelfde mee?",
                ontdekking="oppervlakte is kwadratisch, "
                           "omtrek lineair",
                verklaring="oppervlakte = w×h (twee "
                           "richtingen), omtrek = 2(w+h) "
                           "(één rand)",
                verankering="live area/per-labels tellen "
                            "precies mee",
                toepassing="h verdubbelen en beide "
                           "uitkomsten voorspellen",
                eindconclusie="meer rand zegt niets over "
                              "meer vlakte"),
            theories=["variation","cognitive_load","scaffolding"],
            assessment={
                "herkenning": [
                    {"type": "herkenning",
                     "question": "Welk getal is de oppervlakte en "
                                 "welk de omtrek bij 6×4?"},
                    {"type": "herkenning",
                     "question": "Welke grootheid groeit het "
                                 "snelst als h verdubbelt?"}],
                "redenering": [
                    {"type": "redenering",
                     "question": "Waarom verdubbelt de omtrek "
                                 "maar wordt de oppervlakte 4× "
                                 "zo groot?",
                     "hint": "twee richtingen × twee richtingen"}],
                "transfer": [
                    {"type": "transfer",
                     "question": "Rechthoek 3×7 → verdubbel de "
                                 "h. Geef nieuwe opp en omtrek "
                                 "zonder te rekenen in je hoofd "
                                 "— gebruik de regel."}]}),
        math_extra={"variant": "area_vs_perimeter"})


# ---------------------------------------------------------------------
# Design 4/5 — Functies: lineair (y = ax + b) en kwadratisch
# (y = ax² + b). De renderer kan echte grafieken plotten
# (advanced2dRenderer curve + param-binding); hier comes de
# didactische invulling: ricoeficiënt/startpunt als params,
# een punt dat over de grafiek glijdt, en @param:-sweeps.
# ---------------------------------------------------------------------

def _fn_scenes(*, kwadra: bool, arc3: str) -> list:
    """WP-19: scène-route met expliciete leerfunctie.
    Lineair krijgt een extra 'Vergelijking'-scène (referentie-
    lijnen) die kwadratisch niet heeft."""
    steep = ("de ricoeficiënt — de helling" if not kwadra
             else "de opening van de parabool")
    vert = ("de verticale verschuiving" if not kwadra
            else "de verticale verschuiving")
    scenes = [
        {"title": "Grafiek", "at_ms": 0,
         "role": "probleemintroductie",
         "learning_purpose": "een functie als grafiek "
         "herkennen",
         "student_question": "wat beschrijft deze lijn?",
         "expected_discovery": "elke x heeft precies één y",
         "visual_evidence": "assen + grafiek + glijdend punt",
         "takeaway": "een functie is een vast verband"},
        {"title": "Punt op de grafiek", "at_ms": 1800,
         "role": "verkenning van de kromme",
         "learning_purpose": "koppeling x→y tastbaar maken",
         "student_question": "wat gebeurt er als x "
         "verandert?",
         "expected_discovery": "y volgt de kromme "
         "voorspelbaar",
         "visual_evidence": "punt glijdt over de grafiek",
         "takeaway": "x en y zijn aan elkaar gekoppeld"},
        {"title": "Ricoeficiënt", "at_ms": 5600,
         "role": arc3.split(" — ")[0],
         "learning_purpose": steep + " laten variëren",
         "student_question": "wat doet a met de grafiek?",
         "expected_discovery": ("a bepaalt hoeveel y "
                                "verandert per stap in x"
                                if not kwadra else
                                "|a| bepaalt de spitsheid, "
                                "teken(a) de opening"),
         "visual_evidence": "a-sweep + live delta-label",
         "takeaway": "a is niet willekeurig — het stuurt "
                     "het gedrag"},
    ]
    if not kwadra:
        scenes.append(
            {"title": "Vergelijking", "at_ms": 9800,
             "role": "twee referentie-lijnen als "
                     "gecontroleerde vergelijking",
             "learning_purpose": "verschillende a-waarden "
             "tegelijk vergelijken",
             "student_question": "welke van de drie "
             "lijnen is het steilst?",
             "expected_discovery": "de ricoeficiënt bepaalt "
             "de steilte — niet de positie",
             "visual_evidence": "twee grijze referentie-"
             "lijnen naast de eigen grafiek",
             "takeaway": "zelfde vorm, andere a → "
                         "andere steilte"})
    scenes.append(
        {"title": "Verticaal", "at_ms": 10000,
         "role": arc3,
         "learning_purpose": vert + " isoleren",
         "student_question": "wat doet b?",
         "expected_discovery": "b verschuift de grafiek "
         "omhoog/omlaag zonder de vorm te veranderen",
         "visual_evidence": "b-sweep, helling blijft gelijk",
         "takeaway": "b is een stand, geen vorm"})
    scenes.append(
        {"title": "Conclusie", "at_ms": 13400,
         "role": "eigenwet vastleggen",
         "learning_purpose": "ontdekking in een "
         "leerlingzin verankeren",
         "student_question": "wat heb je nu zelf "
         "ontdekt?",
         "expected_discovery": ("a = hoeveel y verandert "
                                "per stap in x; b = "
                                "startpunt op de y-as"
                                if not kwadra else
                                "|a| = spitsheid, teken(a) = "
                                "opening, b = verschuiving"),
         "visual_evidence": "conclusie-highlight + "
         "formule",
         "takeaway": "ik kan de grafiek nu zelf "
                     "voorspellen"})
    return scenes


def _functie_spec(kind: str) -> dict:
    """``kind`` = 'lineair' of 'kwadratisch'."""
    kwadra = kind == "kwadratisch"
    expr = "{a}*x^2 + {b}" if kwadra else "{a}*x + {b}"
    domain = [-3.5, 3.5] if kwadra else [-8, 8]
    a_lo, a_hi, a_v = (-1.5, 1.5, 0.8) if kwadra else (-3, 3, 1)
    title_key = ("math_animation.functie_kwadratisch"
                 if kwadra else "math_animation.functie_lineair")
    math_topic = "kwadratische_functie" if kwadra else "lineaire_functie"
    # didactische tekst per soort
    if kwadra:
        goal = ("Begrijpen dat a bepaalt of de parabool naar boven "
                "of beneden opent en hoe ' spits ' hij is, en dat b "
                "de grafiek verticaal verschuift.")
        think = "Sleep a: wat gebeurt er met de opening van de parabool?"
        concl = ("a>0 → opening boven, a<0 → opening onder; "
                 "|a| = spitsheid; b verschuift verticaal")
        arc3 = ("b schuif de parabool verticaal — de top beweegt "
                "mee, de vorm niet")
    else:
        goal = ("Begrijpen dat a de richtingscoëfficiënt is "
                "(helling) en b het snijpunt met de y-as.")
        think = "Sleep a: hoe steiler wordt de lijn?"
        concl = ("a vertelt hoeveel y verandert als x één "
                 "stap groter wordt; b is waar de lijn de "
                 "y-as kruist")
        arc3 = ("b verschuift de lijn verticaal — de helling "
                "blijft gelijk")
    ents = [
        {"id": "axes", "type": "axes",
         "position": {"x": 0, "y": 0},
         "data": {"length": 9 if not kwadra else 4},
         "visible": False,
         "style": {"color": "#64748b", "lineWidth": 1.5}},
        {"id": "graph", "type": "curve", "expression": expr,
         "data": {"domain": domain, "samples": 160},
         "visible": False,
         "style": {"color": "#60a5fa", "lineWidth": 2.5}},
        {"id": "pt", "type": "point",
         "data": {"follow": {"kind": "curve", "target": "graph",
                             "parameter": "xs"}},
         "visible": False,
         "style": {"color": "#fbbf24"}},
        mag._label("fx", "y = {a}·x" + ("²" if kwadra else "")
                   + " + {b}", -7.6 if not kwadra else -3.2, 7.6
                   if not kwadra else 6.4, kind="formula"),
        mag._label("think", think, -7.6 if not kwadra else -3.2,
                   6.4 if not kwadra else 5.2),
        mag._label("concl", concl, -7.6 if not kwadra else -3.2,
                   -6.8 if not kwadra else -3.4, kind="formula"),
        # WP-18: de a-sweep passeert a=0 — dat is het
        # tegenvoorbeeld dat 'lineair/kwadratisch' definieert.
        # Benoem het moment expliciet i.p.v. het te laten
        # passes.
        mag._label("zero",
                   ("let op: a = 0 → horizontale lijn, "
                    "ricoef = 0" if not kwadra else
                    "let op: a = 0 → parabool wordt een "
                    "horizontale lijn"),
                   -7.6 if not kwadra else -3.2,
                   5.0 if not kwadra else 4.0),
    ]
    if not kwadra:
        # WP-19 §6 — referentie-situaties: twee vaste lijnen met
        # andere richtingscoëfficiënten als gecontroleerde
        # vergelijking, plus een live delta-label dat de
        # stapgrootte-koppeling Δx→Δy benoemt.
        ents += [
            {"id": "ref1", "type": "curve",
             "expression": "2*x - 1",
             "data": {"domain": domain, "samples": 120},
             "visible": False,
             "style": {"color": "#94a3b8", "lineWidth": 1.5}},
            {"id": "ref2", "type": "curve",
             "expression": "-x + 3",
             "data": {"domain": domain, "samples": 120},
             "visible": False,
             "style": {"color": "#94a3b8", "lineWidth": 1.5}},
            mag._label("reftag", "vergelijk: steil ↗ en "
                       "dalend ↘", -7.6, 4.2),
            mag._label("dlabel", "Δx = 1 → Δy = {dy}",
                       4.6, -7.4, kind="formula"),
        ]
    timeline = [
        {"at_ms": 0, "action": "show", "target": "axes"},
        {"at_ms": 0, "action": "show", "target": "graph"},
        {"at_ms": 1800, "action": "show", "target": "pt"},
        {"at_ms": 2600, "action": "show", "target": "fx"},
        #studentsleep eerst: het punt gleed over de grafiek
        {"at_ms": 3200, "action": "set", "target": "@param:xs",
         "to": {"value": domain[1]}, "duration_ms": 1600,
         "interpolation": "ease_in_out"},
        {"at_ms": 5000, "action": "set", "target": "@param:xs",
         "to": {"value": "@user"}, "duration_ms": 1400,
         "interpolation": "ease_in_out"},
        {"at_ms": 5200, "action": "show", "target": "think"},
        # a-sweep: ricoeficiënt verandert — grafiek roteert/heropent
        {"at_ms": 5600, "action": "show", "target": "zero"},
        {"at_ms": 5600, "action": "highlight", "target": "graph"},
        {"at_ms": 5600, "action": "set", "target": "@param:a",
         "to": {"value": a_hi}, "duration_ms": 1800,
         "interpolation": "ease_in_out"},
        {"at_ms": 7600, "action": "set", "target": "@param:a",
         "to": {"value": a_lo}, "duration_ms": 1800,
         "interpolation": "ease_in_out"},
        {"at_ms": 9600, "action": "set", "target": "@param:a",
         "to": {"value": "@user"}, "duration_ms": 1600,
         "interpolation": "ease_in_out"},
        {"at_ms": 9600, "action": "hide", "target": "zero"},
        # b-sweep: verticale verschuiving
        {"at_ms": 10000, "action": "set", "target": "@param:b",
         "to": {"value": 4}, "duration_ms": 1600,
         "interpolation": "ease_in_out"},
        {"at_ms": 11800, "action": "set", "target": "@param:b",
         "to": {"value": "@user"}, "duration_ms": 1400,
         "interpolation": "ease_in_out"},
        {"at_ms": 13400, "action": "show", "target": "concl"},
        {"at_ms": 13400, "action": "hide", "target": "think"},
        {"at_ms": 13400, "action": "highlight", "target": "concl"},
        {"at_ms": 13400, "action": "highlight", "target": "fx"},
    ]
    if not kwadra:
        # WP-19: delta-koppeling live tijdens de a-sweep en de
        # referentie-scenario's ná de sweep als vergelijking.
        timeline += [
            {"at_ms": 5600, "action": "show", "target": "dlabel"},
            {"at_ms": 9600, "action": "hide", "target": "dlabel"},
            {"at_ms": 9800, "action": "show", "target": "ref1"},
            {"at_ms": 9800, "action": "show", "target": "ref2"},
            {"at_ms": 9800, "action": "show", "target": "reftag"},
            {"at_ms": 13400, "action": "hide", "target": "ref1"},
            {"at_ms": 13400, "action": "hide", "target": "ref2"},
            {"at_ms": 13400, "action": "hide", "target": "reftag"},
        ]
    timeline.sort(key=lambda e: e["at_ms"])
    base = {
        "format": _FORMAT, "schema_version": _VERSION,
        "id": "anim_" + uuid.uuid4().hex,
        "title_key": title_key,
        "duration_ms": 14600, "loop": False,
        "scene": {
            "coordinate_system": {
                "xmin": -9, "xmax": 9, "ymin": -9, "ymax": 9},
            "parameters": {
                "a": {"min": a_lo, "max": a_hi,
                      "value": mag._pyth_num(a_v), "step": 0.1},
                "b": {"min": -8, "max": 8, "value": 1, "step": 0.5},
                "xs": {"min": domain[0], "max": domain[1],
                       "value": 0, "step": 0.5},
            },
            "entities": ents,
        },
        "timeline": timeline,
        "math": {"topic": math_topic,
                 "identity": ("y = a·x² + b" if kwadra
                              else "y = a·x + b"),
                 "domain": domain},
        # WP-23D: de kromme is de uitleg; de formule
        # y=ax(+b) is nodig om de parameternaam a te ankeren.
        "presentation": _presentation(
            "visual_text",
            moments=[
                {"at_ms": 0, "mode": "visual",
                 "note": "assen + kromme — beeld alleen"},
                {"at_ms": 5000, "mode": "visual_text",
                 "note": "parameteraanduiding + functieformule "
                         "verschijnt als a echt verandert"},
                {"at_ms": 11800, "mode": "visual_text",
                 "note": "slotconclusie over ricoeficiënt/"
                         "opening"}],
            rationale="de vorm van de grafiek is de les; "
                      "tekst is beperkt tot assenlabels, "
                      "één formule en de eindconclusie"),
    }
    if not kwadra:
        # WP-19: afgeleide delta-parameter — Δy bij Δx=1 is
        # precies a bij een lineaire functie; live gebonden.
        base["scene"]["parameters"]["dy"] = {
            "min": a_lo, "max": a_hi,
            "value": mag._pyth_num(a_v), "step": 0.1,
            "expr": "a"}
    return _spec(
        base, design=("functie_kwadratisch" if kwadra
                      else "functie_lineair"),
        topic_nl=("kwadratische functie" if kwadra
                  else "lineaire functie"),
        didactics=_didactics(
            goal,
            ["assenstelsel met grafiek y = "
             + ("a·x² + b" if kwadra else "a·x + b"),
             "punt dat over de grafiek glijdt (x-parameter)",
             "a-sweep: ricoeficiënt/opening verandert live",
             "b-sweep: verticale verschuiving",
             "conclusie met rol van a en b"],
            ["sleep a en b — de grafiek hertekent direct",
             "sleep xs — het punt volgt de kromme"],
            audience="havo/vwo onderbouw",
            modes=[MODE_DEMONSTRATIE, MODE_ONTDEKKING,
                   MODE_BEGELEID, MODE_TOEPASSING],
            scenes=_fn_scenes(kwadra=kwadra, arc3=arc3),
            misconceptions=[
                "een steilere grafiek betekent per se een "
                "hogere waarde" if not kwadra else
                "een qwadraat is 'gewoon' twee keer x",
                "b is een horizontale verschuiving (verwarring "
                "met h in y = a(x−h)²+k)"],
            student_role="Voor de sweep de ricoeficiënt of "
                         "opening voorspellen, daarna zelf a en "
                         "b instellen en de grafiek auteurs.",
            conclusion=concl,
            checks={"interactive_params": 3, "conclusion": True},
            reasoning=_reasoning(
                goal=goal,
                prerequisites="Basale algebra en het "
                              "coordinaatbegrip; voor "
                              "kwadratisch: machtsverheffen.",
                hard_step=("Het verband tussen de PARAMETERS "
                           "(a, b) en het VISUELE gedrag van "
                           "de kromme — Ricoeficiënt is geen "
                           "punt op de grafiek."
                           if not kwadra else
                           "Het verband tussen a en de "
                           "opening/spitsheid van de parabool; "
                           "b is niet het maar de "
                           "verticale verschuiving."),
                abstract_relation=("y = ax + b: a = ricoef, "
                                   "b = snijpunt met de y-as"
                                   if not kwadra else
                                   "y = ax² + b: |a| = "
                                   "spitsheid, teken van a = "
                                   "opening, b = "
                                   "verticale verschuiving"),
                visual_discovery="Continue hertekening van "
                                 "de kromme tijdens "
                                 "param-sweeps; punt-op-"
                                 "grafiek (xs) maakt de "
                                 "definitie concreet.",
                student_reasoning="Verwarring tussen "
                                  "parameterwaarde en "
                                  "grafiekpunt; b als "
                                  "'hoogte' i.p.v. "
                                  "verschuiving.",
                strategy="Grafiek → punt-op-grafiek → "
                         "a-sweep (helling/opening) → "
                         "b-sweep (verschuiving) → "
                         "conclusie.",
                proof_of_understanding="Voorspellen van "
                                       "grafiekgedrag bij "
                                       "a/b-wijziging en "
                                       "uitleggen welke "
                                       "parameter wat "
                                       "bepaalt."),
            outcome=_outcome(
                weten=["de notatie y = "
                       + ("a·x² + b" if kwadra else "a·x + b"),
                       "de assenstelsel en het grafiekbegrip"],
                begrijpen=[("a bepaalt de steilte — "
                            "Δy per Δx=1; b verschuift "
                            "verticaal" if not kwadra else
                            "|a| = spitsheid, teken(a) = "
                            "opening, b = verticale "
                            "verschuiving")],
                toepassen=["een nieuwe grafiek bij gegeven "
                           "a en b schetsen",
                           "voorspellen wat a=0 doet"],
                level="toepassen"),
            student_view=_student_view(
                sees="een kromme die live van vorm verandert "
                     "als je sleept",
                discovers=("de steilte is a — bij a=0 wordt "
                           "het horizontaal" if not kwadra else
                           "a bepaalt opening én richting; "
                           "b alleen de hoogte"),
                question=("hoe steiler wordt de lijn als "
                          "ik a vergroot?" if not kwadra else
                          "wat doet a met de parabool?"),
                better_after=("ik kan voor elke a/b-combinatie "
                              "de grafiek voorspellen"
                              if not kwadra else
                              "ik begrijp welke parameter "
                              "welke eigenschap "
                              "bepaalt")),
            route=_route(
                startpunt="assenstelsel en het idee van een "
                          "kromme",
                leerprobleem="welke parameter doet wat met "
                             "de grafiek?",
                ontdekking=("a = ricoeficiënt (Δy per stap "
                            "x); bij a=0 horizontaal"
                            if not kwadra else
                            "a = opening/spitsheid; b = "
                            "verticale verschuiving"),
                verklaring="de formule y = "
                           + ("a·x + b" if not kwadra
                              else "a·x² + b")
                           + " bepaalt de vorm",
                verankering="fx-label + delta-koppeling + "
                            "referentie-lijnen",
                toepassing="zelf a en b instellen en de "
                           "grafiek voorspellen",
                eindconclusie=(concl if not kwadra else
                               "|a| = spitsheid; b = "
                               "verschuiving")),
            theories=["multimedia","variation","scaffolding","retrieval"],
            assessment={
                "herkenning": [
                    {"type": "herkenning",
                     "question": ("Welke parameter bepaalt de "
                                  "helling — en welke het "
                                  "snijpunt met de y-as?"
                                  if not kwadra else
                                  "Welke parameter bepaalt de "
                                  "opening — en welke verschuift "
                                  "de grafiek verticaal?")},
                    {"type": "herkenning",
                     "question": ("Wat betekent a = 0 voor de "
                                  "grafiek?"
                                  if not kwadra else
                                  "Wat gebeurt er met de "
                                  "parabool als a negatief "
                                  "wordt?")}],
                "redenering": [
                    {"type": "redenering",
                     "question": ("Waarom snijdt y = a·x + b de "
                                  "y-as bij b en niet bij a?"
                                  if not kwadra else
                                  "Waarom bepaalt |a| de "
                                  "spitsheid en het TEKEN van a "
                                  "de opening?"),
                     "hint": "zet x = 0 in de formule"}],
                "transfer": [
                    {"type": "transfer",
                     "question": ("Gegeven y = 2x + 1: schets de "
                                  "grafiek, klik x = 3 en lees "
                                  "y af; wat verandert als "
                                  "a → 0?"
                                  if not kwadra else
                                  "Gegeven y = x² − 4: waar "
                                  "snijdt de grafiek de x-as? "
                                  "Wat doet a = −1 met de "
                                  "opening?")}]})
        , math_extra={"variant": kind})


# ---------------------------------------------------------------------
# Catalogus + selectie
# ---------------------------------------------------------------------

class Design:
    __slots__ = ("key", "topics", "builder", "pitch", "grades")

    def __init__(self, key, topics, builder, pitch, grades):
        self.key = key
        self.topics = topics          # regex-strings op genormaliseerde tekst
        self.builder = builder        # () -> spec
        self.pitch = pitch            # NL-pitch voor-topic matching
        self.grades = grades          # thema-woorden (havo/vmbo/...)


# ---------------------------------------------------------------------
# Design 7 — loodrechte middellijn (WP-23 constructie-interactie)
# ---------------------------------------------------------------------

def _loodrechte_middellijn() -> dict:
    """Loodrechte middellijn: de leerling construeert M, Q en de
    verbindingslijn zelf; constraints bewaken midpoint, Ligging
    naast AB, loodrechtheid en de eigenschap PA = PB op de
    middellijn. DeterministischeEntities, geen parameters —
    alle beweging komt van de leerling."""
    A, B = (2.0, 0.0), (18.0, 0.0)
    ents = [
        {"id": "A", "type": "point",
         "position": {"x": A[0], "y": A[1]}, "visible": False,
         "style": {"color": "#f87171"}},
        {"id": "B", "type": "point",
         "position": {"x": B[0], "y": B[1]}, "visible": False,
         "style": {"color": "#60a5fa"}},
        mag._seg("segAB", A, B, width=3.0),
        mag._label("lblA", "A", A[0] - 0.9, A[1] - 1.0),
        mag._label("lblB", "B", B[0] + 0.9, B[1] - 1.0),
        mag._label("opd",
                   "Jij construeert de middellijn van AB — "
                   "geen kant-en-klare tekening.",
                   10.0, 11.5),
        mag._label("concl",
                   "De loodrechte middellijn van AB:",
                   10.0, -9.8),
        mag._label("concl2",
                   "alle punten die even ver van A en B liggen.",
                   10.0, -11.4),
    ]
    ents[2]["style"]["color"] = "#e5eef8"
    timeline = [
        {"at_ms": 0, "action": "show", "target": "A"},
        {"at_ms": 0, "action": "show", "target": "B"},
        {"at_ms": 0, "action": "show", "target": "segAB"},
        {"at_ms": 0, "action": "show", "target": "lblA"},
        {"at_ms": 0, "action": "show", "target": "lblB"},
        {"at_ms": 1400, "action": "show", "target": "opd"},
        # echte beweging: de opdracht glijdt van onderen de
        # canvasrand naar zijn plek — geen slideshow-only spec.
        {"at_ms": 1400, "action": "move", "target": "opd",
         "to": {"position": {"x": 10.0, "y": 8.5}},
         "duration_ms": 900, "interpolation": "ease_out"},
        {"at_ms": 8000, "action": "show", "target": "concl"},
        {"at_ms": 8000, "action": "show", "target": "concl2"},
        {"at_ms": 8000, "action": "highlight", "target": "segAB"},
        {"at_ms": 9400, "action": "hide", "target": "opd"},
    ]
    timeline.sort(key=lambda e: e["at_ms"])
    interactions = [
        {"id": "construct_middellijn", "type": "construct",
         "at_ms": 4000,
         "prompt": "Construeer de loodrechte middellijn van AB",
         "bounds": {"xmin": 0.0, "xmax": 26.0,
                    "ymin": -9.0, "ymax": 9.0},
         "success_feedback":
             "Gelukt — je hebt zelf de middellijn . "
             "Sleep P erop: PA en PB blijven gelijk; "
             "R erbuiten niet. De middellijn is de "
             "verzameling van alle punten met PA = PB.",
         "purpose": "leerling bouwt de constructie stap voor "
                    "stap op; constraints bewaken de "
                    "wiskundige juistheid",
         "student_action": "M als midden plaatsen, Q ernaast, "
                           "M-Q verbinden, P op de lijn "
                           "verslepen en R erbuiten "
                           "vergelijken",
         "expected_discovery": "elk punt op de middellijn is "
                               "evenver van A en B — de "
                               "eigenschap volgt uit de "
                               "constructie zelf en is met "
                               "sleepen te zien",
         "feedback_strategy": "elke stap geeft numerieke "
                              "feedback (afstanden/hoek) i.p.v. "
                              "alleen goed/fout; de "
                              "begripsvraag verwijst terug "
                              "naar de canvas-bewijzen",
         "success_criteria": "M is midpoint, MQ staat "
                             "loodrecht op AB, P op de "
                             "uitgerekte lijn houdt PA = PB "
                             "bij elk sleepen en R erbuiten "
                             "niet; de transfervraag wordt "
                             "correct beantwoord",
         "common_misconceptions":
             "het midden wordt op het oog gezet zonder "
             "MA=MB te controleren; 'loodrecht' wordt "
             "verward met 'ongeveer schuin'",
         # WP-23D: geen reveal-ghost — de constraints garanderen
         # een correcte middellijn, dus een ghost zou exact
         # samenvallen met de oranje lijn (visuele modder).
         "steps": [
             {"id": "M", "action": "place_point", "label": "M",
              "instruction": "Klik om M te plaatsen — het "
                             "midden van AB. Let op: AB wordt "
                             "in AM en MB verdeeld.",
              "show_parts": "segAB",
              "check": {"kind": "midpoint",
                        "points": ["@new", "A", "B"], "tol": 0.7},
              "snap_exact": True,
              "feedback": {
                  "fail": "M is nog niet het midden: "
                          "MA = {ma}, MB = {mb}."}},
             {"id": "Q", "action": "place_point", "label": "Q",
              "instruction": "Plaats Q ergens boven of onder "
                             "AB — niet erop.",
              "check": {"kind": "not_on_segment",
                        "points": ["@new"], "segment": "segAB",
                        "tol": 0.5},
              "feedback": {
                  "fail": "Q ligt (bijna) op AB — kies een "
                          "punt ernaast."}},
             {"id": "lijn", "action": "connect",
              "instruction": "Verbind M met Q — de middellijn "
                             "staat loodrecht op AB. De lijn "
                             "wordt daarna doortrokken.",
              "must_include": ["M"],
              "check": {"kind": "perpendicular",
                        "segment": "@new", "segment2": "segAB",
                        "tol_deg": 6},
              "snap_exact": True,
              "extend": True,
              "right_angle_at": "M",
              "right_angle_with": "segAB"},
             {"id": "P", "action": "place_on", "label": "P",
              "target": "full_seg_lijn", "repeats": 1,
              "draggable": True,
              "measure": ["A", "B"],
              "instruction": "Plaats P op de oranje middellijn "
                             "en sleep hem — de afstanden PA "
                             "en PB blijven gelijk.",
              "check": {"kind": "equidistant",
                        "points": ["@new", "A", "B"], "tol": 0.9},
              "feedback": {
                  "fail": "Op deze plek: PA = {da}, "
                          "PB = {db} — nog niet gelijk."}},
             {"id": "R", "action": "place_point", "label": "R",
              "draggable": True,
              "measure": ["A", "B"],
              "instruction": "Plaats R buiten de middellijn "
                             "en sleep hem rond — zijn afstanden "
                             "zijn wél ongelijk.",
              "check": {"kind": "not_on_segment",
                        "points": ["@new"],
                        "segment": "full_seg_lijn", "tol": 0.5},
              "feedback": {
                  "fail": "R ligt (bijna) op de middellijn — "
                          "kies een punt ernaast."}}]},
        {"id": "vraag_inzicht", "type": "class_question",
         "at_ms": 7000,
         "prompt": "P en R staan er — wat valt jullie op "
                  "aan PA en PB?",
         "note": "De docent stelt de vraag mondeling aan de "
                 "klas en laat de observatie benoemen; "
                 "verdergaan gebeurt pas als de docent "
                 "klaar is.",
         "purpose": "klassikale denkpauze — de leerling "
                    "formuleert de observatie zelf, de "
                    "animatie dwingt geen antwoord af",
         "student_action": "kijkt naar PA/PB op de "
                           "middellijn en RA/RB erbuiten "
                           "en benoemt het verschil",
         "expected_discovery": "op de middellijn zijn de "
                               "afstanden gelijk, erbuiten "
                               "niet — de docent vat dit "
                               "samen",
         "feedback_strategy": "geen schermfeedback nodig; "
                              "de docent leading de "
                              "bespreking",
         "success_criteria": "de klas benoemt dat PA = PB "
                             "op de middellijn en ongelijk "
                             "daarbuiten",
         "common_misconceptions":
             "verwacht dat R op de lijn ligt of dat "
             "gelijkheid toeval is"},
        {"id": "begrip_middellijn", "type": "predict",
         "at_ms": 9500,
         "prompt": "P ligt op de loodrechte middellijn van AB. "
                  "Wat geldt voor PA en PB?",
         "purpose": "begrip van de eigenschap wordt "
                    "toetsget via een transfervraag",
         "student_action": "verkrijgt een positie-gebaseerde "
                           "conclusie over de afstanden",
         "expected_discovery": "op de middellijn is PA = PB; "
                               "daarbuiten is dat niet per "
                               "definitie zo",
         "feedback_strategy": "foute keuzes verwijzen terug "
                              "naar de sleep- en plaats-proof "
                              "op het canvas",
         "success_criteria": "kiest PA = PB met begrip van "
                             "waarom",
         "common_misconceptions":
             "denkt dat gelijkheid alleen near M geldt of dat "
             "één meting volstaat",
         "choices": [
             {"id": "gelijk", "label": "PA = PB",
              "correct": True,
              "feedback": "Klopt — de middellijn is precies de "
                          "verzameling van punten die evenver "
                          "van A en B liggen. Je sleepproef "
                          "toonde dat: de afstanden bleven "
                          "gelijk."},
             {"id": "groter", "label": "PA > PB",
              "correct": False,
              "feedback": "Kijk nog eens: sleep P over de "
                          "middellijn — PA en PB blijven exact "
                          "gelijk. Dat is juist de eigenschap "
                          "van deze lijn."},
             {"id": "kleiner", "label": "PA < PB",
              "correct": False,
              "feedback": "Ook hier: op élk punt van de "
                          "middellijn zijn de afstanden even "
                          "groot. Vergelijk met R buiten de "
                          "lijn — daar wél ongelijk."},
             {"id": "afhankelijk",
              "label": "Hangt af van de plek van P",
              "correct": False,
              "feedback": "Hint: verplaats P van M naar het "
                          "uiteinde van de middellijn en let "
                          "op de twee afstandsetiketten — ze "
                          "veranderen niet."}]},
    ]
    base = {
        "format": _FORMAT, "schema_version": _VERSION,
        "id": "anim_" + uuid.uuid4().hex,
        "title_key": "math_animation.middellijn",
        "duration_ms": 12000, "loop": False,
        "scene": {
            "coordinate_system": {
                "xmin": -4, "xmax": 30, "ymin": -13, "ymax": 13},
            "parameters": {},
            "entities": ents,
        },
        "timeline": timeline,
        "interactions": interactions,
        "math": {"topic": "loodrechte_middellijn",
                 "identity": "M midpoint(AB) ∧ MQ⊥AB ⇒ ∀P op "
                             "lijn: PA = PB"},
        # WP-23D: lesphasen — intro visueel, constructie is
        # actieve Q&A, ontdekking visueel, slot kort tekst.
        "presentation": _presentation(
            "visual_qa",
            moments=[
                {"at_ms": 0, "mode": "visual",
                 "note": "alleen A, B en AB — rustige "
                         "beginsituatie"},
                {"at_ms": 4000, "mode": "visual_qa",
                 "note": "constructiestappen met numerieke "
                         "feedback plus latere predict"},
                {"at_ms": 7000, "mode": "visual_qa",
                 "note": "klassikale vraag — de docent "
                         "bepaalt wanneer de les verdergaat"},
                {"at_ms": 8000, "mode": "visual",
                 "note": "PA=PB- en RA≠RB-bewijs op het "
                         "canvas — tekst alleen als "
                         "slotsamenvatting"},
                {"at_ms": 9500, "mode": "visual_qa",
                 "note": "begripscontrole PA=PB?"}],
            rationale="de middellijneigenschap is een doe- en "
                      "ontdekactiviteit; tekst is beperkt tot "
                      "de opdracht, stapinstructies en één "
                      "conclusie"),
    }
    return _spec(
        base, design="loodrechte_middellijn",
        topic_nl="loodrechte middellijn",
        didactics=_didactics(
            "Zelf de middellijn van AB construeren en "
            "ontdekken dat elk punt erop evenver van A en B "
            "ligt.",
            ["A · twee punten en hun verbindingslijn",
             "B · middelpunt M zelf plaatsen (midpoint-check)",
             "C · loophulpmiddel Q en de loodrechte lijn",
             "D · punten op de lijn: PA = PB_self testen",
             "E · de echte middellijn ter vergelijking"],
            ["M plaatsen tot MA = MB",
             "Q buiten AB plaatsen",
             "M en Q verbinden tot de hoek 90° is",
             "3 punten op de lijn zetten en PA = PB "
             "controleren"],
            audience="havo 3 / vmbo-t / brugklas",
            modes=[MODE_DEMONSTRATIE, MODE_ONTDEKKING,
                   MODE_BEGELEID, MODE_TOEPASSING],
            scenes=[
                {"title": "Introductie", "phase": "A", "at_ms": 0,
                 "role": "A, B en AB visueel introduceren",
                 "learning_purpose": "de basisfiguur als "
                 "uitgangspunt",
                 "student_question": "wat is een "
                 "middellijn eigenlijk?",
                 "expected_discovery": "de middellijn snijdt AB "
                 "loodrecht in het midden",
                 "visual_evidence": "A, B en segment AB",
                 "takeaway": "we construeren de "
                 "middellijn zelf"},
                {"title": "Constructie", "phase": "B",
                 "at_ms": 4000,
                 "role": "leerling plaatst M, Q en de lijn "
                         "zelf — constraints bewaken",
                 "learning_purpose": "begrip via eigen "
                 "handeling, niet via kijken",
                 "student_question": "waar moet M staan "
                 "zodat MA = MB?",
                 "expected_discovery": "M is het midden van "
                 "AB en MQ staat loodrecht",
                 "visual_evidence": "student-punten/segment "
                 "verschijnen live + numerieke feedback",
                 "takeaway": "ik heb de middellijn zelf "
                 "getekend"},
                {"title": "Ontdekking", "phase": "C",
                 "at_ms": 4000,
                 "role": "punten op de middellijn places en "
                         "PA = PB validatoren",
                 "learning_purpose": "de eigenschap "
                 "experimenteel ontdekken",
                 "student_question": "geldt PA = PB ook "
                 "verder van M?",
                 "expected_discovery": "ja — overal op de "
                 "lijn zijn de afstanden gelijk",
                 "visual_evidence": "3 gesnapte punten met "
                 "gelijk-afstandsfeedback",
                 "takeaway": "middellijn = locus van "
                 "equidistante punten"},
                {"title": "Vergelijking", "phase": "D",
                 "at_ms": 8000,
                 "role": "echte middellijn als ghost naast "
                         "de eigen constructie",
                 "learning_purpose": "eigen resultaat "
                 "verankeren",
                 "student_question": "komt mijn lijn overeen "
                 "met de echte?",
                 "expected_discovery": "de ghost ligt exact "
                 "over mijn constructie",
                 "visual_evidence": "groene ghost-lijn + "
                 "conclusie-label",
                 "takeaway": "middellijn ⇔ equidistantielocus"}],
            misconceptions=[
                "het midden wordt 'op het oog' gezet zonder "
                "MA = MB te controleren",
                "loodrecht wordt verward met 'ongeveer "
                "schuin' — de hoekfeedback moet dit "
                "corrigeren",
                "alleen het midden telt — leerlingen "
                "verwachten dat alleen M(eq) de eigenschap "
                "heeft"],
            student_role="Plaatst M, Q en de verbindingslijn "
                         "zelf; krijgt numerieke feedback op "
                         "elke stap; test de eigenschap met 3 "
                         "eigen punten op de lijn.",
            conclusion="De loodrechte middellijn van AB is de "
                       "lijn door het middelpunt M die "
                       "loodrecht op AB staat; elk punt "
                       "erop is evenver van A als van B.",
            checks={"interactive_params": 0,
                    "derived_params": 0, "conclusion": True,
                    "think_pauses": 0,
                    "construct_steps": 4},
            reasoning=_reasoning(
                goal="Zelf de middellijn construeren en de "
                     "equidistantie-eigenschap ontdekken.",
                prerequisites="Kennen van punten, segmenten, "
                              "het midden van een lijnstuk en "
                              "loodrechte hoeken.",
                hard_step="Leerlingen moeten afstanden "
                          "schatten zonder raster; de "
                          "numerieke feedback (MA/MB, hoek) "
                          "is de remedie.",
                abstract_relation="M is midpoint ⇒ MQ ⊥ AB ⇒ "
                                  "de lijn is de middellijn; "
                                  "∀P op de lijn: PA = PB.",
                visual_discovery="Eigen punten/segment "
                                 "verschijnen live; ghost-"
                                 "middellijn ter vergelijking; "
                                 "PA/ PB-getallen per punt.",
                student_reasoning="Verwacht dat alleen M "
                                  "equidistant is; de aha is "
                                  "dat élk punt op de lijn "
                                  "het is.",
                strategy="Intro → M plaatsen → Q plaatsen → "
                         "MQ verbinden → 3 punten testen → "
                         "ghost-vergelijking → conclusie.",
                proof_of_understanding="Leerling plaatst 3 "
                                       "punten op de eigen "
                                       "lijn en ziet PA = "
                                       "PB."),
            outcome=_outcome(
                weten=["middellijn = lijn door het midden "
                       "loodrecht op een lijnstuk",
                       "het midden van AB is het punt met "
                       "MA = MB"],
                begrijpen=["elk punt op de middellijn is "
                           "evenver van A en B",
                           "loodrechte middellijn ⇔ "
                           "equidistantielocus van A en B"],
                toepassen=["de middellijn van een eigen "
                           "lijnstuk construeren",
                           "een punt op de middellijn "
                           "herkennen als equidistant"],
                level="toepassen"),
            student_view=_student_view(
                sees="A en B methun verbindingslijn — "
                     "verder niets",
                discovers="ik kan de middellijn zelf "
                          "construeren én elk punt erop is "
                          "evenver van A en B",
                question="waar moet M staan en waarom "
                         "klopt PA = PB overal?",
                better_after="ik kan een middellijn "
                             "construeren en de "
                             "equidistantie-eigenschap "
                             "toepassen"),
            route=_route(
                startpunt="twee punten A en B met segment "
                          "AB",
                leerprobleem="hoe vind ik de lijn die AB "
                             "loodrecht halveren?",
                ontdekking="M met MA=MB plus MQ⊥AB geeft "
                           "de middellijn",
                verklaring="elke P op de lijn heeft PA=PB "
                           "— de eigenschap valt uit de "
                           "constructie",
                verankering="ghost-vergelijking + "
                            "conclusie-label",
                toepassing="eigen punten op de lijn "
                           "plaatsen en equidistantie "
                           "controleren",
                eindconclusie="middellijn ⇔ equidistantie-"
                              "locus van de eindpunten"),
            theories=["variation", "scaffolding", "retrieval",
                      "cognitive_load"],
            assessment={
                "herkenning": [
                    {"type": "herkenning",
                     "question": "Welk punt is het midden "
                                 "van AB?"},
                    {"type": "herkenning",
                     "question": "Welk punt op de "
                                 "middellijn is evenver van "
                                 "A als van B?"}],
                "redenering": [
                    {"type": "redenering",
                     "question": "Waarom is élk punt op de "
                                 "middellijn equidistant — "
                                 "niet alleen M?",
                     "hint": "symmetrie rond M"}],
                "transfer": [
                    {"type": "transfer",
                     "question": "Teken de middellijn van "
                                 "een lijnstuk CD van "
                                 "jouw keuze — welke "
                                 "voorwaarden controleer "
                                 "je?"}]}),
        math_extra={"variant": "constructions"})


_DESIGNS = [
    Design("pythagoras_klassiek",
           [r"pythagor", r"stelling van pythagoras"],
           lambda: _pythagoras_klassiek(),
           "klassieke opbouw met parametrische zijden",
           ["vmbo", "havo", "onderbouw"]),
    Design("pythagoras_areas",
           [r"pythagor", r"stelling van pythagoras", r"a² ?\+ ?b² ?= ?c²"],
           lambda: _pythagoras_areas(),
           "oppervlakte-bewijs met gekleurde vlakken",
           ["vmbo", "havo", "onderbouw", "wiskunde"]),
    Design("gelijkvormig_driehoeken",
           [r"gelijkvormig", r"verklein", r"vergroot", r"schaal",
            r"congruent", r"verhouding van zijden"],
           lambda: _gelijkvormig(),
           "schaal-factor k tussen twee driehoeken",
           ["havo", "vwo", "vmbo-t", "onderbouw"]),
    Design("oppervlakte_vs_omtrek",
           [r"oppervlakte", r"omtrek", r"rechthoek", r"perceel",
            r"tuin", r"vloer", r"muur", r"\bhoeken?\b"],
           lambda: _oppervlakte_rechthoek(),
           "oppervlakte vs. omtrek van een rechthoek",
           ["vmbo", "havo", "brugklas", "onderbouw"]),
    Design("functie_lineair",
           [r"lineair", r"rechte lijn", r"y ?= ?ax(?!\^)",
            r"y ?= ?ax\s", r"richtingscoefficient", r"ricoef",
            r"richtingscoëfficiënt"],
           lambda: _functie_spec("lineair"),
           "grafiek y = ax + b met ricoeficiënt en startpunt",
           ["havo", "vwo", "onderbouw", "brugklas"]),
    Design("functie_kwadratisch",
           [r"kwadratisch", r"parabool", r"y ?= ?ax\^?2",
            r"kwadratische"],
           lambda: _functie_spec("kwadratisch"),
           "grafiek y = ax² + b — opening en verticale "
           "verschuiving",
           ["havo", "vwo", "onderbouw"]),
    Design("loodrechte_middellijn",
           [r"middellijn", r"loodrechte midden", r"perpendiculair",
            r"construct", r"noem midl"],
           lambda: _loodrechte_middellijn(),
           "interactieve constructie van de middellijn "
           "(WP-23)",
           ["havo", "vwo", "vmbo-t", "brugklas",
            "onderbouw"]),
]

# Self-idea pool: ALGEBEEL bruikbare, breed-inzetbare ontwerpen.
_SELF_IDEA_POOL = ["pythagoras_areas", "gelijkvormig_driehoeken",
                   "oppervlakte_vs_omtrek", "functie_lineair",
                   "functie_kwadratisch"]

_TOPIC_TO_KEYS = {
    "pythagoras": ["pythagoras_areas"],
}

_GRADE_HINTS = {
    "havo 3": ["gelijkvormig_driehoeken", "pythagoras_areas"],
    "havo 4": ["gelijkvormig_driehoeken", "pythagoras_areas"],
    "havo 5": ["gelijkvormig_driehoeken"],
    "vwo": ["gelijkvormig_driehoeken"],
    "vmbo": ["oppervlakte_vs_omtrek", "pythagoras_areas"],
    "brugklas": ["oppervlakte_vs_omtrek", "gelijkvormig_driehoeken"],
}

_BY_KEY = {d.key: d for d in _DESIGNS}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _designs_for(topic_key: str | None, topic: str | None,
                 message: str):
    """Candidate designs voor een expliciet onderwerp.

    WP-09 onderwerpstrouw: matching gebeurt op het GEËXTRAHEERDE
    onderwerp (``topic``/``topic_key``), niet op de volledige
    request-tekst — "een animatie over een rechthoek" mag niet
    per ongeluk op 'muur'-of 'les'-woorden matchen."""
    if topic_key == "pythagoras":
        return [_BY_KEY["pythagoras_klassiek"],
                _BY_KEY["pythagoras_areas"]]
    hay = _norm(f"{topic_key or ''} {topic or ''}")
    hits = [d for d in _DESIGNS
            if any(re.search(p, hay) for p in d.topics)]
    return hits


def choose_design(topic_key: str | None, topic: str | None,
                  message: str, *, variant: int = 0):
    """Kies een design; ``variant`` roteert bij 'andere/variant'-asks.
    Retourneert ``Design`` of ``None``."""
    cands = _designs_for(topic_key, topic, message)
    if not cands:
        return None
    if variant and len(cands) > 1:
        return cands[variant % len(cands)]
    # deterministische spread over candidates zodat herhaalde
    # identieke requests niet altijd dezelfde subvariant pakken
    # (binnen één topic is er meestal maar één design — variant
    # gebeurt via _pythagoras_areas vs klassieker in gen)
    if len(cands) > 1:
        idx = int(hashlib.sha1(
            _norm(message).encode()).hexdigest(), 16) % len(cands)
        return cands[idx]
    return cands[0]


_ROTATE: dict[str, int] = {}


def bump_variant(topic_key: str | None) -> int:
    """'Maak een ANDERE animatie over X' → rotate de design-keuze
    voor dit onderwerp. Retourneert de nieuwe variant-index."""
    k = topic_key or "self"
    _ROTATE[k] = _ROTATE.get(k, 0) + 1
    return _ROTATE[k]


def reset_variants() -> None:
    _ROTATE.clear()


def self_concept(message: str):
    """Kies zelfstandig een concept voor 'bedenk zelf …'-asks.

    Context (leerjaar/niveau) stuurt de keuze; zonder context een
    deterministische rotatie over de self-idea pool zodat
    opeenvolgende 'bedenk zelf'-verzoeken niet altíjd dezelfde
    animatie geven."""
    hay = _norm(message)
    for grade, keys in _GRADE_HINTS.items():
        if grade in hay:
            for k in keys:
                if k in _BY_KEY:
                    return _BY_KEY[k]
    # roteer op basis van de request-tekst + een process-teller
    seed = int(hashlib.sha1(hay.encode()).hexdigest()[:8], 16)
    self_concept._counter = getattr(self_concept, "_counter", 0) + 1
    idx = (seed + self_concept._counter) % len(_SELF_IDEA_POOL)
    return _BY_KEY[_SELF_IDEA_POOL[idx]]


def pitch_for(spec: dict) -> dict:
    """Didactische pitch uit een spec (voor preview_text)."""
    return (spec or {}).get("didactics") or {}


# ---------------------------------------------------------------------
# WP-18 — strengere docentbeoordeling + leerlingbegrip-toets
# ---------------------------------------------------------------------
#
# ``didactic_score`` meet of de vereiste didactische *structuur*
# aanwezig is. ``teacher_review`` beoordeelt of de animatie als
# lesmiddel standout: vijf secties (A–E) van elk 0–20, met een
# onderbouwde rationale. Het is een expert-review-rubric over de
# spec — geen claim van gemeten leerwinst.

def _motion_events(timeline: list) -> list[dict]:
    return [e for e in timeline
            if isinstance(e, dict) and (e.get("duration_ms") or 0) > 0
            and (str(e.get("target") or "").startswith("@param:")
                 or e.get("action") in {"move", "morph", "set",
                                        "camera"})]


def _stage_order_ok(scenes: list) -> tuple[bool, str]:
    """Scènes moeten globaal van concreet naar abstract lopen —
    een 'abstract'-scène vóór een 'concreet'-scène is een
    scaffolding-breuk."""
    order = {s: i for i, s in enumerate(SCAFFOLD_STAGES)}
    seen_idx = []
    for sc in scenes:
        st = str((sc or {}).get("stage") or "")
        if st in order:
            seen_idx.append(order[st])
    if len(seen_idx) < 2:
        return True, "te weinig stadia voor volgorde-oordeel"
    if seen_idx != sorted(seen_idx):
        return False, "scène-volgorde breekt scaffolding " \
                      "(abstract vóór concreet/verkennen)"
    return True, "stadia lopen concreet → abstract"


def teacher_review(spec: dict) -> dict:
    """Inhoudelijke docentbeoordeling (WP-18 §2).

    Vijf secties × 20 punten; elke sectie krijgt een rationale.
    Doel: een animatie die alleen definities/formules/labels
    achter elkaar toont mag hier niet hoog scoren — de visuele
    Verklaring (D) en de opbouw (B) wegen zwaar.
    """
    spec = spec or {}
    did = spec.get("didactics") or {}
    reasoning = did.get("reasoning") or {}
    scenes = did.get("scenes") or []
    timeline = spec.get("timeline") or []
    entities = (spec.get("scene", {}).get("entities") or [])
    params = (spec.get("scene", {}).get("parameters") or {})
    duration = int(spec.get("duration_ms") or 0)
    rep = didactic_check(spec)
    load = peak_text_load(spec)
    text_ents = [e for e in entities
                 if isinstance(e, dict)
                 and e.get("type") in _TEXT_TYPES]
    motion = _motion_events(timeline)
    param_tweens = [e for e in motion
                    if str(e.get("target") or "")
                    .startswith("@param:")]
    think_hits = sum(
        1 for e in text_ents
        if any(w in str(e.get("expression") or "").lower()
               for w in ("voorspel", "denk", "opdracht", "vraag",
                         "hoe ", " wat ", "welke", "probeer",
                         "bereken")))
    editable = sum(
        1 for d in params.values()
        if isinstance(d, dict)
        and not (isinstance(d.get("expr"), str)
                 and str(d["expr"]).strip()))
    order_ok, order_msg = _stage_order_ok(scenes)

    sections: dict[str, dict] = {}

    # --- A. Wiskundige uitleg (0–20) -------------------------------
    a = 0
    a_rat = []
    if did.get("goal"):
        a += 3; a_rat.append("leerdoel expliciet")
    else:
        a_rat.append("GEEN leerdoel")
    if str(reasoning.get("abstract_relation") or "").strip():
        a += 4; a_rat.append("abstracte relatie vastgelegd")
    if str(reasoning.get("hard_step") or "").strip():
        a += 4; a_rat.append("moeilijkste stap benoemd")
    if (did.get("conclusion")
            and str(did.get("math", {}) or "") is not None):
        a += 3; a_rat.append("conclusie + math-blok")
    # wiskundige diepgang: is er een echte hiërarchie
    # concreet→abstract, of alleen formule-labels?
    formula_only = (len(text_ents) > 0
                    and all(str(e.get("expression") or "")
                            .strip().startswith(("{", "a", "b",
                                                  "c", "="))
                            for e in text_ents[:3]))
    if formula_only:
        a -= 2; a_rat.append("voornamelijk formule-labels — "
                             "relatie visueel onderbouwd?")
    if str(reasoning.get("student_reasoning") or "").strip():
        a += 3; a_rat.append("verwachte leerlingredenering")
    sections["A_wiskundige_uitleg"] = {
        "score": max(0, min(20, a)),
        "rationale": "; ".join(a_rat) or "geen onderbouwing"}

    # --- B. Didactische opbouw (0–20) -------------------------------
    b = 0
    b_rat = []
    n_scenes = len([s for s in scenes if isinstance(s, dict)])
    if n_scenes >= 3:
        b += 5; b_rat.append(f"{n_scenes} scènes met rol")
    elif n_scenes:
        b += 2; b_rat.append("weinig scènes")
    else:
        b_rat.append("GEEN scèneopbouw")
    stages = {str(s.get("stage")) for s in scenes
              if isinstance(s, dict) and s.get("stage")}
    if len(stages) >= 3:
        b += 5; b_rat.append("scaffolding-stadia doorlopen")
    if order_ok:
        b += 4; b_rat.append(order_msg)
    else:
        b += 1; b_rat.append(order_msg)
    # denkpauzes: think-labels of lange statische gaps
    if think_hits:
        b += 3; b_rat.append(f"{think_hits} denkprikkel(s)")
    # does the arc have distinct phases?
    arc = did.get("arc") or []
    if len(set(str(x) for x in arc)) >= 3:
        b += 3; b_rat.append("leerlijn heeft distincte fases")
    sections["B_didactische_opbouw"] = {
        "score": max(0, min(20, b)),
        "rationale": "; ".join(b_rat)}

    # --- C. Leerlingactiviteit (0–20) -------------------------------
    c = 0
    c_rat = []
    if think_hits:
        c += 6; c_rat.append("voorspel/denk-momenten aanwezig")
    if editable:
        c += 5; c_rat.append(f"{editable} bewerkbare parameter(s) "
                             "(interactie)")
    else:
        c_rat.append("GEEN parameter-interactie — alleen "
                     "kijken/luisteren")
    if str(did.get("student_role") or "").strip():
        c += 3; c_rat.append("student_role gedefinieerd")
    if str(reasoning.get("proof_of_understanding") or "").strip():
        c += 3; c_rat.append("controleerbare bewijs van begrip")
    modes = set(did.get("modes") or [])
    if len(modes & {MODE_ONTDEKKING, MODE_BEGELEID,
                    MODE_TOEPASSING}):
        c += 3; c_rat.append("actieve werkvorm(en)")
    sections["C_leerlingactiviteit"] = {
        "score": max(0, min(20, c)),
        "rationale": "; ".join(c_rat)}

    # --- D. Visuele uitleg (0–20) -----------------------------------
    dsc = 0
    d_rat = []
    if param_tweens:
        dsc += 6; d_rat.append(
            f"{len(param_tweens)} parametrische tween(s) — "
            "grootheden bewegen continue")
    if motion:
        dsc += 4; d_rat.append(f"{len(motion)} bewegings-events")
    # continue beweging vs slideshow: ratio van motion-events
    # tov show/hide
    show_hide = sum(1 for e in timeline
                    if isinstance(e, dict)
                    and e.get("action") in {"show", "hide"})
    if motion and show_hide:
        ratio = len(motion) / max(1, show_hide)
        if ratio >= 0.4:
            dsc += 4; d_rat.append(
                f"bewegingsdichtheid {ratio:.1f} — geen slideshow")
        else:
            dsc += 2; d_rat.append(
                "vooral zichtbaarheidstijdlijn, weinig beweging")
    # invarianten/markeringen: highlight-events
    n_highlight = sum(1 for e in timeline
                      if isinstance(e, dict)
                      and e.get("action") == "highlight")
    if n_highlight:
        dsc += 3; d_rat.append(f"{n_highlight} highlight(s) — "
                               "signaling aanwezig")
    # visuele verscheidenheid: entity-types
    types = {e.get("type") for e in entities
             if isinstance(e, dict)}
    if len(types & {"polygon", "segment", "curve", "circle",
                    "area"}) >= 2:
        dsc += 3; d_rat.append(
            "meerdere geometrische primitieven — "
            "echte visualisatie")
    sections["D_visuele_uitleg"] = {
        "score": max(0, min(20, dsc)),
        "rationale": "; ".join(d_rat)}

    # --- E. Lesgeschiktheid (0–20) ----------------------------------
    e = 0
    e_rat = []
    if rep["ok"]:
        e += 4; e_rat.append("spec gevalideerd")
    else:
        e_rat.append("spec NIET geldig — niet lesgeschikt")
    if 5000 <= duration <= 30000:
        e += 4; e_rat.append(f"duur {duration/1000:.1f}s — "
                             "les-adequaat")
    elif duration:
        e += 2; e_rat.append(f"duur {duration/1000:.1f}s — "
                             "controleer of dit past")
    if load["peak_chars"] <= 400 and load["peak_entities"] <= 20:
        e += 4; e_rat.append("tekstbelasting laag")
    elif load["peak_chars"] <= 700:
        e += 2; e_rat.append("tekstbelasting matig")
    else:
        e_rat.append("TEKST OVLAD — niet kalm genoeg voor klas")
    if did.get("audience"):
        e += 3; e_rat.append("doelgroep vastgelegd")
    if did.get("conclusion"):
        e += 3; e_rat.append("conclusieGeeft houvast")
    if not rep["warnings"]:
        e += 2; e_rat.append("geen didactische warnings")
    sections["E_lesgeschiktheid"] = {
        "score": max(0, min(20, e)),
        "rationale": "; ".join(e_rat)}

    total = sum(s["score"] for s in sections.values())
    verdict = ("lesgeschikt" if total >= 80
               else "bruikbaar met docentbegeleiding"
               if total >= 60 else "onvoldoende als lesmiddel")
    weakest = min(sections, key=lambda k: sections[k]["score"])
    return {
        "total": total, "verdict": verdict,
        "sections": sections,
        "weakest_section": weakest,
        "weakest_score": sections[weakest]["score"],
        "didactic_score": didactic_score(spec)["score"],
        "errors": rep["errors"], "warnings": rep["warnings"],
        "rationale_summary": {
            k: v["rationale"] for k, v in sections.items()}}


def student_check(spec: dict) -> dict:
    """Leerlingbegrip-toets (WP-18 §3).

    Drie momenten — voor / tijdens / na — plus per animatie
    minimaal drie toepassingsvragen (herkenning, redenering,
    transfer). Vragen komen uit ``didactics.assessment`` als de
    designer die schreef; anders worden ze uit de reasoning-
    velden gesynthetiseerd. Dit zijn TOETSINGEN voor een docent,
    geen simulatie van leerlingresultaten.
    """
    spec = spec or {}
    did = spec.get("didactics") or {}
    reasoning = did.get("reasoning") or {}
    assessment = did.get("assessment") or {}
    outcome = did.get("outcome") or {}
    misconceptions = did.get("misconceptions") or []

    # WP-19 §7 — vragen dragen vier extra velden; de designer
    # mag ze overschrijven, anders backfillen we uit de
    # reasoning-/outcome-structuur (eerlijk afgeleid, niet
    # verzonnen).
    _LEVEL_FOR_TYPE = {"herkenning": "weten",
                       "redenering": "begrijpen",
                       "transfer": "toepassen"}
    _EXPECTED = {
        "herkenning": (outcome.get("weten") or [""])[0]
        or str(reasoning.get("visual_discovery") or ""),
        "redenering": str(reasoning.get("hard_step") or "")
        or str(reasoning.get("abstract_relation") or ""),
        "transfer": str(reasoning.get("proof_of_understanding")
                        or ""),
    }
    _FEEDBACK = {
        "herkenning": "Herkenning = de eigenschap of het "
                      "symbool correct aan de figuur of "
                      "formule koppelen.",
        "redenering": "Redenering = de LEERLING moet kunnen "
                      "uitleggen waarom de relatie geldt, "
                      "niet alleen dat hij hem ziet.",
        "transfer": "Transfer = dezelfde regel toepassen op "
                    "nieuwe getallen of een nieuwe figuur.",
    }

    def _qs(key):
        out = []
        level = _LEVEL_FOR_TYPE.get(key, "open")
        for i, q in enumerate(assessment.get(key) or []):
            if isinstance(q, dict):
                qq = q.get("question", "")
                if not qq:
                    continue
                out.append({
                    "type": q.get("type", key),
                    "question": qq,
                    "hint": q.get("hint", ""),
                    "expected_understanding": q.get(
                        "expected_understanding",
                        _EXPECTED.get(key, "")),
                    "common_wrong_answer": q.get(
                        "common_wrong_answer",
                        misconceptions[i % len(misconceptions)]
                        if misconceptions else ""),
                    "feedback": q.get("feedback",
                                      _FEEDBACK.get(key, "")),
                    "learning_outcome_id": q.get(
                        "learning_outcome_id", level)})
            elif isinstance(q, str) and q.strip():
                out.append({
                    "type": key, "question": q.strip(),
                    "hint": "",
                    "expected_understanding":
                        _EXPECTED.get(key, ""),
                    "common_wrong_answer":
                        misconceptions[0] if misconceptions
                        else "",
                    "feedback": _FEEDBACK.get(key, ""),
                    "learning_outcome_id": level})
        return out

    questions = (_qs("herkenning") + _qs("redenering")
                 + _qs("transfer"))
    # synthese-fallback als de designer geen assessment schreef
    if len(questions) < 3:
        goal = str(reasoning.get("goal")
                   or did.get("goal") or "het onderwerp")
        hard = str(reasoning.get("hard_step") or "")
        transfer_target = str(
            reasoning.get("proof_of_understanding") or "")
        base_qs = [
            {"type": "herkenning",
             "question": f"Wat is het hoofddoel van deze "
                         f"animatie over {goal}?"},
            {"type": "redenering",
             "question": (f"Waarom geldt het verband — welke "
                          f"stap is het moeilijkst"
                          + (f" ({hard[:60]})" if hard else "")
                          + "?")},
            {"type": "transfer",
             "question": ("Pas het inzicht toe op een nieuwe "
                          "situatie met andere getallen of "
                          "figuur — wat verandert er, wat "
                          "blijft gelijk?" +
                          (f" ({transfer_target[:60]})"
                           if transfer_target else ""))}]
        questions = base_qs + questions

    return {
        "voor": [
            f"Leerling moet bekend zijn met: "
            f"{reasoning.get('prerequisites') or did.get('goal') or 'het onderwerp'}",
            "Check: kan de leerling de basisfiguur of het "
            "basisbegrip benoemen?"],
        "tijdens": [
            f"Inzicht dat moet ontstaan: "
            f"{reasoning.get('visual_discovery') or did.get('goal') or ''}",
            "Let op: wat verandert er zichtbaar, wat blijft "
            "gelijk?"],
        "na": [
            f"Toepassing: {reasoning.get('proof_of_understanding') or did.get('conclusion') or ''}",
            "Geef een nieuwe situation en vraag de leerling "
            "het verband toe te passen."],
        "vragen": questions[:6],
        "aantal": len(questions[:6]),
        "let_op": "Dit is een toetsontwerp voor de docent — "
                  "geen gemeten leerwinst bij echte leerlingen."}


# ---------------------------------------------------------------------
# WP-21 — Semantic Mathematical Validation
# ---------------------------------------------------------------------
#
# Drie eerlijke tiers:
#   * ``proven``     — automatisch berekend en vergeleken
#                      (expr-evaluaties, numerieke vergelijkingen,
#                      catalogus-invarianten).
#   * ``checked``    — gestructureerd gecontroleerd maar de
#                     *wiskundige*& betekenis is niet afleidbaar
#                      (bijv. expr-resultaat binnen bereik:
#                      mechanisch ja,Didactisch nee).
#   * ``unverifiable``— vrije NL-tekst (doelen, conclusies,
#                      vragen, labels met symbolen) is
#                      structureel aanwezig maar semantisch
#                      niet machinaal te bewijzen.
# Errors zijn hard: een spec met een detecteerbare
# wiskundige inconsistentie mag niet als correct worden
# gepresenteerd.

_ARITH_BAD = re.compile(r"[A-Za-z_]")


def _arith_eval(src: str) -> float | None:
    """Evalueer een zuiver numerieke uitdrukking (geen letters).

    Conservatief: alleen decimalen, operatoren, haakjes,
    superscripts ²/³ en '·'/'−'. Alles anders → None
    (onverifieerbaar, geen gok)."""
    s = (src or "").strip()
    if not s or _ARITH_BAD.search(s):
        return None
    s = (s.replace("²", "^2").replace("³", "^3")
          .replace("·", "*").replace("−", "-")
          .replace("^", "**"))
    if not re.fullmatch(r"[0-9+\-*/().\s]+", s):
        return None
    try:
        import ast
        tree = ast.parse(s, mode="eval")
        allowed = (ast.Expression, ast.Constant, ast.BinOp,
                   ast.UnaryOp, ast.Add, ast.Sub, ast.Mult,
                   ast.Div, ast.Pow, ast.UAdd, ast.USub)
        for node in ast.walk(tree):
            if not isinstance(node, allowed) \
                    or (isinstance(node, ast.Constant)
                        and not isinstance(node.value,
                                           (int, float))):
                return None
        return float(eval(compile(tree, "<eq>", "eval"),
                          {"__builtins__": {}}, {}))
    except Exception:
        return None


def _numeric_claims(text: str) -> tuple[list, int]:
    """Extract '='-ketens uit vrije tekst.

    Retourneert (chains, unverifiable_count): chains is een
    lijst van lijsten met floats (alleen als élke schakel
    purely numeriek evalueert); segmenten met letters worden
    overgeslagen maar tellen als unverifiable."""
    chains: list[list[float]] = []
    unver = 0
    chain: list[float] = []
    for part in (text or "").split("="):
        part = part.strip()
        if not part:
            continue
        val = _arith_eval(part)
        if val is None:
            if chain:
                chains.append(chain)
                chain = []
            unver += 1
        else:
            chain.append(val)
    if chain:
        chains.append(chain)
    # een keten van 1 is geen vergelijking
    return [c for c in chains if len(c) >= 2], unver


def _math_probes() -> dict:
    """Catalogus-invarianten: design → controleerbare
    wiskundige relaties uit de ``math``-sectie. Alleen voor
    specs met ``math.design`` — AI-specs krijgen geen
    verzonnen invariant."""
    def _num(v):
        return v if isinstance(v, (int, float)) \
            and not isinstance(v, bool) else None

    def _pval(p, name):
        d = (p or {}).get(name) or {}
        v = d.get("value")
        return v if isinstance(v, (int, float)) \
            and not isinstance(v, bool) else None

    def pythagoras(m, p):
        a, b, c = (_num(m.get("a")), _num(m.get("b")),
                   _num(m.get("c")))
        out = []
        for name, mv, pv in (("a", a, _pval(p, "a")),
                             ("b", b, _pval(p, "b"))):
            if mv is not None and pv is not None \
                    and abs(mv - pv) > 1e-6:
                out.append((f"pythagoras: math.{name}={mv} "
                            f"≠ param {pv}", False,
                            f"{name}: {mv} vs {pv}"))
        if a is not None and b is not None and c is not None:
            ok = abs(a * a + b * b - c * c) < 1e-6
            out.append(("pythagoras: a²+b²=c²",
                        ok, f"{a}²+{b}² vs {c}²"))
        a2, b2, c2 = (_num(m.get("a_squared")),
                      _num(m.get("b_squared")),
                      _num(m.get("c_squared")))
        if None not in (a, b, a2, b2, c2):
            ok = (abs(a * a - a2) < 1e-6
                  and abs(b * b - b2) < 1e-6
                  and abs(a2 + b2 - c2) < 1e-6)
            out.append(("pythagoras:-vlakken",
                        ok, f"{a2}+{b2}={c2}"))
        return out

    def opp_van_om(m, p):
        w, h = _num(m.get("w")), _num(m.get("h"))
        area, per = _num(m.get("area")), _num(m.get("perimeter"))
        out = []
        for name, mv in (("w", w), ("h", h),
                         ("area", area)):
            pv = _pval(p, name)
            if mv is not None and pv is not None \
                    and abs(mv - pv) > 1e-6:
                out.append((f"oppervlakte: math.{name}={mv} "
                            f"≠ param {pv}", False,
                            f"{name}: {mv} vs {pv}"))
        if None not in (w, h, area):
            out.append(("oppervlakte: O=w·h",
                        abs(w * h - area) < 1e-6,
                        f"{w}·{h}={area}"))
        if None not in (w, h, per):
            out.append(("omtrek: P=2(w+h)",
                        abs(2 * (w + h) - per) < 1e-6,
                        f"2({w}+{h})={per}"))
        return out

    def gelijkvormig(m, p):
        k, pp, q = (_num(m.get("k")), _num(m.get("p")),
                    _num(m.get("q")))
        out = []
        for name, mv in (("k", k), ("p", pp), ("q", q)):
            pv = _pval(p, name)
            if mv is not None and pv is not None \
                    and abs(mv - pv) > 1e-6:
                out.append((f"gelijkvormig: math.{name}={mv} "
                            f"≠ param {pv}", False,
                            f"{name}: {mv} vs {pv}"))
        if k is not None:
            out.append(("gelijkvormig: k>0", 0 < k < 10,
                        f"k={k}"))
        return out

    def functie(m, p):
        dom = m.get("domain")
        ok = (isinstance(dom, (list, tuple)) and len(dom) == 2
              and all(isinstance(x, (int, float))
                      for x in dom) and dom[0] < dom[1])
        return [("functie: domeininterval",
                 ok, str(dom))]

    return {"pythagoras_klassiek": pythagoras,
            "pythagoras_areas": pythagoras,
            "oppervlakte_vs_omtrek": opp_van_om,
            "gelijkvormig_driehoeken": gelijkvormig,
            "functie_lineair": functie,
            "functie_kwadratisch": functie}


def _eval_derived(spec: dict) -> tuple[dict, list, bool]:
    """Evalueer alle ``expr``-parameters zoals de engine dat
    doet (max 4 passes). Retourneert (values, errors,
    converged)."""
    from core.math_animation_engine import eval_parameter_expr
    params = (spec.get("scene", {}).get("parameters") or {})
    base = {n: float(d.get("value", 0))
            for n, d in params.items()
            if isinstance(d, dict) and not (
                isinstance(d.get("expr"), str)
                and d["expr"].strip())}
    derived = {n: d for n, d in params.items()
               if isinstance(d, dict) and (
                   isinstance(d.get("expr"), str)
                   and d["expr"].strip())}
    values = dict(base)
    errors: list[str] = []
    for _ in range(4):
        changed = False
        for name, defn in derived.items():
            v = eval_parameter_expr(defn["expr"], values)
            if v is None:
                errors.append(
                    f"parameter '{name}': expr evalueert niet "
                    "eindig")
                continue
            if values.get(name) != v:
                values[name] = v
                changed = True
        if not changed:
            return values, errors, True
    return values, errors, False


def math_check(spec: dict) -> dict:
    """Semantische wiskundige controle (WP-21).

    ``errors`` — detecteerbare inconsistenties (kapotte expr,
    cyclus, foutieve numerieke vergelijking, gebroken
    catalogus-invariant). ``warnings`` — gecontroleerd maar
    niet volledig bewijsbaar. ``proven`` — wat automatisch is
    nagerekend. ``unverifiable`` — eerlijke classificatie van
    vrije tekst die niet machinaal te bewijzen is.
    """
    spec = spec or {}
    errors: list[str] = []
    warnings: list[str] = []
    proven: list[str] = []
    unverifiable: list[str] = []

    # 1. Afgeleide parameters: expr moet eindig evalueren en
    #    de keten moet convergeren (cyclus = fout).
    values, expr_errors, converged = _eval_derived(spec)
    errors.extend(expr_errors)
    params = (spec.get("scene", {}).get("parameters") or {})
    for name, defn in params.items():
        if not (isinstance(defn, dict)
                and isinstance(defn.get("expr"), str)
                and defn["expr"].strip()):
            continue
        v = values.get(name)
        if v is not None:
            lo, hi = defn.get("min"), defn.get("max")
            if (isinstance(lo, (int, float))
                    and isinstance(hi, (int, float))
                    and not (lo <= v <= hi)):
                warnings.append(
                    f"parameter '{name}': expr-resultaat {v} "
                    f"valt buiten [{lo}, {hi}] — wordt geclampt")
            proven.append(f"param '{name}' = expr → {v}")
        declared = defn.get("value")
        if (v is not None and isinstance(declared, (int, float))
                and abs(v - float(declared)) > 1e-6):
            warnings.append(
                f"parameter '{name}': waarde {declared} wijkt "
                f"af van expr-resultaat {v}")
    if not converged:
        errors.append("afgeleide parameters convergeren niet "
                      "(waarschijnlijk cyclus)")

    # 2. Numerieke vergelijkingen in label/formula-tekst:
    #    '= 2/4 = 1/2'-claims worden nagerekend; claims met
    #    letters zijn unverifiable.
    entities = (spec.get("scene", {}).get("entities") or [])
    for e in entities:
        if not isinstance(e, dict) or e.get("type") not in {
                "label", "formula"}:
            continue
        text = str(e.get("expression")
                   or e.get("text_key") or "")
        if "=" not in text:
            continue
        chains, unver = _numeric_claims(text)
        unverifiable.append(
            f"{e.get('id', '?')}: {unver} symbolische "
            "schakels niet machinaal te bewijzen")
        for chain in chains:
            if max(chain) - min(chain) > 1e-6:
                errors.append(
                    f"{e.get('id', '?')}: numerieke vergelijking "
                    f"{chain} is onjuist")
            else:
                proven.append(
                    f"{e.get('id', '?')}: vergelijking "
                    f"{chain[0]} = … klopt")

    # 3. Catalogus-invarianten uit de math-sectie.
    mathmeta = spec.get("math") or {}
    design = mathmeta.get("design")
    probe = _math_probes().get(design)
    if probe is not None:
        for name, ok, detail in probe(mathmeta, params):
            (proven if ok else errors).append(
                f"{name} ({detail})")
    elif mathmeta:
        unverifiable.append(
            "math-sectie zonder catalogus-invariant — "
            "inhoudelijk niet automatisch te bewijzen")

    # 3b. WP-23 — constructie-checks zijn declaratieve,
    #     machine-getoetste constraints (midpoint,
    #     equidistant, perpendicular, ...): de geometrie-
    #     predicaten oordelen objectief over de handeling van
    #     de leerling. Dat is automatisch proven — de vrije
    #     instructietekst blijft unverifiable.
    for it in (spec.get("interactions") or []):
        if not isinstance(it, dict) or it.get("type") != "construct":
            continue
        for st in (it.get("steps") or []):
            if isinstance(st, dict) \
                    and isinstance(st.get("check"), dict):
                proven.append(
                    f"construct '{it.get('id')}': stap "
                    f"'{st.get('id')}' constraint "
                    f"'{st['check'].get('kind')}' "
                    "machine-getoetst")

    # 4. Vrije didactische tekst is per definitie niet
    #    semantisch verifieerbaar — eerlijke classificatie.
    did = spec.get("didactics") or {}
    for fld in ("goal", "conclusion", "student_role"):
        if did.get(fld):
            unverifiable.append(f"didactics.{fld}")
    assessment = did.get("assessment") or {}
    if any(isinstance(v, list) and v for v in
           assessment.values()):
        unverifiable.append("assessment-vragen")
    n_scene_txt = sum(
        1 for s in (did.get("scenes") or [])
        if isinstance(s, dict)
        and (s.get("learning_purpose") or s.get("takeaway")))
    if n_scene_txt:
        unverifiable.append(
            f"scene-leerfuncties ({n_scene_txt} scènes)")

    return {"ok": not errors, "errors": errors,
            "warnings": warnings, "proven": proven,
            "unverifiable": unverifiable}


# ---------------------------------------------------------------------
# WP-19 — Learning Outcome Gate
# ---------------------------------------------------------------------
#
# ``didactic_score``/``teacher_review`` meten structurele en
# docentkwaliteit. ``outcome_gate`` beantwoordt de centrale
# vraag: "wat moet de leerling na deze animatie dieper
# begrijpen dan daarvoor?" — en of de spec die claim eerlijk
# ondersteunt.

def _has_motion(timeline: list) -> bool:
    return any(
        isinstance(e, dict) and (e.get("duration_ms") or 0) > 0
        and (str(e.get("target") or "").startswith("@param:")
             or e.get("action") in {"move", "morph", "set",
                                    "camera"})
        for e in timeline)


def _editable_params(spec: dict) -> int:
    params = (spec.get("scene", {}).get("parameters") or {})
    return sum(
        1 for d in params.values()
        if isinstance(d, dict)
        and not (isinstance(d.get("expr"), str)
                 and str(d["expr"]).strip()))


def _transfer_supported(spec: dict) -> bool:
    """Toepassen wordt alleen ondersteund als de spec
    echte transfer biedt: een transfervraag in de
    assessment plus interactiviteit of parametrische
    '@user'-returns."""
    did = (spec or {}).get("didactics") or {}
    assessment = did.get("assessment") or {}
    has_transfer_q = bool(assessment.get("transfer"))
    timeline = (spec or {}).get("timeline") or []
    user_returns = any(
        isinstance(e, dict)
        and str(e.get("target") or "").startswith("@param:")
        and "@user" in str(e.get("to") or "")
        for e in timeline)
    # WP-23: drag/construct-interacties zijn zelf lerende
    # handelingen (toe passen), niet alleen predict/choice-
    # reproductie — die tellen hier niet mee.
    manipulative = any(
        isinstance(i, dict)
        and i.get("type") in ("drag", "construct")
        for i in ((spec or {}).get("interactions") or []))
    return has_transfer_q and (_editable_params(spec) > 0
                               or user_returns or manipulative)


def supported_level(spec: dict) -> str:
    """Hoogste niveau dat de spec structureel ondersteunt —
    onafhankelijk van wat de designer claimt."""
    spec = spec or {}
    did = spec.get("didactics") or {}
    reasoning = did.get("reasoning") or {}
    timeline = spec.get("timeline") or []
    scenes = did.get("scenes") or []
    has_conclusion = bool(did.get("conclusion"))
    has_motion = _has_motion(timeline)
    lo_scenes = sum(
        1 for s in scenes if isinstance(s, dict)
        and s.get("learning_purpose"))
    # toepassen: assessment.transfer + interactiviteit/return
    if _transfer_supported(spec):
        return "toepassen"
    # begrijpen: abstracte relatie + beweging + scene-functies
    if (str(reasoning.get("abstract_relation") or "").strip()
            and has_motion and lo_scenes >= 2):
        return "begrijpen"
    # weten: doel + conclusion + puberty symbols
    if did.get("goal") and has_conclusion:
        return "weten"
    return "onvoldoende"


def interaction_check(spec: dict) -> dict:
    """WP-22 — didactische toets van declaratieve interacties.

    De structurele validiteit (targets, parameters, keuzes,
   .effecten) is gewaarborgd door ``validate_animation_spec``;
    hier telt of elke interactie een leerfunctie heeft. Een
    willekeurige sleepactie zonder ``purpose`` is Didactisch
    ballast en wordt als warning gemeld.
    """
    spec = spec or {}
    items = [i for i in (spec.get("interactions") or [])
             if isinstance(i, dict)]
    warnings: list[str] = []
    summary = {"drag": 0, "predict": 0, "choice": 0, "construct": 0,
               "class_question": 0}
    for it in items:
        typ = it.get("type")
        if typ in summary:
            summary[typ] += 1
        iid = str(it.get("id") or "?")
        if not str(it.get("purpose") or "").strip():
            warnings.append(
                f"interactie '{iid}' heeft geen purpose — "
                "onduidelijke leerfunctie")
        if typ == "construct":
            steps = [s for s in (it.get("steps") or [])
                     if isinstance(s, dict)]
            if not any(isinstance(s.get("check"), dict)
                       for s in steps):
                warnings.append(
                    f"interactie '{iid}' (construct): geen stap "
                    "heeft een wiskundige constraint — de "
                    "constructie wordt niet getoetst")
            if not str(it.get("expected_discovery") or "").strip():
                warnings.append(
                    f"interactie '{iid}' (construct) mist "
                    "expected_discovery — wat moet de leerling "
                    "ontdekken?")
            if not steps:
                warnings.append(
                    f"interactie '{iid}' (construct) heeft geen "
                    "stappen")
        if typ == "class_question":
            # WP-23E: een klassikale vraag is pas zinvol met een
            # leerdoel-gericht prompt of docent-notitie; een
            # kale pauze zonder context is verdacht.
            if not str(it.get("prompt") or "").strip() \
                    and not str(it.get("note") or "").strip():
                warnings.append(
                    f"interactie '{iid}' (class_question) "
                    "heeft geen prompt of note — de docent "
                    "weet niet waar de pauze voor is")
        if typ in ("predict", "choice"):
            choices = it.get("choices") or []
            no_fb = [str(c.get("id") or "?") for c in choices
                     if isinstance(c, dict)
                     and not str(c.get("feedback") or "").strip()]
            if no_fb:
                warnings.append(
                    f"interactie '{iid}': keuzes zonder "
                    "feedback: " + ", ".join(no_fb[:3]))
            if typ == "choice" and not any(
                    c.get("correct") for c in choices
                    if isinstance(c, dict)):
                warnings.append(
                    f"interactie '{iid}' (choice) heeft geen "
                    "referentie-antwoord ofonderscheid")
        if typ == "drag" and not str(
                it.get("expected_discovery") or "").strip():
            warnings.append(
                f"interactie '{iid}' (drag) mist "
                "expected_discovery")
    return {"ok": True, "warnings": warnings, "count": len(items),
            "summary": summary}


def learning_outcome(spec: dict) -> dict:
    """Genormaliseerd leerdoel: de drie niveaus, de claim van de
    designer, en het ondersteund niveau — de animatie mag een
    niveau alleen claimen als de spec het structureel draagt."""
    spec = spec or {}
    did = spec.get("didactics") or {}
    outcome = did.get("outcome") or {}
    claimed = str(outcome.get("claimed_level") or "")
    supported = supported_level(spec)
    level_idx = {l: i for i, l in enumerate(LO_LEVELS)}
    if claimed in level_idx and claimed in level_idx \
            and level_idx.get(supported, -1) < level_idx.get(
                claimed, 99):
        honest = supported
        overclaim = True
    else:
        honest = claimed or supported
        overclaim = False
    return {
        "weten": list(outcome.get("weten") or []),
        "begrijpen": list(outcome.get("begrijpen") or []),
        "toepassen": list(outcome.get("toepassen") or []),
        "claimed_level": claimed,
        "supported_level": supported,
        "honest_level": honest,
        "overclaim": overclaim,
    }


def outcome_gate(spec: dict) -> dict:
    """Strenge leeruitkomst-gate (WP-19 §8).

    Hard errors: geen leerdoel, geen outcome, claim Higher dan
    de spec ondersteunt. Didactische warnings: ontbrekende
    route-stappen, scènes zonder leerfunctie, ontbrekende
    vraag-typen, conclusion die niet uit de route volgt.
    """
    spec = spec or {}
    did = spec.get("didactics") or {}
    errors: list[str] = []
    warnings: list[str] = []

    if not did.get("goal"):
        errors.append("geen concreet leerdoel")
    outcome = did.get("outcome") or {}
    if not outcome:
        errors.append("geen learning_outcome gedefinieerd")
    lo = learning_outcome(spec)
    if lo["overclaim"]:
        errors.append(
            f"overclaim: '{lo['claimed_level']}' geëist maar "
            f"spec ondersteunt maximaal '{lo['supported_level']}'")
    # route-completeness
    route = did.get("route") or {}
    missing_route = [s for s in ROUTE_STEPS
                     if not str(route.get(s) or "").strip()]
    if missing_route:
        warnings.append("onvolledige leerroute: "
                        + ", ".join(missing_route[:4]))
    # scene leerfuncties
    scenes = [s for s in (did.get("scenes") or [])
              if isinstance(s, dict)]
    no_lo = [str(s.get("title") or "?") for s in scenes
             if not s.get("learning_purpose")]
    if no_lo:
        warnings.append("scènes zonder leerfunctie: "
                        + ", ".join(no_lo[:4]))
    if scenes and not any(s.get("takeaway") for s in scenes):
        warnings.append("geen scène heeft een takeaway — "
                        "leerroute eindigt nergens")
    # assessment-typen
    assessment = did.get("assessment") or {}
    for qtype in ("herkenning", "redenering", "transfer"):
        if not assessment.get(qtype):
            warnings.append(f"geen '{qtype}'-vraag in "
                            "assessment")
    # conclusie moet uit de route volgen
    concl = str(did.get("conclusion") or "")
    eind = str(route.get("eindconclusie") or "")
    if concl and eind and concl.strip() != eind.strip():
        # conclusie moet inhoudelijk overlappen met de
        # route-eindconclusie — anders is de leerlijn
        # niet gesloten.
        import re as _re
        cw = set(_re.findall(r"[a-zà-ÿ']+", concl.lower()))
        ew = set(_re.findall(r"[a-zà-ÿ']+", eind.lower()))
        shared = cw & ew - {"de", "het", "een", "en", "of",
                            "in", "op", "te", "is", "dat"}
        if len(shared) < 2:
            warnings.append(
                "conclusie sluit niet aan op route."
                "eindconclusie")
    rep = didactic_check(spec)
    # WP-21 — semantische wiskundige controle: detecteerbare
    # inconsistenties zijn hard errors; een hoge didactische
    # score compenseert een rekenfout nooit.
    mchk = math_check(spec)
    # WP-22 — interacties dragen didactisch weight; structurele
    # fouten zijn al door validate_or_raise afgedwongen.
    ichk = interaction_check(spec)
    return {
        "ok": not errors and rep["ok"] and mchk["ok"],
        "errors": errors + rep["errors"] + mchk["errors"],
        "warnings": (warnings + rep["warnings"]
                     + mchk["warnings"] + ichk["warnings"]),
        "math": mchk,
        "interactions": ichk["summary"],
        "learning_outcome": lo,
        "supported_level": lo["supported_level"],
        "claimed_level": lo["claimed_level"],
        "honest_level": lo["honest_level"],
        "overclaim": lo["overclaim"],
        "completeness": {
            "route_steps": len(ROUTE_STEPS) - len(missing_route),
            "route_total": len(ROUTE_STEPS),
            "scenes_with_lo": sum(
                1 for s in scenes if s.get("learning_purpose")),
            "scenes_total": len(scenes),
            "question_types": sum(
                1 for t in ("herkenning", "redenering",
                            "transfer")
                if assessment.get(t)),
        },
    }


__all__ = ["Design", "choose_design", "self_concept", "pitch_for",
           "didactic_check", "didactic_report",
           "teacher_review", "student_check",
           "learning_outcome", "outcome_gate", "math_check",
           "interaction_check",
           "LO_LEVELS", "ROUTE_STEPS", "LO_SCENE_FIELDS",
           "MODE_DEMONSTRATIE", "MODE_ONTDEKKING", "MODE_BEGELEID",
           "MODE_TOEPASSING", "THEORY_RULES", "SCAFFOLD_STAGES",
           "peak_text_load", "didactic_score", "_DESIGNS"]
