"""Phase 7 tests — expanded catalog integrity, tour contents, locale
coverage for every step key.  Run: PYTHONPATH=. python tools/test_tutorial_catalog_p7.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_p7_test_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.tutorials import catalog, models  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _catalog():
    cat = catalog.get_catalog()
    cat.load_builtin()
    return cat


class CatalogIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = _catalog()

    def test_all_tutorials_validate(self):
        for t in self.cat.all_tutorials():
            with self.subTest(tutorial=t.tutorial_id):
                t.validate()

    def test_expected_tutorials_present(self):
        ids = {t.tutorial_id for t in self.cat.all_tutorials()}
        self.assertTrue({"notes.basics", "settings.basics",
                         "calculator.basics"} <= ids)

    def test_no_duplicate_ids(self):
        ids = [t.tutorial_id for t in self.cat.all_tutorials()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_app_ids_are_known_surfaces(self):
        # Registry app names plus shell surfaces (capabilities.SHELL_APP_IDS)
        # and the webapp-hosted Whiteboard registry name.
        valid = {"Notes", "Settings", "Calculator", "Desktop",
                 "File Manager", "Digital Whiteboard", "Calendar",
                 "Math Toolbox"}
        for t in self.cat.all_tutorials():
            self.assertIn(t.app_id, valid)

    def test_step_targets_are_semantic_ids(self):
        for t in self.cat.all_tutorials():
            for s in t.steps:
                if s.target_id:
                    self.assertRegex(s.target_id, r"^[a-z_]+\.[a-z_.]+$")
                    self.assertNotIn("winfo", s.target_id)
                    self.assertNotIn("0x", s.target_id)

    def test_tour_contents_only_real_tutorials(self):
        ids = {t.tutorial_id for t in self.cat.all_tutorials()}
        short = self.cat.tour("short")
        full = self.cat.tour("full")
        self.assertIsNotNone(short)
        self.assertIsNotNone(full)
        self.assertTrue(set(short.tutorial_ids) <= ids)
        self.assertTrue(set(full.tutorial_ids) <= ids)
        # Short must be meaningfully shorter than Full.
        self.assertLess(len(short.tutorial_ids), len(full.tutorial_ids))
        # Full must contain everything Short has.
        self.assertTrue(set(short.tutorial_ids) <= set(full.tutorial_ids))

    def test_catalog_validate_clean(self):
        problems = self.cat.validate()
        self.assertEqual(problems, [])


class LocaleCoverageTests(unittest.TestCase):
    def test_every_step_key_exists_both_locales(self):
        en = json.loads((ROOT / "locales/en.json").read_text("utf-8"))
        nl = json.loads((ROOT / "locales/nl.json").read_text("utf-8"))
        cat = _catalog()
        missing = []
        for t in cat.all_tutorials():
            for key in (t.title_key, t.body_key):
                if key not in en or key not in nl:
                    missing.append(key)
            for s in t.steps:
                for key in (s.title_key, s.body_key, s.detail):
                    if key and (key not in en or key not in nl):
                        missing.append(key)
        self.assertEqual(missing, [])

    def test_no_raw_ids_as_fallback(self):
        # tr() falls back to title-cased key; ensure tutorial keys are
        # real translations, not just present-but-empty.
        en = json.loads((ROOT / "locales/en.json").read_text("utf-8"))
        for k, v in en.items():
            if k.startswith("tutorial."):
                self.assertTrue(str(v).strip(), k)


class TargetTagPresenceTests(unittest.TestCase):
    """Static check: every target_id used by the catalog is actually
    tagged in the corresponding app file."""

    def test_targets_tagged_in_app_sources(self):
        cat = _catalog()
        needed = {t.app_id: set() for t in cat.all_tutorials()}
        for t in cat.all_tutorials():
            for s in t.steps:
                if s.target_id:
                    needed[t.app_id].add(s.target_id)
        sources = {
            "Notes": (ROOT / "apps/notes.py").read_text("utf-8"),
            "Settings": (ROOT / "apps/settings.py").read_text("utf-8"),
            "Calculator": (ROOT / "apps/calculator.py").read_text("utf-8"),
            "Desktop": "".join(
                p.read_text("utf-8") for p in (
                    ROOT / "ui/desktop.py", ROOT / "ui/start_menu.py",
                    ROOT / "ui/command_palette.py")),
            "File Manager": (ROOT / "apps/file_manager.py").read_text("utf-8"),
            "Calendar": (ROOT / "apps/calendar.py").read_text("utf-8"),
            "Math Toolbox": (ROOT / "apps/math_toolbox.py").read_text("utf-8"),
        }
        for app_id, tids in needed.items():
            if app_id not in sources:
                continue  # targetless surfaces (e.g. Whiteboard webapp)
            src = sources[app_id]
            for tid in tids:
                self.assertIn(f'"{tid}"', src,
                              f"{tid} not tagged in {app_id} source")


if __name__ == "__main__":
    unittest.main(verbosity=2)
