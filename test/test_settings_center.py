"""WP-U-3 — Central Settings experience tests.

Headless coverage: the Settings deep-link route (kind="page"),
category/page validation contract, new locale keys parity, and the
open_settings signature. Widget-level rendering is covered by the
real-Tk screenshot pass (docs/wp_u3/).
"""

import inspect
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault(
    "MARWANAOS_DATA_DIR",
    tempfile.mkdtemp(prefix="settings_center_test_"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


# ---------------------------------------------------------- route layer

class SettingsRouteCase(unittest.TestCase):
    def test_route_registered_with_page_adapter(self):
        from core import app_navigation as an
        route = an._route_for("Settings")
        self.assertEqual(route.app_id, "Settings")
        self.assertEqual(route.window_key, "SETTINGS")
        self.assertFalse(route.multi_instance)
        self.assertIsNotNone(route.launch_kwargs)
        self.assertIsNotNone(route.navigate)

    def test_launch_kwargs_maps_page(self):
        from core import app_navigation as an
        route = an._route_for("Settings")
        self.assertEqual(
            route.launch_kwargs("page", "notifications", None),
            {"page": "notifications"})
        self.assertEqual(route.launch_kwargs("other", "x", None), {})
        self.assertEqual(route.launch_kwargs("page", None, None), {})

    def test_navigate_calls_window_page_selector(self):
        from core import app_navigation as an
        route = an._route_for("Settings")
        calls = []
        win = SimpleNamespace(
            _settings_select_page=lambda key: calls.append(key) or True)
        self.assertTrue(route.navigate(win, "page", "privacy", None))
        self.assertEqual(calls, ["privacy"])
        # Unknown key -> selector reports False -> navigate reports False.
        win2 = SimpleNamespace(_settings_select_page=lambda key: False)
        self.assertFalse(route.navigate(win2, "page", "nope", None))
        # Window without the handle -> False (degrades to plain reuse).
        self.assertFalse(route.navigate(object(), "page", "home", None))

    def test_activate_app_targeted_launch_passes_page_kwarg(self):
        from core import app_navigation as an
        definition = mock.Mock()
        registry = mock.Mock()
        registry.by_name.return_value = definition
        registry.launch.return_value = object()
        app = SimpleNamespace(registry=registry)
        with mock.patch.object(an, "_find_app_window",
                               return_value=None), \
             mock.patch.object(an, "_signed_in", return_value=True):
            an.activate_app(app, "Settings", kind="page",
                            target_id="notifications")
        registry.launch.assert_called_once_with(
            definition, page="notifications")

    def test_activate_app_targeted_reuse_navigates_in_window(self):
        from core import app_navigation as an

        class _Win:
            def __init__(self):
                self.pages = []

            def _settings_select_page(self, key):
                self.pages.append(key)
                return key in {"home", "general", "appearance",
                               "account", "connected", "notifications"}

            def winfo_exists(self):
                return True

            def lift(self):
                pass

            def focus_force(self):
                pass

        win = _Win()
        registry = mock.Mock()
        app = SimpleNamespace(registry=registry)
        with mock.patch.object(an, "_find_app_window",
                               return_value=win):
            out = an.activate_app(app, "Settings", kind="page",
                                  target_id="connected")
        self.assertIs(out, win)
        self.assertEqual(win.pages, ["connected"])
        registry.launch.assert_not_called()


# ------------------------------------------------------------- settings UI

class SettingsSignatureCase(unittest.TestCase):
    def test_open_settings_accepts_page_parameter(self):
        import apps.settings as st
        params = inspect.signature(st.open_settings).parameters
        self.assertIn("page", params)
        self.assertIsNone(params["page"].default)

    def test_new_categories_registered(self):
        """The three WP-U-3 categories exist as builders inside
        open_settings — verified via source (builders are closures)."""
        import apps.settings as st
        import inspect as _i
        src = _i.getsource(st.open_settings)
        for key in ('"general"', '"account"', '"connected"',
                    "build_general", "build_account", "build_connected",
                    "_settings_select_page"):
            self.assertIn(key, src)

    def test_select_page_exposed_for_navigation(self):
        import apps.settings as st
        src = inspect.getsource(st.open_settings)
        self.assertIn("window._settings_select_page", src)


# ---------------------------------------------------------------- locales

class SettingsLocaleCase(unittest.TestCase):
    NEW_KEYS = [
        "settings.nav_general", "settings.general_title",
        "settings.general_desc", "settings.nav_account",
        "settings.account_title", "settings.account_desc",
        "settings.account_signed_in", "settings.account_signed_out",
        "settings.account_open", "settings.nav_connected",
        "settings.connected_title", "settings.connected_desc",
        "settings.connected_backend_state", "settings.connected_signed_in",
        "settings.connected_signed_out", "settings.connected_presence",
        "settings.connected_show_presence",
        "settings.connected_signin_hint",
        "settings.connected_presence_saved",
        "settings.connected_presence_failed", "settings.connected_open",
        # WIP-parity fix: settings.py already referenced this key.
        "settings.language_restart_notice",
    ]

    def test_new_keys_in_both_locales(self):
        root = Path(__file__).resolve().parents[1]
        en = json.loads((root / "locales/en.json").read_text("utf-8"))
        nl = json.loads((root / "locales/nl.json").read_text("utf-8"))
        for key in self.NEW_KEYS:
            self.assertIn(key, en, f"missing en: {key}")
            self.assertIn(key, nl, f"missing nl: {key}")
            self.assertTrue(en[key].strip(), key)
            self.assertTrue(nl[key].strip(), key)

    def test_tr_resolves_new_keys(self):
        from core.i18n import tr
        self.assertEqual(tr("settings.nav_general", language="en"),
                         "General")
        self.assertEqual(tr("settings.nav_general", language="nl"),
                         "Algemeen")
        self.assertEqual(tr("settings.connected_open", language="nl"),
                         "Connected openen")


# ------------------------------------------------------- config persistence

class ConfigPersistenceCase(unittest.TestCase):
    def test_language_roundtrip_preserves_other_keys(self):
        from core.config import load_config, save_config
        cfg = load_config()
        before = dict(cfg)
        cfg["language"] = "en"
        save_config(cfg)
        after = load_config()
        self.assertEqual(after.get("language"), "en")
        for key in ("appearance", "favorites", "recent_apps",
                    "notifications", "motion"):
            self.assertIn(key, after)
        # restore
        cfg2 = load_config()
        cfg2["language"] = before.get("language", "nl")
        save_config(cfg2)


if __name__ == "__main__":
    unittest.main()
