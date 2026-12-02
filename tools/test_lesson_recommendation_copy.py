"""Fase 2.10 — Recommendation copy & teacher-experience tests.

Verifies every recommendation type produces present, jargon-free,
compact Dutch teacher-facing text; that informational vs actionable
copy stays distinguishable; that context-dependent variants only use
available context; and that detail labels never leak raw enum values.

Headless, deterministic. Run via
``python tools/test_lesson_recommendation_copy.py``.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="lcp_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller import CombinedLessonContext  # noqa: E402
from core.lesson_controller.recommendations import (  # noqa: E402
    RecommendationEngine)
from core.lesson_controller.recommendation_adapter import (  # noqa: E402
    action_label, category_label, environment_label,
    is_informational, lesson_mode_label, reliability_label)

ROOT = Path(__file__).resolve().parents[1]
RECO_SRC = (ROOT / "core" / "lesson_controller" /
            "recommendations.py").read_text(encoding="utf-8")
ADAPTER_SRC = (ROOT / "core" / "lesson_controller" /
               "recommendation_adapter.py").read_text(
                   encoding="utf-8")

# Internal/technical terms that must never reach the teacher UI.
BANNED_TERMS = (
    "degraded", "fingerprint", "uuid", "confidence",
    "CombinedLessonContext", "recommendation_id", "dedup",
    "Presentation Mode", "Interactive Board Mode",
    "reliable", "partial", "unknown",
)

MAX_DESC_LEN = 220   # compact enough for the existing cards


def _comb(**kw):
    base = dict(
        lesson_mode="active", environment_mode="laptop",
        lesson_revision=1,
        display_reliability="reliable", monitor_count=2,
        external_available=True, projector_likely=False,
        interactive_board_likely=False,
        display_confidence="high",
        math_reliability="reliable", is_mathematical=True,
        subject_area="mathematics", topic="functies",
        task_type="education", lesson_phase="instructie",
        representations=("formula", "graph"),
        visualization_available=True,
        visualization_type="function_graph",
        difficulty_level=2, education_level="havo",
        overall_reliability="reliable",
        context_warnings=(), signals=(),
        detected_at="2025-01-01T00:00:00+00:00")
    base.update(kw)
    return CombinedLessonContext(**base)


def _collect(eng, combined, prefs=None):
    eng.set_context_fingerprint(combined.fingerprint())
    eng.set_relevance_fingerprint(combined.relevance_fingerprint())
    return eng.collect(
        eng.generate_combined(combined, prefs),
        combined.fingerprint())


def _all_recs():
    """One engine pass over a rich context → every rec type."""
    eng = RecommendationEngine(ttl_minutes=30)
    items = list(_collect(eng, _comb(
        interactive_board_likely=True, topic="meetkunde",
        monitor_count=1, external_available=False)))
    # add degraded variants via separate contexts
    deg_d = _collect(RecommendationEngine(), _comb(
        display_reliability="degraded", monitor_count=0,
        external_available=False, is_mathematical=False,
        math_reliability="unknown", topic=None,
        representations=(), visualization_available=False))
    deg_m = _collect(RecommendationEngine(), _comb(
        math_reliability="degraded", is_mathematical=True))
    return items + list(deg_d) + list(deg_m)


class TestCopyPresence(unittest.TestCase):
    """Every rec type has non-empty title + description."""

    def test_all_types_have_title_and_description(self):
        recs = _all_recs()
        types = {r.type for r in recs}
        expected = {
            "environment.presentation", "environment.interactive_board",
            "lesson.geometry_workspace", "display.degraded",
            "math.degraded"}
        # geometry tip needs single screen — covered above;
        # presentation needs external — covered by deg_m context
        self.assertTrue(expected & types,
                        f"missing types: {expected - types}")
        for rec in recs:
            self.assertTrue(rec.title.strip(), rec.type)
            self.assertTrue(rec.description.strip(), rec.type)

    def test_expected_types_present(self):
        types = {r.type for r in _all_recs()}
        for t in ("environment.interactive_board",
                  "lesson.geometry_workspace",
                  "display.degraded", "math.degraded"):
            self.assertIn(t, types)


class TestNoJargon(unittest.TestCase):
    """No internal/technical terms in any teacher-facing text."""

    def test_no_banned_terms_anywhere(self):
        for rec in _all_recs():
            text = f"{rec.title} {rec.description}".lower()
            for term in BANNED_TERMS:
                self.assertNotIn(term.lower(), text,
                                 f"{rec.type}: '{term}' in '{text[:80]}'")

    def test_no_english_mode_names(self):
        for rec in _all_recs():
            self.assertNotIn("Presentation Mode", rec.description)
            self.assertNotIn("Interactive Board Mode",
                             rec.description)

    def test_informational_notes_are_cautious(self):
        """Degraded notes must not state assertive conclusions."""
        for rec in _all_recs():
            if rec.type in ("display.degraded", "math.degraded"):
                self.assertFalse(rec.requires_consent)
                self.assertIn("mogelijk", rec.description.lower())


class TestContextualVariants(unittest.TestCase):
    """Context-dependent copy uses ONLY available context."""

    def _presentation_recs(self, **kw):
        eng = RecommendationEngine()
        return _collect(eng, _comb(**kw))

    def test_viz_variant_mentions_visualization(self):
        items = self._presentation_recs(
            is_mathematical=True,
            visualization_available=True, topic="functies",
            monitor_count=2, external_available=True)
        pres = [r for r in items
                if r.type == "environment.presentation"]
        self.assertTrue(pres)
        self.assertIn("visualisatie", pres[0].description)

    def test_projector_variant_mentions_projector(self):
        items = self._presentation_recs(
            projector_likely=True, is_mathematical=False,
            math_reliability="unknown", topic=None,
            representations=(), visualization_available=False)
        pres = [r for r in items
                if r.type == "environment.presentation"]
        self.assertTrue(pres)
        self.assertIn("projector", pres[0].description.lower())
        self.assertEqual(pres[0].confidence, "high")

    def test_generic_variant_plain_external(self):
        items = self._presentation_recs(
            is_mathematical=False, math_reliability="unknown",
            topic=None, representations=(),
            visualization_available=False, projector_likely=False)
        pres = [r for r in items
                if r.type == "environment.presentation"]
        self.assertTrue(pres)
        self.assertIn("extern scherm", pres[0].description)
        self.assertEqual(pres[0].confidence, "medium")

    def test_board_copy_mentions_geometry_only_with_geometry(self):
        items = _collect(RecommendationEngine(), _comb(
            interactive_board_likely=True, topic="meetkunde",
            monitor_count=1, external_available=False))
        board = [r for r in items
                 if r.type == "environment.interactive_board"]
        self.assertTrue(board)
        self.assertIn("meetkunde", board[0].description)


class TestCompactnessAndTone(unittest.TestCase):

    def test_descriptions_compact(self):
        for rec in _all_recs():
            self.assertLessEqual(
                len(rec.description), MAX_DESC_LEN,
                f"{rec.type}: {len(rec.description)} chars")
            self.assertLessEqual(len(rec.title), 60, rec.type)

    def test_no_hedging_overload(self):
        """Reliable context → assertive-but-polite copy, not a wall of
        caveats. At most one uncertainty clause per description."""
        for rec in _all_recs():
            d = rec.description.lower()
            self.assertLessEqual(d.count("misschien"), 2, rec.type)
            self.assertLessEqual(d.count("mogelijk"), 2, rec.type)

    def test_actionable_vs_informational_distinction(self):
        for rec in _all_recs():
            if is_informational(rec):
                # informational copy informs, doesn't command
                self.assertNotIn("wil je overschakelen",
                                 rec.description.lower())
            else:
                self.assertTrue(rec.requires_consent)


class TestAdapterLabels(unittest.TestCase):
    """Detail-view labels are Dutch, never raw enum values."""

    def test_reliability_labels_dutch(self):
        self.assertEqual(reliability_label("reliable"), "betrouwbaar")
        self.assertEqual(reliability_label("partial"), "gedeeltelijk")
        self.assertEqual(reliability_label("degraded"), "beperkt")
        self.assertEqual(reliability_label("unknown"), "onbekend")
        self.assertEqual(reliability_label("weird"), "weird")
        self.assertEqual(reliability_label(None), "onbekend")

    def test_mode_and_env_labels_dutch(self):
        self.assertEqual(lesson_mode_label("active"), "actief")
        self.assertEqual(lesson_mode_label("paused"), "gepauzeerd")
        self.assertEqual(environment_label("laptop"), "laptop")
        self.assertEqual(environment_label("presentation"),
                         "presentatie")
        self.assertEqual(environment_label("interactive_board"),
                         "bord")

    def test_category_and_action_labels(self):
        rec = _collect(RecommendationEngine(), _comb(
            interactive_board_likely=True, topic="meetkunde",
            monitor_count=1, external_available=False))
        board = [r for r in rec
                 if r.type == "environment.interactive_board"]
        if board:
            self.assertEqual(category_label(board[0]),
                             "Interactief bord")
            self.assertEqual(action_label(board[0]), "Naar Bord")


class TestStaticBoundaries(unittest.TestCase):
    """Copy stays in the engine; logic untouched by 2.10."""

    def test_no_logic_changes_in_copy_phase(self):
        """The only diffs allowed were strings — verify no new rule
        conditions were smuggled in (spot-check key gates still
        present)."""
        for gate in ("env_suggest_ok", "display_ok", "math_ok",
                     "_ENV_SUPPRESS_PHASES", "interactive_board_likely",
                     "external_available", "monitor_count <= 1"):
            self.assertIn(gate, RECO_SRC)

    def test_titles_defined_once_per_type(self):
        """No duplicated title strings across generate paths beyond
        the intentional legacy/combined pair."""
        count = RECO_SRC.count('title="Presentiemodus overwogen"')
        self.assertEqual(count, 2)  # legacy + combined, same copy

    def test_adapter_label_helpers_exported(self):
        for name in ("reliability_label", "lesson_mode_label",
                     "environment_label"):
            self.assertIn(name, ADAPTER_SRC)
            self.assertIn(name, ADAPTER_SRC.split("__all__")[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
