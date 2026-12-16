"""Phase 8 tests — desktop-scope, File Manager and Whiteboard catalog.

Run: PYTHONPATH=. python tools/test_tutorial_desktop_p8.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_p8_test_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.tutorials import catalog, capabilities, models  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _catalog():
    cat = catalog.get_catalog()
    cat.load_builtin()
    return cat


class DesktopCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = _catalog()
        cls.by_id = {t.tutorial_id: t for t in cls.cat.all_tutorials()}

    def test_new_tutorials_present(self):
        for tid in ("desktop.basics", "taskbar.basics",
                    "start_menu.basics", "command_palette.basics",
                    "windows.basics", "file_manager.basics",
                    "whiteboard.basics"):
            self.assertIn(tid, self.by_id)

    def test_all_validate(self):
        for t in self.cat.all_tutorials():
            with self.subTest(tutorial=t.tutorial_id):
                t.validate()

    def test_desktop_app_id(self):
        for tid in ("desktop.basics", "taskbar.basics",
                    "start_menu.basics", "command_palette.basics",
                    "windows.basics"):
            self.assertEqual(self.by_id[tid].app_id, "Desktop")

    def test_whiteboard_gated_on_host(self):
        t = self.by_id["whiteboard.basics"]
        self.assertIn("whiteboard", t.availability)
        # targetless by design — the board is a separate-process webapp
        self.assertTrue(all(s.target_id is None for s in t.steps))
        self.assertTrue(all(s.action == "read" for s in t.steps))

    def test_transient_targets_use_read(self):
        # start menu / palette widgets only exist while open — steps that
        # reference them must never block the tutorial.
        for tid in ("start_menu.basics", "command_palette.basics"):
            for s in self.by_id[tid].steps:
                if s.target_id and (
                        "start_menu" in s.target_id
                        or "command_palette" in s.target_id):
                    # read/input never block; only click/navigate require
                    # a live target.
                    self.assertIn(s.action, ("read", "input"),
                                  (tid, s.step_id))

    def test_catalog_clean(self):
        self.assertEqual(self.cat.validate(), [])


class TourContentsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = _catalog()

    def test_full_tour_order(self):
        full = self.cat.tour("full")
        self.assertEqual(full.tutorial_ids, (
            "desktop.basics", "taskbar.basics", "start_menu.basics",
            "command_palette.basics", "windows.basics", "settings.basics",
            "file_manager.basics", "calendar.basics", "notes.basics",
            "calculator.basics", "math_toolbox.basics",
            "whiteboard.basics"))

    def test_short_tour_is_essentials(self):
        short = self.cat.tour("short")
        self.assertEqual(short.tutorial_ids, (
            "desktop.basics", "start_menu.basics", "settings.basics",
            "file_manager.basics", "notes.basics"))
        self.assertLess(len(short.tutorial_ids),
                        len(self.cat.tour("full").tutorial_ids))


class CapabilitiesTests(unittest.TestCase):
    def test_desktop_shell_always_available(self):
        caps = capabilities.Capabilities(
            app_available=lambda _a: False)  # registry says nothing
        t = _catalog().tutorial("desktop.basics")
        self.assertTrue(caps.tutorial_available(t))

    def test_whiteboard_probe_registered(self):
        self.assertIn("whiteboard", capabilities.BUILTIN_PROBES)

    def test_whiteboard_unavailable_without_host(self):
        # Fresh interpreter state: no host running -> probe False.
        caps = capabilities.Capabilities(
            app_available=lambda _a: True,
            probes={"whiteboard": lambda: False})
        t = _catalog().tutorial("whiteboard.basics")
        self.assertFalse(caps.tutorial_available(t))


class TargetTagPresenceTests(unittest.TestCase):
    """Every non-transient target used by the catalog must be tagged in
    the corresponding source file."""

    SOURCES = {
        "Desktop": [ROOT / "ui/desktop.py", ROOT / "ui/start_menu.py",
                    ROOT / "ui/command_palette.py"],
        "File Manager": [ROOT / "apps/file_manager.py"],
    }

    def test_targets_tagged(self):
        cat = _catalog()
        for t in cat.all_tutorials():
            srcs = self.SOURCES.get(t.app_id)
            if not srcs:
                continue
            text = "".join(p.read_text("utf-8") for p in srcs)
            for s in t.steps:
                if s.target_id:
                    self.assertIn(f'"{s.target_id}"', text,
                                  f"{s.target_id} not tagged for "
                                  f"{t.app_id}")


class LocaleCoverageP8Tests(unittest.TestCase):
    def test_all_step_keys_both_locales(self):
        import json
        en = json.loads((ROOT / "locales/en.json").read_text("utf-8"))
        nl = json.loads((ROOT / "locales/nl.json").read_text("utf-8"))
        missing = []
        for t in _catalog().all_tutorials():
            for key in (t.title_key, t.body_key):
                if key not in en or key not in nl:
                    missing.append(key)
            for s in t.steps:
                for key in (s.title_key, s.body_key):
                    if key not in en or key not in nl:
                        missing.append(key)
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
