"""Fase 2.9 — Recommendation quality & intelligence scenario suite.

Evaluates the ACTUAL recommendation output for realistic secondary-
school math-teaching situations (VO/Wiskunde). For every scenario the
test records: input context, source reliability, expected
recommendations, expected priority order, expected ABSENCE of
recommendations, and the reason.

Headless, deterministic fixtures only — no user data, no real
detectors, no randomness. Run via
``python tools/test_lesson_recommendation_quality.py``.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="lq_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller import CombinedLessonContext  # noqa: E402
from core.lesson_controller.recommendations import (  # noqa: E402
    PRIORITY_ENVIRONMENT, PRIORITY_LESSON_TIP,
    PRIORITY_STATUS_INFO, RecommendationEngine)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _comb(**kw):
    """Realistic combined context; override per scenario."""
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
    props = eng.generate_combined(combined, prefs)
    return eng.collect(props, combined.fingerprint())


def _types(items):
    return [r.type for r in items]


def _by_type(items, rtype):
    return [r for r in items if r.type == rtype]


class ScenarioBase(unittest.TestCase):
    def setUp(self):
        self.eng = RecommendationEngine(ttl_minutes=30)


# ---------------------------------------------------------------------------
# Scenario A — klassikale instructie (uitleg + projector + visualisatie)
# ---------------------------------------------------------------------------

class TestScenarioA_KlassikaleInstructie(ScenarioBase):
    """Instructie-fase, extern scherm, wiskundige visualisatie.

    Expected: presentation advice present, top priority, consent-gated.
    """

    def test_presentation_suggested_top_priority(self):
        c = _comb(lesson_phase="instructie",
                  projector_likely=True,
                  topic="kwadratische_functions",
                  visualization_available=True)
        items = _collect(self.eng, c)
        pres = _by_type(items, "environment.presentation")
        self.assertEqual(len(pres), 1)
        self.assertTrue(pres[0].requires_consent)
        self.assertEqual(pres[0].priority, PRIORITY_ENVIRONMENT)
        self.assertEqual(pres[0].confidence, "high")  # projector_likely
        # highest priority overall
        self.assertEqual(items[0].type, "environment.presentation")

    def test_no_board_without_board_signal(self):
        items = _collect(self.eng, _comb(lesson_phase="instructie"))
        self.assertNotIn("environment.interactive_board",
                         _types(items))


# ---------------------------------------------------------------------------
# Scenario B — interactief digibord + meetkunde
# ---------------------------------------------------------------------------

class TestScenarioB_InteractiefBord(ScenarioBase):
    """Board likely + geometry topic + math context, instructie phase.

    Expected: board advice present (below presentation), geometry tip
    only when single screen.
    """

    def _board_ctx(self, **kw):
        base = dict(interactive_board_likely=True,
                    topic="meetkunde",
                    signals=("interactive_board_with_geometry_context",
                             "math_context_available"))
        base.update(kw)
        return _comb(**base)

    def test_board_suggested_with_geometry(self):
        items = _collect(self.eng, self._board_ctx())
        board = _by_type(items, "environment.interactive_board")
        self.assertEqual(len(board), 1)
        self.assertTrue(board[0].requires_consent)
        self.assertEqual(board[0].priority,
                         PRIORITY_ENVIRONMENT - 10)
        # presentation also present (external available) and outranks
        self.assertEqual(items[0].type, "environment.presentation")

    def test_no_board_suggestion_for_non_math(self):
        """Board flag alone must NOT produce advice without math/
        geometry evidence — the combined rules gate on both."""
        c = self._board_ctx(
            is_mathematical=False, math_reliability="unknown",
            topic="aardrijkskunde",
            representations=(), visualization_available=False)
        items = _collect(self.eng, c)
        self.assertNotIn("environment.interactive_board",
                         _types(items))

    def test_no_board_advice_while_on_board(self):
        """Already in INTERACTIVE_BOARD → no board advice (and no
        presentation advice either — cross-suppression)."""
        items = _collect(
            self.eng, self._board_ctx(
                environment_mode="interactive_board"))
        types = _types(items)
        self.assertNotIn("environment.interactive_board", types)
        self.assertNotIn("environment.presentation", types)

    def test_no_presentation_advice_while_presenting(self):
        items = _collect(self.eng, _comb(
            environment_mode="presentation"))
        self.assertNotIn("environment.presentation",
                         _types(items))


# ---------------------------------------------------------------------------
# Scenario C — zelfstandig werken (leerlingen individueel)
# ---------------------------------------------------------------------------

class TestScenarioC_ZelfstandigWerken(ScenarioBase):
    """lesson_phase=zelfstandige_verwerking: teacher is NOT fronting
    the class — environment-switch advice is noise.

    Expected: NO presentation/board advice; informational lesson tips
    may still appear.
    """

    def test_no_environment_advice_during_independent_work(self):
        c = _comb(lesson_phase="zelfstandige_verwerking",
                  projector_likely=True)
        items = _collect(self.eng, c)
        types = _types(items)
        self.assertNotIn("environment.presentation", types)
        self.assertNotIn("environment.interactive_board", types)

    def test_geometry_tip_still_allowed(self):
        """Informational tips are not environment switches — they may
        remain during independent work."""
        c = _comb(lesson_phase="zelfstandige_verwerking",
                  monitor_count=1, external_available=False,
                  topic="meetkunde", representations=(),
                  visualization_available=False)
        items = _collect(self.eng, c)
        # geometry tip is informational, allowed in any phase
        self.assertIn("lesson.geometry_workspace", _types(items))

    def test_evaluatie_phase_also_suppresses_env_advice(self):
        c = _comb(lesson_phase="evaluatie", projector_likely=True)
        items = _collect(self.eng, c)
        self.assertNotIn("environment.presentation",
                         _types(items))

    def test_unknown_phase_does_not_suppress(self):
        """Absent/unrecognized lesson_phase fails OPEN — advice still
        allowed (phase is only known from lesson plans)."""
        c = _comb(lesson_phase=None, projector_likely=True)
        items = _collect(self.eng, c)
        self.assertIn("environment.presentation", _types(items))

    def test_phase_change_reenables_after_workflow(self):
        """verwerking → instructie: phase is in the relevance
        fingerprint, so suppression lifts and advice may return."""
        c_work = _comb(lesson_phase="zelfstandige_verwerking")
        _collect(self.eng, c_work)
        c_les = _comb(lesson_phase="instructie")
        self.assertNotEqual(c_work.relevance_fingerprint(),
                            c_les.relevance_fingerprint())
        items = _collect(self.eng, c_les)
        self.assertIn("environment.presentation", _types(items))


# ---------------------------------------------------------------------------
# Scenario D — wiskundige instructie op één scherm
# ---------------------------------------------------------------------------

class TestScenarioD_EenSchermWiskunde(ScenarioBase):
    """Single screen, math+geometry → only the informational tip;
    no environment advice possible (nothing to switch to)."""

    def test_only_geometry_tip(self):
        c = _comb(monitor_count=1, external_available=False,
                  interactive_board_likely=False,
                  topic="meetkunde", representations=(),
                  visualization_available=False)
        items = _collect(self.eng, c)
        types = _types(items)
        self.assertIn("lesson.geometry_workspace", types)
        self.assertNotIn("environment.presentation", types)
        self.assertNotIn("environment.interactive_board", types)
        tip = _by_type(items, "lesson.geometry_workspace")[0]
        self.assertFalse(tip.requires_consent)
        self.assertEqual(tip.priority, PRIORITY_LESSON_TIP)

    def test_no_tip_without_geometry(self):
        c = _comb(monitor_count=1, external_available=False,
                  topic="algebra", representations=(),
                  visualization_available=False)
        items = _collect(self.eng, c)
        self.assertNotIn("lesson.geometry_workspace",
                         _types(items))


# ---------------------------------------------------------------------------
# Scenario E — onbetrouwbare context
# ---------------------------------------------------------------------------

class TestScenarioE_OnbetrouwbareContext(ScenarioBase):
    """Degraded/unknown sources → cautious informational note only,
    never assertive advice."""

    def test_display_degraded_single_info_note(self):
        c = _comb(display_reliability="degraded",
                  monitor_count=0, external_available=False,
                  projector_likely=False, interactive_board_likely=False,
                  is_mathematical=False, math_reliability="unknown",
                  topic=None, representations=(),
                  visualization_available=False,
                  display_confidence="unknown")
        items = _collect(self.eng, c)
        types = _types(items)
        self.assertEqual(types, ["display.degraded"])
        note = items[0]
        self.assertFalse(note.requires_consent)
        self.assertEqual(note.priority, PRIORITY_STATUS_INFO)
        self.assertEqual(note.confidence, "low")

    def test_math_degraded_math_lesson(self):
        c = _comb(math_reliability="degraded",
                  is_mathematical=True, topic="functies")
        items = _collect(self.eng, c)
        types = _types(items)
        self.assertIn("math.degraded", types)
        # display still reliable → env advice may coexist
        self.assertIn("environment.presentation", types)

    def test_unknown_display_no_env_advice(self):
        c = _comb(display_reliability="unknown",
                  monitor_count=0, external_available=False,
                  is_mathematical=False, math_reliability="unknown",
                  topic=None, representations=(),
                  visualization_available=False)
        items = _collect(self.eng, c)
        types = _types(items)
        self.assertNotIn("environment.presentation", types)
        self.assertNotIn("environment.interactive_board", types)


# ---------------------------------------------------------------------------
# Scenario F — geen wiskundige les
# ---------------------------------------------------------------------------

class TestScenarioF_GeenWiskunde(ScenarioBase):
    """Non-math lesson: no math-specific advice; environment advice
    remains legitimate (presentation is not math-specific)."""

    def test_no_lesson_tips_for_non_math(self):
        c = _comb(is_mathematical=False, math_reliability="unknown",
                  subject_area="geschiedenis", topic="tweede wereldoorlog",
                  representations=(), visualization_available=False,
                  visualization_type=None, task_type="education")
        items = _collect(self.eng, c)
        types = _types(items)
        self.assertNotIn("lesson.geometry_workspace", types)
        self.assertNotIn("math.degraded", types)

    def test_board_not_suggested_for_non_math(self):
        """Even with board hardware + geometry-ish topic string,
        is_mathematical=False must gate the board advice."""
        c = _comb(is_mathematical=False, math_reliability="unknown",
                  interactive_board_likely=True, topic="meetkunde",
                  representations=(), visualization_available=False)
        items = _collect(self.eng, c)
        self.assertNotIn("environment.interactive_board",
                         _types(items))

    def test_empty_when_nothing_relevant(self):
        """Single internal screen + non-math + paused → truly empty."""
        c = _comb(lesson_mode="paused",
                  monitor_count=1, external_available=False,
                  interactive_board_likely=False, projector_likely=False,
                  is_mathematical=False, math_reliability="unknown",
                  topic=None, representations=(),
                  visualization_available=False)
        items = _collect(self.eng, c)
        self.assertEqual(items, [])


# ---------------------------------------------------------------------------
# Scenario G — tegenstrijdige signalen
# ---------------------------------------------------------------------------

class TestScenarioG_TegenstrijdigeSignalen(ScenarioBase):
    """Mixed reliability: display reliable, math degraded, board flag
    set but no math evidence → cautious output, correct ordering."""

    def test_degraded_math_note_below_env_advice(self):
        c = _comb(math_reliability="degraded", is_mathematical=True,
                  topic="functies", projector_likely=True)
        items = _collect(self.eng, c)
        types = _types(items)
        self.assertIn("math.degraded", types)
        self.assertIn("environment.presentation", types)
        # env advice (actionable) outranks the informational note
        self.assertLess(types.index("environment.presentation"),
                        types.index("math.degraded"))

    def test_board_flag_without_math_evidence_no_board_advice(self):
        c = _comb(interactive_board_likely=True,
                  math_reliability="partial", is_mathematical=True,
                  topic="algebra", representations=(),
                  visualization_available=False)
        items = _collect(self.eng, c)
        # partial math reliability IS reliable-enough, but topic is
        # not geometry → board advice requires geometry+math
        self.assertNotIn("environment.interactive_board",
                         _types(items))


# ---------------------------------------------------------------------------
# Scenario H — veranderende lessituatie
# ---------------------------------------------------------------------------

class TestScenarioH_VeranderendeSituatie(ScenarioBase):
    """instructie → verwerking → instructie: advice follows context,
    suppression lifts on relevant (phase) change."""

    def test_full_cycle(self):
        c_les = _comb(lesson_phase="instructie")
        items1 = _collect(self.eng, c_les)
        self.assertIn("environment.presentation", _types(items1))
        rid = _by_type(items1, "environment.presentation")[0] \
            .recommendation_id
        # teacher accepts during instructie
        self.eng.respond(rid, accepted=True)
        # → independent work: no env advice anyway
        c_work = _comb(lesson_phase="zelfstandige_verwerking")
        items2 = _collect(self.eng, c_work)
        self.assertNotIn("environment.presentation",
                         _types(items2))
        # → back to instructie: the RELEVANT context is identical to
        # the moment of acceptance → suppression fp matches again →
        # the same advice correctly stays hidden (teacher already
        # consented; "  ").
        items3 = _collect(self.eng, c_les)
        self.assertNotIn("environment.presentation",
                         _types(items3))
        # …but a GENUINELY different relevant situation re-arms:
        c_new = _comb(lesson_phase="instructie", monitor_count=3,
                      projector_likely=True)
        items4 = _collect(self.eng, c_new)
        pres = _by_type(items4, "environment.presentation")
        self.assertEqual(len(pres), 1)
        self.assertNotEqual(pres[0].recommendation_id, rid)


# ---------------------------------------------------------------------------
# Cross-cutting quality: priority, redundancy, empty outcomes
# ---------------------------------------------------------------------------

class TestQualityCrossCutting(ScenarioBase):

    def test_priority_hierarchy(self):
        """env(100) > board(90) > lesson tip(40) > status(10)."""
        c = _comb(interactive_board_likely=True, topic="meetkunde",
                  monitor_count=1, external_available=False)
        # single screen kills presentation; craft board+tip instead:
        c = _comb(interactive_board_likely=True, topic="meetkunde")
        items = _collect(self.eng, c)
        prios = [r.priority for r in items]
        self.assertEqual(prios, sorted(prios, reverse=True))
        self.assertTrue(all(p >= PRIORITY_STATUS_INFO for p in prios))

    def test_no_duplicate_same_type(self):
        c = _comb(interactive_board_likely=True, topic="meetkunde")
        items = _collect(self.eng, c)
        for _ in range(3):
            items = _collect(self.eng, c)
        types = _types(items)
        self.assertEqual(len(types), len(set(types)))

    def test_ending_mode_produces_nothing(self):
        c = _comb(lesson_mode="ending")
        items = _collect(self.eng, c)
        self.assertEqual(items, [])

    def test_paused_mode_no_consent_advice(self):
        c = _comb(lesson_mode="paused", projector_likely=True)
        items = _collect(self.eng, c)
        consent = [r for r in items if r.requires_consent]
        self.assertEqual(consent, [])

    def test_min_priority_pref_still_filters(self):
        c = _comb(interactive_board_likely=True, topic="meetkunde")
        items = _collect(self.eng, c,
                         prefs={"minimum_recommendation_priority": 95})
        types = _types(items)
        # board(90) and tip(40) filtered; presentation(100) stays
        self.assertIn("environment.presentation", types)
        self.assertNotIn("environment.interactive_board", types)

    def test_auto_suggest_pref_off_empty(self):
        c = _comb()
        items = _collect(self.eng, c,
                         prefs={"auto_suggest_environments": False})
        self.assertEqual(items, [])

    def test_info_pref_off_hides_informational(self):
        c = _comb(monitor_count=1, external_available=False,
                  topic="meetkunde", representations=(),
                  visualization_available=False)
        items = _collect(
            self.eng, c,
            prefs={"show_informational_recommendations": False})
        self.assertNotIn("lesson.geometry_workspace", _types(items))

    def test_accept_suppression_survives_in_lifecycle_28(self):
        """Regression anchor: 2.8 acceptance suppression still holds
        under the new phase-aware rules."""
        c = _comb(lesson_phase="instructie")
        items = _collect(self.eng, c)
        rid = _by_type(items, "environment.presentation")[0] \
            .recommendation_id
        self.eng.respond(rid, accepted=True)
        again = _collect(self.eng, c)
        self.assertNotIn("environment.presentation", _types(again))


if __name__ == "__main__":
    unittest.main(verbosity=2)
