"""Fase 6.6 — task-metadata weergave in het kwaliteitsrapport.
Display-model tests; geen Tk-afhankelijkheid."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from apps.marwana_chat import _quality_report_model, _task_metadata_section


FULL_TASK = {
    "intent": "lesson_plan_review",
    "intent_confidence": "high",
    "response_type": "didactic_review",
    "response_confidence": "medium",
    "secondary_intents": ["lesson_plan_grade"],
    "secondary_response_types": ["worked_math"],
    "strategy_confidence": "medium",
    "strategy_warnings": ["response_type_mismatch",
                          "missing_referent"],
    "referent": {"kind": "lesson_plan", "role": "user", "index": 1},
}

BASE_Q = {"overall_status": "attention", "answer_type": "lesson_plan",
          "math_status": "not_checked"}


def sections_with_task(task):
    q = dict(BASE_Q)
    if task is not ...:
        q["task"] = task
    return _quality_report_model(q)


def find_task_section(sections):
    for s in sections:
        if s.get("title") == "Taakcontext en classificatie":
            return s
    return None


class TestTaskSection(unittest.TestCase):
    def test_full_metadata(self):
        sec = find_task_section(sections_with_task(FULL_TASK))
        self.assertIsNotNone(sec)
        self.assertTrue(sec.get("collapsible"))
        text = " | ".join(f"{l}: {v}" for l, v, _ in sec["rows"])
        self.assertIn("lesplan beoordelen", text)
        self.assertIn("didactische beoordeling", text)
        self.assertIn("intent: hoog", text)
        self.assertIn("antwoord: gemiddeld", text)
        self.assertIn("lesplan", text)  # referent
        self.assertIn("jouw bericht", text)
        self.assertIn("lesplan becijferen", text)  # secondary intent
        self.assertIn("uitgewerkte berekening", text)  # secondary resp
        # warnings explained in Dutch
        self.assertIn("wijkt af", text)
        self.assertIn("Geen eenduidige bron", text)

    def test_task_none_no_section(self):
        self.assertIsNone(find_task_section(sections_with_task(None)))

    def test_task_missing_key_no_section(self):
        self.assertIsNone(find_task_section(sections_with_task({})))

    def test_old_report_without_task_key(self):
        # pre-6.4 dict: no 'task' key at all
        sections = _quality_report_model(dict(BASE_Q))
        self.assertIsNone(find_task_section(sections))
        # and all legacy sections still render
        titles = [s["title"] for s in sections]
        self.assertIn("Beoordeling", titles)
        self.assertIn("Wiskundige controle (deterministisch)", titles)

    def test_partial_metadata(self):
        sec = find_task_section(sections_with_task(
            {"intent": "math_calculation"}))
        self.assertIsNotNone(sec)
        text = " | ".join(f"{l}: {v}" for l, v, _ in sec["rows"])
        self.assertIn("wiskundige berekening", text)
        self.assertNotIn("Antwoordtype:", text.split("|", 1)[0])

    def test_unknown_values_shown_raw_not_invented(self):
        sec = _task_metadata_section(
            {"intent": "onbekende_intentie",
             "response_type": "onbekend_type"})
        text = " | ".join(v for _, v, _ in sec["rows"])
        self.assertIn("onbekende_intentie", text)
        self.assertIn("onbekend_type", text)

    def test_unknown_warning_shown_raw(self):
        sec = _task_metadata_section({"strategy_warnings": ["custom_warn"]})
        text = " | ".join(v for _, v, _ in sec["rows"])
        self.assertIn("custom_warn", text)

    def test_invalid_task_type_ignored(self):
        for bad in ("tekst", 42, ["x"], None):
            sections = sections_with_task(bad)
            self.assertIsNone(find_task_section(sections))

    def test_semantics_note_present(self):
        sec = _task_metadata_section(FULL_TASK)
        text = " | ".join(v for _, v, _ in sec["rows"])
        self.assertIn("geen kwaliteitslabels", text)
        self.assertIn("nog niet uitgevoerd", text)

    def test_confidence_not_a_grade(self):
        sec = _task_metadata_section({"intent_confidence": "low"})
        rows = {l: (v, tone) for l, v, tone in sec["rows"]}
        self.assertEqual(rows["Betrouwbaarheid"][0], "intent: laag")
        self.assertEqual(rows["Betrouwbaarheid"][1], "muted")

    def test_task_is_last_section(self):
        sections = sections_with_task(FULL_TASK)
        self.assertEqual(sections[-1]["title"],
                         "Taakcontext en classificatie")

    def test_no_task_in_legacy_model_unchanged(self):
        # legacy report: model output identical whether or not task key
        # exists with None
        a = _quality_report_model(dict(BASE_Q))
        b = _quality_report_model({**BASE_Q, "task": None})
        self.assertEqual([s["title"] for s in a],
                         [s["title"] for s in b])


if __name__ == "__main__":
    unittest.main(verbosity=2)
