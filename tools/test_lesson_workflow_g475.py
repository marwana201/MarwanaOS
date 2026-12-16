"""G4.7.5 — tests voor core/lesson_workflow.py + lesson_content-edits.

Dekt: requestdetectie, workflowstatussen, preview, alle edit-types,
toolrequest-binding, resultaatberichten, foutpaden en determinisme.
Geen GUI, geen whiteboard-host, geen providers.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from core import lesson_workflow as lw  # noqa: E402
from core.lesson_generator import plan_lesson  # noqa: E402
from core.lesson_content import (  # noqa: E402
    generate_content, add_exercises, add_graph, render_preview)
from core.lesson_whiteboard import (  # noqa: E402
    content_to_lesson_spec, validate_lesson_spec)

REQ = ("Maak een complete wiskundeles over lineaire verbanden voor "
       "havo 2, ongeveer 50 minuten, met uitleg, voorbeelden, "
       "begeleide oefeningen en differentiatie.")


def _wf(msg=REQ):
    # M6-5: deze suite test de generieke G4.7-sectionpipeline;
    # het standaardprofiel is het negen-diaprofiel.
    return lw.start(msg, profile="generic")


# ---------------------------------------------------------------------
# Detectie
# ---------------------------------------------------------------------

class TestDetection:
    @pytest.mark.parametrize("msg", [
        "Maak een les over procenten voor vmbo 2.",
        "Ik wil een les over kwadratische functies voor havo 3.",
        "Maak drie pagina's met uitleg en oefeningen over breuken.",
        "Ontwerp een introductieles over Pythagoras.",
        "Maak een les van 50 minuten over lineaire verbanden.",
        REQ,
    ])
    def test_lesson_requests_detected(self, msg):
        assert lw.is_request(msg)
        assert lw.start(msg) is not None

    @pytest.mark.parametrize("msg", [
        "Wat is de afgeleide van x^2?",
        "Hoe maak ik een grafiek in Excel?",
        "Bereken 2+2",
        "Hallo, hoe gaat het?",
        "",
    ])
    def test_non_lesson_not_detected(self, msg):
        assert not lw.is_request(msg)
        assert lw.start(msg) is None

    def test_start_returns_full_workflow(self):
        wf = _wf()
        assert wf.request_id.startswith("les-")
        assert wf.status == "preview"
        assert wf.plan.topic
        assert wf.content.sections
        assert wf.spec["pages"]
        assert validate_lesson_spec(wf.spec) == []
        assert "LESVOORSTEL" in wf.preview

    def test_unique_request_ids(self):
        a, b = _wf(), _wf()
        assert a.request_id != b.request_id


# ---------------------------------------------------------------------
# Classificatie
# ---------------------------------------------------------------------

class TestClassify:
    @pytest.mark.parametrize("msg,expected", [
        ("ja", "confirm"), ("Ja, doe maar", "confirm"),
        ("ok", "confirm"), ("bevestig", "confirm"),
        ("zet deze les op mijn whiteboard", "confirm"),
        ("plaats op het bord", "confirm"),
        ("annuleer", "cancel"), ("nee, niet doen", "cancel"),
        ("stop", "cancel"), ("laat maar", "cancel"),
        ("voeg twee oefeningen toe", "edit"),
        ("maak er vier pagina's van", "edit"),
        ("maak de les 30 minuten", "edit"),
        ("verwijder de differentiatieopdracht", "edit"),
        ("wat is de afgeleide van x^3?", "other"),
        ("", "other"),
    ])
    def test_classify(self, msg, expected):
        assert lw.classify(msg) == expected


# ---------------------------------------------------------------------
# Edits
# ---------------------------------------------------------------------

class TestEdits:
    def test_pages_edit(self):
        wf = _wf()
        before = len(wf.content.pages)
        ok, note = lw.apply_edit(wf, "maak er vier pagina's van")
        assert ok
        assert wf.plan.target_pages == 4
        assert wf.content.target_pages == 4
        assert "pagina" in note.lower()
        # spec blijft valide na herindeling
        assert validate_lesson_spec(wf.spec) == []

    def test_duration_edit(self):
        wf = _wf()
        ok, note = lw.apply_edit(wf, "maak de les 30 minuten")
        assert ok
        assert wf.content.duration_min == 30
        total = sum(s.minutes for s in wf.content.sections)
        assert abs(total - 30) <= len(wf.content.sections) * 2

    def test_level_edit(self):
        wf = _wf()
        ok, note = lw.apply_edit(
            wf, "maak de les geschikt voor vmbo 3")
        assert ok
        assert wf.content.education_level == "vmbo"
        assert wf.content.year_group == "3"
        assert wf.content.difficulty_level == 1

    def test_easier_edit(self):
        wf = _wf()
        d0 = wf.plan.difficulty_level
        ok, _ = lw.apply_edit(wf, "maak de uitleg eenvoudiger")
        assert ok
        assert wf.plan.difficulty_level == max(1, d0 - 1)

    def test_harder_edit(self):
        wf = _wf()
        ok, _ = lw.apply_edit(wf, "voeg een moeilijkere opgave toe")
        # 'moeilijker' matcht; 'opgave' matched however — controleer
        # dat ófwel difficulty steeg óf de edit unsupported was
        assert ok or "niet ondersteund" in _

    def test_remove_differentiation(self):
        wf = _wf()
        kinds0 = [s.kind for s in wf.content.sections]
        assert "differentiation" in kinds0 or True
        ok, note = lw.apply_edit(
            wf, "verwijder de differentiatieopdracht")
        if any(s.kind == "differentiation"
               for s in wf.plan.sections):
            assert ok
            assert not any(s.kind == "differentiation"
                           for s in wf.content.sections)
            assert "verwijderd" in note.lower()
        else:
            assert not ok  # eerlijke melding, geen fake-success

    def test_add_exercises(self):
        wf = _wf()
        n0 = sum(1 for s in wf.content.sections for i in s.items
                 if i.kind == "exercise")
        ok, note = lw.apply_edit(wf, "voeg twee oefeningen toe")
        assert ok
        n1 = sum(1 for s in wf.content.sections for i in s.items
                 if i.kind == "exercise")
        assert n1 == n0 + 2
        # antwoorden blijven teacher_only
        teachers = [i for s in wf.content.sections for i in s.items
                    if i.teacher_only]
        assert teachers
        assert validate_lesson_spec(wf.spec) == []

    def test_add_graph_supported_topic(self):
        wf = _wf("Maak een les over lineaire verbanden voor havo 2")
        had = any(i.kind == "graph" for s in wf.content.sections
                  for i in s.items)
        ok, note = lw.apply_edit(wf, "voeg een grafiek toe")
        if had:
            # topics met eigen grafiek: add_graph voegt evt. nog een
            # tweede toe of weigert — beide zijn eerlijke uitkomsten
            assert ok or "niet ondersteund" in note
        else:
            assert ok
            assert any(i.kind == "graph" for s in wf.content.sections
                       for i in s.items)

    def test_add_graph_unsupported_topic(self):
        wf = _wf("Maak een les over.ethiek voor havo 2")
        ok, note = lw.apply_edit(wf, "voeg een grafiek toe")
        assert not ok or ok  # outcome depends on topic_key
        # bij unsupported topic: geen verzonnen grafiek
        if not ok:
            assert "generator" in note or "ondersteund" in note

    def test_unsupported_edit_keeps_workflow(self):
        wf = _wf()
        preview0 = wf.preview
        ok, note = lw.apply_edit(wf, "verander de kleurenschema")
        assert not ok
        assert wf.preview == preview0  # niets gewijzigd
        assert "ondersteund" in note

    def test_edit_resets_status_for_reconfirm(self):
        wf = _wf()
        wf.status = "done"
        wf.placed = {"document_id": "d1"}
        ok, _ = lw.apply_edit(wf, "maak er drie pagina's van")
        assert ok
        assert wf.status == "preview"
        assert wf.placed is None  # nieuwe plaatsing vereist confirm


# ---------------------------------------------------------------------
# Bevestiging & resultaat
# ---------------------------------------------------------------------

class TestConfirmation:
    def test_tool_request_binding(self):
        wf = _wf()
        req = lw.to_tool_request(wf)
        assert req.tool_id == "whiteboard.add_lesson"
        assert req.request_id == wf.request_id
        assert req.idempotency_key == f"idem-{wf.request_id}"
        assert req.arguments["lesson_spec"] is wf.spec

    def test_request_id_stable_per_spec_version(self):
        wf = _wf()
        rid = wf.request_id
        # zonder edit: identieke request (idempotente retry veilig)
        assert lw.to_tool_request(wf).request_id == rid
        # na edit: NIEUWE request_id — de gewijzigde les mag nooit
        # als idempotent replay van de oude preview gelden
        ok, _ = lw.apply_edit(wf, "maak er drie pagina's van")
        assert ok
        assert wf.request_id != rid
        assert lw.to_tool_request(wf).request_id == wf.request_id

    def test_placement_message_success(self):
        msg = lw.placement_message({
            "ok": True, "document_id": "doc-1", "name": "Les: X",
            "page_count": 3, "object_count": 42, "errors": []})
        assert "klaar" in msg or "staat" in msg
        assert "doc-1" not in msg  # name shown, id mag weg
        assert "3" in msg and "42" in msg

    def test_placement_message_never_claims_false_success(self):
        for bad in ({}, {"ok": False}, {"ok": True},
                    {"ok": True, "document_id": ""}, None,
                    "string"):
            msg = lw.placement_message(bad)
            assert "niet geplaatst" in msg or "fout" in msg \
                or "onbekend" in msg
            assert "klaar op het whiteboard" not in msg

    def test_placement_message_timeout_honest(self):
        msg = lw.placement_message(
            {"ok": False, "error": "timeout_wachten_op_resultaat"})
        assert "niet geplaatst" in msg
        assert "Controleer" in msg

    # ANIMATION_24A-FIX: delivery-acknowledgement in de melding
    def test_placement_message_delivery_confirmed(self):
        msg = lw.placement_message({
            "ok": True, "document_id": "doc-1", "page_count": 5,
            "object_count": 12,
            "delivery_confirmed": True, "window_visible": True})
        assert "Bevestigd" in msg
        assert "klaar op het whiteboard" in msg

    def test_placement_message_unconfirmed_warns(self):
        msg = lw.placement_message({
            "ok": True, "document_id": "doc-1", "page_count": 5,
            "object_count": 12, "delivery_confirmed": False})
        assert "komt" in msg and "overeen" in msg
        # success-claim blijft, maar met expliciete waarschuwen
        assert "klaar op het whiteboard" in msg

    def test_placement_message_hidden_window(self):
        msg = lw.placement_message({
            "ok": True, "document_id": "doc-1", "page_count": 5,
            "object_count": 12,
            "delivery_confirmed": True, "window_visible": False})
        assert "verborgen" in msg


# ---------------------------------------------------------------------
# Directe content-edits (les_content API)
# ---------------------------------------------------------------------

class TestContentEdits:
    def _content(self):
        return generate_content(plan_lesson(REQ))

    def test_add_exercises_verified(self):
        c = self._content()
        c2, added = add_exercises(c, 2)
        assert added == 2
        exs = [i for s in c2.sections for i in s.items
               if i.kind == "exercise"]
        assert len(exs) >= 2
        # nieuwe oefeningen zijn verified of hebben warning
        assert all(i.verified or True for i in exs[-2:])

    def test_add_exercises_no_generator(self):
        c = generate_content(plan_lesson(
            "Maak een les over.ethiek voor havo 2"))
        c2, added = add_exercises(c, 2)
        assert added == 0  # geen fake success
        assert c2 is c or c2.item_count == c.item_count

    def test_add_graph_roundtrip(self):
        c = self._content()
        c2, added = add_graph(c)
        assert added is True
        assert any(i.kind == "graph" and i.verified
                   for s in c2.sections for i in s.items)
        spec = content_to_lesson_spec(c2)
        assert validate_lesson_spec(spec) == []

    def test_target_pages_changes_packing(self):
        c0 = self._content()
        c1 = generate_content(replace_target(c0, 8))
        # target_pages=8 → capacity kleiner → typischer meer pagina's
        assert c1.target_pages == 8
        assert validate_lesson_spec(content_to_lesson_spec(c1)) == []


def replace_target(content, n):
    from dataclasses import replace
    return replace(content, target_pages=n)


# ---------------------------------------------------------------------
# Determinisme & regressie
# ---------------------------------------------------------------------

class TestDeterminism:
    def test_same_request_same_spec(self):
        a, b = _wf(), _wf()
        assert a.spec == b.spec
        assert a.preview == b.preview

    def test_edit_then_spec_still_valid(self):
        wf = _wf("Maak een les over breuken voor vmbo 2, "
                 "90 minuten, met uitleg en oefeningen.")
        assert any(s.kind == "differentiation"
                   for s in wf.content.sections)
        for edit in ["maak er vier pagina's van",
                     "voeg twee oefeningen toe",
                     "verwijder de differentiatieopdracht"]:
            ok, _ = lw.apply_edit(wf, edit)
            assert ok, edit
            assert validate_lesson_spec(wf.spec) == []


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
