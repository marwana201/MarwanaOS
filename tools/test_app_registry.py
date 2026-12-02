"""App Registry integrity tests (Phase III, Part 2.2).

Verifies registry metadata completeness, uniqueness, search/hidden
semantics, auth-gate flags on connected apps, and launch side-effects
(recent_apps bookkeeping + fullscreen flag handoff) without opening
any real windows. Run: PYTHONPATH=. python tools/test_app_registry.py
"""
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.app_registry import AppDefinition, AppRegistry  # noqa: E402


class _FakeApp:
    pass


class RegistryMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = AppRegistry(_FakeApp())

    def test_all_apps_have_complete_metadata(self):
        for app in self.registry.apps:
            with self.subTest(app=app.name):
                self.assertTrue(app.name.strip())
                self.assertTrue(app.icon.strip())
                self.assertTrue(app.description.strip())
                self.assertTrue(app.category.strip())
                self.assertTrue(callable(app.command))
                self.assertIsInstance(app.hidden, bool)
                self.assertIsInstance(app.fullscreen_start, bool)
                self.assertIsInstance(app.requires_authentication, bool)

    def test_app_names_unique(self):
        names = [a.name for a in self.registry.apps]
        self.assertEqual(len(names), len(set(names)))

    def test_expected_core_apps_present(self):
        names = {a.name for a in self.registry.apps}
        for required in ("Notes", "Calendar", "Calculator", "Settings",
                         "My Account", "Owner Console", "Terminal",
                         "Digital Whiteboard", "MarwanAI", "MARWANA CHAT"):
            self.assertIn(required, names)

    def test_connected_apps_require_auth(self):
        gated = {a.name for a in self.registry.apps
                 if a.requires_authentication}
        self.assertEqual(
            gated,
            {"Notifications", "MarwanaOS Share", "Invitations",
             "Chat", "Workspaces"})

    def test_local_apps_do_not_require_auth(self):
        for name in ("Notes", "Calendar", "Calculator", "Settings",
                     "File Manager", "Terminal", "Owner Console"):
            app = self.registry.by_name(name)
            self.assertIsNotNone(app, name)
            self.assertFalse(app.requires_authentication, name)


class RegistryQueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = AppRegistry(_FakeApp())

    def test_hidden_apps_excluded_by_default(self):
        hidden = {a.name for a in self.registry.apps if a.hidden}
        self.assertTrue(hidden, "expected at least one hidden app")
        for name in hidden:
            self.assertIsNone(self.registry.by_name(name))
            self.assertIsNotNone(
                self.registry.by_name(name, include_hidden=True))

    def test_search_filters_and_respects_hidden(self):
        visible = self.registry.search("notes")
        self.assertTrue(any(a.name == "Notes" for a in visible))
        self.assertFalse(any(a.hidden for a in visible))
        # Hidden apps only appear when explicitly requested.
        self.assertEqual(self.registry.search("ahk"), ())
        self.assertTrue(self.registry.search("ahk", include_hidden=True))

    def test_search_case_insensitive_and_description(self):
        hits = self.registry.search("CALCULATOR")
        self.assertTrue(any(a.name == "Calculator" for a in hits))
        # Description text is searchable too.
        self.assertTrue(self.registry.search("lesson"))

    def test_by_names_respects_order_and_hidden(self):
        got = self.registry.by_names(["Notes", "Calculator", "Nope"])
        self.assertEqual([a.name for a in got], ["Notes", "Calculator"])
        self.assertEqual(self.registry.by_names(["AHK Center"]), ())
        self.assertEqual(
            [a.name for a in
             self.registry.by_names(["AHK Center"], include_hidden=True)],
            ["AHK Center"])


class RegistryLaunchTests(unittest.TestCase):
    """launch() side effects — no real windows opened."""

    def setUp(self):
        self.app = _FakeApp()
        self.registry = AppRegistry(self.app)
        self.calls = []
        fake = AppDefinition(
            "Fake App", "◈", "test", "Tools",
            lambda a: self.calls.append(a),
            fullscreen_start=True)
        # Swap the app list so launch() never touches real open_* fns.
        self.registry.apps = (fake,)
        self.fake = fake
        patchers = [
            mock.patch("core.config.load_config",
                       return_value={"recent_apps": ["Old App"]}),
            mock.patch("core.config.save_config"),
            mock.patch("core.window_manager.request_fullscreen"),
        ]
        self.mocks = [p.start() for p in patchers]
        self.load_config, self.save_config, self.request_fs = self.mocks
        self.addCleanup(lambda: [p.stop() for p in patchers])

    def test_launch_invokes_command_with_app(self):
        result = self.registry.launch(self.fake)
        self.assertEqual(self.calls, [self.app])
        self.assertIsNone(result)

    def test_launch_records_recent_and_dedupes(self):
        self.registry.launch(self.fake)
        config = self.load_config.return_value
        self.assertEqual(config["recent_apps"][0], "Fake App")
        self.assertNotIn("Fake App",
                         config["recent_apps"][1:])
        self.save_config.assert_called_with(config)

    def test_launch_sets_and_clears_fullscreen_flag(self):
        self.registry.launch(self.fake)
        calls = self.request_fs.call_args_list
        self.assertEqual([c.args[0] for c in calls], [True, False])

    def test_fullscreen_flag_cleared_on_command_error(self):
        def boom(_app):
            raise RuntimeError("open failed")

        bad = AppDefinition("Bad", "◈", "t", "Tools", boom,
                            fullscreen_start=True)
        self.registry.apps = (bad,)
        with self.assertRaises(RuntimeError):
            self.registry.launch(bad)
        self.assertEqual(self.request_fs.call_args_list[-1].args[0],
                         False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
