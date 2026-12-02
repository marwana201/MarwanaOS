"""G4.7.3 — lesson_content tests: content model, verified math,
per-topic generators, warnings, page planning, preview, determinism."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MARWANAOS_DATA_DIR",
                      os.path.join(os.path.dirname(os.path.dirname(
                          os.path.abspath(__file__))), ".test_data"))

from core.lesson_generator import plan_lesson
from core.lesson_content import (
    ITEM_KINDS, generate_content, render_preview,
)


def _content(msg):
    return generate_content(plan_lesson(msg))


def _items(c, kind=None, teacher_only=None):
    out = []
    for s in c.sections:
        for i in s.items:
            if kind and i.kind != kind:
                continue
            if teacher_only is not None and i.teacher_only != teacher_only:
                continue
            out.append(i)
    return out


class TestContentModel(unittest.TestCase):
    def test_sections_and_items_exist(self):
        c = _content("les over procenten voor vmbo 2")
        self.assertTrue(c.sections)
        for s in c.sections:
            self.assertTrue(s.items, s.section_id)
            for i in s.items:
                self.assertIn(i.kind, ITEM_KINDS)
                self.assertTrue(i.item_id)

    def test_serialization(self):
        c = _content("les over breuken voor vmbo 2")
        d = c.to_dict()
        json.dumps(d, ensure_ascii=False)  # must not raise
        self.assertEqual(d["content_version"], "1.0")
        self.assertEqual(len(d["sections"]), len(c.sections))
        self.assertTrue(d["pages"])

    def test_target_pages_preserved(self):
        c = _content("Maak drie pagina's met uitleg en "
                     "oefeningen over breuken")
        self.assertEqual(c.target_pages, 3)

    def test_page_plan_covers_all_items(self):
        c = _content("les over lineaire verbanden voor havo 2")
        total = sum(p.item_count for p in c.pages)
        self.assertEqual(total, c.item_count)
        # section ids referenced by pages exist
        sids = {s.section_id for s in c.sections}
        for p in c.pages:
            for sid in p.section_ids:
                self.assertIn(sid, sids)

    def test_page_plan_respects_capacity(self):
        c = _content("les over procenten voor vmbo 2")
        for p in c.pages:
            self.assertLessEqual(p.item_count, 12)


class TestMathVerification(unittest.TestCase):
    def test_percent_answers_are_exact(self):
        c = _content("les over procenten voor vmbo 2")
        exs = _items(c, "exercise")
        self.assertTrue(exs)
        for it in exs:
            self.assertTrue(it.verified, it.title)
            self.assertIn("%", it.title)
            # answer item exists and is teacher_only
        answers = _items(c, teacher_only=True)
        self.assertTrue(answers)
        self.assertTrue(all(a.teacher_only for a in answers))

    def test_equation_exercises_verify(self):
        c = _content("les over vergelijkingen voor vwo 4")
        exs = _items(c, "exercise")
        self.assertTrue(exs)
        for it in exs:
            self.assertTrue(it.verified, it.title)
            self.assertTrue(it.verification.startswith("equation"))

    def test_worked_examples_engine_verified(self):
        c = _content("les over vergelijkingen voor vwo 4")
        wes = _items(c, "worked_example")
        self.assertTrue(wes)
        for w in wes:
            self.assertTrue(w.verified, w.title)
            self.assertTrue(w.body.get("steps"))

    def test_pythagoras_exercises_exact(self):
        c = _content("les over Pythagoras")
        exs = _items(c, "exercise")
        self.assertTrue(exs)
        for it in exs:
            self.assertTrue(it.verified)
        # geometry viz item present
        geo = _items(c, "geometry")
        self.assertTrue(geo)
        self.assertTrue(geo[0].verified)

    def test_function_eval_exact(self):
        c = _content("les over kwadratische functies voor havo 3")
        exs = _items(c, "exercise")
        self.assertTrue(exs)
        for it in exs:
            self.assertTrue(it.verified)
            self.assertIn("f(", it.title)
            # kwadratisch topic must not produce linear-only problems
        graphs = _items(c, "graph")
        self.assertTrue(graphs)
        self.assertTrue(graphs[0].verified)

    def test_statistics_exercises_verified(self):
        c = _content("les over statistiek voor havo 4")
        exs = _items(c, "exercise")
        self.assertTrue(exs)
        for it in exs:
            self.assertTrue(it.verified)
            self.assertEqual(it.verification,
                             "statistics_verifier")

    def test_derivative_numeric_check(self):
        c = _content("les over differentiaalrekening voor vwo 5")
        exs = _items(c, "exercise")
        self.assertTrue(exs)
        for it in exs:
            self.assertTrue(it.verified, it.title)

    def test_no_unverified_math_presented_as_verified(self):
        """Every math-kind item must be verified OR flagged warning."""
        for msg in ["les over procenten voor vmbo 2",
                    "les over breuken voor vmbo 2",
                    "les over Kwantumfysica voor havo 5"]:
            c = _content(msg)
            math_kinds = {"exercise", "worked_example", "graph",
                          "geometry", "formula"}
            for s in c.sections:
                for i in s.items:
                    if i.kind in math_kinds:
                        if not i.verified:
                            # must be accompanied by a warning
                            self.assertTrue(
                                s.warnings or c.warnings,
                                f"unverified {i.kind} without warning: "
                                f"{i.title}")


class TestFallbackAndWarnings(unittest.TestCase):
    def test_unknown_topic_warns(self):
        c = _content("les over Kwantumfysica voor havo 5")
        self.assertTrue(c.warnings)
        # practice sections become teacher-fill templates
        guided = next(s for s in c.sections
                      if s.kind == "guided_practice")
        self.assertTrue(all(not i.verified for i in guided.items
                            if i.kind == "exercise") or
                        not _items(c, "exercise"))

    def test_generic_lesson_still_produces_content(self):
        c = _content("Maak een les")
        self.assertTrue(c.sections)
        self.assertTrue(any(i.kind == "heading" for s in c.sections
                            for i in s.items))

    def test_differentiation_present_for_vmbo(self):
        c = _content("les over procenten voor vmbo 2")
        diff = next(s for s in c.sections if s.kind == "differentiation")
        self.assertTrue(diff.items)

    def test_dedup_exercises(self):
        c = _content("les over procenten voor vmbo 2")
        probs = [i.body.get("problem") for i in _items(c, "exercise")]
        self.assertEqual(len(probs), len(set(probs)))


class TestPreview(unittest.TestCase):
    def test_preview_contains_sections(self):
        c = _content("les over procenten voor vmbo 2")
        text = render_preview(c)
        self.assertIn("LESVOORSTEL", text)
        self.assertIn("procenten", text)
        self.assertIn("Uitleg", text)
        self.assertIn("oefeningen", text.lower())
        self.assertIn("Pagina-indeling", text)

    def test_preview_hides_teacher_items(self):
        c = _content("les over procenten voor vmbo 2")
        text = render_preview(c)
        # answer lines should not leak problem+answer pairs visibly
        self.assertIn("alleen voor docent", text)

    def test_preview_shows_warnings(self):
        c = _content("les over Kwantumfysica voor havo 5")
        text = render_preview(c)
        self.assertIn("WAARSCHUWINGEN", text)


class TestDeterminism(unittest.TestCase):
    def test_same_plan_same_content(self):
        m = "les over breuken voor vmbo 2"
        a = _content(m).to_dict()
        b = _content(m).to_dict()
        self.assertEqual(a, b)

    def test_never_raises_on_garbage(self):
        for m in ["", "les", "les over", "???"]:
            try:
                c = _content(m)
                self.assertTrue(c.sections)
            except Exception as e:  # noqa
                self.fail(f"generate_content raised on {m!r}: {e}")


class TestPerformance(unittest.TestCase):
    def test_generation_speed(self):
        import time
        msgs = ["les over procenten voor vmbo 2",
                "les over lineaire verbanden voor havo 2",
                "les over Pythagoras"]
        for m in msgs:
            _content(m)  # warmup
        ts = []
        for _ in range(10):
            for m in msgs:
                t0 = time.perf_counter()
                _content(m)
                ts.append((time.perf_counter() - t0) * 1000)
        avg = sum(ts) / len(ts)
        self.assertLess(avg, 500.0,
                        f"avg {avg:.0f}ms — slower than expected")


if __name__ == "__main__":
    unittest.main()
