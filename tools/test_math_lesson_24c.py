"""ANIMATION_24C — onderwerp-specifieke Whiteboard-lesgeneratie.

Dekt aan:
- drie referentie-onderwerpen met elk een eigen pagina-structuur
- didactischeYDYMBOUW per onderwerp (vraag → verkenning → animatie
  → redenering → toepassing → conclusie, samengevoegd waar passend)
- animatie-integratie (MarwanaMathAnimation-spec op eigen pagina)
- payload-validatie en workflow-integratie per onderwerp
- paginatalen verschillen per onderwerp (geen vast template)
"""
from __future__ import annotations

from core import math_lesson as ml
from core import lesson_workflow as lw
from core.lesson_whiteboard import validate_lesson_spec


CASES = {
    "les over de loodrechte middellijn": {
        "key": "loodrechte_middellijn", "pages": 6,
        "anim_key": "loodrechte_middellijn",
    },
    "les over de stelling van pythagoras": {
        "key": "pythagoras", "pages": 5,
        "anim_key": "pythagoras_areas",
    },
    "les over lineaire functies": {
        "key": "functie_lineair", "pages": 4,
        "anim_key": "functie_lineair",
    },
}


def test_catalog_has_three_subject_lessons():
    assert set(ml._DESIGNS) == {"loodrechte_middellijn",
                                "pythagoras", "functie_lineair"}


def test_page_counts_differ_per_subject():
    counts = set()
    for req in CASES:
        les = ml.for_request(req)
        assert les is not None, req
        counts.add(len(les.pages))
    assert len(counts) == 3, "elke les heeft een eigen paginatal"


def test_each_lesson_validates_clean():
    for req, meta in CASES.items():
        les = ml.for_request(req)
        assert les.key == meta["key"]
        assert len(les.pages) == meta["pages"]
        assert ml.validate_lesson(les) == [], req
        spec = ml.to_payload(les)
        assert validate_lesson_spec(spec) == [], req


def test_animation_on_dedicated_page_per_subject():
    for req, meta in CASES.items():
        les = ml.for_request(req)
        anim = les.animation
        assert anim is not None and anim["key"] == meta["anim_key"]
        page = les.pages[anim["page_index"]]
        kinds = [it["kind"] for it in page["items"]]
        assert "animation" in kinds, req
        aitem = next(it for it in page["items"]
                     if it["kind"] == "animation")
        assert aitem["spec"]["format"] == "MarwanaMathAnimation"


def test_didactic_blocks_present_per_subject():
    """Elke les bevat de kernblokken: doel, verkenning, animatie,
    redenering/toepassing en conclusie — in eigen volgorde."""
    for req, meta in CASES.items():
        les = ml.for_request(req)
        names = " ".join(p["name"] for p in les.pages).lower()
        assert "animatie" in names, req
        assert "conclusie" in names or "toepassing" in names, req
        assert any("redenering" in p["name"].lower()
                   for p in les.pages), req
        # geen lege pagina's
        assert all(p["items"] for p in les.pages), req


def test_middellijn_has_application_page():
    les = ml.for_request("les over de loodrechte middellijn")
    names = [p["name"] for p in les.pages]
    assert any("Toepassing" in n for n in names)
    assert names[-1].startswith("06")


def test_function_lesson_uses_function_items():
    les = ml.for_request("les over lineaire functies")
    kinds = {it["kind"] for p in les.pages for it in p["items"]}
    assert "function" in kinds
    assert "formula" in kinds


def test_pythagoras_lesson_has_geometry_items():
    les = ml.for_request("les over de stelling van pythagoras")
    kinds = {it["kind"] for p in les.pages for it in p["items"]}
    assert "triangle" in kinds
    assert "formula" in kinds


def test_workflow_produces_designed_lesson_per_subject():
    for req in CASES:
        wf = lw.start(req)
        assert wf is not None and wf.designed is True, req
        assert wf.status == "preview"
        assert validate_lesson_spec(wf.spec) == []


def test_preview_text_shows_subject_structure():
    wf = lw.start("les over lineaire functies")
    msg = lw.preview_message(wf)
    assert "lineaire" in msg.lower() or "Lineaire" in msg
    assert "4 pagina" in msg
