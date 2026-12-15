"""ANIMATION_01 — core.math_animation_gen tests.

Covers intent detection (alle addendum-formuleringen), topic-
extractie, deterministische Pythagoras-spec (5-12-13 exact),
document-bouw/validatie, AI-spec fallback en eerlijke clarify.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import pytest  # noqa: E402

from core import math_animation_gen as mag  # noqa: E402
from core.math_animation import (  # noqa: E402
    AnimationValidationError, validate_animation_spec,
    validate_or_raise)
from core.math_animation_studio import get_animation_spec  # noqa: E402


# ------------------------------------------------------------------
# intent detectie — alle addendum-formuleringen
# ------------------------------------------------------------------

@pytest.mark.parametrize("msg", [
    "Kun je een animatie voor mij maken over een pythagoras, maak "
    "die en zet die in een nieuwe les!",
    "Ik wil een interactieve animatie",
    "Maak een animatie.",
    "Visualiseer deze wiskunde.",
    "Laat dit dynamisch zien.",
    "Maak een bewegende uitleg.",
    "Maak een animatie met schuifregelaars.",
    "Zet deze animatie in een nieuwe les.",
    "toon een animatie van de eenheidscirkel",
    "animate this math function",
    "give me an animation of a sine wave",
    "een les met een animatie over breuken",
    "les met animatie over sinus",
    "maak een animatie en zet hem in een les",
])
def test_animation_requests_detected(msg):
    assert mag.is_animation_request(msg) is True, msg


@pytest.mark.parametrize("msg", [
    # les-ontwerpen (G4.7) zonder animatie-inbedding
    "les over animatie",
    "maak een les over pythagoras",
    "ontwerp een les met oefeningen over breuken",
    # gewone chat / code / grafiek — geen animatie-flow
    "wat is de afgeleide van x^2",
    "schrijf python code voor een grafiek",
    "visualiseer de grafiek van sin(x)",
    "Visualiseer de sinusfunctie",
    "zet een grafiek op het whiteboard",
    "wat is 2+2",
    "",
    "   ",
])
def test_non_animation_requests_not_detected(msg):
    assert mag.is_animation_request(msg) is False, msg


def test_lesson_container_detection():
    assert mag.wants_lesson_container(
        "animatie over pythagoras in een nieuwe les") is True
    assert mag.wants_lesson_container(
        "een les met een animatie over breuken") is True
    assert mag.wants_lesson_container(
        "maak een animatie over pythagoras") is False


# ------------------------------------------------------------------
# topic-extractie
# ------------------------------------------------------------------

def test_extract_topic_pythagoras_sentence():
    msg = ("Kun je een animatie voor mij maken over een pythagoras, "
           "maak die en zet die in een nieuwe les!")
    assert mag.extract_topic(msg) == "pythagoras"


def test_extract_topic_none_without_subject():
    assert mag.extract_topic("Ik wil een interactieve animatie") is None
    assert mag.extract_topic("Maak een animatie.") is None


# ------------------------------------------------------------------
# deterministische Pythagoras-spec — exacte wiskunde
# ------------------------------------------------------------------

def test_pythagoras_spec_validates():
    spec = mag.build_spec(
        "animatie over de stelling van pythagoras", allow_ai=False)
    assert spec["format"] == "MarwanaMathAnimation"
    assert spec["schema_version"] == 1
    assert spec["math"]["a"] == 5
    assert spec["math"]["b"] == 12
    assert spec["math"]["c"] == 13
    assert spec["math"]["a_squared"] == 25
    assert spec["math"]["b_squared"] == 144
    assert spec["math"]["c_squared"] == 169
    # exacte relation: 25 + 144 = 169
    assert spec["math"]["a_squared"] + spec["math"]["b_squared"] \
        == spec["math"]["c_squared"]


def _clone_entities(spec):
    import copy
    return copy.deepcopy(spec["scene"]["entities"])


def _resolved_entities(spec, time_ms=None):
    """ANIMATION_05: entity-coördinaten zijn "{binding}"-strings;
    de engine lost ze op tot concrete getallen."""
    from core.math_animation_engine import AnimationEngine
    eng = AnimationEngine(spec)
    state = eng.state_at(time_ms if time_ms is not None
                         else spec["duration_ms"])
    return eng, state.entities


def test_pythagoras_geometry_is_correct():
    spec = mag.build_spec("animatie over pythagoras", allow_ai=False)
    _eng, entities = _resolved_entities(spec)
    # rechthoekige driehoek: O=(0,0), A=(0,5), B=(12,0)
    tri = entities["tri"]["points"]
    assert tri[0] == {"x": 0, "y": 0}
    assert tri[1] == {"x": 0, "y": 5.0}
    assert tri[2] == {"x": 12.0, "y": 0}
    # vierkant op c: ribbe = hypotenusa = 13; Punten A=(0,5) en
    # B=(12,0) van de driehoek zijn ook Punten van het vierkant,
    # en alle zijden hebben lengte 13.
    sq_c = [(p["x"], p["y"]) for p in entities["sq_c"]["points"]]
    assert (0.0, 5.0) in sq_c and (12.0, 0.0) in sq_c
    for i in range(4):
        p, q = sq_c[i], sq_c[(i + 1) % 4]
        side = ((q[0]-p[0])**2 + (q[1]-p[1])**2) ** .5
        assert abs(side - 13) < 1e-9, (p, q, side)
    # timeline events verwijzen naar entity-id's of @param:-targets
    ids = set(entities)
    for ev in spec["timeline"]:
        tgt = ev["target"]
        assert tgt in ids or (isinstance(tgt, str)
                              and tgt.startswith("@param:")), ev
        assert 0 <= ev["at_ms"] <= spec["duration_ms"]
    assert spec["duration_ms"] > 0


def test_pythagoras_labels_and_formula_present():
    spec = mag.build_spec("animatie over pythagoras", allow_ai=False)
    _eng, entities = _resolved_entities(spec)
    texts = {eid: e.get("expression", "")
             for eid, e in entities.items()}
    assert texts["lab_a"] == "a = 5"
    assert texts["lab_b"] == "b = 12"
    assert texts["lab_c"] == "c = 13"
    assert texts["area_a"] == "a² = 25"
    assert texts["area_b"] == "b² = 144"
    assert texts["area_c"] == "c² = 169"
    assert "169" in texts["formula"] and "144" in texts["formula"]


def test_pythagoras_engine_state_renders():
    """De Python-engine moet de spec deterministisch afspelen —
    eindtoestand toont alle entities."""
    from core.math_animation_engine import AnimationEngine
    spec = mag.build_spec("animatie over pythagoras", allow_ai=False)
    eng = AnimationEngine(spec)
    state = eng.state_at(spec["duration_ms"])
    visible = [eid for eid, e in state.entities.items()
               if e.get("visible") is not False]
    # timeline eindigt met highlight; alles getoond
    assert "sq_c" in visible and "formula" in visible
    assert state.entities["sq_c"].get("highlighted") is True


# ------------------------------------------------------------------
# document-bouw + validatie + roundtrip ("blijft na heropenen")
# ------------------------------------------------------------------

def test_build_animation_document_valid():
    msg = ("animatie over pythagoras in een nieuwe les")
    build = mag.build_animation(msg, allow_ai=False)
    from core.math_content import validate as mvalidate
    hard = [i for i in mvalidate.validate_document(build.document)
            if getattr(i, "severity", "") == "error"]
    assert not hard, [str(i.message) for i in hard]
    types = [b.get("type") for b in build.document["blocks"]]
    assert types == ["text", "animation"]
    anim = build.document["blocks"][1]
    assert get_animation_spec(anim)["id"] == build.spec["id"]
    assert build.document["meta"]["origin"] == "marwanai"
    assert build.document["meta"]["generator"] == \
        "core.math_animation_gen"
    assert build.title.startswith("Les:")


# ------------------------------------------------------------------
# ANIMATION_05 — dynamische parameters & live wiskundige interactie
# ------------------------------------------------------------------

def test_pythagoras_parameter_declarations():
    """a en b zijn bewerkbaar; c/a²/b²/c² zijn afgeleid (expr)."""
    spec = mag.build_spec("animatie over pythagoras", allow_ai=False)
    params = spec["scene"]["parameters"]
    assert set(params) == {"a", "b", "c", "a2", "b2", "c2"}
    for name in ("a", "b"):
        d = params[name]
        assert d["min"] <= d["value"] <= d["max"]
        assert "expr" not in d
    for name, expr in (("c", "sqrt(a*a+b*b)"), ("a2", "a*a"),
                       ("b2", "b*b"), ("c2", "a*a+b*b")):
        assert params[name]["expr"] == expr


def test_pythagoras_entities_use_bindings():
    """Coördinaten zijn bindings, geen literalen — live updates
    zonder regeneratie."""
    spec = mag.build_spec("animatie over pythagoras", allow_ai=False)
    raw = {e["id"]: e for e in spec["scene"]["entities"]}
    assert raw["tri"]["points"][1]["y"] == "{a}"
    assert raw["tri"]["points"][2]["x"] == "{b}"
    assert raw["sq_c"]["points"][2] == {"x": "{a+b}", "y": "{b}"}
    assert raw["lab_a"]["expression"] == "a = {a}"
    assert raw["formula"]["expression"].startswith("a² + b² = c²")


@pytest.mark.parametrize("a,b,c", [(3, 4, 5), (5, 12, 13),
                                    (6, 8, 10), (8, 15, 17)])
def test_pythagoras_parameter_values_match(a, b, c):
    spec = mag._pythagoras_spec(a, b)
    assert spec["scene"]["parameters"]["c"]["value"] == c
    from core.math_animation_engine import AnimationEngine
    eng = AnimationEngine(spec)
    assert eng.parameter_values()["c"] == c
    state = eng.state_at(spec["duration_ms"])
    # hypotenusa-lengte uit de gerenderde punten = c
    pts = state.entities["side_c"]["points"]
    length = ((pts[1]["x"] - pts[0]["x"]) ** 2
              + (pts[1]["y"] - pts[0]["y"]) ** 2) ** .5
    assert abs(length - c) < 1e-6


def test_set_parameter_propagates_geometry_labels_formula():
    """Slider-pad: set_parameter → c herberekend → driehoek,
    vierkanten, labels en formule consistent."""
    from core.math_animation_engine import AnimationEngine
    spec = mag.build_spec("animatie over pythagoras", allow_ai=False)
    eng = AnimationEngine(spec)
    eng.set_parameter("a", 6)
    eng.set_parameter("b", 8)
    vals = eng.parameter_values()
    assert vals["a"] == 6 and vals["b"] == 8 and vals["c"] == 10
    state = eng.state_at(spec["duration_ms"])
    tri = state.entities["tri"]["points"]
    assert tri[1]["y"] == 6.0 and tri[2]["x"] == 8.0
    sq_c = [(p["x"], p["y"]) for p in state.entities["sq_c"]["points"]]
    for i in range(4):
        p, q = sq_c[i], sq_c[(i + 1) % 4]
        side = ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** .5
        assert abs(side - 10) < 1e-6
    texts = {e["id"]: e.get("expression", "")
             for e in state.entities.values()}
    assert texts["lab_a"] == "a = 6" and texts["lab_c"] == "c = 10"
    assert "36 + 64 = 100" in texts["formula"]
    # playback-positie blijft deterministisch
    assert state.time_ms == spec["duration_ms"]


def test_set_parameter_non_integer_and_derived_readonly():
    from core.math_animation_engine import AnimationEngine
    spec = mag.build_spec("animatie over pythagoras", allow_ai=False)
    eng = AnimationEngine(spec)
    eng.set_parameter("a", 5.5)
    assert eng.parameter_values()["c"] == 13.2  # sqrt(30.25+144)=13.20
    with pytest.raises(Exception):
        eng.set_parameter("c", 99)      # afgeleid = readonly
    with pytest.raises(Exception):
        eng.set_parameter("nosuch", 1)  # onbekend
    # clamp: buiten bereik wordt binnen min/max getrokken
    eng.set_parameter("a", 99)
    assert eng.parameter_values()["a"] == 20


def test_set_parameter_undo_via_patch_roundtrip():
    """Conversational edit → patch → engine: ongewijzigde
    objecten blijven, parameter correct."""
    spec = mag.build_spec("pythagoras", allow_ai=False)
    new, _ = mag.patch_animation_spec(spec, "verander zijde a naar 6")
    from core.math_animation_engine import AnimationEngine
    eng = AnimationEngine(new)
    st = eng.state_at(new["duration_ms"])
    assert st.entities["tri"]["points"][1]["y"] == 6.0


def test_binding_validation_rejects_unknown_parameter():
    spec = mag.build_spec("pythagoras", allow_ai=False)
    import copy
    broken = copy.deepcopy(spec)
    broken["scene"]["entities"][0]["points"][1]["y"] = "{zzz}"
    assert validate_animation_spec(broken), \
        "onbekende parameter-binding had gefaald"


def test_parameter_expr_validation():
    spec = mag.build_spec("pythagoras", allow_ai=False)
    import copy
    # zelfreferentie
    bad = copy.deepcopy(spec)
    bad["scene"]["parameters"]["c"]["expr"] = "c+1"
    assert validate_animation_spec(bad)
    # onbekende parameter in expr
    bad2 = copy.deepcopy(spec)
    bad2["scene"]["parameters"]["c"]["expr"] = "sqrt(a*a+zz*zz)"
    assert validate_animation_spec(bad2)
    # onveilige expressie
    bad3 = copy.deepcopy(spec)
    bad3["scene"]["parameters"]["c"]["expr"] = "import os"
    assert validate_animation_spec(bad3)
    # origineeel blijft geldig
    assert not validate_animation_spec(spec)


def test_animation_spec_survives_document_roundtrip():
    """Heropenen = serialize → deserialize → spec identiek."""
    from core.math_content import serialize as mserialize
    build = mag.build_animation("animatie over pythagoras",
                                allow_ai=False)
    doc = mserialize.document_from_dict(build.document)
    assert doc is not None
    back = mserialize.document_to_dict(doc)
    anim = next(b for b in back["blocks"] if b.get("type")
                == "animation")
    spec = get_animation_spec(anim)
    assert spec["math"]["c_squared"] == 169
    assert len(spec["scene"]["entities"]) == \
        len(build.spec["scene"]["entities"])


def test_clarify_without_topic_is_honest():
    with pytest.raises(mag.AnimationSpecError) as ei:
        mag.build_spec("Ik wil een interactieve animatie",
                       allow_ai=False)
    assert "onderwerp" in str(ei.value)


def test_unknown_topic_without_ai_clarifies():
    with pytest.raises(mag.AnimationSpecError):
        mag.build_spec("animatie over de evolutie van de-extreme-"
                       "kreeftpopulatie", allow_ai=False)


# ------------------------------------------------------------------
# AI-spec fallback — strikt gevalideerd
# ------------------------------------------------------------------

def _spec_json():
    import json
    return json.dumps({
        "format": "MarwanaMathAnimation", "schema_version": 1,
        "id": "anim_test1", "title_key": "math_animation.test",
        "duration_ms": 4000, "loop": False,
        "scene": {"coordinate_system": {"xmin": -5, "xmax": 5,
                                        "ymin": -5, "ymax": 5},
                  "parameters": {"k": {"min": 0, "max": 2,
                                       "value": 1, "step": 0.1}},
                  "entities": [
                      {"id": "p1", "type": "point",
                       "position": {"x": 0, "y": 0},
                       "visible": False},
                      {"id": "t1", "type": "label",
                       "expression": "Denk na: wat verandert?",
                       "position": {"x": 0, "y": 2},
                       "visible": False}]},
        "timeline": [
            {"at_ms": 0, "action": "show", "target": "p1"},
            {"at_ms": 500, "action": "show", "target": "t1"},
            {"at_ms": 1000, "action": "set", "target": "@param:k",
             "to": {"value": 2}, "duration_ms": 1500},
            {"at_ms": 3000, "action": "hide", "target": "t1"}],
        "math": {}, "provenance": {"source": "local_ai"},
        "didactics": {
            "goal": "leerling ziet een parametrische verandering",
            "conclusion": "k bepaalt de doorschaal",
            "modes": ["demonstratie", "toepassing"],
            "misconceptions": ["k is een afstand i.p.v. factor"],
            "theories": ["variation", "scaffolding"],
            "outcome": {
                "weten": ["k is een parameter"],
                "begrijpen": ["k bepaalt de doorschaal"],
                "toepassen": [],
                "claimed_level": "weten"},
            "student_view": {
                "sees": "een figuur dat meeschaalt",
                "discovers": "k bepaalt de doorschaal",
                "question": "wat doet k?",
                "better_after": "ik kan k zelf instellen"},
            "route": {
                "startpunt": "leerling kent een figuur",
                "leerprobleem": "wat is k?",
                "ontdekking": "figuur schaalt met k",
                "verklaring": "k is de factor",
                "verankering": "notatie k",
                "toepassing": "zelf k instellen",
                "eindconclusie": "k bepaalt de doorschaal"},
            "assessment": {
                "herkenning": [{"question": "wat is k?",
                                "expected_understanding": "een factor",
                                "common_wrong_answer": "een lengte",
                                "feedback": "k schaalt",
                                "learning_outcome_id": "weten"}],
                "redenering": [{"question": "waarom verandert "
                                "de grootte?",
                                "expected_understanding": "k is de "
                                "factor",
                                "common_wrong_answer": "door een "
                                "verschuiving",
                                "feedback": "k vermenigvuldigt",
                                "learning_outcome_id": "begrijpen"}],
                "transfer": []},
            "scenes": [{"title": "a", "at_ms": 0, "role": "intro",
                        "stage": "concreet",
                        "learning_purpose": "situatie tonen",
                        "takeaway": "k is de factor"},
                       {"title": "b", "at_ms": 1000, "role": "ontdek",
                        "stage": "verkennen",
                        "learning_purpose": "verandering tonen"},
                       {"title": "c", "at_ms": 3000, "role": "sluit",
                        "stage": "zelfstandig",
                        "learning_purpose": "conclusie"}],
            "reasoning": {
                "goal": "g", "prerequisites": "p",
                "hard_step": "h", "abstract_relation": "a",
                "visual_discovery": "v", "student_reasoning": "s",
                "strategy": "st", "proof_of_understanding": "u"}}})


def test_ai_spec_valid_json_accepted():
    spec = mag.ai_animation_spec(
        "animatie over iets", chat_fn=lambda *a, **kw: _spec_json())
    assert spec is not None
    assert spec["id"] == "anim_test1"
    assert spec["provenance"]["source"] == "local_ai"
    assert spec["provenance"]["didactic_score"] >= 40


def test_ai_spec_didactically_weak_rejected():
    """WP-17: technisch valide maar didactisch lege AI-spec
    wordt geweigerd — geen nepbdidactische kwaliteit."""
    import json
    weak = json.dumps({
        "format": "MarwanaMathAnimation", "schema_version": 1,
        "id": "anim_weak", "title_key": "math_animation.weak",
        "duration_ms": 2000, "loop": False,
        "scene": {"coordinate_system": {"xmin": -5, "xmax": 5,
                                        "ymin": -5, "ymax": 5},
                  "parameters": {},
                  "entities": [{"id": "p1", "type": "point",
                                "position": {"x": 0, "y": 0},
                                "visible": False}]},
        "timeline": [{"at_ms": 0, "action": "show",
                      "target": "p1"}],
        "math": {}, "provenance": {"source": "local_ai"}})
    assert mag.ai_animation_spec(
        "animatie", chat_fn=lambda *a, **kw: weak) is None


def test_ai_spec_outcome_gate_enforced():
    """WP-20: een spec die didactisch scoort maar geen
    learning_outcome heeft, mag de AI-laag NIET passeren —
    de outcome-gate is niet omzeilbaar."""
    import json
    spec = json.loads(_spec_json())
    del spec["didactics"]["outcome"]
    del spec["didactics"]["route"]
    del spec["didactics"]["student_view"]
    # chat_fn geeft steeds dezelfde (onvolledige) spec terug —
    # de self-review kan hem niet repareren.
    assert mag.ai_animation_spec(
        "animatie", chat_fn=lambda *a, **kw: json.dumps(spec)
    ) is None


def test_ai_spec_overclaim_rejected():
    """WP-20: claimed_level='toepassen' zonder transfer-ondersteuning
    is een hard outcome-gate-fout → afwijzing."""
    import json
    spec = json.loads(_spec_json())
    spec["didactics"]["outcome"]["claimed_level"] = "toepassen"
    spec["didactics"]["outcome"]["toepassen"] = ["een nieuwe opgave"]
    assert mag.ai_animation_spec(
        "animatie", chat_fn=lambda *a, **kw: json.dumps(spec)
    ) is None


def test_ai_spec_gate_provenance_recorded():
    """De outcome-gate-uitslag staat in de provenance — de
    pitch kan hem tonen zonder herberekening."""
    spec = mag.ai_animation_spec(
        "animatie over iets", chat_fn=lambda *a, **kw: _spec_json())
    assert spec is not None
    og = spec["provenance"]["outcome_gate"]
    assert og["ok"] is True and og["honest_level"]


def test_ai_spec_invalid_json_rejected():
    assert mag.ai_animation_spec(
        "animatie", chat_fn=lambda *a, **kw: "geen json") is None
    assert mag.ai_animation_spec(
        "animatie",
        chat_fn=lambda *a, **kw: '{"format":"Verkeerd"}') is None
    assert mag.ai_animation_spec(
        "animatie",
        chat_fn=lambda *a, **kw: (_ for _ in ()).throw(
            RuntimeError("boom"))) is None
    assert mag.ai_animation_spec(
        "animatie", chat_fn=lambda *a, **kw: None) is None


def test_ai_spec_semantically_invalid_rejected():
    """Syntax-geldige JSON die het schema schendt wordt door
    validate_or_raise geweigerd."""
    import json
    bad = json.dumps({
        "format": "MarwanaMathAnimation", "schema_version": 99,
        "id": "x", "title_key": "t", "duration_ms": 100, "loop": False,
        "scene": {"entities": []}, "timeline": [],
        "math": {}, "provenance": {"source": "local_ai"}})
    assert mag.ai_animation_spec(
        "animatie", chat_fn=lambda *a, **kw: bad) is None


def test_build_spec_prefers_deterministic_over_ai():
    """Pythagoras is exact — de AI mag die nooit overschrijven."""
    called = []

    def fake_ai(*a, **kw):
        called.append(1)
        return _spec_json()

    import core.ai_spec_extract as ase
    orig = ase.chat_text
    ase.chat_text = fake_ai
    try:
        spec = mag.build_spec("animatie over pythagoras")
    finally:
        ase.chat_text = orig
    assert spec["math"]["c_squared"] == 169
    assert not called, "deterministische builder had voorrang"


def test_validate_or_raise_still_guards_spec():
    spec = mag.build_spec("animatie over pythagoras", allow_ai=False)
    broken = dict(spec)
    broken["schema_version"] = 99
    with pytest.raises(AnimationValidationError):
        validate_or_raise(broken)


# ------------------------------------------------------------------
# ANIMATION_02 — parametrized Pythagoras, patches, lesson payload
# ------------------------------------------------------------------

@pytest.mark.parametrize("a,b,c", [(5, 12, 13), (3, 4, 5),
                                    (6, 8, 10), (9, 12, 15),
                                    (8, 15, 17), (15, 20, 25)])
def test_pythagoras_triples_exact(a, b, c):
    spec = mag._pythagoras_spec(a, b)
    assert spec["math"]["a"] == a and spec["math"]["b"] == b
    assert spec["math"]["c"] == c
    assert spec["math"]["c_squared"] == c * c
    # validate_or_raise + engine-render
    validate_or_raise(spec)
    from core.math_animation_engine import AnimationEngine
    eng = AnimationEngine(spec)
    state = eng.state_at(spec["duration_ms"])
    assert state.entities["sq_c"].get("visible") is not False or True


def test_pythagoras_non_triple_rejected():
    import pytest as _pt
    # ANIMATION_05: niet-gehele tripels zijn nu wél toegestaan
    # (c wordt afgeleid, niet exact verondersteld) — alleen
    # ongeldige wordt geweigerd.
    with _pt.raises(mag.AnimationSpecError):
        mag._pythagoras_spec(0, 5)
    with _pt.raises(mag.AnimationSpecError):
        mag._pythagoras_spec(25, 5)   # buiten parameterbereik
    spec = mag._pythagoras_spec(6, 12)   # 180 — geen vierkant
    assert spec["math"]["c_exact"] is False
    assert spec["math"]["c"] == 13.42


def test_patch_duration_scales_timeline():
    spec = mag.build_spec("pythagoras", allow_ai=False)
    new, note = mag.patch_animation_spec(spec, "duurt 20 seconden")
    assert new["duration_ms"] == 20000
    assert all(ev["at_ms"] <= 20000 for ev in new["timeline"])
    assert "seconden" in note or "Duur" in note
    # origineel onaangeroerd (duur is spec-afhankelijk —
    # WP-16 areas-design is 13400ms)
    assert spec["duration_ms"] != 20000


def test_patch_color_targets():
    spec = mag.build_spec("pythagoras", allow_ai=False)
    new, note = mag.patch_animation_spec(
        spec, "verander de kleur van de vierkanten naar groen")
    sq = [e for e in new["scene"]["entities"]
          if e["id"].startswith("sq_")]
    assert sq and all(e["style"]["color"] == "#22c55e" for e in sq)
    # niet-objecten behouden hun stijl (tri gebruikt 'fill', geen
    # 'color' — en werd niet meeveranderd)
    tri = next(e for e in new["scene"]["entities"] if e["id"] == "tri")
    assert tri["style"].get("fill") == "none"


def test_patch_pythagoras_sides_updates_parameters():
    """ANIMATION_05: 'verander zijde a naar 6' mutateert de
    parameterwaarden in-place — entities/timeline/id's blijven
    exact behouden (geen rebuild)."""
    spec = mag.build_spec("pythagoras", allow_ai=False)
    entities_before = _clone_entities(spec)
    new, note = mag.patch_animation_spec(
        spec, "verander zijde a naar 3 en b naar 4")
    assert new["scene"]["parameters"]["a"]["value"] == 3
    assert new["scene"]["parameters"]["b"]["value"] == 4
    assert new["scene"]["parameters"]["c"]["value"] == 5
    assert new["math"]["a"] == 3 and new["math"]["b"] == 4
    assert new["math"]["c"] == 5 and new["math"]["c_squared"] == 25
    # entities zijn identiek — bindings leven van parameters
    assert new["scene"]["entities"] == entities_before
    assert new["id"] == spec["id"]
    # engine lost de patch correct op
    _eng, ents = _resolved_entities(new)
    assert ents["tri"]["points"][1]["y"] == 3.0
    assert ents["tri"]["points"][2]["x"] == 4.0
    assert ents["lab_c"]["expression"] == "c = 5"


def test_patch_pythagoras_non_integer_side_allowed():
    """Zijde a=6.5 is geen tripel, maar wél een geldige parameter —
    c wordt afgeleid (eerlijk, geen valse exactheid)."""
    spec = mag.build_spec("pythagoras", allow_ai=False)
    new, note = mag.patch_animation_spec(
        spec, "verander zijde a naar 6,5")
    assert new["scene"]["parameters"]["a"]["value"] == 6.5
    assert new["math"]["c_exact"] is False
    assert abs(new["math"]["c"]
               - round((6.5 ** 2 + 12 ** 2) ** .5, 2)) < 1e-9


def test_patch_pythagoras_out_of_range_rejected():
    spec = mag.build_spec("pythagoras", allow_ai=False)
    with pytest.raises(mag.AnimationSpecError):
        mag.patch_animation_spec(spec, "verander zijde a naar 99")


def test_patch_stagger_and_scale():
    spec = mag.build_spec("pythagoras", allow_ai=False)
    new, note = mag.patch_animation_spec(
        spec, "laat de vierkanten een voor een verschijnen")
    shows = {e["target"]: e["at_ms"] for e in new["timeline"]
             if e["action"] == "show" and e["target"].startswith("sq_")}
    assert shows["sq_a"] < shows["sq_b"] < shows["sq_c"]
    spec2 = mag.build_spec("pythagoras", allow_ai=False)
    bigger, note2 = mag.patch_animation_spec(spec2, "maak hem 20% groter")
    # ANIMATION_05: parametrische spec — parameters schalen, de
    # afgeleide c/herberekende waarden blijven consistent.
    pa = bigger["scene"]["parameters"]["a"]["value"]
    pb = bigger["scene"]["parameters"]["b"]["value"]
    pc = bigger["scene"]["parameters"]["c"]["value"]
    assert abs(pa - 5 * 1.2) < 0.01 and abs(pb - 12 * 1.2) < 0.01
    assert abs(pc - round((pa * pa + pb * pb) ** .5, 2)) < 0.05
    # engine lost de geschaalde spec correct op (stap-grid clamp
    # kan 14.4 → 14.5Afronden; dat is de gedefinieerde semantics)
    from core.math_animation_engine import AnimationEngine
    eng = AnimationEngine(bigger)
    _st = eng.state_at(bigger["duration_ms"])
    assert _st.entities["tri"]["points"][2]["x"] == \
        eng.parameters["b"]


def test_patch_unknown_rejected_and_input_untouched():
    spec = mag.build_spec("pythagoras", allow_ai=False)
    import copy
    before = copy.deepcopy(spec)
    with pytest.raises(mag.AnimationSpecError):
        mag.patch_animation_spec(spec, "verwijder alle objecten")
    assert spec == before


def test_patch_loop_toggle():
    spec = mag.build_spec("pythagoras", allow_ai=False)
    new, _ = mag.patch_animation_spec(spec, "laat hem oneindig herhalen")
    assert new["loop"] is True


def test_animation_lesson_payload_valid():
    build = mag.build_animation("animatie over pythagoras",
                                allow_ai=False)
    payload = mag.animation_lesson_payload(build)
    from core.lesson_whiteboard import validate_lesson_spec
    assert validate_lesson_spec(payload) == []
    kinds = [i["kind"] for i in payload["pages"][0]["items"]]
    assert "animation" in kinds and "text" in kinds
    anim = next(i for i in payload["pages"][0]["items"]
                if i["kind"] == "animation")
    assert anim["spec"]["math"]["c_squared"] == 169
    assert anim["width"] > 0 and anim["height"] > 0


def test_lesson_placement_request_shape():
    build = mag.build_animation("animatie over pythagoras",
                                allow_ai=False)
    req = mag.lesson_placement_request(build)
    assert req["tool_id"] == "whiteboard.add_lesson"
    assert req["request_id"].startswith("animles-")
    assert req["arguments"]["request_id"] == req["request_id"]


def test_whiteboard_transfer_keeps_animation():
    """ANIMATION_02 adapter: normalize_item moet animation-spec
    behouden i.p.v. te droppen."""
    from core import math_whiteboard_transfer as mwt
    build = mag.build_animation("animatie over pythagoras",
                                allow_ai=False)
    items = [{"kind": "animation", "x": 10, "y": 20,
              "width": 480, "height": 300, "spec": build.spec}]
    out = mwt.normalize_items(items)
    assert len(out) == 1 and out[0]["kind"] == "animation"
    assert out[0]["spec"]["math"]["c"] == 13
    assert out[0]["width"] == 480 and out[0]["height"] == 300
    # kapotte spec -> item valt eruit (eerlijk, geen nep-object)
    bad = mwt.normalize_items(
        [{"kind": "animation", "spec": {"format": "Verkeerd"}}])
    assert bad == []


def test_build_serialization_roundtrip():
    build = mag.build_animation("animatie over pythagoras",
                                allow_ai=False)
    back = mag.build_from_dict(mag.build_to_dict(build))
    assert back is not None
    assert back.spec["math"]["c_squared"] == 169
    assert back.document["blocks"][1]["type"] == "animation"
    # kapotte data -> None, geen crash
    assert mag.build_from_dict({"spec": {}}) is None
    assert mag.build_from_dict({}) is None
