"""Fase 6.5 — pipeline-integratie: task-metadata van intent+response+
strategy naar QualityReport.task. Deterministisch, geen Ollama."""

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from apps.marwana_chat import MarwanaChat
from core import teacher_intel as ti
from core.task_intent import classify_task_intent
from core.response_classifier import classify_response
from core.quality_strategy import (
    build_quality_strategy, task_metadata)


PLAN = """# Lesplan: Breuken optellen

**Lesdoel:** Leerlingen kunnen ongelijknamige breuken optellen.
Leerlingen bepalen de KGV.

## Lesopbouw
1. Activatie (10 min): herhaling.
2. Instructie (15 min): demo van 1/2 + 1/3.
3. Oefening (20 min): tweetallen.
4. Afsluiting (5 min): exit-ticket.

## Werkvormen
- Klassikaal
- Think-pair-share

## Differentiatie
- Basis: noemer 12
- Uitdaging: drie breuken

## Evaluatie
Exit-ticket met 3 sommen; formatieve check halverwege.
"""

REVIEW = """## Didactische beoordeling

### Sterke punten
- Duidelijk lesdoel
- Afwisselende werkvormen

### Zwakke punten
- Summiere differentiatie
- Geen formatief evaluatiemoment

### Conclusie
Bruikbaar plan, aan te scherpen. Didactisch onderbouwd oordeel.
"""

GRADE = """## Cijfer: 7,5/10

- Lesdoel: 8/10 — helder
- Werkvormen: 7/10 — afdoende
- Differentiatie: 6/10 — summier
- Evaluatie: 8/10 — exit-ticket

Gemiddelde 7,5/10, onderbouwd door de criteria.
"""

IMPROVED = """## Verbeterd lesplan: Breuken

### Wijzigingen ten opzichte van het origineel
- Lesdoel aangescherpt
- Drie differentiatieniveaus

### Lesdoel
Leerlingen optellen breuken; criterium 8/10.

## Opbouw
1. Activatie (10 min)
2. Instructie (15 min)

## Werkvormen
- Klassikaal, duo

## Evaluatie
Exit-ticket plus formatieve check.
"""

MATH = """## Uitwerking

Eerst gelijke noemer:
5/8 + 3/4 = 5/8 + 6/8 = 11/8
Dus het antwoord is 11/8.
"""

GENERAL = "De hoofdstad van Frankrijk is Parijs, aan de Seine gelegen."


def ctx(*items):
    return [{"role": r, "content": c} for r, c in items]


class TestTaskMetadataAssembly(unittest.TestCase):
    def test_full_metadata_shape(self):
        meta = MarwanaChat._task_metadata(
            "Beoordeel dit lesplan.", REVIEW, ctx(("user", PLAN)))
        self.assertIsNotNone(meta)
        self.assertEqual(set(meta.keys()), {
            "intent", "intent_confidence", "response_type",
            "response_confidence", "secondary_intents",
            "secondary_response_types", "strategy_confidence",
            "strategy_warnings", "referent"})
        self.assertEqual(meta["intent"], "lesson_plan_review")
        self.assertEqual(meta["response_type"], "didactic_review")
        self.assertEqual(meta["referent"]["kind"], "lesson_plan")

    def test_no_text_stored(self):
        meta = MarwanaChat._task_metadata(
            "Beoordeel dit lesplan.", REVIEW, ctx(("user", PLAN)))
        blob = json.dumps(meta)
        # no excerpt / message content may leak into metadata
        self.assertNotIn("Lesdoel", blob)
        self.assertNotIn("Breuken optellen\n\n", blob)

    def test_applies_never_stored_as_status(self):
        # strategy 'applies' is planning, not execution: the task dict
        # must not carry per-check passed/failed results
        meta = MarwanaChat._task_metadata(
            "Maak een lesplan over breuken.", PLAN, None)
        self.assertNotIn("checks", meta)
        self.assertNotIn("passed", json.dumps(meta))
        self.assertNotIn("failed", json.dumps(meta))

    def test_classification_failure_returns_none(self):
        with mock.patch(
                "core.task_intent.classify_task_intent",
                side_effect=RuntimeError("boom")):
            meta = MarwanaChat._task_metadata("x", "y", None)
        self.assertIsNone(meta)

    def test_none_inputs(self):
        meta = MarwanaChat._task_metadata(None, None, None)
        # tolerant: returns a dict or None, never raises
        self.assertTrue(meta is None or isinstance(meta, dict))


class TestScenarioFlows(unittest.TestCase):
    def test_create_plan(self):
        meta = MarwanaChat._task_metadata(
            "Maak een lesplan over breuken.", PLAN, None)
        self.assertEqual(meta["intent"], "lesson_plan_create")
        self.assertEqual(meta["response_type"], "lesson_plan")
        self.assertNotIn("response_type_mismatch",
                         meta["strategy_warnings"])

    def test_review_then_grade_same_plan(self):
        # conversation: user plan -> review -> "geef cijfer"
        context = ctx(("user", PLAN), ("assistant", REVIEW))
        meta = MarwanaChat._task_metadata("Geef mijn plan een cijfer.",
                                          GRADE, context)
        self.assertEqual(meta["intent"], "lesson_plan_grade")
        self.assertEqual(meta["response_type"], "grade_report")
        # referent must be the ORIGINAL plan, not the AI review
        self.assertEqual(meta["referent"]["kind"], "lesson_plan")
        self.assertEqual(meta["referent"]["role"], "user")

    def test_improve_assistant_plan(self):
        context = ctx(("user", "Maak een lesplan over breuken."),
                      ("assistant", PLAN))
        meta = MarwanaChat._task_metadata("Verbeter dit lesplan.",
                                          IMPROVED, context)
        self.assertEqual(meta["intent"], "lesson_plan_improve")
        self.assertEqual(meta["response_type"], "improvement_proposal")
        self.assertEqual(meta["referent"]["role"], "assistant")

    def test_review_asked_plan_produced_mismatch(self):
        meta = MarwanaChat._task_metadata(
            "Beoordeel dit lesplan.", PLAN, ctx(("user", PLAN)))
        self.assertIn("response_type_mismatch", meta["strategy_warnings"])
        self.assertEqual(meta["intent"], "lesson_plan_review")
        self.assertEqual(meta["response_type"], "lesson_plan")

    def test_multiple_plans_ambiguity(self):
        context = ctx(("user", PLAN), ("user", PLAN.replace(
            "Breuken optellen", "Procenten berekenen")))
        meta = MarwanaChat._task_metadata("Beoordeel dit lesplan.",
                                          REVIEW, context)
        # either resolved or honestly unresolved — never a silent guess
        if meta["referent"] is None:
            self.assertTrue(meta["intent_confidence"] in
                            {"low", "medium"})
        else:
            self.assertEqual(meta["referent"]["kind"], "lesson_plan")

    def test_missing_referent(self):
        meta = MarwanaChat._task_metadata("Beoordeel dit lesplan.",
                                          REVIEW, None)
        self.assertIsNone(meta["referent"])
        self.assertIn("missing_referent", meta["strategy_warnings"])

    def test_low_confidence_recorded(self):
        meta = MarwanaChat._task_metadata("Beoordeel dit.", REVIEW, None)
        self.assertIn(meta["intent"], {"general_question",
                                       "lesson_plan_review"})
        # low confidence must surface, never hidden
        if meta["intent"] == "lesson_plan_review":
            self.assertEqual(meta["intent_confidence"], "low")

    def test_math_flow(self):
        meta = MarwanaChat._task_metadata("Bereken 5/8 + 3/4.", MATH, None)
        self.assertEqual(meta["intent"], "math_calculation")
        self.assertEqual(meta["response_type"], "worked_math")

    def test_general_flow(self):
        meta = MarwanaChat._task_metadata(
            "Wat is de hoofdstad van Frankrijk?", GENERAL, None)
        self.assertEqual(meta["intent"], "general_question")
        self.assertEqual(meta["response_type"], "general_explanation")


class TestQualityReportIntegration(unittest.TestCase):
    def test_task_survives_report_roundtrip(self):
        report = ti.QualityReport()
        report.task = MarwanaChat._task_metadata(
            "Beoordeel dit lesplan.", REVIEW, ctx(("user", PLAN)))
        blob = json.dumps(report.to_dict())
        back = ti.QualityReport.from_dict(json.loads(blob))
        self.assertIsNotNone(back.task)
        self.assertEqual(back.task["intent"], "lesson_plan_review")
        self.assertEqual(back.task["referent"]["kind"], "lesson_plan")

    def test_old_report_still_none(self):
        back = ti.QualityReport.from_dict({"math_status": "verified"})
        self.assertIsNone(back.task)

    def test_error_report_has_no_task(self):
        # classification failure path: report without task stays valid
        report = ti.QualityReport(error="mislukt")
        self.assertIsNone(report.task)
        back = ti.QualityReport.from_dict(report.to_dict())
        self.assertIsNone(back.task)
        self.assertEqual(back.error, "mislukt")


class TestMathRegression(unittest.TestCase):
    def test_wrong_claim_still_detected(self):
        # 5B guarantee: the frozen verifier still catches the wrong claim.
        # (5/8+3/4 = 11/8, never 17/8.) Claim must sit on its own line —
        # prose on the '=' line is a known parser limitation, unchanged.
        claims = ti._embedded_math_claims(
            "Uitwerking:\n5/8 + 3/4 = 17/8")
        statuses = {c["status"] for c in claims}
        self.assertIn("incorrect", statuses)

    def test_review_mentioning_math_not_worked_math(self):
        review_math = REVIEW + "\nDe oefeningrekensom 5/8 + 3/4 is " \
                               "foutief uitgewerkt in de opgave."
        r = classify_response(review_math)
        self.assertNotEqual(r.primary_type, "worked_math")


if __name__ == "__main__":
    unittest.main(verbosity=2)
