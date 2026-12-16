"""ANIMATION_08A — creative generation & design-diversity tests."""
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from core import math_animation_gen as mag  # noqa: E402
from core import math_animation_designs as designs  # noqa: E402
from core.math_animation import validate_or_raise  # noqa: E402


@pytest.fixture(autouse=True)
def _reset():
    designs.reset_variants()
    designs.self_concept._counter = 0
    yield
    designs.reset_variants()


# -- self-idea: 'bedenk zelf' zonder onderwerp -------------------------

def test_self_idea_builds_without_topic():
    b = mag.build_animation(
        "Bedenk zelf een animatie over iets wiskundigs.", allow_ai=False)
    assert b.spec["math"].get("design") in {
        "pythagoras_klassiek", "pythagoras_areas",
        "gelijkvormig_driehoeken", "oppervlakte_vs_omtrek"}
    # preview pitch aanwezig (didactisch, geen kale stats)
    text = mag.preview_text(b)
    assert "Leerdoel:" in text and "Verloop:" in text


def test_self_idea_no_clarify_question():
    """Zonder topic mag het NIET bij de clarify-vraag belanden."""
    b = mag.build_animation(
        "Verzin een animatie — jij mag iets kiezen.", allow_ai=False)
    assert b.spec["scene"]["entities"]


def test_self_idea_grade_context():
    b = mag.build_animation(
        "Bedenk zelf een animatie voor havo 3.", allow_ai=False)
    assert b.spec["math"].get("design") in {
        "gelijkvormig_driehoeken", "pythagoras_areas",
        "pythagoras_klassiek"}


def test_self_idea_rotates():
    """Opeenvolgende 'bedenk zelf' zonder context → verschillende
    concepten (echte variatie, geen kopie)."""
    got = set()
    for _ in range(4):
        b = mag.build_animation(
            "Bedenk zelf een animatie.", allow_ai=False)
        got.add(b.spec["math"].get("design"))
    assert len(got) >= 2


# -- topic routing + variatie ------------------------------------------

def test_pythagoras_two_distinct_designs():
    """>1 inhoudelijk andere Pythagoras-benaderingen."""
    designs.reset_variants()
    a = mag.build_animation(
        "Maak een animatie over de stelling van Pythagoras.",
        allow_ai=False)
    designs.reset_variants()
    b = mag.build_animation(
        "Maak een andere animatie over de stelling van Pythagoras.",
        allow_ai=False)
    da, db = a.spec["math"]["design"], b.spec["math"]["design"]
    assert da != db
    # structureel verschillend: timeline-volgorde en entity-stijlen
    assert a.spec["timeline"] != b.spec["timeline"]


def test_gelijkvormig_topic_routes():
    b = mag.build_animation(
        "Maak een animatie over gelijkvormige driehoeken.",
        allow_ai=False)
    assert b.spec["math"]["design"] == "gelijkvormig_driehoeken"
    params = b.spec["scene"]["parameters"]
    assert "k" in params  # de scale-factor is interactief


def test_oppervlakte_topic_routes():
    b = mag.build_animation(
        "Maak een animatie over de oppervlakte van een rechthoek.",
        allow_ai=False)
    assert b.spec["math"]["design"] == "oppervlakte_vs_omtrek"
    # afgeleide parameters kloppen: area=w*h, per=2(w+h)
    p = b.spec["scene"]["parameters"]
    assert abs(p["area"]["value"] - p["w"]["value"] * p["h"]["value"]) < 1e-6
    assert abs(p["per"]["value"] -
               2 * (p["w"]["value"] + p["h"]["value"])) < 1e-6


def test_all_design_specs_validate():
    for d in designs._DESIGNS:
        spec = d.builder()
        assert validate_or_raise(spec) == spec or True
        assert spec["format"] == mag.FORMAT


# -- WP-09: didactische ontwerplaag ------------------------------------

def test_didactic_check_clean_for_all_designs():
    """Elke catalogus-design moet didactisch schoon scoren —
    geen errors, hooguit warnings."""
    for d in designs._DESIGNS:
        rep = designs.didactic_check(d.builder())
        assert rep["ok"], (d.key, rep["errors"])
        assert not rep["errors"], (d.key, rep["errors"])


def test_didactic_check_flags_incomplete():
    """Een spec zonder doel/conclusie/interactie krijgt eerlijke
    waarschuwingen — nooit 'volledig didactisch' claimen."""
    weak = {"format": mag.FORMAT, "scene": {"entities": [],
            "parameters": {}}, "timeline": [],
            "didactics": {}}
    rep = designs.didactic_check(weak)
    assert not rep["ok"]
    assert any("leerdoel" in e for e in rep["errors"])
    spec = mag._pythagoras_spec()
    spec["didactics"] = {}  # doel én conclude weghalen
    rep2 = designs.didactic_check(spec)
    assert rep2["warnings"], "verwachtswaarschuwingen"


def test_gelijkvormig_reference_scenes():
    """Referentieontwerp: zes didactische scènes A–F, 
    'miss'→0, overeenkomstige zijden in paarkleuren."""
    b = mag.build_animation(
        "Maak een animatie over gelijkvormige driehoeken.",
        allow_ai=False)
    spec = b.spec
    did = spec["didactics"]
    assert len(did["scenes"]) == 6
    phases = [s.get("phase") for s in did["scenes"]]
    assert phases == ["A", "B", "C", "D", "E", "F"]
    assert did["conclusion"]
    assert set(did["modes"]) >= {
        designs.MODE_DEMONSTRATIE, designs.MODE_ONTDEKKING,
        designs.MODE_TOEPASSING}
    params = spec["scene"]["parameters"]
    assert "miss" in params and "target" in params
    # miss is afgeleid (expr) — niet bewerkbaar
    assert "expr" in params["miss"]
    # timeline kent scène-overgangen (minstens 6 tijdstippen)
    times = sorted({e["at_ms"] for e in spec["timeline"]})
    assert len(times) >= 10
    # preview pitch toont de nieuwe didactische lagen
    text = mag.preview_text(b)
    # WP-19: pitch toont Leerbelofte (leerlingentaal) i.p.v.
    # de oude "Leerlingen:"-regel.
    for needle in ("Werkvorm:", "Scènes:", "Leerbelofte",
                   "Conclusie:"):
        assert needle in text, needle


def test_no_composite_bindings_in_label_text():
    """WP-11 regressie: tekst-interpolatie accepteert alleen
    ``{param}``-namen — ``{k*p}`` of ``{sqrt(..)}`` in een
    label-expression zou literal rendered worden. Elke
    design-spec moet alleen naambindings in tekst bevatten."""
    import re
    name_only = re.compile(r"^\{[A-Za-z][A-Za-z0-9_]*\}$")
    for d in designs._DESIGNS:
        spec = d.builder()
        for e in spec["scene"]["entities"]:
            ex = e.get("expression") or ""
            for m in re.finditer(r"\{([^{}]+)\}", ex):
                inner = m.group(1)
                # tekst-bindingen ({naam} in 'a = {a}') moeten
                # exacte param-namen zijn; numerieke
                # whole-bindings ({p+2}) komen alleen in
                # position/points voor, niet in expression.
                assert name_only.match("{" + inner + "}"), (
                    d.key, e["id"], inner)


def test_gelijkvormig_wp11_polish():
    """Denk-pauze, hoek-markeringen en scene-marks (WP-12:
    think2/eq_ang/lab_* zijn bij de visual-first rewrite
    verwijderd als tekstreductie)."""
    b = mag.build_animation(
        "Maak een animatie over gelijkvormige driehoeken.",
        allow_ai=False)
    spec = b.spec
    ids = {e["id"] for e in spec["scene"]["entities"]}
    assert "think1" in ids
    assert "think2" not in ids and "eq_ang" not in ids
    tl = {e["target"]: e["at_ms"] for e in spec["timeline"]
          if e["action"] == "show"}
    assert tl["think1"] < tl["ratio_all"] < tl["opd"] \
        < tl["formula"]
    # hoek-markeringen: rechthoek-vierkanten + boog-segmenten
    assert "sqC" in ids and "sqCp" in ids
    assert {"arcA1", "arcA2", "arcA3", "arcB1", "arcB2",
            "arcB3", "arcAp1", "arcAp2", "arcAp3",
            "arcBp1", "arcBp2", "arcBp3"} <= ids
    # afgeleide waarden kloppen (k=0.6,p=6,q=8 defaults bij
    # builder(); via request-message kunnen params afwijken —
    # hier de spec-parameters direct checken)
    prm = spec["scene"]["parameters"]
    k, p, q = prm["k"]["value"], prm["p"]["value"], prm["q"]["value"]
    assert abs(prm["ap"]["value"] - k * p) < 1e-6
    assert abs(prm["bp"]["value"] - k * q) < 1e-6
    import math as _m
    assert abs(prm["c_big"]["value"] - _m.hypot(p, q)) < 0.02
    assert abs(prm["c_sml"]["value"] - k * _m.hypot(p, q)) < 0.02
    # scene-marks dekken de nieuwe timeline
    marks = [s["at_ms"] for s in spec["didactics"]["scenes"]]
    assert marks == sorted(marks) and marks[0] == 0


def test_wp12_real_motion_all_designs():
    """WP-12: elke catalogus-design moet échte doorlopende
    beweging bevatten — @param:- of entity-tweens met
    duration_ms — en de didactische check mag geen
    slideshow-waarschuwing geven."""
    for d in designs._DESIGNS:
        spec = d.builder()
        motion = [e for e in spec["timeline"]
                  if isinstance(e, dict)
                  and (e.get("duration_ms") or 0) > 0
                  and (str(e.get("target") or "")
                       .startswith("@param:")
                       or e.get("action") in
                       {"move", "morph", "set", "camera"})]
        assert motion, f"{d.key}: geen doorlopende beweging"
        rep = designs.didactic_check(spec)
        assert not any("beweging" in w for w in rep["warnings"]), (
            d.key, rep["warnings"])
        # tweens moeten binnen duration vallen (validator dekt
        # dit, maar expliciet voor de sweep-events)
        dur = spec["duration_ms"]
        for e in motion:
            assert e["at_ms"] + e["duration_ms"] <= dur


def test_wp12_gelijkvormig_k_sweep():
    """De k-sweeps zijn het visuele hoofdmoment: krimpen
    (0.6→0.35) dan groeien (→0.92), parámetros blijven
    gebonden."""
    b = mag.build_animation(
        "Maak een animatie over gelijkvormige driehoeken.",
        allow_ai=False)
    sweeps = [e for e in b.spec["timeline"]
              if e.get("target") == "@param:k"]
    assert len(sweeps) == 3
    assert all(e["action"] == "set" and e["duration_ms"] > 0
               and e.get("interpolation") for e in sweeps)
    vals = [e["to"]["value"] for e in sweeps]
    assert vals[0] < 0.6 < vals[1]
    # de laatste sweep keert terug naar "@user" — playback mag de
    # gebruiker-parameter nooit overschrijven
    assert vals[2] == "@user"
    # -definitie: k moet fegbaar genoeg zijn voor
    # vloeiende tweens (geen grove step-snap)
    assert b.spec["scene"]["parameters"]["k"]["step"] <= 0.02


def test_wp12_didactic_check_slideshow_and_text():
    """Slideshow-specs (alleen show/hide) en tekstmuren
    krijgen expliciete waarschuwingen."""
    fake = {
        "scene": {"entities": [
            {"id": "a", "type": "label", "expression": "x"}],
            "parameters": {}},
        "timeline": [
            {"at_ms": 0, "action": "show", "target": "a"},
            {"at_ms": 500, "action": "hide", "target": "a"}],
        "didactics": {"goal": "g"}}
    warns = designs.didactic_check(fake)["warnings"]
    assert any("beweging" in w for w in warns)
    # tekstmuur: >20 tekstobjecten of >600 tekens → warning
    many = {"scene": {"entities": [
        {"id": f"l{i}", "type": "label",
         "expression": "x" * 60} for i in range(15)],
        "parameters": {}},
        "timeline": [{"at_ms": 0, "action": "show",
                      "target": "l0"},
                     {"at_ms": 100, "action": "set",
                      "target": "l0", "duration_ms": 100,
                      "to": {"position": {"x": 1}}}],
        "didactics": {"goal": "g"}}
    warns2 = designs.didactic_check(many)["warnings"]
    assert any("tekstdichtheid" in w or "tekstobjecten" in w
               for w in warns2)


def test_topic_faithfulness_explicit_unknown():
    """WP-09 onderwerpstrouw: 'bedenk zelf … over functies' mag
    NIET een willekeurig ander onderwerp opleveren — zonder
    AI/faalt het eerlijk met clarify."""
    from core.math_animation_gen import AnimationSpecError
    # NB: 'lineaire functies' is sinds WP-15 wél een catalogus-
    # design; hier wordt een nog-ondersteundloos topic gebruikt.
    with pytest.raises(AnimationSpecError):
        mag.build_animation(
            "Bedenk zelf een animatie over differentiaalvergelijkingen.",
            allow_ai=False)
    # …en zonder self-idea idem: een onbekend topic mag niet op
    # een willekeurige design matchen
    with pytest.raises(AnimationSpecError):
        mag.build_animation(
            "Maak een animatie over de tekens van regenboog-")
        #-topic dat nergens op slaat


# -- 'preview' zonder flow → geen provider-loze tekst -------------------

def test_bare_preview_regex_only_exact():
    from apps.marwanai_web.chat_engine import ChatEngine
    rx = ChatEngine._BARE_PREVIEW_RE
    assert rx.match("preview")
    assert rx.match("  Afspelen!  ")
    assert not rx.match("preview de grafiek van x")
    assert not rx.match("kun je een preview maken")


# ------------------------------------------------------------------
# WP-20 — adversarial didactic tests: de gates moeten Zwakke
# animaties herkennen, niet alleen volledige specs compliments
# geven.
# ------------------------------------------------------------------

def _lineair_spec():
    return designs._BY_KEY["functie_lineair"].builder()


def test_adversarial_text_overload_detected():
    """Veel tekst, weinig inzicht → piek-load + score-daling."""
    spec = _lineair_spec()
    ents = spec["scene"]["entities"]
    for i in range(14):
        ents.append({"id": f"spam{i}", "type": "label",
                     "expression": "Lange overbodige tekst die "
                                   "niets toevoegt aan de wiskunde",
                     "position": {"x": 0, "y": 0},
                     "visible": True})
    load = designs.peak_text_load(spec)
    assert load["peak_entities"] > 15
    rep = designs.didactic_report(spec)
    assert any("tekst" in w or "piek" in w for w in rep["warnings"])
    score = designs.didactic_score(spec)
    assert score["score"] < 100


def test_adversarial_missing_transfer_becomes_overclaim():
    """Transfer-vraag weghalen → claim 'toepassen' is suddenly
    een hard overclaim-fout (de spec ondersteunt het niet meer)."""
    spec = _lineair_spec()
    spec["didactics"]["assessment"]["transfer"] = []
    og = designs.outcome_gate(spec)
    assert not og["ok"]
    assert any("overclaim" in e for e in og["errors"])


def test_adversarial_scenes_without_learning_function():
    """Scènes zonder leerfunctie → expliciete warning."""
    spec = _lineair_spec()
    for s in spec["didactics"]["scenes"]:
        s.pop("learning_purpose", None)
        s.pop("takeaway", None)
    og = designs.outcome_gate(spec)
    assert any("zonder leerfunctie" in w for w in og["warnings"])
    assert any("takeaway" in w for w in og["warnings"])


def test_adversarial_missing_outcome_hard_error():
    """Zonder learning_outcome is er geen doelcontract →
    hard error, geen warning."""
    spec = _lineair_spec()
    spec["didactics"].pop("outcome")
    og = designs.outcome_gate(spec)
    assert not og["ok"]
    assert any("learning_outcome" in e for e in og["errors"])


def test_adversarial_wrong_conclusion_flagged():
    """Conclusie die niet uit de route volgt → warning."""
    spec = _lineair_spec()
    spec["didactics"]["conclusion"] = (
        "De Sahara is de grootste woestijn ter wereld.")
    og = designs.outcome_gate(spec)
    assert any("conclusie" in w and "route" in w
               for w in og["warnings"])


def test_adversarial_slideshow_not_animation():
    """Alleen show/hide → geen beweging → didactische
    waarschuwing +-supported_level kan 'toepassen' niet zijn."""
    spec = _lineair_spec()
    for e in spec["timeline"]:
        e.pop("duration_ms", None)
        if e.get("action") in {"set", "morph", "move", "camera"}:
            e["action"] = "show" if e.get("target") else "hide"
    rep = designs.didactic_check(spec)
    assert any("beweging" in w or "slideshow" in w
               for w in rep["warnings"])


def test_adversarial_rich_metadata_weak_visuals():
    """Uitstekende metadata maar geen visuele promenade →
    docente-beoordeling moet visuele sectie laten zakken,
    niet alles op 100 houden."""
    spec = _lineair_spec()
    # behoud didactics maar strip ALLE entities → visueel leeg
    spec["scene"]["entities"] = []
    spec["timeline"] = [{"at_ms": 0, "action": "show",
                         "target": "@param:a"}]
    trev = designs.teacher_review(spec)
    assert trev["total"] < 100
    rep = designs.didactic_report(spec)
    assert rep["errors"]  # geen entities → hard error


def test_adversarial_student_check_transfer_present():
    """Elke catalogus-spec heeft een echte transfervraag met
    nieuwe getallen — niet alleen herhaling van de animatie."""
    for key, dd in designs._BY_KEY.items():
        spec = dd.builder()
        sc = designs.student_check(spec)
        transfer = [q for q in sc["vragen"]
                    if q.get("type") == "transfer"
                    or "transfer" in str(
                        q.get("learning_outcome_id", ""))]
        assert transfer, f"{key}: geen transfervraag"
        q = transfer[0]
        for fld in ("expected_understanding",
                    "common_wrong_answer", "feedback",
                    "learning_outcome_id"):
            assert q.get(fld), f"{key}: transfer mist {fld}"


# ------------------------------------------------------------------
# WP-21 — semantic mathematical correctness gate
# ------------------------------------------------------------------

def _add_label(spec, eid, text):
    spec["scene"]["entities"].append(
        {"id": eid, "type": "label", "expression": text,
         "position": {"x": 0, "y": 0}, "visible": True})
    # timeline moet niet-afnemende at_ms behouden — de claim-
    # check leest alleen entity-expressies, dus een late
    # show is voldoende.
    last = max((e.get("at_ms", 0) for e in spec["timeline"]
                if isinstance(e, dict)), default=0)
    spec["timeline"].append(
        {"at_ms": min(last, spec["duration_ms"]),
         "action": "show", "target": eid})
    return spec


def test_math_check_catalog_specs_clean():
    """Alle catalogus-designs: 0 errors, proven > 0."""
    for key, dd in designs._BY_KEY.items():
        mc = designs.math_check(dd.builder())
        assert mc["ok"], f"{key}: {mc['errors']}"
        assert mc["proven"], f"{key}: niets nagerekend"
        assert mc["unverifiable"], f"{key}: geen honestieve"
        "onverifiable-classificatie"


def test_math_wrong_numeric_claim_detected():
    """'= 1/4 + 1/4 = 2/8' is fout (0.5 ≠ 0.25) → hard error."""
    spec = _lineair_spec()
    _add_label(spec, "bad", "1/4 + 1/4 = 2/8")
    spec = __import__("core.math_animation",
                      fromlist=["x"]).validate_or_raise(spec)
    mc = designs.math_check(spec)
    assert not mc["ok"]
    assert any("vergelijking" in e for e in mc["errors"])
    og = designs.outcome_gate(spec)
    assert not og["ok"]


def test_math_correct_numeric_claim_proven():
    """'= 25 + 144 = 169' klopt → proven, geen error."""
    spec = _lineair_spec()
    _add_label(spec, "ok1", "25 + 144 = 169")
    spec = __import__("core.math_animation",
                      fromlist=["x"]).validate_or_raise(spec)
    mc = designs.math_check(spec)
    assert mc["ok"]
    assert any("169" in p for p in mc["proven"])


def test_math_symbolic_claim_unverifiable_not_error():
    """'y = ax + b' bevat letters → unverifiable, GEEN error —
    de gate claimt nooit te bewijzen wat hij niet kan."""
    spec = _lineair_spec()
    _add_label(spec, "sym", "y = ax + b")
    spec = __import__("core.math_animation",
                      fromlist=["x"]).validate_or_raise(spec)
    mc = designs.math_check(spec)
    assert mc["ok"]
    assert any("sym" in u for u in mc["unverifiable"])


def test_math_broken_expr_detected():
    """expr die niet-eindig evalueert → hard error (de engine
    zou de parameter stil op de oude waarde houden)."""
    spec = _lineair_spec()
    spec["scene"]["parameters"]["dy"]["expr"] = "a/0 + b*0"
    spec = __import__("core.math_animation",
                      fromlist=["x"]).validate_or_raise(spec)
    mc = designs.math_check(spec)
    assert not mc["ok"]
    assert any("evalueert niet" in e or "convergeren" in e
               for e in mc["errors"])


def test_math_expr_cycle_detected():
    """Twee afgeleide parameters die elkaar refereren →
    non-convergentie of niet-eindige evaluatie → error."""
    spec = _lineair_spec()
    params = spec["scene"]["parameters"]
    params["p1"] = {"min": -10, "max": 10, "value": 0,
                    "step": 0.1, "expr": "p2 + 1"}
    params["p2"] = {"min": -10, "max": 10, "value": 0,
                    "step": 0.1, "expr": "p1 - 1"}
    spec = __import__("core.math_animation",
                      fromlist=["x"]).validate_or_raise(spec)
    mc = designs.math_check(spec)
    assert not mc["ok"]


def test_math_pythagoras_invariant_tamper():
    """math.c_squared manipuleren → probe detecteert."""
    spec = designs._BY_KEY["pythagoras_klassiek"].builder()
    spec["math"]["c_squared"] = 144  # fout: 25+144=169
    mc = designs.math_check(spec)
    assert not mc["ok"]
    assert any("vlakken" in e or "a²" in e for e in mc["errors"])


def test_math_area_invariant_tamper():
    """math.area ≠ w·h → probe detecteert."""
    spec = designs._BY_KEY["oppervlakte_vs_omtrek"].builder()
    spec["math"]["area"] = 999
    mc = designs.math_check(spec)
    assert not mc["ok"]
    assert any("O=w" in e or "math.area" in e
               for e in mc["errors"])


def test_math_param_math_mismatch():
    """math.a ≠ param a.value → cross-check detecteert."""
    spec = designs._BY_KEY["pythagoras_klassiek"].builder()
    spec["math"]["a"] = 7  # param a.value is 5
    mc = designs.math_check(spec)
    assert not mc["ok"]
    assert any("math.a" in e for e in mc["errors"])


def test_ai_spec_math_error_rejected():
    """Integratie: AI-spec met foutieve numerieke claim in een
    label wordt door outcome_gate→math_check geweigerd."""
    import json
    import sys as _s
    _s.path.insert(0, str(REPO))
    from tools.test_math_animation_gen import _spec_json
    spec = json.loads(_spec_json())
    spec["scene"]["entities"].append(
        {"id": "badclaim", "type": "label",
         "expression": "2 + 2 = 5",
         "position": {"x": 0, "y": 0}, "visible": True})
    spec["timeline"].append(
        {"at_ms": 3500, "action": "show", "target": "badclaim"})
    from core import math_animation_gen as _mag
    assert _mag.ai_animation_spec(
        "animatie", chat_fn=lambda *a, **kw: json.dumps(spec)
    ) is None


# ------------------------------------------------------------------
# WP-22 — advanced declarative interactions (drag/predict/choice)
# ------------------------------------------------------------------

def _gelijk_spec():
    return designs._BY_KEY["gelijkvormig_driehoeken"].builder()


def test_wp22_reference_has_all_three_types():
    """De referentie-animatie draagt drag + predict + choice met
    didactische metadata."""
    spec = _gelijk_spec()
    types = {i["type"] for i in spec["interactions"]}
    assert types == {"drag", "predict", "choice"}
    for it in spec["interactions"]:
        assert it.get("purpose"), f"{it['id']} mist purpose"
        assert it.get("expected_discovery") or it["type"] != "drag"
    ichk = designs.interaction_check(spec)
    assert ichk["ok"] and ichk["count"] == 3
    assert ichk["summary"] == {"drag": 1, "predict": 1,
                               "choice": 1, "construct": 0,
                               "class_question": 0}


def test_wp22_drag_targets_editable_param_and_entity():
    """Drag-target is een echte entity en param is bewerkbaar
    (geen expr) — de validator handhaaft dit."""
    spec = _gelijk_spec()
    drag = next(i for i in spec["interactions"]
                if i["type"] == "drag")
    ids = {e["id"] for e in spec["scene"]["entities"]}
    assert drag["target"] in ids
    assert "expr" not in spec["scene"]["parameters"][drag["param"]]
    # apex-entity is param-gebonden en wordt getoond
    apex = next(e for e in spec["scene"]["entities"]
                if e["id"] == "sml_apex")
    assert apex["position"]["y"] == "{k*p}"


def test_wp22_predict_requires_exactly_one_correct():
    """predict met 0 of 2 correcte keuzes → validatiefout."""
    from core.math_animation import (
        validate_animation_spec, AnimationIssue)
    spec = _gelijk_spec()
    pred = next(i for i in spec["interactions"]
                if i["type"] == "predict")
    # verwijder correct-vlaggen
    for c in pred["choices"]:
        c.pop("correct", None)
    issues = validate_animation_spec(spec)
    assert any("precies één correcte" in i.message
               for i in issues)
    # twee correct → ook fout
    spec2 = _gelijk_spec()
    pred2 = next(i for i in spec2["interactions"]
                 if i["type"] == "predict")
    pred2["choices"][1]["correct"] = True
    issues2 = validate_animation_spec(spec2)
    assert any("precies één correcte" in i.message
               for i in issues2)


def test_wp22_drag_rejects_derived_param():
    """Drag op een expr-parameter is ongeldig — afgeleide waarden
    zijn niet bewerkbaar."""
    spec = _gelijk_spec()
    drag = next(i for i in spec["interactions"]
                if i["type"] == "drag")
    drag["param"] = "ap"   # ap heeft expr 'k*p'
    from core.math_animation import validate_animation_spec
    issues = validate_animation_spec(spec)
    assert any("bewerkbare parameter" in i.message
               for i in issues)


def test_wp22_drag_rejects_unknown_entity():
    spec = _gelijk_spec()
    drag = next(i for i in spec["interactions"]
                if i["type"] == "drag")
    drag["target"] = "bestaat_niet"
    from core.math_animation import validate_animation_spec
    issues = validate_animation_spec(spec)
    assert any("bestaande entity" in i.message for i in issues)


def test_wp22_interaction_without_purpose_warns():
    """Interactie zonder purpose → didactische warning in de gate,
    geen silent."""
    spec = _gelijk_spec()
    spec["interactions"][0].pop("purpose")
    og = designs.outcome_gate(spec)
    assert any("purpose" in w for w in og["warnings"])


def test_wp22_choice_feedback_required_warns():
    """Keuzes zonder feedback → warning; foutieve antwoorden
    worden niet stilzwijgend geaccepteerd."""
    spec = _gelijk_spec()
    ch = next(i for i in spec["interactions"]
              if i["type"] == "choice")
    for c in ch["choices"]:
        c.pop("feedback", None)
    og = designs.outcome_gate(spec)
    assert any("feedback" in w for w in og["warnings"])


def test_wp22_effect_validates_params_and_seek():
    """set_param-effect op afgeleide param of ongeldige seek
    → validatiefout."""
    from core.math_animation import validate_animation_spec
    spec = _gelijk_spec()
    pred = next(i for i in spec["interactions"]
                if i["type"] == "predict")
    pred["choices"][0]["effect"] = {"set_param": {"ap": 5.0}}
    issues = validate_animation_spec(spec)
    assert any("afgeleid" in i.message or "bestaat niet"
               in i.message for i in issues)
    spec2 = _gelijk_spec()
    pred2 = next(i for i in spec2["interactions"]
                 if i["type"] == "predict")
    pred2["choices"][0]["effect"] = {"seek": 999999}
    issues2 = validate_animation_spec(spec2)
    assert any("seek" in i.path for i in issues2)


def test_wp22_spec_still_passes_all_gates():
    """De verrijkte referentie-spec blijft door alle WP-09..21
    gates — interacties zijn een aanvulling, geen omweg."""
    spec = _gelijk_spec()
    og = designs.outcome_gate(spec)
    assert og["ok"], og["errors"] + og["warnings"][:3]
    assert og["interactions"]["drag"] == 1
    dsc = designs.didactic_score(spec)
    assert dsc["score"] >= 90
    mc = designs.math_check(spec)
    assert mc["ok"]


def test_wp22_other_designs_unaffected():
    """Ontwerpen zonder interactions-veld blijven exact zoals
    voorheen — geen regressie in de catalogus. WP-23-designs
    (construct) zijn de enige uitzondering."""
    construct_keys = {"gelijkvormig_driehoeken",
                      "loodrechte_middellijn"}
    for key, dd in designs._BY_KEY.items():
        if key in construct_keys:
            continue
        spec = dd.builder()
        assert not spec.get("interactions"), key
        og = designs.outcome_gate(spec)
        assert og["ok"], f"{key}: {og['errors'][:2]}"


# ------------------------------------------------------------------
# WP-23 — interactive mathematical construction (construct)
# ------------------------------------------------------------------

def _middellijn_spec():
    return designs._BY_KEY["loodrechte_middellijn"].builder()


def test_wp23_reference_construct_spec():
    """De middellijn-referentie is een valide construct-interactie
    met 5 didactische stappen en constraints."""
    spec = _middellijn_spec()
    cx = spec["interactions"][0]
    assert cx["type"] == "construct"
    assert cx["at_ms"] == 4000
    steps = cx["steps"]
    assert [s["action"] for s in steps] == [
        "place_point", "place_point", "connect",
        "place_on", "place_point"]
    kinds = {s.get("check", {}).get("kind") for s in steps
             if s.get("check")}
    assert kinds == {"midpoint", "not_on_segment",
                     "perpendicular", "equidistant"}
    ichk = designs.interaction_check(spec)
    assert ichk["summary"]["construct"] == 1
    assert ichk["summary"]["predict"] == 1


def test_wp23b_visual_helpers_in_spec():
    """WP-23B: de referentie gebruikt de nieuwe visuele helpers —
    AM/MB-splitsing, doortrokken lijn, rechthoekmarkering,
    sleepbare meetpunten en een begrips-predict."""
    spec = _middellijn_spec()
    steps = spec["interactions"][0]["steps"]
    assert steps[0]["show_parts"] == "segAB"
    assert steps[2]["extend"] is True
    assert steps[2]["right_angle_at"] == "M"
    assert steps[2]["right_angle_with"] == "segAB"
    p, r = steps[3], steps[4]
    assert p["target"] == "full_seg_lijn"
    assert p["draggable"] is True and p["measure"] == ["A", "B"]
    assert r["draggable"] is True and r["measure"] == ["A", "B"]
    assert r["check"]["segment"] == "full_seg_lijn"
    pred = next(i for i in spec["interactions"]
                if i["type"] == "predict")
    assert pred["type"] == "predict" and pred["at_ms"] == 9500
    assert sum(1 for c in pred["choices"] if c["correct"]) == 1


def test_wp23b_extend_registers_full_segment_ref():
    """Zonder extend zou 'full_seg_lijn' een ongeldige target
    zijn — de validator moet de doortrokken lijn registreren."""
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    assert validate_animation_spec(spec) == []
    spec["interactions"][0]["steps"][2].pop("extend")
    issues = validate_animation_spec(spec)
    assert any("target" in i.path or "segment" in i.message
               for i in issues)


def test_wp23b_rejects_measure_on_connect():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0]["steps"][2]["measure"] = ["A", "B"]
    issues = validate_animation_spec(spec)
    assert any("measure" in i.path for i in issues)


def test_wp23b_rejects_draggable_on_connect():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0]["steps"][2]["draggable"] = True
    issues = validate_animation_spec(spec)
    assert any("draggable" in i.path for i in issues)


def test_wp23b_rejects_lone_right_angle():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0]["steps"][2].pop("right_angle_with")
    issues = validate_animation_spec(spec)
    assert any("right_angle" in i.path for i in issues)


def test_wp23b_rejects_right_angle_unknown_refs():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0]["steps"][2]["right_angle_at"] = "NG"
    spec["interactions"][0]["steps"][2]["right_angle_with"] = "segNG"
    issues = validate_animation_spec(spec)
    assert any("right_angle_at" in i.path for i in issues)
    assert any("right_angle_with" in i.path for i in issues)


def test_wp23b_rejects_show_parts_on_connect():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0]["steps"][2]["show_parts"] = "segAB"
    issues = validate_animation_spec(spec)
    assert any("show_parts" in i.path for i in issues)


def test_wp23_construct_passes_all_gates():
    spec = _middellijn_spec()
    og = designs.outcome_gate(spec)
    assert og["ok"], og["errors"] + og["warnings"][:3]
    assert og["honest_level"] in ("begrijpen", "toepassen")
    assert designs.math_check(spec)["ok"]


def test_wp23_construct_rejects_unknown_step_action():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0]["steps"][0]["action"] = "teleport"
    issues = validate_animation_spec(spec)
    assert any("action" in i.path for i in issues)


def test_wp23_construct_rejects_forward_reference():
    """Een check mag niet naar een LATER stadium verwijzen —
    de construeervolgorde is dwingend."""
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    # stap 0 (M) refereert aan Q — gedefinieerd in stap 1
    spec["interactions"][0]["steps"][0]["check"]["points"] = [
        "@new", "A", "Q"]
    issues = validate_animation_spec(spec)
    assert any("nog niet gedefinieerde" in i.message
               for i in issues)


def test_wp23_construct_rejects_bad_constraint_kind():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0]["steps"][2]["check"]["kind"] = \
        "voodoo"
    issues = validate_animation_spec(spec)
    assert any("constraint" in i.message for i in issues)


def test_wp23_construct_rejects_missing_instruction():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0]["steps"][1].pop("instruction")
    issues = validate_animation_spec(spec)
    assert any("instruction" in i.path for i in issues)


def test_wp23_construct_rejects_place_on_without_target():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0]["steps"][3].pop("target")
    issues = validate_animation_spec(spec)
    assert any("target" in i.path for i in issues)


def test_wp23_construct_rejects_unknown_segment_ref():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0]["steps"][3]["target"] = "segNG"
    issues = validate_animation_spec(spec)
    assert any("segment" in i.message for i in issues)


def test_wp23_construct_bounds_must_be_ordered():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0]["bounds"] = {
        "xmin": 5, "xmax": 1, "ymin": -9, "ymax": 9}
    issues = validate_animation_spec(spec)
    assert any("bounds" in i.path for i in issues)


def test_wp23_construct_requires_at_ms():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["interactions"][0].pop("at_ms")
    issues = validate_animation_spec(spec)
    assert any("at_ms" in i.path for i in issues)


def test_wp23_construct_no_check_warns():
    """Een constructie zonder enkele getoetste stap is didactisch
    ballast — warning in de gate."""
    spec = _middellijn_spec()
    for s in spec["interactions"][0]["steps"]:
        s.pop("check", None)
    og = designs.outcome_gate(spec)
    assert any("constraint" in w for w in og["warnings"])


def test_wp23_construct_counts_as_application_level():
    """drag/construct-interacties + transfervraag → 'toepassen'
    wordt structureel ondersteund (Eerlijke claim)."""
    spec = _middellijn_spec()
    assert designs.supported_level(spec) == "toepassen"
    # referentie claimt ook toepassen → geen overclaim
    lo = designs.learning_outcome(spec)
    assert lo["overclaim"] is False


# ---------------------------------------------------------------------
# WP-23D — snap_exact, presentation-model en classroom-presentatie
# ---------------------------------------------------------------------

def test_wp23d_snap_exact_in_reference():
    """De middellijn snapt exact: M op het midden, de getrokken
    lijn exact loodrecht — geen 'ongeveer'-restwaarden voor de
    klas."""
    spec = _middellijn_spec()
    steps = spec["interactions"][0]["steps"]
    assert steps[0]["snap_exact"] is True
    assert steps[0]["check"]["kind"] == "midpoint"
    assert steps[2]["snap_exact"] is True
    assert steps[2]["check"]["kind"] == "perpendicular"
    # geen reveal-ghost meer — die zou samenvallen met de lijn
    assert "reveal" not in spec["interactions"][0]


def test_wp23d_snap_exact_validation():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    # snap_exact op een niet-ondersteunde stap/check → fout
    spec["interactions"][0]["steps"][1]["snap_exact"] = True
    issues = validate_animation_spec(spec)
    assert any("snap_exact" in i.path for i in issues)
    spec = _middellijn_spec()
    spec["interactions"][0]["steps"][0]["snap_exact"] = "ja"
    issues = validate_animation_spec(spec)
    assert any("snap_exact" in i.path for i in issues)


def test_wp23d_presentation_declared_all_designs():
    """Elke catalogusdesign declareert een presentation-keuze —
    MarwanAI kiest de communicatielaag, niet de renderer."""
    for key, d in designs._BY_KEY.items():
        spec = d.builder()
        pres = spec.get("presentation")
        assert isinstance(pres, dict), key
        assert pres.get("default") in designs.PRESENTATION_MODES, key
        assert pres.get("rationale"), key
        for m in pres.get("moments") or []:
            assert m["mode"] in designs.PRESENTATION_MODES


def test_wp23d_presentation_middellijn_phases():
    """De middellijn doorloopt visual → visual_qa → visual →
    visual_qa: precies de classroom-didactiek."""
    spec = _middellijn_spec()
    pres = spec["presentation"]
    assert pres["default"] == "visual_qa"
    modes = [m["mode"] for m in pres["moments"]]
    assert modes == ["visual", "visual_qa", "visual_qa",
                     "visual", "visual_qa"]
    pc = designs.presentation_check(spec)
    assert pc["warnings"] == []


def test_wp23d_presentation_validation():
    from core.math_animation import validate_animation_spec
    spec = _middellijn_spec()
    spec["presentation"] = {"default": "onzin"}
    issues = validate_animation_spec(spec)
    assert any("presentation.default" in i.path for i in issues)
    spec = _middellijn_spec()
    spec["presentation"] = {"moments": [
        {"at_ms": 999999, "mode": "visual"}]}
    issues = validate_animation_spec(spec)
    assert any("at_ms" in i.path for i in issues)
    spec = _middellijn_spec()
    spec["presentation"] = {"default": "visual",
                           "moments": [{"at_ms": 0,
                                        "mode": "visual_qa"}]}
    issues = validate_animation_spec(spec)
    # visual_qa-moment zonder interactie in de buurt → warning,
    # geen structurele fout (semantic check zit in designs)
    assert not any("presentation" in i.path for i in issues)
    pc = designs.presentation_check(spec)
    assert any("visual_qa" in w for w in pc["warnings"])


def test_wp23d_didactic_check_includes_presentation():
    spec = _middellijn_spec()
    rep = designs.didactic_report(spec)
    assert rep["presentation"]["declared"] is True
    dc = designs.didactic_check(spec)
    assert dc["ok"] is True


# ---------------------------------------------------------------------
# WP-23E — class_question: klassikale vraag vs individuele input
# ---------------------------------------------------------------------

def _cq_spec():
    spec = _middellijn_spec()
    return spec


def test_wp23e_class_question_in_reference():
    """De middellijn bevat een klassikale vraag (docent leads)
    náást de individuele predict-begripscontrole."""
    spec = _cq_spec()
    cq = next(i for i in spec["interactions"]
              if i["type"] == "class_question")
    assert cq["at_ms"] == 7000
    assert cq["prompt"]
    assert "choices" not in cq
    assert any(i["type"] == "predict"
               for i in spec["interactions"])
    ichk = designs.interaction_check(spec)
    assert ichk["summary"]["class_question"] == 1
    assert ichk["ok"]


def test_wp23e_class_question_validation():
    from core.math_animation import validate_animation_spec
    spec = _cq_spec()
    #choices op een class_question → fout (het is mondeling)
    spec["interactions"][1]["choices"] = [
        {"id": "a", "label": "x", "correct": True}]
    issues = validate_animation_spec(spec)
    assert any("choices" in i.path or "choices" in i.message
               for i in issues)
    #prompt optioneel; note moet niet-leeg zijn
    spec = _cq_spec()
    spec["interactions"][1]["note"] = ""
    issues = validate_animation_spec(spec)
    assert any("note" in i.path for i in issues)
    #at_ms verplicht
    spec = _cq_spec()
    spec["interactions"][1].pop("at_ms")
    issues = validate_animation_spec(spec)
    assert any("at_ms" in i.path for i in issues)


def test_wp23e_class_question_needs_context():
    """Een kale pauze zonder prompt of notitie is didactisch
    verdacht — warning in interaction_check."""
    spec = _cq_spec()
    spec["interactions"][1].pop("prompt")
    spec["interactions"][1].pop("note")
    ichk = designs.interaction_check(spec)
    assert any("class_question" in w for w in ichk["warnings"])
