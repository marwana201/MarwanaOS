"""Fase 6.3 — Quality Strategy Engine tests. Deterministic, no Ollama."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from core.quality_strategy import (
    CHECK_CATALOG, CheckDecision, QualityStrategy,
    build_quality_strategy, strategy_for,
)
from core.task_intent import TaskIntent, classify_task_intent
from core.response_classifier import ResponseType, classify_response


PLAN = """# Lesplan: Breuken optellen

**Lesdoel:** Leerlingen kunnen ongelijknamige breuken optellen.
Leerlingen bepalen de KGV.

## Lesopbouw
1. Activatie (10 min): herhaling.
2. Instructie (15 min): demo.
3. Oefening (20 min): tweetallen.
4. Afsluiting (5 min): exit-ticket.

## Werkvormen
- Klassikaal
- Think-pair-share

## Differentiatie
- Basis: noemer 12
- Uitdaging: drie breuken

## Evaluatie
Exit-ticket met 3 sommen.
"""

REVIEW = """## Didactische beoordeling

### Sterke punten
- Duidelijk lesdoel
- Afwisselende werkvormen

### Zwakke punten
- Summiere differentiatie
- Geen formatief evaluatiemoment

### Conclusie
Bruikbaar plan, aan te scherpen. Dit is een didactisch onderbouwd
oordeel op basis van de criteria.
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


def ti(intent, conf="high", secondary=(), referent=None, reason=""):
    return TaskIntent(intent=intent, confidence=conf, reason=reason,
                      referent=referent, secondary=secondary)


def rt(primary, conf="high", secondary=(), signals=None):
    return ResponseType(primary_type=primary, confidence=conf,
                        reason="test", signals=signals or {},
                        secondary_types=secondary)


def strat(ti_obj, rt_obj):
    return build_quality_strategy(ti_obj, rt_obj)


class TestMatchingCombinations(unittest.TestCase):
    def test_create_x_lesson_plan(self):
        s = strat(ti("lesson_plan_create"), rt("lesson_plan"))
        for c in ("task_alignment", "response_completeness",
                  "response_consistency", "lesson_structure",
                  "lesson_timing", "lesson_goal_quality",
                  "differentiation", "assessment_alignment",
                  "math_claim_detection", "math_verification"):
            self.assertEqual(s.status_of(c), "applies", c)
        # didactic_review is optional — not a second full review
        self.assertIn(s.status_of("didactic_review"),
                      {"applies", "skipped"})
        self.assertNotIn("response_type_mismatch", s.warnings)

    def test_review_x_didactic_review(self):
        s = strat(ti("lesson_plan_review"), rt("didactic_review"))
        self.assertEqual(s.status_of("didactic_review"), "applies")
        self.assertEqual(s.status_of("math_claim_detection"), "applies")
        # lesson_structure is a CREATE control — skipped for reviews
        self.assertEqual(s.status_of("lesson_structure"), "skipped")
        self.assertEqual(s.status_of("lesson_timing"), "skipped")
        self.assertNotIn("response_type_mismatch", s.warnings)

    def test_grade_x_grade_report(self):
        s = strat(ti("lesson_plan_grade"), rt("grade_report"))
        for c in ("task_alignment", "response_completeness",
                  "grade_justification", "grade_consistency"):
            self.assertEqual(s.status_of(c), "applies", c)
        self.assertNotIn("response_type_mismatch", s.warnings)

    def test_improve_x_improvement_proposal(self):
        s = strat(ti("lesson_plan_improve"), rt("improvement_proposal"))
        for c in ("improvement_traceability", "source_preservation",
                  "regression_check", "math_claim_detection",
                  "math_verification"):
            self.assertEqual(s.status_of(c), "applies", c)

    def test_math_calc_x_worked_math(self):
        s = strat(ti("math_calculation"), rt("worked_math"))
        for c in ("task_alignment", "math_claim_detection",
                  "math_verification", "response_consistency"):
            self.assertEqual(s.status_of(c), "applies", c)

    def test_math_explain_x_general(self):
        s = strat(ti("math_explanation"), rt("general_explanation"))
        self.assertEqual(s.status_of("task_alignment"), "applies")
        # math checks apply only when math content signals exist
        s2 = strat(ti("math_explanation"),
                   rt("general_explanation",
                      signals={"worked_math": ["math_tokens:4"]}))
        self.assertEqual(s2.status_of("math_verification"), "applies")

    def test_general_x_general(self):
        s = strat(ti("general_question"), rt("general_explanation"))
        self.assertEqual(s.status_of("task_alignment"), "applies")
        self.assertEqual(s.status_of("lesson_structure"), "skipped")
        self.assertNotIn("response_type_mismatch", s.warnings)


class TestMismatchScenarios(unittest.TestCase):
    def test_review_asked_plan_produced(self):
        s = strat(ti("lesson_plan_review"), rt("lesson_plan"))
        self.assertIn("response_type_mismatch", s.warnings)
        # produced plan still gets plan checks; review check skipped
        self.assertEqual(s.status_of("lesson_structure"), "applies")
        self.assertEqual(s.status_of("didactic_review"), "skipped")
        self.assertEqual(s.status_of("task_alignment"), "applies")

    def test_grade_asked_general_produced(self):
        s = strat(ti("lesson_plan_grade"), rt("general_explanation"))
        self.assertIn("response_type_mismatch", s.warnings)
        self.assertEqual(s.status_of("task_alignment"), "applies")
        self.assertEqual(s.status_of("grade_justification"), "skipped")

    def test_create_asked_review_produced(self):
        s = strat(ti("lesson_plan_create"), rt("didactic_review"))
        self.assertIn("response_type_mismatch", s.warnings)
        self.assertEqual(s.intent, "lesson_plan_create")   # intent kept
        self.assertEqual(s.response_type, "didactic_review")  # response kept
        self.assertEqual(s.status_of("didactic_review"), "applies")
        self.assertEqual(s.status_of("lesson_structure"), "skipped")

    def test_review_with_math_secondary(self):
        s = strat(ti("lesson_plan_review"),
                  rt("didactic_review", secondary=("worked_math",)))
        self.assertEqual(s.status_of("didactic_review"), "applies")
        self.assertEqual(s.status_of("math_claim_detection"), "applies")
        self.assertEqual(s.status_of("math_verification"), "applies")
        # no automatic full lesson-plan suite
        self.assertEqual(s.status_of("lesson_structure"), "skipped")

    def test_plan_with_math_secondary(self):
        s = strat(ti("lesson_plan_create"),
                  rt("lesson_plan", secondary=("worked_math",)))
        self.assertEqual(s.status_of("lesson_structure"), "applies")
        self.assertEqual(s.status_of("math_verification"), "applies")

    def test_grade_report_as_secondary_no_grade_checks(self):
        # grade_report secondary in a review must NOT force grade_consistency
        s = strat(ti("lesson_plan_review"),
                  rt("didactic_review", secondary=("grade_report",)))
        self.assertEqual(s.status_of("grade_consistency"), "skipped")
        self.assertEqual(s.status_of("grade_justification"), "skipped")


class TestUncertaintyAndEdgeCases(unittest.TestCase):
    def test_low_confidence_intent(self):
        s = strat(ti("lesson_plan_review", conf="low"),
                  rt("didactic_review", conf="high"))
        self.assertIn("low_intent_confidence", s.warnings)
        self.assertEqual(s.confidence, "low")
        # still applies/skipped only — never failed
        for c in s.checks:
            self.assertIn(c.status, {"applies", "skipped"})

    def test_low_confidence_response(self):
        s = strat(ti("lesson_plan_create", conf="high"),
                  rt("lesson_plan", conf="low"))
        self.assertIn("low_response_confidence", s.warnings)
        self.assertEqual(s.confidence, "low")

    def test_missing_referent_grade(self):
        s = strat(ti("lesson_plan_grade", referent=None),
                  rt("grade_report"))
        self.assertIn("missing_referent", s.warnings)

    def test_ambiguous_referent_reflected(self):
        s = strat(ti("lesson_plan_grade",
                     referent={"kind": "lesson_plan", "role": "user",
                               "index": 0, "excerpt": "..."}),
                  rt("grade_report"))
        self.assertNotIn("missing_referent", s.warnings)

    def test_combined_intent(self):
        s = strat(ti("lesson_plan_review",
                     secondary=("lesson_plan_improve",)),
                  rt("improvement_proposal"))
        self.assertIn("combined_intent", s.warnings)
        # secondary improve action adds improvement checks on proposal
        self.assertEqual(s.status_of("improvement_traceability"),
                         "applies")

    def test_unknown_intent(self):
        s = build_quality_strategy({"intent": "bogus_intent",
                                    "confidence": "high"},
                                   rt("general_explanation"))
        self.assertIn("unknown_intent", s.warnings)
        self.assertEqual(s.intent, "general_question")
        # unknown != failed: no check reports failed
        for c in s.checks:
            self.assertIn(c.status, {"applies", "skipped"})

    def test_unknown_response_type(self):
        s = build_quality_strategy(ti("lesson_plan_create"),
                                   {"primary_type": "bogus",
                                    "confidence": "high"})
        self.assertIn("unknown_response_type", s.warnings)
        self.assertEqual(s.response_type, "general_explanation")

    def test_empty_inputs(self):
        s = build_quality_strategy(None, None)
        self.assertIn("unknown_intent", s.warnings)
        self.assertIn("unknown_response_type", s.warnings)
        self.assertEqual(s.confidence, "low")

    def test_none_objects(self):
        s = strat(None, None)
        self.assertIsInstance(s, QualityStrategy)
        self.assertTrue(s.checks)

    def test_math_regression(self):
        # 5/8 + 3/4 = 17/8 is WRONG math — but strategy only PLANS checks;
        # verification belongs to math_verifier, not this engine.
        s = strategy_for("Bereken 5/8 + 3/4.", None, MATH)
        self.assertEqual(s.status_of("math_claim_detection"), "applies")
        self.assertEqual(s.status_of("math_verification"), "applies")

    def test_determinism(self):
        a = strat(ti("lesson_plan_review"), rt("lesson_plan"))
        b = strat(ti("lesson_plan_review"), rt("lesson_plan"))
        self.assertEqual(a.to_dict(), b.to_dict())

    def test_no_mutation_of_inputs(self):
        t = ti("lesson_plan_review")
        r = rt("lesson_plan")
        strat(t, r)
        self.assertEqual(t.intent, "lesson_plan_review")
        self.assertEqual(r.primary_type, "lesson_plan")
        self.assertEqual(t.secondary, ())

    def test_only_applies_or_skipped(self):
        for combo in [("lesson_plan_create", "lesson_plan"),
                      ("lesson_plan_review", "didactic_review"),
                      ("lesson_plan_grade", "grade_report"),
                      ("lesson_plan_improve", "improvement_proposal"),
                      ("math_calculation", "worked_math"),
                      ("general_question", "general_explanation")]:
            s = strat(ti(combo[0]), rt(combo[1]))
            for c in s.checks:
                self.assertIn(c.status, {"applies", "skipped"},
                              f"{combo}:{c.check_id}")

    def test_full_catalog_coverage(self):
        # every catalog check appears exactly once in decisions
        s = strat(ti("lesson_plan_create"), rt("lesson_plan"))
        ids = [c.check_id for c in s.checks]
        self.assertEqual(sorted(ids), sorted(CHECK_CATALOG))
        for c in s.checks:
            self.assertIsInstance(c, CheckDecision)

    def test_serialization(self):
        s = strat(ti("lesson_plan_grade"), rt("grade_report"))
        d = s.to_dict()
        self.assertEqual(d["intent"], "lesson_plan_grade")
        self.assertEqual(d["response_type"], "grade_report")
        self.assertTrue(all("status" in c for c in d["checks"]))

    def test_strategy_for_end_to_end(self):
        # scenario A: review request, plan produced
        ctx = [{"role": "user", "content": PLAN}]
        s = strategy_for("Beoordeel dit lesplan.", ctx, PLAN)
        self.assertEqual(s.intent, "lesson_plan_review")
        self.assertEqual(s.response_type, "lesson_plan")
        self.assertIn("response_type_mismatch", s.warnings)


if __name__ == "__main__":
    unittest.main(verbosity=2)
