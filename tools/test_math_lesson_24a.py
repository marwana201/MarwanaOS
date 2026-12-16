"""ANIMATION_24A — Whiteboard-lesgeneratie: model, validatie,
workflow-integratie en whiteboard-overdracht.

Dekt aan:
- DesignedLesson-herkenning per onderwerp
- payload-bouw + validate_lesson_spec
- animatie-item met gevalideerde MarwanaMathAnimation-spec
- paginavolvolgorde en didactische metadata
- ongeldige modellen (ontbrekende velden, foute page_index,
  onbekende item-kinds) → expliciete problemen, nooit silent
- lesson_workflow: designed=True, preview, edit-weigering,
  to_tool_request
"""
from __future__ import annotations

import copy

import pytest

from core import math_lesson as ml
from core import lesson_workflow as lw
from core.lesson_whiteboard import validate_lesson_spec
from core.math_whiteboard_transfer import normalize_item


# ---------------------------------------------------------------------
# Model + catalogus
# ---------------------------------------------------------------------

def test_for_request_finds_middellijn_lesson():
    les = ml.for_request("Maak een les over de loodrechte middellijn")
    assert les is not None
    assert les.key == "loodrechte_middellijn"
    assert les.title
    assert les.objective
    assert len(les.pages) == 6  # WP-24C: 6-pagina-opbouw


def test_for_request_other_topic_returns_none():
    assert ml.for_request("les over breuken") is None
    assert ml.for_request("een willekeurige vraag") is None
    assert ml.for_request("") is None


def test_lesson_has_didactic_page_sequence():
    les = ml.for_request("les over de middellijn")
    names = [p["name"] for p in les.pages]
    assert names[0].startswith("01")
    assert names[-1].startswith("06")
    purposes = [p["purpose"] for p in les.pages]
    assert all(purposes), "elke pagina heeft een lesdoel"


def test_animation_embedded_on_own_page():
    les = ml.for_request("les over de middellijn")
    anim = les.animation
    assert anim is not None
    page = les.pages[anim["page_index"]]
    kinds = [it["kind"] for it in page["items"]]
    assert "animation" in kinds
    aitem = next(it for it in page["items"]
                 if it["kind"] == "animation")
    assert aitem["spec"]["format"] == "MarwanaMathAnimation"
    # de spec is de gevalideerde fase-2-middellijn-spec
    ix = {i["type"] for i in aitem["spec"]["interactions"]}
    assert {"construct", "class_question", "predict"} <= ix


def test_payload_passes_lesson_spec_validation():
    les = ml.for_request("les over de middellijn")
    spec = ml.to_payload(les)
    assert validate_lesson_spec(spec) == []
    assert spec["title"] == les.title
    assert len(spec["pages"]) == 6


def test_validate_lesson_clean():
    les = ml.for_request("les over de middellijn")
    assert ml.validate_lesson(les) == []


# ---------------------------------------------------------------------
# Negatieve validatie — niets wordt stilletjes weggelaten
# ---------------------------------------------------------------------

def _bad_lesson(**kw):
    base = ml.for_request("les over de middellijn")
    les = copy.deepcopy(base)
    for k, v in kw.items():
        setattr(les, k, v)
    return les


def test_missing_title_flagged():
    les = _bad_lesson(title="  ")
    assert any("title" in p for p in ml.validate_lesson(les))


def test_missing_objective_flagged():
    les = _bad_lesson(objective="")
    assert any("objective" in p for p in ml.validate_lesson(les))


def test_empty_pages_flagged():
    les = _bad_lesson(pages=[])
    assert any("pagina" in p for p in ml.validate_lesson(les))


def test_bad_animation_page_index_flagged():
    les = _bad_lesson()
    les.animation = dict(les.animation, page_index=99)
    assert any("page_index" in p for p in ml.validate_lesson(les))


def test_invalid_animation_spec_flagged():
    les = _bad_lesson()
    les.animation = dict(les.animation, spec={"format": "KAPOT"})
    assert any("animation.spec" in p for p in ml.validate_lesson(les))


def test_unknown_item_kind_rejected_by_payload_validation():
    les = _bad_lesson()
    les.pages[0]["items"].append({"kind": "hologram", "x": 0, "y": 0})
    spec = ml.to_payload(les)
    problems = validate_lesson_spec(spec)
    assert any("onbekend kind" in p for p in problems)


def test_animation_item_normalizes_via_transfer_contract():
    les = ml.for_request("les over de middellijn")
    spec = ml.to_payload(les)
    page3 = spec["pages"][2]
    aitem = next(it for it in page3["items"]
                 if it["kind"] == "animation")
    n = normalize_item(aitem)
    assert n is not None
    assert n["kind"] == "animation"
    assert n["spec"]["format"] == "MarwanaMathAnimation"


# ---------------------------------------------------------------------
# Workflow-integratie
# ---------------------------------------------------------------------

def test_workflow_start_produces_designed_lesson():
    wf = lw.start("Maak een les over de loodrechte middellijn")
    assert wf is not None
    assert wf.designed is True
    assert wf.status == "preview"
    kinds = {it["kind"] for p in wf.spec["pages"] for it in p["items"]}
    assert "animation" in kinds
    assert "formula" in kinds and "text" in kinds


def test_workflow_other_topic_stays_generic():
    wf = lw.start("les over de stelling van de Wortel")
    # wortel heeft (nog) geen ontworpen les → bestaande pipeline
    assert wf.designed is False
    assert "animation" not in {
        it["kind"] for p in wf.spec["pages"] for it in p["items"]}


def test_designed_lesson_preview_mentions_animation():
    wf = lw.start("les over de middellijn")
    msg = lw.preview_message(wf)
    assert "LESVOORSTEL" in msg
    assert "Animatie" in msg or "animatie" in msg


def test_designed_lesson_edit_refused_honestly():
    wf = lw.start("les over de middellijn")
    ok, note = lw.apply_edit(wf, "maak er 3 pagina's van")
    assert ok is False
    assert "vast lesontwerp" in note
    # spec ongewijzigd na geweigerde edit
    assert len(wf.spec["pages"]) == 6


def test_designed_lesson_tool_request_targets_add_lesson():
    wf = lw.start("les over de middellijn")
    req = lw.to_tool_request(wf)
    assert req.tool_id == "whiteboard.add_lesson"
    assert req.arguments["lesson_spec"] is wf.spec
    spec = req.arguments["lesson_spec"]
    assert validate_lesson_spec(spec) == []
    anim_pages = [i for i, p in enumerate(spec["pages"])
                  if any(it["kind"] == "animation"
                         for it in p["items"])]
    assert anim_pages == [2]


def test_designed_lesson_summary_fields():
    wf = lw.start("les over de middellijn")
    s = wf.to_summary()
    assert s["topic"] == "de loodrechte middellijn"
    assert s["pages"] == 6
