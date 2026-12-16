"""Tutorial localization regression — full NL/EN coverage.

Verifies that every i18n key the Tutorials & Learning system actually
uses resolves to real translations in BOTH locales — no internal
key-fallback text ("Tutorial Notes Basics S4 Body") may reach the UI.

Also covers live language switching: tr() resolves per call, and the
GuidePanel re-resolves all visible strings on every refresh, so a
mid-tutorial language change updates text without losing the session.

Run: PYTHONPATH=. python tools/test_tutorial_i18n.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_i18n_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ROOT = Path(__file__).resolve().parent.parent
NL = json.loads((ROOT / "locales" / "nl.json").read_text(encoding="utf-8"))
EN = json.loads((ROOT / "locales" / "en.json").read_text(encoding="utf-8"))

from core.tutorials import catalog, capabilities, engine as E, models  # noqa: E402
from core.tutorials.targets import reset_registry_for_tests  # noqa: E402

# Static UI keys used outside tutorial definitions (guide panel,
# welcome/update dialogs, completion dialog, Settings page, status
# badges, tour definitions are harvested from the catalog itself).
STATIC_KEYS = {
    # guide panel
    "tutorial.guide.title", "tutorial.guide.next",
    "tutorial.guide.finish", "tutorial.guide.pause",
    "tutorial.guide.resume", "tutorial.guide.exit",
    "tutorial.guide.target_unavailable",
    # welcome / update intro
    "tutorial.welcome.title", "tutorial.welcome.body",
    "tutorial.welcome.note", "tutorial.welcome.full",
    "tutorial.welcome.short", "tutorial.welcome.skip",
    "tutorial.update.title", "tutorial.update.full",
    "tutorial.update.short", "tutorial.update.skip",
    # completion dialog
    "tutorial.completion.title", "tutorial.completion.done",
    "tutorial.completion.tour_done", "tutorial.completion.repeat_hint",
    "tutorial.completion.close",
    # Settings → Tutorials & Learning
    "nav_tutorials", "tutorials_desc", "tutorials_getting_started",
    "tutorials_tours_desc", "tutorials_full_tour",
    "tutorials_short_tour", "tutorials_library",
    "tutorials_library_empty", "tutorials_start", "tutorials_restart",
    "tutorials_progress", "tutorials_progress_summary",
    "tutorials_tour_active", "tutorials_no_active_tour",
    "tutorials_reset_section", "tutorials_reset_desc",
    "tutorials_reset", "tutorials_reset_title",
    "tutorials_reset_confirm",
    # per-tutorial status badges
    "tutorials_status_not_started", "tutorials_status_in_progress",
    "tutorials_status_completed", "tutorials_status_skipped",
    # accessibility label used inside the guide panel
    "a11y.prev_step",
}


def _catalog_keys():
    cat = catalog.get_catalog()
    cat.load_builtin()
    keys = set()
    for t in cat.all_tutorials():
        keys.add(t.title_key)
        keys.add(t.body_key)
        for s in t.steps:
            keys.add(s.title_key)
            keys.add(s.body_key)
    for tour in cat.all_tours():
        keys.add(tour.title_key)
        keys.add(tour.description_key)
    return keys


def _all_keys():
    return _catalog_keys() | STATIC_KEYS


class LocaleCoverageTests(unittest.TestCase):
    def test_every_used_key_exists_in_both_locales(self):
        keys = _all_keys()
        self.assertGreater(len(keys), 150)  # sanity: full inventory
        missing_nl = sorted(k for k in keys if k not in NL)
        missing_en = sorted(k for k in keys if k not in EN)
        self.assertEqual(missing_nl, [], f"missing in nl.json: {missing_nl}")
        self.assertEqual(missing_en, [], f"missing in en.json: {missing_en}")

    def test_nl_en_key_parity_for_tutorials(self):
        tut_keys = {k for k in set(NL) | set(EN)
                    if k.startswith(("tutorial.", "tutorials_",
                                     "nav_tutorials"))}
        self.assertEqual({k for k in NL if k in tut_keys},
                         {k for k in EN if k in tut_keys},
                         "NL/EN tutorial key sets diverged")

    def test_no_fallback_or_empty_values(self):
        for lang, table in (("nl", NL), ("en", EN)):
            for key in _all_keys():
                value = table.get(key)
                self.assertIsInstance(value, str, f"{lang}:{key}")
                self.assertTrue(value.strip(), f"{lang}:{key} empty")
                # tr() falls back to a Title-cased key when missing —
                # a stored value must never BE the key or contain it.
                self.assertNotEqual(value.strip(), key,
                                    f"{lang}:{key} stores its own key")
                self.assertNotIn(".title", value.lower().split()[0]
                                 if value else "", key)

    def test_placeholder_parity(self):
        import re
        for key in _all_keys():
            ph_nl = set(re.findall(r"\{(\w+)\}", str(NL.get(key, ""))))
            ph_en = set(re.findall(r"\{(\w+)\}", str(EN.get(key, ""))))
            self.assertEqual(ph_nl, ph_en,
                             f"{key}: nl{ph_nl} != en{ph_en}")

    def test_real_translations_not_dutch_in_english(self):
        # Spot-check that EN values are actually English and NL Dutch.
        self.assertEqual(EN["tutorial.notes.basics.s4.title"],
                         "Note text")
        self.assertNotEqual(NL["tutorial.notes.basics.s4.title"],
                            EN["tutorial.notes.basics.s4.title"])
        self.assertIn("Volgende", NL["tutorial.guide.next"])
        self.assertEqual(EN["tutorial.guide.next"], "Next")

    def test_tr_resolves_both_languages(self):
        from core.i18n import tr
        self.assertEqual(tr("tutorial.notes.basics.title",
                            language="nl"),
                         NL["tutorial.notes.basics.title"])
        self.assertEqual(tr("tutorial.notes.basics.title",
                            language="en"),
                         EN["tutorial.notes.basics.title"])
        # unknown keys still fall back safely (never crash)
        self.assertTrue(tr("no.such.key", language="nl"))


class _Reset:
    @staticmethod
    def run():
        import shutil
        if _TMP.exists():
            shutil.rmtree(_TMP, ignore_errors=True)
        _TMP.mkdir(parents=True, exist_ok=True)
        (_TMP / "data").mkdir(exist_ok=True)
        (_TMP / "logs").mkdir(exist_ok=True)
        catalog.reset_catalog_for_tests()
        reset_registry_for_tests()


class LanguageSwitchTests(unittest.TestCase):
    """Live NL<->EN switch mid-tutorial: text updates, session survives."""

    @classmethod
    def setUpClass(cls):
        import customtkinter as ctk
        cls.root = ctk.CTk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def setUp(self):
        _Reset.run()
        from core.config import load_config, save_config
        cfg = load_config()
        cfg["language"] = "nl"
        save_config(cfg)
        self.cat = catalog.TutorialCatalog()
        # Real i18n keys on a demo tutorial — no fake text.
        self.cat.register_tutorial(models.TutorialDefinition(
            tutorial_id="i18n.demo", app_id="Demo", category="basics",
            title_key="tutorial.notes.basics.title",
            body_key="tutorial.notes.basics.body",
            steps=(
                models.TutorialStep(
                    "s1", "tutorial.notes.basics.s1.title",
                    "tutorial.notes.basics.s1.body", action="read"),
                models.TutorialStep(
                    "s2", "tutorial.notes.basics.s2.title",
                    "tutorial.notes.basics.s2.body", action="read"),
            )))
        self.eng = E.TutorialEngine(
            catalog=self.cat,
            capabilities=capabilities.Capabilities(
                app_available=lambda a: True, current_version="1.0.0"))
        from ui.tutorials.guide_panel import GuidePanel
        self.panel = GuidePanel(self.eng, parent=self.root)
        self.panels = [self.panel]

    def tearDown(self):
        for p in getattr(self, "panels", []):
            try:
                p.close()
            except Exception:
                pass
        try:
            self.eng.cancel_tutorial()
        except Exception:
            pass
        self.root.update()

    def _pump(self, ms=180):
        self.root.update()
        self.root.after(ms)
        self.root.update()

    def _set_language(self, lang):
        from core.config import load_config, save_config
        cfg = load_config()
        cfg["language"] = lang
        save_config(cfg)

    def test_panel_shows_dutch_by_default(self):
        self.eng.start_tutorial("i18n.demo")
        self._pump()
        self.assertEqual(
            self.panel._title.cget("text"),
            NL["tutorial.notes.basics.s1.title"])
        self.assertEqual(
            self.panel._body.cget("text"),
            NL["tutorial.notes.basics.s1.body"])
        self.assertEqual(self.panel._next.cget("text"),
                         NL["tutorial.guide.next"])

    def test_language_switch_updates_all_text_live(self):
        self.eng.start_tutorial("i18n.demo")
        self._pump()
        session_before = self.eng.get_session()
        state_before = self.eng.state
        step_before = session_before.step_index
        self._set_language("en")
        self._pump()
        # step text switched
        self.assertEqual(
            self.panel._title.cget("text"),
            EN["tutorial.notes.basics.s1.title"])
        self.assertEqual(
            self.panel._body.cget("text"),
            EN["tutorial.notes.basics.s1.body"])
        # control labels switched too
        self.assertEqual(self.panel._next.cget("text"),
                         EN["tutorial.guide.next"])
        self.assertEqual(self.panel._pause.cget("text"),
                         EN["tutorial.guide.pause"])
        self.assertEqual(self.panel._exit.cget("text"),
                         EN["tutorial.guide.exit"])
        # session fully preserved
        self.assertIs(self.eng.get_session(), session_before)
        self.assertEqual(self.eng.state, state_before)
        self.assertEqual(self.eng.get_session().step_index, step_before)
        # and back to Dutch
        self._set_language("nl")
        self._pump()
        self.assertEqual(
            self.panel._title.cget("text"),
            NL["tutorial.notes.basics.s1.title"])

    def test_pause_button_label_follows_state_and_language(self):
        self.eng.start_tutorial("i18n.demo")
        self._pump()
        self.eng.pause_tutorial()
        self._pump()
        self.assertEqual(self.panel._pause.cget("text"),
                         NL["tutorial.guide.resume"])
        self.eng.resume_tutorial()
        self._pump()
        self.assertEqual(self.panel._pause.cget("text"),
                         NL["tutorial.guide.pause"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
