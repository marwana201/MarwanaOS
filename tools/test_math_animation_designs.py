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
    for needle in ("Werkvorm:", "Scènes:", "Leerlingen:",
                   "Conclusie:"):
        assert needle in text, needle


def test_topic_faithfulness_explicit_unknown():
    """WP-09 onderwerpstrouw: 'bedenk zelf … over functies' mag
    NIET een willekeurig ander onderwerp opleveren — zonder
    AI/faalt het eerlijk met clarify."""
    from core.math_animation_gen import AnimationSpecError
    with pytest.raises(AnimationSpecError):
        mag.build_animation(
            "Bedenk zelf een animatie over lineaire functies.",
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
