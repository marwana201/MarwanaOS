"""G4.7.2 — lesson_generator tests: plan structure, levels, durations,
section selection, determinism, serialization, edge cases."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MARWANAOS_DATA_DIR",
                      os.path.join(os.path.dirname(os.path.dirname(
                          os.path.abspath(__file__))), ".test_data"))

from core.lesson_generator import (
    DEFAULT_DURATION_MIN, SECTION_KINDS, LessonPlan, is_lesson_request,
    plan_lesson,
)


class TestLessonRequestDetection(unittest.TestCase):
    def test_lesson_phrases_detected(self):
        for m in [
            "Maak een wiskundeles over lineaire verbanden voor havo 2",
            "Maak een complete les over procenten voor vmbo 2",
            "introductieles over Pythagoras",
            "lesvoorbereiding breuken",
            "lesopdracht statistiek",
            "Maak drie pagina's met uitleg en oefeningen over breuken",
        ]:
            self.assertTrue(is_lesson_request(m), m)

    def test_non_lesson_phrases_rejected(self):
        for m in [
            "Wat is de afgeleide van x^3?",
            "Leg lineaire verbanden uit",
            "Hoeveel is 12 x 15?",
            "",
            None,
        ]:
            self.assertFalse(is_lesson_request(m or ""), m)


class TestPlanStructure(unittest.TestCase):
    def test_full_arc_for_standard_lesson(self):
        p = plan_lesson("Maak een les over procenten voor vmbo 2")
        kinds = [s.kind for s in p.sections]
        self.assertEqual(kinds[0], "title_goal")
        self.assertEqual(kinds[-1], "summary")
        for required in ("explanation", "worked_example",
                         "guided_practice"):
            self.assertIn(required, kinds)
        # canonical order preserved
        order = [SECTION_KINDS.index(k) for k in kinds]
        self.assertEqual(order, sorted(order))

    def test_minutes_sum_to_duration(self):
        for dur_msg, expected in [
            ("les over breuken, 30 minuten", 30),
            ("les over breuken, anderhalf uur", None),
        ]:
            p = plan_lesson(dur_msg)
            self.assertEqual(p.total_minutes, p.duration_min)
            if expected:
                self.assertEqual(p.duration_min, expected)

    def test_duration_parsing(self):
        self.assertEqual(plan_lesson("les over x, 45 minuten").duration_min, 45)
        self.assertEqual(plan_lesson("les over x, 2 uur").duration_min, 120)
        self.assertEqual(plan_lesson("les over x").duration_min,
                         DEFAULT_DURATION_MIN)
        self.assertEqual(plan_lesson("les over x", duration_min=70).duration_min, 70)

    def test_duration_clamped(self):
        self.assertEqual(plan_lesson("les over x, 500 minuten").duration_min, 240)
        self.assertEqual(plan_lesson("les over x, 5 minuten").duration_min, 15)

    def test_lesson_count_warns(self):
        p = plan_lesson("Maak drie lessen over breuken")
        self.assertTrue(any("lessen" in w for w in p.warnings))


class TestContextExtraction(unittest.TestCase):
    def test_level_and_year(self):
        p = plan_lesson("les over procenten voor havo 3")
        self.assertEqual(p.education_level, "havo")
        self.assertEqual(p.year_group, "havo 3")

    def test_explicit_topic_beats_category(self):
        p = plan_lesson("les over Pythagoras")
        self.assertEqual(p.topic, "pythagoras")
        p2 = plan_lesson("les over lineaire verbanden voor havo 2")
        self.assertEqual(p2.topic, "lineaire verbanden")

    def test_target_pages(self):
        p = plan_lesson("Maak drie pagina's met uitleg en oefeningen over breuken")
        self.assertEqual(p.target_pages, 3)
        self.assertTrue(any("pagina" in w for w in p.warnings))
        self.assertIsNone(plan_lesson("les over breuken").target_pages)

    def test_generic_fallback_warns(self):
        p = plan_lesson("Maak een les")
        self.assertEqual(p.topic, "wiskunde")
        self.assertTrue(p.warnings)

    def test_conversation_context_carries_level(self):
        conv = [{"role": "user", "content": "les over procenten voor vmbo 2"}]
        p = plan_lesson("maak er een les van", conversation=conv)
        self.assertIsNotNone(p.education_level)


class TestDidacticSelection(unittest.TestCase):
    def test_differentiation_for_vmbo(self):
        p = plan_lesson("les over procenten voor vmbo 2")
        self.assertTrue(p.differentiation)
        self.assertIn("differentiation", [s.kind for s in p.sections])

    def test_short_lesson_merges_practice(self):
        p = plan_lesson("les over breuken, 25 minuten")
        kinds = [s.kind for s in p.sections]
        self.assertNotIn("independent_practice", kinds)
        self.assertIn("guided_practice", kinds)

    def test_prior_knowledge_included_by_default(self):
        # 50-minute lessons afford a prior-knowledge activation slot
        p = plan_lesson("les over breuken")
        self.assertIn("prior_knowledge", [s.kind for s in p.sections])

    def test_examples_scale_with_difficulty(self):
        # havo/vwo-level asks tend to higher difficulty → >=1 example
        p = plan_lesson("les over kwadratische functies voor vwo 5, "
                        "met verdiepende opgaven")
        ex = next(s for s in p.sections if s.kind == "worked_example")
        self.assertGreaterEqual(ex.examples, 1)

    def test_sections_have_difficulty_and_ids(self):
        p = plan_lesson("les over statistiek voor havo 4")
        for s in p.sections:
            self.assertTrue(s.section_id.startswith("sec-"))
            self.assertIn(s.difficulty, (1, 2, 3))
            self.assertTrue(s.title)
            self.assertTrue(s.intent)


class TestDeterminismAndSerialization(unittest.TestCase):
    def test_deterministic(self):
        m = "les over breuken voor vmbo 2"
        a, b = plan_lesson(m), plan_lesson(m)
        self.assertEqual(a.to_dict(), b.to_dict())

    def test_to_dict_roundtrip_shape(self):
        p = plan_lesson("les over procenten voor vmbo 2")
        d = p.to_dict()
        self.assertEqual(d["topic"], "procenten")
        self.assertEqual(d["plan_version"], "1.0")
        self.assertEqual(len(d["sections"]), len(p.sections))
        self.assertEqual(d["sections"][0]["kind"], "title_goal")
        json_ok = __import__("json").dumps(d, ensure_ascii=False)
        self.assertIn("procenten", json_ok)

    def test_never_raises_on_garbage(self):
        for m in ["", "???", "les", "les over", "99999999", "les over " + "x" * 500]:
            try:
                p = plan_lesson(m)
                self.assertIsInstance(p, LessonPlan)
            except Exception as e:  # noqa
                self.fail(f"plan_lesson raised on {m!r}: {e}")


if __name__ == "__main__":
    unittest.main()
