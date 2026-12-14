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


def _didactics(goal: str, arc: list[str], interactions: list[str],
               audience: str = "vmbo/havo onderbouw", *,
               modes=None, scenes=None, misconceptions=None,
               student_role: str = "", conclusion: str = "",
               checks=None) -> dict:
    """Didactische metadata — presenter + validatiebron.

    Didactische ontwerplaag (WP-09): naast goal/arc/interactions/
    audience structureert dit werkvormen (``modes``), scènerollen
    (``scenes``), gekende misconcepties, de rol van de leerling en
    de afsluitende ``conclusion``. ``didactic_check`` leest deze
    velden en scheidt harde fouten van kwaliteitswaarschuwingen.
    """
    return {"goal": goal, "arc": arc, "interactions": interactions,
            "audience": audience,
            "modes": list(modes or []),
            "scenes": [dict(s) for s in (scenes or [])],
            "misconceptions": list(misconceptions or []),
            "student_role": student_role or "",
            "conclusion": conclusion or "",
            "checks": dict(checks or {})}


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
    modes = set(did.get("modes") or [])
    if not editable:
        if modes & {MODE_ONTDEKKING, MODE_BEGELEID, MODE_TOEPASSING}:
            warnings.append(
                "werkvorm vereist interactie maar er zijn geen "
                "bewerkbare parameters")
        else:
            warnings.append("geen student-interactie (alleen "
                            "demonstratie)")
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
    return rep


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
    # goal-first boog: driehoek → c²-contour → a²/b² opvulling →
    # vergelijking → formules
    timeline = [
        {"at_ms": 0, "action": "show", "target": "tri"},
        {"at_ms": 0, "action": "show", "target": "side_a"},
        {"at_ms": 0, "action": "show", "target": "side_b"},
        {"at_ms": 0, "action": "show", "target": "side_c"},
        {"at_ms": 1200, "action": "show", "target": "sq_c"},
        {"at_ms": 2400, "action": "show", "target": "sq_a"},
        {"at_ms": 2400, "action": "show", "target": "sq_b"},
        {"at_ms": 3600, "action": "highlight", "target": "sq_a"},
        {"at_ms": 4200, "action": "highlight", "target": "sq_b"},
        {"at_ms": 4800, "action": "highlight", "target": "sq_c"},
        {"at_ms": 5400, "action": "show", "target": "lab_a"},
        {"at_ms": 5400, "action": "show", "target": "lab_b"},
        {"at_ms": 5400, "action": "show", "target": "lab_c"},
        {"at_ms": 5400, "action": "show", "target": "area_a"},
        {"at_ms": 5400, "action": "show", "target": "area_b"},
        {"at_ms": 5400, "action": "show", "target": "area_c"},
        {"at_ms": 6600, "action": "show", "target": "formula"},
        {"at_ms": 7800, "action": "highlight", "target": "formula"},
        {"at_ms": 7800, "action": "highlight", "target": "sq_c"},
    ]
    base["timeline"] = timeline
    base["duration_ms"] = 9000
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
                 "role": "probleemintroductie"},
                {"title": "Vierkanten", "at_ms": 1200,
                 "role": "visuele verkenning"},
                {"title": "Oppervlaktevergelijking", "at_ms": 3600,
                 "role": "evidentie voor de stelling"},
                {"title": "Formule", "at_ms": 6600,
                 "role": "conclusie"}],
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
            checks={"interactive_params": 2, "conclusion": True}),
        math_extra={"variant": "area_proof"})


def _pythagoras_klassiek(a: float = 5, b: float = 12) -> dict:
    """De proven klassieker (ANIMATION-05) als eigen design —
    bruikbaar als variant naast het oppervlakte-bewijs."""
    base = mag._pythagoras_spec(a=a, b=b)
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
             "role": "probleemintroductie"},
            {"title": "Vierkanten", "at_ms": 1500,
                 "role": "visuele verkenning"},
            {"title": "Relatie a²+b²=c²", "at_ms": 4500,
             "role": "evidentie"},
            {"title": "Formule", "at_ms": 6000,
             "role": "conclusie"}],
        misconceptions=[
            "a + b = c in plaats van a² + b² = c²",
            "c als vrije parameter i.p.v. afgeleid"],
        student_role="De zijden zelf instellen en het verband "
                     "tussen zijden en vierkanten observeren.",
        conclusion="Voor elke rechthoekige driehoek met "
                   "rechthoekszijden a en b en schuine zijde c "
                   "geldt a² + b² = c².",
        checks={"interactive_params": 2, "conclusion": True})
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
    """Gelijkvormige driehoeken — referentieontwerp WP-09.

    Scènes: A intro twee driehoeken · B gelijke hoeken ·
    C schaalfactor k · D verhoudingen · E ontbrekende factor
    zelf vinden · F conclusie. Overeenkomstige zijden delen
    per paar dezelfde kleur; de opdracht gebruikt ``miss`` → 0
    als feedback."""
    p_f, q_f, k_f = float(p), float(q), float(k)
    if not (0.3 <= k_f <= 1.0 and 2 <= p_f <= 15 and 2 <= q_f <= 15):
        raise mag.AnimationSpecError(
            "geldig bereik: 0.3 ≤ k ≤ 1, 2 ≤ p,q ≤ 15")
    p_n, q_n = mag._pyth_num(p_f), mag._pyth_num(q_f)
    k_n = mag._pyth_num(k_f)
    # Overeenkomstige zijden per paar dezelfde kleur:
    # a-paar (rechthoekszijden verticaal) blauw, b-paar
    # (horizontal) violet, c-paar (schuine) amber.
    C_A, C_B, C_C = "#38bdf8", "#a78bfa", "#fbbf24"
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
    # Overeenkomstige zijden per paar dezelfde kleur — de
    # correspondentie is direct leesbaar.
    _seg_colors = {"big_a": C_A, "sml_a": C_A,
                   "big_b": C_B, "sml_b": C_B,
                   "big_c": C_C, "sml_c": C_C}
    for e in ents:
        col = _seg_colors.get(e["id"])
        if col:
            e["style"]["color"] = col
    # Scène B — hoekpunten A,B,C ↔ A′,B′,C′, zelfde kleur per
    # overeenkomstig punt
    ents += [
        mag._label("vA", "A", "{-1.6}", "{p+0.7}"),
        mag._label("vB", "B", "{q+0.7}", "{-0.9}"),
        mag._label("vC", "C", "{-1.4}", "{-1.0}"),
        mag._label("vAp", "A′", "{q+3.4}", "{k*p+0.7}"),
        mag._label("vBp", "B′", "{q+5+k*q+0.7}", "{-0.9}"),
        mag._label("vCp", "C′", "{q+3.4}", "{-1.0}"),
        mag._label("eq_ang", "∠A = ∠A′, ∠B = ∠B′, ∠C = ∠C′",
                   "{q/2}", "{-3.4}", kind="formula"),
    ]
    # Scène D — zijdenlengtes + verhoudingen
    ents += [
        mag._label("len_a", "a = {p}", "{-3.4}", "{p/2}",
                   kind="formula"),
        mag._label("len_ap", "a′ = {k*p}", "{q+1.4}", "{k*p/2}",
                   kind="formula"),
        mag._label("len_b", "b = {q}", "{q/2}", "{-2.2}",
                   kind="formula"),
        mag._label("len_bp", "b′ = {k*q}", "{q+5+k*q/2}",
                   "{-2.2}", kind="formula"),
        mag._label("len_c", "c = {sqrt(p*p+q*q)}",
                   "{q/2+1.6}", "{p/2+1.2}", kind="formula"),
        mag._label("len_cp", "c′ = {k*sqrt(p*p+q*q)}",
                   "{q+5+k*q/2+1.4}", "{k*p/2+1.0}",
                   kind="formula"),
        mag._label("r_a", "a′/a = {k}", "{q*0.2}", "{-4.6}",
                   kind="formula"),
        mag._label("r_b", "b′/b = {k}", "{q*0.5}", "{-4.6}",
                   kind="formula"),
        mag._label("r_c", "c′/c = {k}", "{q*0.8}", "{-4.6}",
                   kind="formula"),
    ]
    # Scène E — opdracht: vind k zodat b′ de gevraagde lengte heeft
    # target = 0.55·q (afgeleid), miss = |k·q − target| → 0
    ents += [
        mag._label("opd", "Opdracht: sleep k tot de kleine "
                   "basislengte b′ = {target} wordt",
                   "{q+5+k*q/2}", "{k*p+3.2}"),
        mag._label("miss", "afwijking: {miss}",
                   "{q+2}", "{-6.4}", kind="formula"),
        mag._label("lab_big", "grote driehoek",
                   "{q/2}", "{p+2.6}"),
        mag._label("lab_small", "kleine driehoek",
                   "{q+5+k*q/2}", "{k*p+2.6}"),
        mag._label("formula",
                   "Gelijkvormig ⇔ gelijke hoeken én "
                   "overeenkomstige zijden verhouden als k",
                   "{q/2}", "{-8.2}", kind="formula"),
    ]
    timeline = [
        # A — intro: grote driehoek, dan de kleine ontstaat
        {"at_ms": 0, "action": "show", "target": "tri_big"},
        {"at_ms": 0, "action": "show", "target": "big_a"},
        {"at_ms": 0, "action": "show", "target": "big_b"},
        {"at_ms": 0, "action": "show", "target": "big_c"},
        {"at_ms": 900, "action": "show", "target": "lab_big"},
        {"at_ms": 1800, "action": "show", "target": "tri_small"},
        {"at_ms": 1800, "action": "show", "target": "sml_a"},
        {"at_ms": 1800, "action": "show", "target": "sml_b"},
        {"at_ms": 1800, "action": "show", "target": "sml_c"},
        {"at_ms": 2700, "action": "show", "target": "lab_small"},
        # B — gelijke hoeken + corresponderende punten
        {"at_ms": 3600, "action": "show", "target": "vA"},
        {"at_ms": 3600, "action": "show", "target": "vB"},
        {"at_ms": 3600, "action": "show", "target": "vC"},
        {"at_ms": 3900, "action": "show", "target": "vAp"},
        {"at_ms": 3900, "action": "show", "target": "vBp"},
        {"at_ms": 3900, "action": "show", "target": "vCp"},
        {"at_ms": 4800, "action": "show", "target": "eq_ang"},
        {"at_ms": 5700, "action": "highlight", "target": "tri_big"},
        {"at_ms": 5700, "action": "highlight", "target": "tri_small"},
        # C — schaalfactor
        {"at_ms": 6600, "action": "show", "target": "r_a"},
        {"at_ms": 6600, "action": "show", "target": "r_b"},
        {"at_ms": 6600, "action": "show", "target": "r_c"},
        # D — zijdenlengtes + verhoudingen live
        {"at_ms": 7800, "action": "show", "target": "len_a"},
        {"at_ms": 7800, "action": "show", "target": "len_ap"},
        {"at_ms": 8100, "action": "show", "target": "len_b"},
        {"at_ms": 8100, "action": "show", "target": "len_bp"},
        {"at_ms": 8400, "action": "show", "target": "len_c"},
        {"at_ms": 8400, "action": "show", "target": "len_cp"},
        # E — opdracht: miss → 0
        {"at_ms": 9600, "action": "show", "target": "opd"},
        {"at_ms": 9600, "action": "show", "target": "miss"},
        {"at_ms": 9600, "action": "highlight", "target": "sml_b"},
        # F — conclusie
        {"at_ms": 11400, "action": "show", "target": "formula"},
        {"at_ms": 12600, "action": "highlight", "target": "formula"},
    ]
    base = {
        "format": _FORMAT, "schema_version": _VERSION,
        "id": "anim_" + uuid.uuid4().hex,
        "title_key": "math_animation.gelijkvormig",
        "duration_ms": 14000, "loop": False,
        "scene": {
            "coordinate_system": {
                "xmin": -6, "xmax": 42, "ymin": -11, "ymax": 20},
            "parameters": {
                "k": {"min": 0.3, "max": 1.0, "value": k_n,
                      "step": 0.05},
                "p": {"min": 2, "max": 15, "value": p_n, "step": 0.5},
                "q": {"min": 2, "max": 15, "value": q_n, "step": 0.5},
                # afgeleid — niet bewerkbaar
                "target": {"min": 0, "max": 15, "value": 0.55 * q_n,
                           "step": 0.05, "expr": "0.55*q"},
                "miss": {"min": 0, "max": 15, "value": abs(k_n * q_n
                           - 0.55 * q_n), "step": 0.01,
                         "expr": "abs(k*q-target)"},
            },
            "entities": ents,
        },
        "timeline": timeline,
        "math": {"topic": "gelijkvormig", "k": k_n, "p": p_n,
                 "q": q_n, "identity": "a′/a = b′/b = c′/c = k"},
    }
    return _spec(
        base, design="gelijkvormig_driehoeken",
        topic_nl="gelijkvormige driehoeken",
        didactics=_didactics(
            "Ontdekken dat gelijkvormige driehoeken gelijke "
            "hoeken hebben en dat álle overeenkomstige zijden "
            "met dezelfde factor k schalen.",
            ["A · twee driehoeken naast elkaar",
             "B · gelijke hoeken en correspondente punten",
             "C · schaalfactor k",
             "D · zijdenlengtes en verhoudingen = k",
             "E · opdracht: ontbrekende factor zelf vinden",
             "F · definitie van gelijkvormigheid"],
            ["sleep k, p of q — beide driehoeken, labels en "
             "verhoudingen herberekenen live",
             "sleep k tot 'afwijking' bij de opdracht 0 wordt",
             "verbeter de driehoeken en controleer of de "
             "verhoudingen gelijk blijven"],
            audience="havo 3 / vmbo-t",
            modes=[MODE_DEMONSTRATIE, MODE_ONTDEKKING,
                   MODE_BEGELEID, MODE_TOEPASSING],
            scenes=[
                {"title": "Introductie", "phase": "A", "at_ms": 0,
                 "role": "twee driehoeken visueel introduceren"},
                {"title": "Gelijke hoeken", "phase": "B", "at_ms": 3600,
                 "role": "overeenkomstige hoeken en punten "
                         "herkenbaar maken"},
                {"title": "Schaalfactor", "phase": "C", "at_ms": 6600,
                 "role": "k als enige vrijheidsparameter"},
                {"title": "Verhoudingen", "phase": "D", "at_ms": 7800,
                 "role": "a′/a = b′/b = c′/c = k aantonen"},
                {"title": "Zelf toepassen", "phase": "E", "at_ms": 9600,
                 "role": "opdracht: miss → 0 door k te "
                         "instellen"},
                {"title": "Conclusie", "phase": "F", "at_ms": 11400,
                 "role": "definitie van gelijkvormigheid "
                         "vastleggen"}],
            misconceptions=[
                "alleen de langste zijde bepaalt de vorm — "
                "leerlingen moeten álle zijden controleren",
                "'verkleinen' wordt als 'korter maken' gezien "
                "i.p.v. uniform schalen",
                "de verhouding k wordt verward met een verschil "
                "of procentuele AFRONDING"],
            student_role="Voorspellen hoe de kleine driehoek "
                         "verandert als k verandert; bij de "
                         "opdracht k zelf instellen tot de "
                         "afwijking 0 is; verhoudingen in een "
                         "eigen driehoek nakijken.",
            conclusion="Twee driehoeken zijn gelijkvormig "
                       "⇔ overeenkomstige hoeken gelijk zijn "
                       "én overeenkomstige zijden dezelfde "
                       "verhouding k hebben.",
            checks={"interactive_params": 3,
                    "derived_params": 2, "conclusion": True}),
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
    ]
    timeline = [
        {"at_ms": 0, "action": "show", "target": "rect"},
        {"at_ms": 0, "action": "show", "target": "side_w"},
        {"at_ms": 0, "action": "show", "target": "side_h"},
        {"at_ms": 2000, "action": "show", "target": "lab_w"},
        {"at_ms": 2000, "action": "show", "target": "lab_h"},
        {"at_ms": 3200, "action": "show", "target": "area"},
        {"at_ms": 3200, "action": "show", "target": "per"},
        {"at_ms": 4800, "action": "show", "target": "lesson"},
        {"at_ms": 6000, "action": "highlight", "target": "area"},
        {"at_ms": 6000, "action": "highlight", "target": "rect"},
    ]
    base = {
        "format": _FORMAT, "schema_version": _VERSION,
        "id": "anim_" + uuid.uuid4().hex,
        "title_key": "math_animation.oppervlakte_rechthoek",
        "duration_ms": 7500, "loop": False,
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
                 "role": "probleemintroductie"},
                {"title": "Groei meten", "at_ms": 3200,
                 "role": "kwadratisch vs. lineair interviewing"},
                {"title": "Regel eenproeven", "at_ms": 4800,
                 "role": "eigen voorbeelden nakijken"}],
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
            checks={"interactive_params": 2, "conclusion": True}),
        math_extra={"variant": "area_vs_perimeter"})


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
]

# Self-idea pool: ALGEBEEL bruikbare, breed-inzetbare ontwerpen.
_SELF_IDEA_POOL = ["pythagoras_areas", "gelijkvormig_driehoeken",
                   "oppervlakte_vs_omtrek"]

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


__all__ = ["Design", "choose_design", "self_concept", "pitch_for",
           "didactic_check", "didactic_report",
           "MODE_DEMONSTRATIE", "MODE_ONTDEKKING", "MODE_BEGELEID",
           "MODE_TOEPASSING", "_DESIGNS"]
