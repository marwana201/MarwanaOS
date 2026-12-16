"""Tutorial Core Phase-2 tests — models, progress, catalog, capabilities,
onboarding, release_learning.  Tk-free, isolated profile.
Run: PYTHONPATH=. python tools/test_tutorial_core.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_tutorial_test_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.tutorials import (capabilities, catalog, models, onboarding,  # noqa: E402
                            progress, release_learning)


def _reset():
    import shutil
    if _TMP.exists():
        shutil.rmtree(_TMP, ignore_errors=True)
    _TMP.mkdir(parents=True, exist_ok=True)
    (_TMP / "data").mkdir(exist_ok=True)
    (_TMP / "logs").mkdir(exist_ok=True)


def _tut(tid="app.tutorial", **kw):
    defaults = dict(
        tutorial_id=tid, app_id="Notes", category="basics",
        title_key="t.title", body_key="t.body",
        steps=(models.TutorialStep("s1", "st.t", "st.b",
                                   target_id="notes.canvas",
                                   action="click"),))
    defaults.update(kw)
    return models.TutorialDefinition(**defaults)


class ModelTests(unittest.TestCase):
    def test_valid_definition(self):
        t = _tut()
        t.validate()
        self.assertTrue(t.is_compatible("1.0.0"))
        self.assertFalse(_tut(min_version="2.0.0").is_compatible("1.0.0"))
        self.assertTrue(_tut(min_version="1.0.0").is_compatible("1.0.0"))

    def test_missing_id_rejected(self):
        with self.assertRaises(models.ModelError):
            _tut(tutorial_id="").validate()

    def test_duplicate_step_ids_rejected(self):
        steps = (models.TutorialStep("s1", "a", "b"),
                 models.TutorialStep("s1", "c", "d"))
        with self.assertRaises(models.ModelError):
            _tut(steps=steps).validate()

    def test_invalid_step_action_rejected(self):
        with self.assertRaises(models.ModelError):
            models.TutorialStep("s", "a", "b", action="bogus").validate("x")

    def test_click_requires_target(self):
        with self.assertRaises(models.ModelError):
            models.TutorialStep("s", "a", "b", action="click").validate("x")

    def test_immutable(self):
        t = _tut()
        with self.assertRaises(Exception):
            t.tutorial_id = "other"

    def test_bad_min_version_rejected(self):
        with self.assertRaises(models.ModelError):
            _tut(min_version="not-semver").validate()

    def test_tour_and_release_validation(self):
        tour = models.TourDefinition("full", "full", "t", "d",
                                     ("a", "b"))
        tour.validate()
        with self.assertRaises(models.ModelError):
            models.TourDefinition("x", "weird", "t", "d", ("a",)).validate()
        rel = models.ReleaseLearningDefinition("1.0.0", "t", "i")
        rel.validate()
        with self.assertRaises(models.ModelError):
            models.ReleaseLearningDefinition("bogus", "t", "i").validate()


class ProgressTests(unittest.TestCase):
    def setUp(self):
        _reset()

    def test_first_init_defaults(self):
        p = progress.get_progress()
        self.assertEqual(p["schema_version"], progress.SCHEMA_VERSION)
        self.assertEqual(p["tutorials"], {})
        self.assertIsNone(p["active_tutorial"])

    def test_start_update_complete_flow(self):
        progress.start_tutorial("app.t")
        progress.update_tutorial_step("app.t", "s1")
        rec = progress.get_tutorial_progress("app.t")
        self.assertEqual(rec["status"], progress.ST_IN_PROGRESS)
        self.assertEqual(rec["last_step_id"], "s1")
        self.assertEqual(rec["starts"], 1)
        progress.complete_tutorial("app.t")
        rec = progress.get_tutorial_progress("app.t")
        self.assertEqual(rec["status"], progress.ST_COMPLETED)
        self.assertIsNotNone(rec["completed_at"])
        self.assertIsNone(progress.get_progress()["active_tutorial"])

    def test_skip_and_resume(self):
        progress.start_tutorial("app.t")
        progress.update_tutorial_step("app.t", "s2")
        progress.skip_tutorial("app.t")
        self.assertEqual(progress.get_tutorial_progress("app.t")["status"],
                         progress.ST_SKIPPED)
        # restart resumes with prior step info preserved in record
        progress.start_tutorial("app.t")
        rec = progress.get_tutorial_progress("app.t")
        self.assertEqual(rec["starts"], 2)
        self.assertEqual(rec["status"], progress.ST_IN_PROGRESS)

    def test_tour_queue_and_advance(self):
        progress.start_tour("short", ["a", "b", "c"])
        tour = progress.get_tour_progress("short")
        self.assertEqual(tour["queue"], ["a", "b", "c"])
        self.assertEqual(tour["current_tutorial"], "a")
        progress.advance_tour("short")
        tour = progress.get_tour_progress("short")
        self.assertEqual(tour["queue"], ["b", "c"])
        self.assertEqual(tour["current_tutorial"], "b")
        progress.advance_tour("short")
        progress.advance_tour("short")
        tour = progress.get_tour_progress("short")
        self.assertEqual(tour["status"], progress.TOUR_COMPLETED)
        self.assertEqual(progress.get_progress()["active_tour"], None)

    def test_release_choice_persisted(self):
        progress.mark_release_eligible("1.0.0")
        progress.mark_release_shown("1.0.0")
        self.assertEqual(progress.get_release_status("1.0.0")["status"],
                         progress.REL_SHOWN)
        rec = progress.save_release_choice("1.0.0", progress.CHOICE_SHORT)
        self.assertEqual(rec["status"], progress.REL_COMPLETED)
        self.assertEqual(rec["choice"], "short")
        with self.assertRaises(ValueError):
            progress.save_release_choice("1.0.0", "bogus")

    def test_corrupt_file_quarantined(self):
        path = _TMP / "data" / "tutorial_progress.json"
        path.write_text("{broken", encoding="utf-8")
        p = progress.load_progress()
        self.assertEqual(p["tutorials"], {})
        self.assertTrue(list((_TMP / "data").glob(
            "tutorial_progress.corrupt-*.json")))

    def test_partial_fields_migrated(self):
        path = _TMP / "data" / "tutorial_progress.json"
        path.write_text(json.dumps({
            "schema_version": 1,
            "tutorials": {"x": {"status": "completed",
                                "completed_at": "2020-01-01"}},
        }), encoding="utf-8")
        rec = progress.get_tutorial_progress("x")
        self.assertEqual(rec["status"], "completed")
        self.assertEqual(rec["starts"], 0)  # default filled

    def test_future_schema_not_overwritten(self):
        path = _TMP / "data" / "tutorial_progress.json"
        path.write_text(json.dumps({
            "schema_version": 77, "future": {"a": 1}}), encoding="utf-8")
        progress.start_tutorial("x")
        on_disk = json.loads(path.read_text("utf-8"))
        self.assertEqual(on_disk["schema_version"], 77)
        self.assertEqual(on_disk["future"], {"a": 1})

    def test_reset_only_progress_file(self):
        progress.start_tutorial("x")
        hist = _TMP / "data" / "install_history.json"
        hist.write_text('{"schema_version":1,"install":{}}',
                        encoding="utf-8")
        before = hist.read_bytes()
        progress.reset_tutorial_progress()
        self.assertFalse((_TMP / "data" / "tutorial_progress.json").exists())
        self.assertEqual(hist.read_bytes(), before)

    def test_unknown_id_no_corruption(self):
        progress.start_tutorial("nonexistent.tutorial")
        self.assertEqual(
            progress.get_tutorial_progress("nonexistent.tutorial")["starts"],
            1)

    def test_onboarding_state_roundtrip(self):
        onboarding.choose_onboarding("full")
        ob = onboarding.onboarding_state()
        self.assertEqual(ob["status"], onboarding.ON_COMPLETED)
        self.assertEqual(ob["choice"], "full")
        self.assertEqual(ob["tour_id"], "full")
        onboarding.restart_onboarding()
        self.assertEqual(onboarding.onboarding_state()["status"],
                         onboarding.ON_NOT_OFFERED)


class CatalogTests(unittest.TestCase):
    def setUp(self):
        _reset()
        catalog.reset_catalog_for_tests()
        self.cat = catalog.TutorialCatalog()

    def test_register_and_duplicate(self):
        self.cat.register_tutorial(_tut("a.b"))
        with self.assertRaises(catalog.CatalogError):
            self.cat.register_tutorial(_tut("a.b"))

    def test_tour_references_validated(self):
        self.cat.register_tutorial(_tut("real.t"))
        self.cat.register_tour(models.TourDefinition(
            "t1", "short", "k", "d", ("real.t",)))
        problems = self.cat.validate()
        self.assertEqual(problems, [])
        bad = catalog.TutorialCatalog()
        bad.register_tour(models.TourDefinition(
            "t2", "short", "k", "d", ("ghost.t",)))
        self.assertTrue(bad.validate())

    def test_filters(self):
        self.cat.register_tutorial(_tut("n1", app_id="Notes"))
        self.cat.register_tutorial(_tut("n2", app_id="Notes",
                                        category="advanced"))
        self.cat.register_tutorial(_tut("c1", app_id="Calendar"))
        self.assertEqual(len(self.cat.tutorials_for_app("Notes")), 2)
        self.assertEqual(len(self.cat.tutorials_for_category("basics")), 2)
        self.assertEqual(len(self.cat.tutorials_for_category("advanced")),
                         1)

    def test_version_filter(self):
        self.cat.register_tutorial(_tut("old", min_version="2.0.0"))
        self.cat.register_tutorial(_tut("new"))
        avail = self.cat.available_tutorials(current_version="1.0.0")
        self.assertEqual([t.tutorial_id for t in avail], ["new"])

    def test_availability_probe_injection(self):
        self.cat.register_tutorial(_tut("gated", availability=("ollama",)))
        avail = self.cat.available_tutorials(
            is_available=lambda t: True, current_version="1.0.0")
        self.assertEqual(len(avail), 1)  # probe is capabilities' job


class CapabilityTests(unittest.TestCase):
    def _caps(self, **kw):
        return capabilities.Capabilities(current_version="1.0.0", **kw)

    def test_app_available(self):
        caps = self._caps(app_available=lambda app: app == "Notes")
        self.assertTrue(caps.app_available("Notes"))
        self.assertFalse(caps.app_available("HiddenApp"))

    def test_missing_app_is_unavailable(self):
        caps = self._caps(app_available=lambda app: False)
        self.assertFalse(caps.app_available("Anything"))

    def test_probe_injection(self):
        caps = self._caps(app_available=lambda a: True,
                          probes={"ollama": lambda: False})
        t = _tut("chat.t", app_id="Marwana Chat",
                 availability=("ollama",))
        self.assertFalse(caps.tutorial_available(t))
        caps2 = self._caps(app_available=lambda a: True,
                           probes={"ollama": lambda: True})
        self.assertTrue(caps2.tutorial_available(t))

    def test_auth_gate(self):
        caps = self._caps(app_available=lambda a: True,
                          probes={"authenticated": lambda: False})
        t = _tut("auth.t", requires_auth=True)
        self.assertFalse(caps.tutorial_available(t))
        caps2 = self._caps(app_available=lambda a: True,
                           probes={"authenticated": lambda: True})
        self.assertTrue(caps2.tutorial_available(t))

    def test_version_incompatible_unavailable(self):
        caps = self._caps(app_available=lambda a: True)
        self.assertFalse(caps.tutorial_available(_tut(min_version="9.9.9")))

    def test_hidden_app_never_available(self):
        # app_available lambda simulates registry returning hidden->False
        caps = self._caps(app_available=lambda a: False)
        self.assertFalse(caps.app_available("Owner Console"))


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        _reset()

    def test_new_profile_offered(self):
        self.assertTrue(onboarding.should_offer_onboarding(profile="new",
                                                           progress_state={
                "status": onboarding.ON_NOT_OFFERED}))

    def test_existing_and_unknown_never_offered(self):
        for cls in ("existing", "unknown"):
            self.assertFalse(onboarding.should_offer_onboarding(
                profile=cls, progress_state={"status": "not_offered"}))

    def test_decided_not_reoffered(self):
        state = {"status": onboarding.ON_SKIPPED}
        self.assertFalse(onboarding.should_offer_onboarding(
            profile="new", progress_state=state))
        state = {"status": onboarding.ON_COMPLETED}
        self.assertFalse(onboarding.should_offer_onboarding(
            profile="new", progress_state=state))

    def test_choices(self):
        for choice, tour in (("full", "full"), ("short", "short")):
            _reset()
            onboarding.choose_onboarding(choice)
            ob = onboarding.onboarding_state()
            self.assertEqual(ob["choice"], choice)
            self.assertEqual(ob["tour_id"], tour)
            self.assertTrue(onboarding.is_onboarding_decided())
        _reset()
        onboarding.skip_onboarding()
        self.assertEqual(onboarding.onboarding_state()["status"],
                         onboarding.ON_SKIPPED)
        self.assertFalse(onboarding.should_offer_onboarding(
            profile="new", progress_state=onboarding.onboarding_state()))

    def test_restart_clears_decision_only(self):
        onboarding.choose_onboarding("skip")
        progress.start_tutorial("keep.me")
        onboarding.restart_onboarding()
        self.assertEqual(onboarding.onboarding_state()["status"],
                         onboarding.ON_NOT_OFFERED)
        # tutorial progress untouched
        self.assertEqual(
            progress.get_tutorial_progress("keep.me")["starts"], 1)


class ReleaseLearningTests(unittest.TestCase):
    def setUp(self):
        _reset()
        self.root = _TMP / "tutorials" / "releases"
        self.root.mkdir(parents=True)
        self._orig_root = release_learning._releases_root
        release_learning._releases_root = lambda: self.root
        (self.root / "index.json").write_text(json.dumps(
            {"versions": ["1.0.0", "1.1.0", "bogus"]}), encoding="utf-8")
        (self.root / "1.0.0.json").write_text(json.dumps({
            "version": "1.0.0", "title_key": "r.1.title",
            "intro_key": "r.1.intro", "kind": "update",
            "tutorial_ids": ["a.t"], "highlights": ["h1"]}),
            encoding="utf-8")
        (self.root / "1.1.0.json").write_text(json.dumps({
            "version": "1.1.0", "title_key": "r.11.title",
            "intro_key": "r.11.intro", "kind": "debut"}),
            encoding="utf-8")

    def tearDown(self):
        release_learning._releases_root = self._orig_root

    def test_index_loads_valid_semver_only(self):
        self.assertEqual(release_learning.load_release_index(),
                         ["1.0.0", "1.1.0"])

    def test_load_definition(self):
        d = release_learning.load_release_definition("1.0.0")
        self.assertIsNotNone(d)
        self.assertEqual(d.kind, "update")
        self.assertEqual(d.tutorial_ids, ("a.t",))
        self.assertIsNone(release_learning.load_release_definition("9.9.9"))
        self.assertIsNone(release_learning.load_release_definition("bogus"))

    def test_relevant_releases_range(self):
        rel = release_learning.relevant_releases("1.1.0", "0.9.0")
        self.assertEqual([d.version for d in rel], ["1.0.0", "1.1.0"])
        rel = release_learning.relevant_releases("1.1.0", "1.0.0")
        self.assertEqual([d.version for d in rel], ["1.1.0"])
        # downgrade: nothing newer than current
        self.assertEqual(release_learning.relevant_releases(
            "1.0.0", "1.1.0"), [])

    def test_pending_respects_choices(self):
        pending = release_learning.pending_releases("1.1.0", "0.9.0")
        self.assertEqual(len(pending), 2)
        release_learning.choose_intro("1.0.0", "skip")
        pending = release_learning.pending_releases("1.1.0", "0.9.0")
        self.assertEqual([d.version for d in pending], ["1.1.0"])
        # re-evaluation never resurfaces skipped
        pending = release_learning.pending_releases("1.1.0", "0.9.0")
        self.assertEqual(len(pending), 1)

    def test_intro_content(self):
        content = release_learning.intro_content("1.1.0", "short")
        self.assertEqual(content["release_kind"], "debut")
        self.assertEqual(content["title_key"], "r.11.title")
        content = release_learning.intro_content("1.0.0", "full")
        self.assertEqual(content["tutorial_ids"], ["a.t"])

    def test_choice_only_counts_after_save(self):
        progress.mark_release_eligible("1.0.0")
        # eligible but no choice -> still pending
        self.assertEqual(len(release_learning.pending_releases(
            "1.0.0", "0.9.0")), 1)
        release_learning.choose_intro("1.0.0", "full")
        self.assertEqual(release_learning.pending_releases(
            "1.0.0", "0.9.0"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
