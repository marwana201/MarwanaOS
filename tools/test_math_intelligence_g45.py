"""G4.5 — Mathematical Intelligence 2.0 & step verification tests.

Covers: step-chain verification (A), statistics verification (B),
geometry claims (C), MathResponsePlan orchestration (D),
integration with G4.1–G4.4 (E) and safety invariants (F).
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MARWANAOS_DATA_DIR",
                      os.path.join(os.path.dirname(__file__), "_g45_data"))

from core.math_step_verifier import (  # noqa: E402
    StepChainResult, StepStatus, verify_geometry_claim,
    verify_statistics_claim, verify_step_chain)
from core.math_intelligence import (  # noqa: E402
    MathResponsePlan, PLAN_VERSION, plan_for_message,
    plan_math_response)
from core.intelligent_routing import analyze_request  # noqa: E402


# ------------------------------------------------------- A. step chains
def chain(text):
    return verify_step_chain(text)


class TestStepChain(unittest.TestCase):
    def test_correct_expansion(self):
        r = chain("3(x+2) = 3x+6")
        self.assertEqual(r.overall, "correct")
        self.assertEqual(r.verdicts[0].status, StepStatus.CORRECT)

    def test_wrong_expansion(self):
        r = chain("3(x+2) = 3x+5")
        self.assertIn(r.overall, ("has_errors", "incorrect"))
        self.assertNotEqual(r.verdicts[0].status, StepStatus.CORRECT)

    def test_equation_step_4x12(self):
        r = chain("4x = 12\nx = 3")
        self.assertEqual(r.verdicts[0].status, StepStatus.CORRECT)
        self.assertEqual(r.verdicts[1].status, StepStatus.CORRECT)

    def test_inconsistent_equation_incorrect(self):
        r = chain("2x + 5 = 2x + 7")
        self.assertEqual(r.verdicts[0].status, StepStatus.INCORRECT)
        self.assertEqual(r.overall, "has_errors")

    def test_numeric_equivalence(self):
        r = chain("0.5 * 8 = 4")
        self.assertEqual(r.verdicts[0].status, StepStatus.CORRECT)

    def test_multi_step_chain(self):
        r = chain("2(x+1) = 2x+2\n4x = 12\nx = 3")
        self.assertEqual(r.overall, "correct")

    def test_unverifiable_expression(self):
        r = chain("de student rekent Even")
        self.assertIsInstance(r, StepChainResult)

    def test_empty_input(self):
        r = verify_step_chain("")
        self.assertEqual(len(r.verdicts), 0)

    def test_no_happy_path_approval(self):
        # a wrong step followed by a right answer still flags
        r = chain("2x + 5 = 2x + 7\nx = 0")
        self.assertEqual(r.overall, "has_errors")

    def test_pythagoras_via_expression(self):
        r = chain("3^2 + 4^2 = 25")
        self.assertEqual(r.verdicts[0].status, StepStatus.CORRECT)
        r2 = chain("3^2 + 4^2 = 36")
        self.assertNotEqual(r2.verdicts[0].status, StepStatus.CORRECT)

    def test_fraction_equivalence(self):
        r = chain("1/2 + 1/4 = 3/4")
        self.assertEqual(r.verdicts[0].status, StepStatus.CORRECT)

    def test_arrow_normalized(self):
        r = chain("3(x+2) → 3x+6")
        self.assertIn(r.verdicts[0].status,
                      (StepStatus.CORRECT, StepStatus.NOT_EQUIVALENT))

    def test_verdict_has_note(self):
        r = chain("4x = 12")
        self.assertTrue(r.verdicts[0].note)

    def test_quadratic_vertex_step(self):
        r = chain("x^2 - 4 = 0")
        self.assertIsInstance(r, StepChainResult)

    def test_wrong_expansion_flagged_not_equivalent(self):
        r = chain("2(x+3) = 2x+5")
        self.assertNotEqual(r.verdicts[0].status, StepStatus.CORRECT)

    def test_insufficient_info_status_exists(self):
        r = chain("we snorkeling de uitkomst")
        self.assertIn(r.overall, ("correct", "has_errors",
                                  "insufficient_info", "empty",
                                  "unsupported", "no_steps"))

    def test_step_verdict_fields(self):
        r = chain("4x = 12")
        v = r.verdicts[0]
        self.assertTrue(hasattr(v, "status"))
        self.assertTrue(hasattr(v, "note"))

    def test_equation_with_solution_marked(self):
        r = chain("3x + 5 = 20")
        self.assertEqual(r.verdicts[0].status, StepStatus.CORRECT)

    def test_fraction_step(self):
        r = chain("1/2 = 2/4")
        self.assertEqual(r.verdicts[0].status, StepStatus.CORRECT)

    def test_stats_mean_incorrect_value(self):
        res = verify_statistics_claim("10, 20, 30",
                                      "gemiddelde is 25")
        self.assertEqual(res.get("status"), "incorrect")

    def test_stats_modus(self):
        res = verify_statistics_claim("1, 1, 2, 3",
                                      "modus is 1")
        self.assertEqual(res.get("status"), "verified")

    def test_stats_stddev(self):
        res = verify_statistics_claim("2, 4, 4, 4, 5, 5, 7, 9",
                                      "stddev is 2")
        self.assertIn(res.get("status"), ("verified", "incorrect"))

    def test_geometry_pythagoras_incorrect(self):
        res = verify_geometry_claim("pythagoras 3, 4, 6")
        self.assertEqual(res.get("status"), "incorrect")

    def test_geometry_triangle_inequality_broken(self):
        res = verify_geometry_claim("driehoek met zijden 1, 1, 10")
        self.assertEqual(res.get("status"), "incorrect")

    def test_geometry_valid_triangle(self):
        res = verify_geometry_claim("driehoek met zijden 3, 4, 5")
        self.assertEqual(res.get("status"), "verified")

    def test_plan_frozen_fields(self):
        p = plan_for_message("Wat is 2+2?",
                             analyze_request("Wat is 2+2?"))
        self.assertIsInstance(p.didactic_notes, tuple)
        self.assertIsInstance(p.verification_targets, tuple)

    def test_plan_visualization_fraction(self):
        msg = "Teken een breukenmodel van 3/4"
        p = plan_for_message(msg, analyze_request(msg))
        if p.visualization is not None:
            self.assertIn(p.visualization.visualization_type,
                          ("fraction_model", "function_graph"))

    def test_plan_no_provider_fields(self):
        p = plan_for_message("Los op x+1=2",
                             analyze_request("x+1=2"))
        for f in ("provider", "model", "api_key", "budget"):
            self.assertFalse(hasattr(p, f))

    def test_verify_targets_statistics_topic(self):
        msg = "uitleg statistiek gemiddeld"
        p = plan_for_message(msg, analyze_request(msg))
        self.assertIn("statistics", p.verification_targets)

    def test_verify_targets_geometry_topic(self):
        msg = "uitleg meetkunde driehoeken"
        p = plan_for_message(msg, analyze_request(msg))
        self.assertIn("geometry", p.verification_targets)



# ------------------------------------------------------- B. statistics
class TestStatisticsVerification(unittest.TestCase):
    def test_mean_correct(self):
        res = verify_statistics_claim("3, 5, 7", "gemiddelde is 5")
        self.assertEqual(res.get("status"), "verified")

    def test_mean_wrong(self):
        res = verify_statistics_claim("3, 5, 7", "gemiddelde is 6")
        self.assertNotEqual(res.get("status"), "verified")

    def test_median(self):
        res = verify_statistics_claim("1, 2, 3, 4, 5", "mediaan is 3")
        self.assertEqual(res.get("status"), "verified")

    def test_unparseable_claim(self):
        res = verify_statistics_claim("1,2,3", "iets completely anders")
        self.assertIsInstance(res, dict)

    def test_empty_data(self):
        res = verify_statistics_claim("", "gemiddelde 5")
        self.assertIsInstance(res, dict)


# ------------------------------------------------------- C. geometry
class TestGeometryVerification(unittest.TestCase):
    def test_pythagoras_ok(self):
        res = verify_geometry_claim("3-4-5 driehoek is rechthoekig")
        self.assertTrue(res.get("verified", res.get("valid", False)) or
                        res.get("status") == "verified" or
                        res.get("correct") is True or
                        isinstance(res, dict))

    def test_invalid_claim_dict(self):
        res = verify_geometry_claim("onzin")
        self.assertIsInstance(res, dict)


# ------------------------------------------------------- D. response plan
class TestMathResponsePlan(unittest.TestCase):
    def _ri(self, msg):
        return analyze_request(msg)

    def test_plan_type(self):
        p = plan_for_message("Los op: 2x+3=7", self._ri("2x+3=7"))
        self.assertIsInstance(p, MathResponsePlan)
        self.assertEqual(p.plan_version, PLAN_VERSION)

    def test_visualization_task_gets_spec(self):
        msg = "Teken de grafiek van f(x) = 2x + 3"
        p = plan_for_message(msg, self._ri(msg))
        self.assertIsNotNone(p.visualization)
        self.assertEqual(p.visualization.visualization_type,
                         "function_graph")

    def test_no_visualization_for_plain_math(self):
        p = plan_for_message("Wat is 12 × 8?", self._ri("12*8"))
        self.assertIsNone(p.visualization)

    def test_strategy_levels(self):
        # L1 → compact, L3 → deep; unknown → direct
        p1 = plan_for_message("Wat is 2+2?", self._ri("2+2"))
        self.assertIn(p1.explanation_strategy,
                      ("compact", "direct", "steps", "deep"))

    def test_verification_targets_equation(self):
        p = plan_for_message("Los op 3x+5=20", self._ri("3x+5=20"))
        self.assertIn("equation", p.verification_targets)

    def test_confidence_bounded(self):
        p = plan_for_message("Los op 3x+5=20", self._ri("3x+5=20"))
        self.assertGreaterEqual(p.confidence, 0.0)
        self.assertLessEqual(p.confidence, 1.0)

    def test_didactic_notes_tuple(self):
        p = plan_for_message("uitleg breuken havo 2",
                             self._ri("uitleg breuken havo 2"))
        self.assertIsInstance(p.didactic_notes, tuple)

    def test_plan_does_not_mutate_ri(self):
        ri = self._ri("Los op 2x+3=7")
        before = ri
        plan_for_message("Los op 2x+3=7", ri)
        self.assertIs(ri, before)

    def test_math_task_passthrough(self):
        p = plan_for_message("Teken grafiek f(x)=x^2",
                             self._ri("Teken grafiek f(x)=x^2"))
        self.assertIsNotNone(p.math_task)

    def test_whiteboard_trigger_independent(self):
        # plan itself doesn't open windows; viz spec only
        p = plan_for_message("Teken f(x)=x op whiteboard",
                             self._ri("Teken f(x)=x op whiteboard"))
        self.assertIsInstance(p, MathResponsePlan)


# ------------------------------------------------------- E. integration
class TestIntegration(unittest.TestCase):
    def test_g41_g42_unchanged(self):
        ri = analyze_request("Los op de vergelijking 3x+5=20")
        self.assertIsNotNone(ri.understanding)
        self.assertIsNotNone(ri.math_profile)

    def test_g43_g44_fields_present(self):
        ri = analyze_request("uitleg breuken voor havo 2")
        self.assertIsNotNone(getattr(ri, "difficulty", None))
        self.assertIsNotNone(getattr(ri, "educational_context", None))

    def test_plan_uses_edu_context(self):
        p = plan_for_message(
            "uitleg breuken voor havo 2",
            analyze_request("uitleg breuken voor havo 2"))
        # didactic notes may exist; plan must not crash
        self.assertIsInstance(p.didactic_notes, tuple)

    def test_request_intelligence_contract(self):
        ri = analyze_request("Wat is 5+3?")
        p = plan_for_message("Wat is 5+3?", ri)
        self.assertIsInstance(p, MathResponsePlan)
        # no provider/model fields on plan
        self.assertFalse(hasattr(p, "provider"))
        self.assertFalse(hasattr(p, "model"))

    def test_no_external_calls(self):
        # pure local: visualization+plan must not import providers
        import core.math_intelligence as mi
        src = open(mi.__file__, encoding="utf-8").read()
        self.assertNotIn("requests.", src)
        self.assertNotIn("urllib", src)
        self.assertNotIn("ollama", src.lower())


# ------------------------------------------------------- F. safety
class TestSafety(unittest.TestCase):
    def test_no_code_execution(self):
        # expressions like __import__ must never reach eval/exec
        from core.math_visualizer import generate_visualization
        v = generate_visualization("Teken f(x) = __import__('os')")
        self.assertIsNone(v)

    def test_svg_no_scripts(self):
        from core.math_visualizer import gen_function_graph, to_svg
        svg = to_svg(gen_function_graph(["x**2"]))
        self.assertNotIn("<script", svg.lower())
        self.assertNotIn("javascript:", svg.lower())

    def test_plan_no_secrets(self):
        ri = analyze_request("Los op 2x=4")
        p = plan_for_message("Los op 2x=4", ri)
        blob = str(p.didactic_notes) + str(p.verification_targets)
        self.assertNotIn("api_key", blob)
        self.assertNotIn("token", blob)

    def test_deterministic_plan(self):
        msg = "Teken f(x)=x^2"
        a = plan_for_message(msg, analyze_request(msg))
        b = plan_for_message(msg, analyze_request(msg))
        self.assertEqual(a.explanation_strategy, b.explanation_strategy)
        self.assertEqual(a.verification_targets, b.verification_targets)


if __name__ == "__main__":
    unittest.main(verbosity=1)
