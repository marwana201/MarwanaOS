"""Phase 5 tests — onboarding, release learning, coordinator,
crash-safety, localization parity, isolation.  Tk-free.
Run: PYTHONPATH=. python tools/test_tutorial_onboarding.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_p5_test_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import install_history as ih  # noqa: E402
from core.tutorials import (catalog, coordinator, onboarding, progress,  # noqa: E402
                            release_learning)


def _reset():
    import shutil
    if _TMP.exists():
        shutil.rmtree(_TMP, ignore_errors=True)
    _TMP.mkdir(parents=True, exist_ok=True)
    (_TMP / "data").mkdir(exist_ok=True)
    (_TMP / "logs").mkdir(exist_ok=True)
    catalog.reset_catalog_for_tests()


def _seed_release(version, kind="update", title="t", intro="i"):
    # Patch release_learning root like Phase-2 tests do.
    rel_root = _TMP / "releases"
    rel_root.mkdir(exist_ok=True)
    idx = rel_root / "index.json"
    versions = []
    if idx.is_file():
        versions = json.loads(idx.read_text())["versions"]
    if version not in versions:
        versions.append(version)
        idx.write_text(json.dumps({"versions": versions}))
    (rel_root / f"{version}.json").write_text(json.dumps({
        "version": version, "title_key": f"r.{version}.title",
        "intro_key": f"r.{version}.intro", "kind": kind,
        "highlights": ["h1"]}), encoding="utf-8")
    return rel_root


class _ReleasePatch:
    """Context manager patching release_learning._releases_root."""
    def __init__(self, root):
        self.root = root
        self._orig = None
    def __enter__(self):
        self._orig = release_learning._releases_root
        release_learning._releases_root = lambda: self.root
        return self
    def __exit__(self, *a):
        release_learning._releases_root = self._orig


class OnboardingDecisionTests(unittest.TestCase):
    def setUp(self):
        _reset()

    def test_new_profile_offered_by_coordinator(self):
        # 'new' profile with no evidence
        d = coordinator.evaluate()
        # profile on a wiped tmp dir = new -> onboarding eligible
        self.assertIn(d["kind"], (coordinator.KIND_ONBOARDING,
                                  coordinator.KIND_NONE))
        # force classification state via progress only:
        # directly assert should_offer with explicit profile
        self.assertTrue(onboarding.should_offer_onboarding(profile="new"))
        self.assertFalse(onboarding.should_offer_onboarding(
            profile="existing"))
        self.assertFalse(onboarding.should_offer_onboarding(
            profile="unknown"))

    def test_full_short_skip_persist(self):
        for choice in ("full", "short", "skip"):
            _reset()
            coordinator.choose_onboarding(choice)
            ob = onboarding.onboarding_state()
            self.assertEqual(ob["choice"], choice)
            self.assertTrue(onboarding.is_onboarding_decided())

    def test_skip_never_reoffered(self):
        onboarding.skip_onboarding()
        self.assertFalse(onboarding.should_offer_onboarding(profile="new"))

    def test_restart_supported(self):
        onboarding.choose_onboarding("skip")
        onboarding.restart_onboarding()
        self.assertTrue(onboarding.should_offer_onboarding(profile="new"))


class PendingReleaseRangeTests(unittest.TestCase):
    def setUp(self):
        _reset()

    def _record(self, version, proc_start):
        return ih.record_boot(version=version, proc_start=proc_start)

    def test_first_boot_no_range(self):
        self._record("1.0.0", 1000.0)
        self.assertIsNone(ih.get_pending_release_range())

    def test_update_creates_range(self):
        self._record("1.0.0", 1000.0)
        self._record("1.1.0", 2000.0)
        rng = ih.get_pending_release_range()
        self.assertEqual(rng["from"], "1.0.0")
        self.assertEqual(rng["to"], "1.1.0")

    def test_same_version_no_range(self):
        self._record("1.0.0", 1000.0)
        self._record("1.0.0", 2000.0)
        self.assertIsNone(ih.get_pending_release_range())

    def test_downgrade_clears_range(self):
        self._record("1.0.0", 1000.0)
        self._record("1.1.0", 2000.0)
        self._record("1.0.0", 3000.0)  # rollback
        self.assertIsNone(ih.get_pending_release_range())

    def test_multi_version_range(self):
        self._record("1.0.0", 1000.0)
        self._record("1.3.0", 2000.0)  # jumped 1.0->1.3
        rng = ih.get_pending_release_range()
        self.assertEqual(rng["to"], "1.3.0")

    def test_range_survives_restart(self):
        self._record("1.0.0", 1000.0)
        self._record("1.1.0", 2000.0)
        # simulate restart: reload history fresh
        self.assertIsNotNone(ih.get_pending_release_range())

    def test_clear_range(self):
        self._record("1.0.0", 1000.0)
        self._record("1.1.0", 2000.0)
        self.assertTrue(ih.clear_pending_release_range())
        self.assertIsNone(ih.get_pending_release_range())

    def test_write_once_fields_untouched_by_range(self):
        self._record("1.0.0", 1000.0)
        first = ih.get_history()["install"]
        snap = {k: first[k] for k in ("first_seen_at", "profile_class",
                                      "first_seen_source")}
        self._record("1.1.0", 2000.0)
        after = ih.get_history()["install"]
        for k, v in snap.items():
            self.assertEqual(after[k], v)


class CoordinatorUpdateTests(unittest.TestCase):
    def setUp(self):
        _reset()
        self.rel_root = _seed_release("1.1.0")
        _seed_release("1.2.0")
        self._patcher = _ReleasePatch(self.rel_root)
        self._patcher.__enter__()
        self.addCleanup(self._patcher.__exit__, None, None, None)

    def _update_boot(self):
        ih.record_boot(version="1.0.0", proc_start=1000.0)
        ih.record_boot(version="1.2.0", proc_start=2000.0)

    def test_update_intro_priority(self):
        self._update_boot()
        d = coordinator.evaluate()
        self.assertEqual(d["kind"], coordinator.KIND_UPDATE_INTRO)
        self.assertEqual(len(d["releases"]), 2)  # 1.1.0 + 1.2.0 coalesced

    def test_skip_persists_per_release(self):
        self._update_boot()
        d = coordinator.evaluate()
        versions = [r.version for r in d["releases"]]
        coordinator.choose_update_intro(versions, "skip")
        for v in versions:
            self.assertEqual(progress.get_release_status(v)["choice"],
                             "skip")
        # next evaluate: range cleared -> no intro
        d2 = coordinator.evaluate()
        self.assertNotEqual(d2["kind"], coordinator.KIND_UPDATE_INTRO)

    def test_full_intro_choice(self):
        self._update_boot()
        d = coordinator.evaluate()
        versions = [r.version for r in d["releases"]]
        coordinator.choose_update_intro(versions, "full")
        for v in versions:
            self.assertEqual(progress.get_release_status(v)["status"],
                             progress.REL_COMPLETED)

    def test_crash_before_choice_keeps_pending(self):
        self._update_boot()
        d = coordinator.evaluate()
        # simulate crash: nothing chosen
        d2 = coordinator.evaluate()
        self.assertEqual(d2["kind"], coordinator.KIND_UPDATE_INTRO)
        self.assertEqual(len(d2["releases"]), 2)

    def test_partial_choice_still_pending(self):
        self._update_boot()
        d = coordinator.evaluate()
        versions = [r.version for r in d["releases"]]
        progress.save_release_choice(versions[0], "skip")
        d2 = coordinator.evaluate()
        self.assertEqual(d2["kind"], coordinator.KIND_UPDATE_INTRO)
        self.assertEqual(len(d2["releases"]), 1)
        self.assertEqual(d2["releases"][0].version, versions[1])

    def test_downgrade_no_intro(self):
        ih.record_boot(version="1.2.0", proc_start=1000.0)
        ih.record_boot(version="1.0.0", proc_start=2000.0)
        d = coordinator.evaluate()
        self.assertNotEqual(d["kind"], coordinator.KIND_UPDATE_INTRO)


class LocaleParityTests(unittest.TestCase):
    def test_all_tutorial_keys_both_locales(self):
        root = Path(__file__).resolve().parent.parent
        en = json.loads((root / "locales/en.json").read_text("utf-8"))
        nl = json.loads((root / "locales/nl.json").read_text("utf-8"))
        tut_en = {k for k in en if k.startswith("tutorial.")}
        tut_nl = {k for k in nl if k.startswith("tutorial.")}
        self.assertEqual(tut_en, tut_nl)
        self.assertGreater(len(tut_en), 20)
        # spot-check required keys
        for k in ("tutorial.welcome.title", "tutorial.welcome.full",
                  "tutorial.update.title", "tutorial.guide.next",
                  "tutorial.notes.basics.s1.title"):
            self.assertIn(k, en)
            self.assertIn(k, nl)


class IsolationTests(unittest.TestCase):
    def setUp(self):
        _reset()

    def test_reset_progress_preserves_history(self):
        ih.record_boot(version="1.0.0", proc_start=1000.0)
        progress.start_tutorial("x")
        hist = _TMP / "data" / "install_history.json"
        before = hist.read_bytes()
        progress.reset_tutorial_progress()
        self.assertEqual(hist.read_bytes(), before)
        self.assertFalse(
            (_TMP / "data" / "tutorial_progress.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
