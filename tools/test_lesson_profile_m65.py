"""M6-5 — tests voor het personalized_nine_slide lesprofiel.

Dekt de 17 acceptatiecriteria uit de spec: exact negen dia's,
witte achtergronden, volgorde, inhoud per dia, twee-koloms
voorbeelden zonder uitwerkingen, exacte dia-6=dia-9 kopie,
bewerkbaarheid, preview, bevestiging en nieuwe documentplaatsing.
Plus regressie op de generieke G4.7-pipeline en spec-validatie.

Geen GUI, geen whiteboard-host, geen providers.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from core import lesson_workflow as lw  # noqa: E402
from core.lesson_generator import plan_lesson  # noqa: E402
from core.lesson_profiles import (  # noqa: E402
    DEFAULT_LESSON_PROFILE, build_lesson_profile, lesson_to_spec,
    SLIDE_COUNT)
from core.lesson_whiteboard import (  # noqa: E402
    validate_lesson_spec, content_to_lesson_spec)
from core.lesson_content import generate_content  # noqa: E402

REQ = ("Maak een wiskundeles over lineaire verbanden voor havo 2, "
       "ongeveer 50 minuten.")

ALLOWED_KINDS = {"text", "formula", "function", "segment", "circle",
                 "triangle", "polygon", "ellipse", "point",
                 "expressie"}


def _lesson(msg=REQ):
    plan = plan_lesson(msg)
    return build_lesson_profile(plan, msg)


def _wf(msg=REQ, profile=None):
    return lw.start(msg, profile=profile)


def _texts(items):
    return [str(i.get("text", "")) for i in items
            if i.get("kind") == "text"]


def _slide(les, no):
    return les.slides[no - 1]


# ---------------------------------------------------------------------
# 1-4. Structuur: negen dia's, wit, volgorde, inhoud
# ---------------------------------------------------------------------

class TestStructure:
    def test_exactly_nine_slides(self):
        les = _lesson()
        assert len(les.slides) == SLIDE_COUNT == 9
        assert [s.slide_no for s in les.slides] == list(range(1, 10))

    def test_all_pages_white_background(self):
        spec = lesson_to_spec(_lesson())
        assert spec["theme"] == "light"
        for p in spec["pages"]:
            assert p["background"]["theme"] == "light"
            assert p["background"]["pattern"] == "blank"
            assert p["format"]["preset"] == "free"
            assert p["format"]["width"] == 1280
            assert p["format"]["height"] == 720

    def test_slide_order_and_kinds(self):
        les = _lesson()
        kinds = [s.kind for s in les.slides]
        assert kinds == ["welcome", "quiz", "explain_1",
                         "practice_1", "homework_talk", "homework",
                         "explain_2", "practice_2", "homework_repeat"]

    def test_content_per_slide(self):
        les = _lesson()
        t1 = _texts(_slide(les, 1).items)
        assert any("Welkom" in t for t in t1)
        assert any("spullen" in t for t in t1)
        assert any("Vandaag leren we" in t for t in t1)
        t2 = _texts(_slide(les, 2).items)
        assert any("Weten jullie het nog" in t for t in t2)
        t3 = _texts(_slide(les, 3).items)
        assert any("Uitleg" in t and "deel 1" in t for t in t3)
        t5 = _texts(_slide(les, 5).items)
        assert t5 == ["Zijn er moeilijkheden met het vorige "
                      "huiswerk?"]

    def test_slide1_topic_auto_filled(self):
        les = _lesson()
        t1 = " ".join(_texts(_slide(les, 1).items))
        assert "lineaire" in t1.lower() or "verbanden" in t1.lower()

    def test_quiz_kind_recorded_and_answers_editable(self):
        les = _lesson()
        assert les.quiz_kind in ("voorkennis", "eerdere_stof")
        items = _slide(les, 2).items
        texts = _texts(items)
        # 3 vragen + docent-antwoordenregel
        assert sum(1 for t in texts
                   if t[:2] in ("1.", "2.", "3.")) == 3
        assert any("Docent" in t and "antwoorden" in t.lower()
                   for t in texts)
        # antwoorden zijn gewone bewerkbare text-items
        ans = [i for i in items if "antwoorden" in
               str(i.get("text", "")).lower()]
        assert ans and all(i["kind"] == "text" for i in ans)

    def test_explain_slides_are_different_blocks(self):
        les = _lesson()
        t3 = set(_texts(_slide(les, 3).items))
        t7 = set(_texts(_slide(les, 7).items))
        # geen identieke uitlegregels tussen blok 1 en blok 2
        overlap = {t for t in t3 & t7 if len(t) > 40}
        assert not overlap, f"herhaling gevonden: {overlap}"
        assert any("deel 2" in t for t in _texts(
            _slide(les, 7).items))

    def test_practice_slides_two_columns_no_solutions(self):
        for no in (4, 8):
            items = _slide(les := _lesson(), no).items
            xs = [i.get("x", 0) for i in items]
            left = [i for i in items if i.get("x", 0) < 400]
            right = [i for i in items if i.get("x", 0) >= 400]
            assert left and right, f"dia {no}: kolommen ontbreken"
            assert any("voorbeeld" in str(i.get("text", "")).lower()
                       for i in left)
            assert any("beurt" in str(i.get("text", "")).lower()
                       for i in right)
            # geen uitwerkingen/antwoorden op de dia
            blob = " ".join(str(i.get("text", "")) for i in items)
            assert "antwoord" not in blob.lower()
            assert "stap" not in blob.lower().replace(
                "stappen", "")  # 'stappen' pas in huiswerk-dia's

    def test_practice_problems_comparable_not_identical(self):
        les = _lesson()
        for no in (4, 8):
            items = _slide(les, no).items
            left = [i for i in items if i.get("x", 0) < 400
                    and i.get("kind") == "text"
                    and not i.get("text", "").startswith(("✎", "→"))]
            right = [i for i in items if i.get("x", 0) >= 400
                     and i.get("kind") == "text"
                     and not i.get("text", "").startswith("✎")]
            lprob = " ".join(i["text"] for i in left)
            rprob = " ".join(i["text"] for i in right)
            assert lprob and rprob
            assert lprob != rprob
            # zelfde leerdoelvaardigheid: beide zijn ejercicio's van
            # dezelfde generator (function-eval bij lineair)
            assert "Bereken" in lprob and "Bereken" in rprob

    def test_slide5_only_fixed_question(self):
        items = _slide(_lesson(), 5).items
        assert len(items) == 1
        assert items[0]["kind"] == "text"

    def test_homework_slide_fixed_template(self):
        items = _slide(_lesson(), 6).items
        blob = " ".join(_texts(items))
        for needle in ("Huiswerk", "Dit maakt iedereen",
                       "Opdrachten op blz.", "Klaar met je huiswerk",
                       "Kijk je antwoorden goed na",
                       "Heb je een vraag", "Kijk eerst goed in je boek",
                       "Vraag het aan je buur", "vinger op"):
            assert needle in blob, needle
        # geen verzonnen opdrachten: de pagina-regel bevat een blank
        assert "____" in blob

    def test_slide9_exact_copy_of_slide6(self):
        les = _lesson()
        i6 = [dict(i) for i in _slide(les, 6).items]
        i9 = [dict(i) for i in _slide(les, 9).items]
        assert i6 == i9

    def test_all_items_are_editable_kinds(self):
        les = _lesson()
        for s in les.slides:
            for it in s.items:
                assert it["kind"] in ALLOWED_KINDS, \
                    f"dia {s.slide_no}: onbekend kind {it['kind']}"
                # tekst/formule gebruiken x/y; wiskunde-objecten
                # cx/cy of pts — een van beide moet aanwezig zijn
                has_pos = any(k in it for k in ("x", "cx", "pts"))
                assert has_pos, \
                    f"dia {s.slide_no}: item zonder positie"

    def test_no_items_outside_slide_bounds(self):
        def _pos(it):
            if "x" in it and "y" in it:
                return it["x"], it["y"]
            if "cx" in it and "cy" in it:
                return it["cx"], it["cy"]
            pts = it.get("pts") or []
            if pts:
                return pts[0][0], pts[0][1]
            return 0.0, 0.0
        for s in _lesson().slides:
            for it in s.items:
                x, y = _pos(it)
                assert -50 <= x <= 1330 and -50 <= y <= 770, \
                    f"dia {s.slide_no}: item ver buiten dia ({x},{y})"


# ---------------------------------------------------------------------
# Spec + validatie
# ---------------------------------------------------------------------

class TestSpec:
    def test_spec_validates_clean(self):
        spec = lesson_to_spec(_lesson())
        assert validate_lesson_spec(spec) == []

    def test_spec_has_nine_pages_and_stats(self):
        spec = lesson_to_spec(_lesson())
        assert len(spec["pages"]) == 9
        assert spec["stats"]["page_count"] == 9
        assert spec["stats"]["profile"] == DEFAULT_LESSON_PROFILE

    def test_spec_rejects_bad_theme(self):
        spec = lesson_to_spec(_lesson())
        spec["theme"] = "neon"
        assert validate_lesson_spec(spec)

    def test_spec_rejects_bad_background(self):
        spec = lesson_to_spec(_lesson())
        spec["pages"][0]["background"]["theme"] = "sepia"
        assert validate_lesson_spec(spec)


# ---------------------------------------------------------------------
# Workflow-integratie: preview, bevestiging, plaatsing
# ---------------------------------------------------------------------

class TestWorkflow:
    def test_start_uses_profile_by_default(self):
        wf = _wf()
        assert wf.profile == DEFAULT_LESSON_PROFILE
        assert len(wf.content.pages) == 9
        assert wf.status == "preview"

    def test_generic_profile_still_works(self):
        wf = _wf(profile="generic")
        assert wf.profile == ""
        assert wf.spec["pages"]  # sectie-pagina's, niet 9 dia's
        kinds = {s.kind for s in wf.content.sections}
        assert "explanation" in kinds or "worked_example" in kinds

    def test_preview_message_shows_nine_slides(self):
        wf = _wf()
        msg = lw.preview_message(wf)
        assert "9 pagina's" in msg or "9" in msg
        assert "profiel" in msg.lower() or "dia" in msg.lower()

    def test_tool_request_carries_profile_spec(self):
        wf = _wf()
        req = lw.to_tool_request(wf)
        assert req.tool_id == "whiteboard.add_lesson"
        spec = req.arguments["lesson_spec"]
        assert spec["profile"] == DEFAULT_LESSON_PROFILE
        assert len(spec["pages"]) == 9
        assert req.request_id == wf.request_id

    def test_confirm_path_unchanged(self):
        """Bevestiging loopt via dezelfde tool-request/idempotency."""
        wf = _wf()
        r1 = lw.to_tool_request(wf)
        r2 = lw.to_tool_request(wf)
        assert r1.request_id == r2.request_id  # idempotent replay

    def test_profile_edit_duration_rebuilds(self):
        wf = _wf()
        ok, note = lw.apply_edit(wf, "maak er 30 minuten van")
        assert ok
        assert len(wf.content.slides) == 9  # nog steeds 9 dia's
        assert wf.content.duration_min == 30

    def test_profile_edit_level_rebuilds(self):
        wf = _wf()
        ok, _ = lw.apply_edit(wf, "voor vmbo 3")
        assert ok
        assert wf.content.education_level == "vmbo"
        assert len(wf.content.slides) == 9

    def test_profile_edit_pages_honestly_refused(self):
        wf = _wf()
        ok, note = lw.apply_edit(wf, "maak er 5 pagina's van")
        assert not ok
        assert "profiel" in note.lower() or "dia" in note.lower()

    def test_profile_edit_exercises_honestly_refused(self):
        wf = _wf()
        ok, note = lw.apply_edit(wf, "voeg twee oefeningen toe")
        assert not ok
        assert "profiel" in note.lower()

    def test_profile_edit_difficulty_rebuilds(self):
        wf = _wf()
        before = wf.plan.difficulty_level
        ok, _ = lw.apply_edit(wf, "maak het moeilijker")
        assert ok
        assert wf.plan.difficulty_level == min(3, before + 1)
        assert len(wf.content.slides) == 9

    def test_edit_new_request_id_no_false_replay(self):
        wf = _wf()
        rid1 = wf.request_id
        lw.apply_edit(wf, "voor vmbo 3")
        assert wf.request_id != rid1

    def test_cancel_and_expiry_unchanged(self):
        wf = _wf()
        assert lw.classify("annuleer") == "cancel"
        assert not lw.is_expired(wf)


# ---------------------------------------------------------------------
# Didactische checks (meer dan structuu)
# ---------------------------------------------------------------------

class TestDidactics:
    def test_two_blocks_different_seed_content(self):
        """Deel 2 moet geen kopie van deel 1 zijn — andere opgaven."""
        les = _lesson()
        p4 = _slide(les, 4)
        p8 = _slide(les, 8)
        probs4 = [i["text"] for i in p4.items
                  if i.get("kind") == "text"
                  and "Bereken" in str(i.get("text", ""))]
        probs8 = [i["text"] for i in p8.items
                  if i.get("kind") == "text"
                  and "Bereken" in str(i.get("text", ""))]
        assert probs4 and probs8
        assert set(probs4).isdisjoint(probs8)

    def test_quiz_and_practice_use_verified_exercises(self):
        """Opgaven komen uit geverifieerde generators (lineair →
        function-eval met exacte antwoorden)."""
        les = _lesson()
        quiz_texts = _texts(_slide(les, 2).items)
        assert any("Bereken f(" in t for t in quiz_texts)
        # verificatie-vlag zit in de generator, niet op de dia;
        # hier controleren we dat de opgave-vorm klopt
        assert all("Gegeven f(x)" in t or "Bereken" in t
                   for t in quiz_texts if t[:2] in ("1.", "2.", "3."))

    def test_different_topic_gets_different_content(self):
        les2 = _lesson("Maak een wiskundeles over breuken voor vmbo 2")
        les1 = _lesson()
        blob1 = str([i.get("text", "") for s in les1.slides
                     for i in s.items])
        blob2 = str([i.get("text", "") for s in les2.slides
                     for i in s.items])
        assert blob1 != blob2
        assert "breuken" in " ".join(_texts(
            _slide(les2, 1).items)).lower()

    def test_unsupported_topic_still_builds_honestly(self):
        """Onbekend onderwerp → sjabloon + warning, geen crash."""
        plan = plan_lesson("Maak een les over xyz-abc-theorie")
        les = build_lesson_profile(plan, "")
        assert len(les.slides) == 9
        assert les.warnings  # eerlijke melding
