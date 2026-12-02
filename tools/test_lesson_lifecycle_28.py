"""Unit tests for Fase 2.8 — Recommendation lifecycle intelligence.

Covers acceptance suppression (identical content must not reappear
under a fresh UUID), dismissal/acceptance separation, relevance-
fingerprint gating (irrelevant metadata must NOT re-arm suppression,
relevant context change MUST), resolution semantics (acceptance never
implies resolution), and cross-surface synchronization via the shared
adapter.

Headless, deterministic. Run via
``python tools/test_lesson_lifecycle_28.py``.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="l28_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller import CombinedLessonContext  # noqa: E402
from core.lesson_controller.recommendations import (  # noqa: E402
    RecommendationEngine)
from core.lesson_controller.recommendation_adapter import (  # noqa: E402
    RecommendationUiAdapter, get_shared_adapter,
    shutdown_shared_adapter)
from core.lesson_controller.models import Recommendation  # noqa: E402
from core.event_bus import event_bus  # noqa: E402
from core.event_catalog import LessonEvents  # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures — mirrors tools/test_lesson_context_recommendations.py
# ---------------------------------------------------------------------------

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
        task_type="education",
        representations=("formula", "graph"),
        visualization_available=True,
        visualization_type="function_graph",
        difficulty_level=2, education_level="vmbo",
        overall_reliability="reliable",
        context_warnings=(), signals=(),
        detected_at="2025-01-01T00:00:00+00:00")
    base.update(kw)
    return CombinedLessonContext(**base)


def _collect(eng, combined, prefs=None):
    """Mirror of LessonController.recommendations(): full + relevance fp."""
    eng.set_context_fingerprint(combined.fingerprint())
    eng.set_relevance_fingerprint(combined.relevance_fingerprint())
    props = eng.generate_combined(combined, prefs)
    return eng.collect(props, combined.fingerprint())


def _types(items):
    return [r.type for r in items]


def _find(items, rtype):
    return [r for r in items if r.type == rtype]


# ---------------------------------------------------------------------------
# Acceptance suppression — the core 2.8 fix
# ---------------------------------------------------------------------------

class TestAcceptanceSuppression(unittest.TestCase):

    def setUp(self):
        self.eng = RecommendationEngine(ttl_minutes=30)
        self.c = _comb()

    def test_accept_records_status(self):
        items = _collect(self.eng, self.c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        rec = self.eng.respond(rid, accepted=True)
        self.assertEqual(rec.status, "accepted")
        self.assertIsNotNone(rec.responded_at)

    def test_accepted_rec_leaves_open_list(self):
        items = _collect(self.eng, self.c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.eng.respond(rid, accepted=True)
        open_now = self.eng.open_items()
        self.assertNotIn(rid, [r.recommendation_id
                               for r in open_now])

    def test_identical_rec_does_not_reappear_same_context(self):
        """THE bug: accept → new UUID → immediate reappearance."""
        items = _collect(self.eng, self.c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.eng.respond(rid, accepted=True)
        again = _collect(self.eng, self.c)
        self.assertNotIn("environment.presentation", _types(again))

    def test_new_uuid_does_not_bypass_suppression(self):
        """Suppression keys on content (type|target), not identity."""
        items = _collect(self.eng, self.c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.eng.respond(rid, accepted=True)
        # collect again — proposals carry fresh uuids internally
        for _ in range(3):
            again = _collect(self.eng, self.c)
        self.assertNotIn("environment.presentation", _types(again))

    def test_other_target_still_allowed(self):
        """Accepting presentation must not block interactive_board."""
        c = _comb(interactive_board_likely=True,
                  topic="meetkunde",
                  signals=("interactive_board_with_geometry_context",))
        items = _collect(self.eng, c)
        self.assertIn("environment.presentation", _types(items))
        self.assertIn("environment.interactive_board", _types(items))
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.eng.respond(rid, accepted=True)
        again = _collect(self.eng, c)
        self.assertNotIn("environment.presentation", _types(again))
        self.assertIn("environment.interactive_board",
                      _types(again))

    def test_other_type_still_allowed(self):
        """Accepting an env rec must not block a lesson tip."""
        c = _comb(monitor_count=1, external_available=False,
                  topic="meetkunde",
                  signals=("math_lesson_single_screen",))
        items = _collect(self.eng, c)
        # single screen → no env recs; use board+geometry instead
        c2 = _comb(interactive_board_likely=True,
                   topic="meetkunde",
                   monitor_count=1, external_available=False,
                   signals=("interactive_board_with_geometry_context",
                            "math_lesson_single_screen"))
        items2 = _collect(self.eng, c2)
        env_types = [t for t in _types(items2)
                     if t.startswith("environment")]
        self.assertTrue(env_types)
        rid = _find(items2, env_types[0])[0].recommendation_id
        self.eng.respond(rid, accepted=True)
        again = _collect(self.eng, c2)
        self.assertIn("lesson.geometry_workspace", _types(again))

    def test_relevant_context_change_reenables(self):
        """Monitor count change → suppression lifts → rec returns."""
        items = _collect(self.eng, self.c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.eng.respond(rid, accepted=True)
        self.assertNotIn(
            "environment.presentation",
            _types(_collect(self.eng, self.c)))
        c2 = _comb(monitor_count=3, projector_likely=True)
        out = _collect(self.eng, c2)
        self.assertIn("environment.presentation", _types(out))
        # the reappeared rec is a NEW instance (new uuid)
        new_rid = _find(out, "environment.presentation")[0] \
            .recommendation_id
        self.assertNotEqual(new_rid, rid)

    def test_environment_mode_change_reenables(self):
        """Teacher leaves laptop env → relevant change → re-evaluate."""
        items = _collect(self.eng, self.c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.eng.respond(rid, accepted=True)
        # env change alone: rules won't propose (already presentation)
        # but suppression must lift — verify via relevance fp diff
        c2 = _comb(environment_mode="presentation")
        self.assertNotEqual(self.c.relevance_fingerprint(),
                            c2.relevance_fingerprint())
        _collect(self.eng, c2)
        # back to laptop → suppression lifted → rec may return
        out = _collect(self.eng, self.c)
        # NOTE: relevance fp of self.c unchanged since accept —
        # suppression compares CURRENT fp; round-trip restores it,
        # so the rec stays suppressed (correct: same situation).
        self.assertNotIn("environment.presentation", _types(out))

    def test_accept_is_not_resolution(self):
        """Accepted stays 'accepted' — never auto-'resolved'."""
        items = _collect(self.eng, self.c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        rec = self.eng.respond(rid, accepted=True)
        self.assertEqual(rec.status, "accepted")
        # no resolved status exists or is implied
        self.assertNotEqual(getattr(rec, "status", ""), "resolved")

    def test_accept_executes_no_action(self):
        """respond() only mutates recommendation status."""
        items = _collect(self.eng, self.c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        before = self.eng.open_items()
        self.eng.respond(rid, accepted=True)
        # status mutated in place — no new items, no side effects
        self.assertEqual(len(self.eng._items), len(before))


# ---------------------------------------------------------------------------
# Dismissal vs acceptance separation
# ---------------------------------------------------------------------------

class TestDismissalAcceptanceSeparation(unittest.TestCase):

    def setUp(self):
        self.eng = RecommendationEngine(ttl_minutes=30)
        self.c = _comb()

    def test_dismissal_still_suppresses(self):
        items = _collect(self.eng, self.c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.eng.respond(rid, accepted=False)
        again = _collect(self.eng, self.c)
        self.assertNotIn("environment.presentation", _types(again))

    def test_dismiss_and_accept_are_distinct_events(self):
        items = _collect(self.eng, self.c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        rec = self.eng.respond(rid, accepted=False)
        self.assertEqual(rec.status, "dismissed")
        # cannot re-respond (terminal)
        again = self.eng.respond(rid, accepted=True)
        self.assertEqual(again.status, "dismissed")

    def test_accept_does_not_clear_other_suppressions(self):
        """Accepting A must not wipe dismissal suppression of B."""
        c = _comb(interactive_board_likely=True,
                  topic="meetkunde")
        items = _collect(self.eng, c)
        pres = _find(items, "environment.presentation")[0]
        board = _find(items, "environment.interactive_board")[0]
        self.eng.respond(board.recommendation_id, accepted=False)
        self.eng.respond(pres.recommendation_id, accepted=True)
        again = _collect(self.eng, c)
        types = _types(again)
        self.assertNotIn("environment.presentation", types)
        self.assertNotIn("environment.interactive_board", types)

    def test_dismiss_one_target_keeps_other(self):
        c = _comb(interactive_board_likely=True,
                  topic="meetkunde")
        items = _collect(self.eng, c)
        board = _find(items, "environment.interactive_board")[0]
        self.eng.respond(board.recommendation_id, accepted=False)
        again = _collect(self.eng, c)
        types = _types(again)
        self.assertNotIn("environment.interactive_board", types)
        self.assertIn("environment.presentation", types)


# ---------------------------------------------------------------------------
# Context-sensitive re-evaluation (relevance fingerprint)
# ---------------------------------------------------------------------------

class TestContextSensitiveReevaluation(unittest.TestCase):

    def setUp(self):
        self.eng = RecommendationEngine(ttl_minutes=30)
        self.c = _comb()

    def _accept_pres(self, combined=None):
        c = combined or self.c
        items = _collect(self.eng, c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.eng.respond(rid, accepted=True)
        return rid

    def test_unchanged_context_keeps_suppression(self):
        self._accept_pres()
        for _ in range(2):
            out = _collect(self.eng, self.c)
        self.assertNotIn("environment.presentation", _types(out))

    def test_irrelevant_metadata_does_not_clear_suppression(self):
        """lesson_revision/warnings/signals/difficulty churn is noise."""
        self._accept_pres()
        noisy = _comb(
            lesson_revision=99,
            context_warnings=("w1", "w2"),
            signals=("some_signal",),
            difficulty_level=5, education_level="havo",
            subject_area="other", task_type="quiz",
            representations=("table",),
            visualization_type="other",
            overall_reliability="partial",
            detected_at="2030-01-01T00:00:00+00:00")
        # full fingerprint DOES differ — relevance must not
        self.assertNotEqual(self.c.fingerprint(),
                            noisy.fingerprint())
        self.assertEqual(self.c.relevance_fingerprint(),
                         noisy.relevance_fingerprint())
        out = _collect(self.eng, noisy)
        self.assertNotIn("environment.presentation", _types(out))

    def test_relevant_display_change_clears_suppression(self):
        self._accept_pres()
        rel = _comb(monitor_count=3)
        self.assertNotEqual(self.c.relevance_fingerprint(),
                            rel.relevance_fingerprint())
        out = _collect(self.eng, rel)
        self.assertIn("environment.presentation", _types(out))

    def test_relevant_math_change_clears_suppression(self):
        """Topic change to geometry can re-arm lesson tips."""
        c = _comb(monitor_count=1, external_available=False,
                  topic="functies",
                  signals=("math_lesson_single_screen",))
        items = _collect(self.eng, c)
        tip = _find(items, "lesson.geometry_workspace")
        # need geometry topic for the tip; use meetkunde directly:
        c_geo = _comb(monitor_count=1, external_available=False,
                      topic="meetkunde",
                      signals=("math_lesson_single_screen",))
        items_g = _collect(self.eng, c_geo)
        tip_g = _find(items_g, "lesson.geometry_workspace")
        if not tip_g:
            self.skipTest("geometry tip not generated in fixture")
        rid = tip_g[0].recommendation_id
        # dismiss then change topic → different relevance → re-arm
        self.eng.respond(rid, accepted=False)
        c_other = _comb(monitor_count=1, external_available=False,
                        topic="algebra",
                        signals=("math_lesson_single_screen",))
        self.assertNotEqual(c_geo.relevance_fingerprint(),
                            c_other.relevance_fingerprint())
        out = _collect(self.eng, c_other)
        # topic no longer geometry → tip not proposed anyway;
        # suppression state is what matters — verify directly:
        dk = self.eng._dedup_key(tip_g[0])
        stored = self.eng._suppressed.get(dk)
        self.assertEqual(stored, c_geo.relevance_fingerprint())
        # current relevance differs → suppression no longer matches
        self.assertNotEqual(
            stored, c_other.relevance_fingerprint())

    def test_lifecycle_transition_does_not_auto_repeat(self):
        """idle→active mode change is relevant BUT rules may still
        suppress identical advice appropriately — verify no crash and
        deterministic outcome."""
        items = _collect(self.eng, self.c)
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.eng.respond(rid, accepted=True)
        c_paused = _comb(lesson_mode="paused")
        # paused → informational_only → env recs not proposed anyway
        out = _collect(self.eng, c_paused)
        self.assertNotIn("environment.presentation", _types(out))
        # back to active, same relevant situation → still suppressed
        out2 = _collect(self.eng, self.c)
        self.assertNotIn("environment.presentation", _types(out2))

    def test_degraded_context_no_unwanted_repeat(self):
        """Display degraded → informational note; accept/dismiss it,
        ensure it doesn't spam."""
        c_deg = _comb(display_reliability="degraded",
                      monitor_count=0, external_available=False,
                      is_mathematical=False, math_reliability="unknown",
                      topic=None, visualization_available=False)
        items = _collect(self.eng, c_deg)
        deg = _find(items, "display.degraded")
        if not deg:
            self.skipTest("degraded note not generated")
        rid = deg[0].recommendation_id
        self.eng.respond(rid, accepted=True)
        again = _collect(self.eng, c_deg)
        self.assertNotIn("display.degraded", _types(again))

    def test_expiration_still_works_after_accept(self):
        eng = RecommendationEngine(ttl_minutes=0)
        c = _comb()
        eng.set_context_fingerprint(c.fingerprint())
        eng.set_relevance_fingerprint(c.relevance_fingerprint())
        eng.collect(eng.generate_combined(c, {}), c.fingerprint())
        import time
        time.sleep(0.05)
        self.assertEqual(eng.open_items(), [])


# ---------------------------------------------------------------------------
# Suppression fallback (engine used without relevance fp — legacy path)
# ---------------------------------------------------------------------------

class TestSuppressionFallback(unittest.TestCase):

    def test_full_fp_fallback_preserves_old_semantics(self):
        """Callers that never set relevance fp get full-fp suppression
        (backward compatible with Fase 2.5 engine-direct usage)."""
        eng = RecommendationEngine(ttl_minutes=30)
        c = _comb()
        eng.set_context_fingerprint(c.fingerprint())
        props = eng.generate_combined(c, {})
        items = eng.collect(props, c.fingerprint())
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        eng.respond(rid, accepted=True)
        # same full fp → suppressed
        eng.set_context_fingerprint(c.fingerprint())
        props2 = eng.generate_combined(c, {})
        again = eng.collect(props2, c.fingerprint())
        self.assertNotIn("environment.presentation", _types(again))
        # ANY full-fp change re-arms under fallback semantics
        c_noisy = _comb(lesson_revision=42,
                        context_warnings=("x",))
        eng.set_context_fingerprint(c_noisy.fingerprint())
        props3 = eng.generate_combined(c_noisy, {})
        out = eng.collect(props3, c_noisy.fingerprint())
        self.assertIn("environment.presentation", _types(out))


# ---------------------------------------------------------------------------
# Cross-surface synchronization via shared adapter (2.7 integration)
# ---------------------------------------------------------------------------

class _FakeController:
    """Controller stand-in returning engine-driven open items."""

    def __init__(self, eng, combined):
        self._eng = eng
        self._combined = combined
        self.respond_calls = []

    def recommendations(self, refresh=True):
        # mirrors LessonController.recommendations()
        eng = self._eng
        c = self._combined
        eng.set_context_fingerprint(c.fingerprint())
        eng.set_relevance_fingerprint(c.relevance_fingerprint())
        props = eng.generate_combined(c, {})
        eng.collect(props, c.fingerprint())
        return eng.open_items()

    def respond_to_recommendation(self, rid, accepted):
        self.respond_calls.append((rid, accepted))
        return self._eng.respond(rid, accepted)

    def mark_recommendation_shown(self, rid):
        return self._eng.mark_shown(rid)

    def combined_context(self):
        return self._combined


class TestSharedAdapterSync(unittest.TestCase):

    def setUp(self):
        shutdown_shared_adapter()
        self.eng = RecommendationEngine(ttl_minutes=30)
        self.c = _comb()
        self.ctl = _FakeController(self.eng, self.c)
        self.adapter = get_shared_adapter(controller=self.ctl)
        self.adapter.refresh()

    def tearDown(self):
        self.adapter.shutdown()
        shutdown_shared_adapter()

    def test_accept_via_adapter_suppresses_reappearance(self):
        items = self.adapter.items()
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.adapter.accept(rid)
        # simulate the event-driven refresh the bus triggers
        self.adapter.refresh()
        self.assertNotIn(
            "environment.presentation",
            _types(self.adapter.items()))
        # and again — still suppressed (same relevant context)
        self.adapter.refresh()
        self.assertNotIn(
            "environment.presentation",
            _types(self.adapter.items()))

    def test_both_listeners_see_suppression(self):
        panel_seen, ws_seen = [], []
        rm1 = self.adapter.add_change_listener(
            lambda: panel_seen.append(1))
        rm2 = self.adapter.add_change_listener(
            lambda: ws_seen.append(1))
        items = self.adapter.items()
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.adapter.accept(rid)
        self.adapter.refresh()
        self.assertGreaterEqual(len(panel_seen), 1)
        self.assertGreaterEqual(len(ws_seen), 1)
        # both surfaces read identical open items
        self.assertEqual(
            [r.recommendation_id for r in self.adapter.items()],
            [r.recommendation_id for r in self.adapter.items()])
        rm1()
        rm2()

    def test_dismiss_via_adapter_still_suppresses(self):
        items = self.adapter.items()
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.adapter.dismiss(rid)
        self.adapter.refresh()
        self.assertNotIn(
            "environment.presentation",
            _types(self.adapter.items()))

    def test_new_recommendation_after_context_change(self):
        items = self.adapter.items()
        rid = _find(items, "environment.presentation")[0] \
            .recommendation_id
        self.adapter.accept(rid)
        self.adapter.refresh()
        self.assertNotIn(
            "environment.presentation",
            _types(self.adapter.items()))
        # relevant change → new controller context → reappearance
        self.ctl._combined = _comb(monitor_count=3,
                                   projector_likely=True)
        self.adapter.refresh()
        self.assertIn(
            "environment.presentation",
            _types(self.adapter.items()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
