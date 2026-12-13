"""WP-U-2 — Unified Launcher & Overview tests.

Headless: nav-group mapping, launcher filtering/grouping, favorites,
activate_app routing, deep-link route adapters and theme tokens.
No Tk windows are created (StartMenu.__init__ is Tk-free by design).
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault(
    "MARWANAOS_DATA_DIR",
    tempfile.mkdtemp(prefix="launcher_test_profile_"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import nav_groups  # noqa: E402
from core.app_registry import AppDefinition, AppRegistry  # noqa: E402
from core.search_engine import SearchResult  # noqa: E402
from ui.start_menu import StartMenu  # noqa: E402


class _FakeEntry:
    def __init__(self, text=""):
        self._text = text

    def get(self):
        return self._text


def _registry():
    return AppRegistry(app=object())


def _menu(category="All", query=""):
    menu = StartMenu(desktop=None, registry=_registry(), animation=None)
    menu.search = _FakeEntry(query)
    menu.category = category
    menu.render = lambda: None  # Tk-free: render needs widgets
    return menu


# ---------------------------------------------------------------- groups

class NavGroupsCase(unittest.TestCase):
    def test_wp_u1_mapping(self):
        self.assertEqual(nav_groups.group_for("Connected"), "connected")
        self.assertEqual(nav_groups.group_for("Chat"), "connected")
        self.assertEqual(nav_groups.group_for("Digital Whiteboard"), "create")
        self.assertEqual(nav_groups.group_for("Math Studio"), "create")
        self.assertEqual(nav_groups.group_for("Notes"), "create")
        self.assertEqual(nav_groups.group_for("Lesson Planner"), "create")
        self.assertEqual(nav_groups.group_for("Teaching Library"), "create")
        self.assertEqual(nav_groups.group_for("MARWANA CHAT"), "create")
        self.assertEqual(nav_groups.group_for("Classroom Mode"), "classroom")
        self.assertEqual(nav_groups.group_for("Classroom Timer"), "classroom")
        self.assertEqual(nav_groups.group_for("File Manager"), "system")
        self.assertEqual(nav_groups.group_for("Terminal"), "system")
        self.assertEqual(nav_groups.group_for("Calculator"), "system")
        self.assertEqual(nav_groups.group_for("Settings"), "settings")
        self.assertEqual(nav_groups.group_for("My Account"), "settings")

    def test_unknown_app_falls_back_to_category(self):
        self.assertEqual(
            nav_groups.group_for("Future App", "Productivity"), "create")
        self.assertEqual(
            nav_groups.group_for("Future App", "System"), "system")
        self.assertEqual(nav_groups.group_for("Future App"), "system")

    def test_apps_by_group_covers_registry_and_hides_hidden(self):
        grouped = nav_groups.apps_by_group(_registry())
        names = {a.name for apps in grouped.values() for a in apps}
        # Every visible registry app lands in exactly one group.
        visible = {a.name for a in _registry().apps if not a.hidden}
        self.assertEqual(names, visible)
        self.assertNotIn("AHK Center", names)
        self.assertNotIn("MarwanaCraft", names)
        # Spot-check group membership.
        self.assertIn("Connected",
                      {a.name for a in grouped["connected"]})
        self.assertIn("Notes", {a.name for a in grouped["create"]})
        self.assertIn("Settings", {a.name for a in grouped["settings"]})

    def test_group_for_result(self):
        app_result = SearchResult(kind="app", title="Notes", subtitle="",
                                  icon="", category="Productivity",
                                  payload={"app": "Notes"})
        self.assertEqual(nav_groups.group_for_result(app_result), "create")
        note_result = SearchResult(kind="note", title="N", subtitle="",
                                   icon="", category="Productivity",
                                   payload={"app": "Notes",
                                            "note_id": "x"})
        self.assertEqual(nav_groups.group_for_result(note_result), "create")
        event_result = SearchResult(kind="event", title="E", subtitle="",
                                    icon="", category="Productivity",
                                    payload={"app": "Calendar"})
        self.assertEqual(nav_groups.group_for_result(event_result),
                         "classroom")


# ------------------------------------------------------------- filtering

class FilteredCase(unittest.TestCase):
    def test_all_returns_everything(self):
        menu = _menu("All")
        results = menu.filtered()
        names = {r.title for r in results}
        self.assertIn("Notes", names)
        self.assertIn("Connected", names)

    def test_group_filter_uses_nav_groups(self):
        menu = _menu("create")
        names = {r.title for r in menu.filtered()}
        self.assertIn("Notes", names)
        self.assertIn("Math Studio", names)
        self.assertNotIn("Connected", names)
        self.assertNotIn("File Manager", names)

    def test_query_still_searches(self):
        menu = _menu("All", "whiteboard")
        names = {r.title for r in menu.filtered()}
        self.assertIn("Digital Whiteboard", names)


# ------------------------------------------------------------- favorites

class FavouritesCase(unittest.TestCase):
    def setUp(self):
        from core.config import load_config, save_config
        cfg = load_config()
        cfg["favorites"] = []
        save_config(cfg)

    def test_toggle_favourite_roundtrip(self):
        from core.config import load_config
        menu = _menu()
        item = SimpleNamespace(name="Notes", title="Notes")
        menu.toggle_favourite(item)
        self.assertIn("Notes", load_config().get("favorites", []))
        menu.toggle_favourite(item)
        self.assertNotIn("Notes", load_config().get("favorites", []))

    def test_favourite_uses_app_name_for_search_results(self):
        menu = _menu()
        # kind="app" results carry the registry name as their title.
        item = SearchResult(kind="app", title="Calculator", subtitle="",
                            icon="", category="Mathematics",
                            payload={"app": "Calculator"})
        menu.toggle_favourite(item)
        from core.config import load_config
        self.assertIn("Calculator", load_config().get("favorites", []))


# ------------------------------------------------- activate_app routing

class LaunchRoutingCase(unittest.TestCase):
    def test_app_definition_goes_through_activate_app(self):
        registry = _registry()
        menu = _menu()
        menu.registry = registry
        item = registry.by_name("Notes")
        sentinel = object()
        with mock.patch("core.app_navigation.activate_app",
                        return_value=sentinel) as act:
            menu.launch(item)
        act.assert_called_once_with(registry.app, "Notes")

    def test_activate_app_none_falls_back_to_registry_launch(self):
        registry = _registry()
        menu = _menu()
        menu.registry = registry
        item = registry.by_name("Notes")
        with mock.patch("core.app_navigation.activate_app",
                        return_value=None), \
             mock.patch.object(registry, "launch") as launch:
            menu.launch(item)
        launch.assert_called_once_with(item)

    def test_search_result_delegates_to_open_search_result(self):
        registry = _registry()
        menu = _menu()
        menu.registry = registry
        item = SearchResult(kind="app", title="Notes", subtitle="",
                            icon="", category="Productivity",
                            payload={"app": "Notes"})
        with mock.patch("ui.start_menu.open_search_result") as opn:
            menu.launch(item)
        opn.assert_called_once_with(registry.app, registry, item)


# ------------------------------------------------- deep-link route adapters

class DeepLinkRoutesCase(unittest.TestCase):
    def test_note_route_kwargs(self):
        from core import app_navigation as an
        route = an._route_for("Notes")
        self.assertTrue(route.multi_instance)
        self.assertEqual(
            route.launch_kwargs("note", "abc-123", None),
            {"note_id": "abc-123"})
        self.assertEqual(route.launch_kwargs("other", "x", None), {})

    def test_lesson_route_kwargs(self):
        from core import app_navigation as an
        route = an._route_for("Lesson Planner")
        self.assertEqual(
            route.launch_kwargs("lesson", "3", None),
            {"lesson_index": 3})
        self.assertEqual(route.launch_kwargs("lesson", "x", None), {})

    def test_math_document_route_kwargs(self):
        from core import app_navigation as an
        route = an._route_for("Math Studio")
        self.assertEqual(
            route.launch_kwargs("math_document", "doc9", None),
            {"document_id": "doc9"})

    def test_whiteboard_path_via_destination(self):
        from core import app_navigation as an
        route = an._route_for("Digital Whiteboard")
        self.assertEqual(
            route.launch_kwargs("whiteboard", None,
                                {"path": "C:/boards/a.wb"}),
            {"path": "C:/boards/a.wb"})
        self.assertEqual(route.launch_kwargs("whiteboard", None, None), {})

    def test_multi_instance_reuse_semantics(self):
        """Untargeted activate reuses the live window; a targeted deep
        link skips reuse and launches fresh with its payload."""
        from core import app_navigation as an

        class _Win:
            def winfo_exists(self):
                return True

            def lift(self):
                pass

            def focus_force(self):
                pass

        win = _Win()
        definition = mock.Mock()
        registry = mock.Mock()
        registry.by_name.return_value = definition
        registry.launch.return_value = object()
        app = SimpleNamespace(registry=registry)

        with mock.patch.object(an, "_find_app_window",
                               return_value=win) as finder, \
             mock.patch.object(an, "_signed_in", return_value=True):
            # Untargeted -> reuse, no launch.
            self.assertIs(an.activate_app(app, "Notes"), win)
            registry.launch.assert_not_called()
            # Targeted -> reuse skipped, fresh launch with kwargs.
            finder.return_value = win
            an.activate_app(app, "Notes", kind="note", target_id="n1")
            registry.launch.assert_called_once()
            _, kwargs = registry.launch.call_args
            self.assertEqual(kwargs, {"note_id": "n1"})


# ------------------------------------------------------------- search i18n

class LocaleParityCase(unittest.TestCase):
    def test_launcher_keys_exist_in_both_locales(self):
        import json
        root = Path(__file__).resolve().parents[1]
        en = json.loads((root / "locales/en.json").read_text("utf-8"))
        nl = json.loads((root / "locales/nl.json").read_text("utf-8"))
        keys = [k for k in en if k.startswith("launcher.")]
        self.assertGreaterEqual(len(keys), 20)
        for key in keys:
            self.assertIn(key, nl, f"missing nl: {key}")
            self.assertNotEqual(en[key], "", key)
            self.assertNotEqual(nl[key], "", key)

    def test_tr_resolves_launcher_keys(self):
        from core.i18n import tr
        self.assertEqual(tr("launcher.group.create", language="en"),
                         "Create & Teach")
        self.assertEqual(tr("launcher.group.create", language="nl"),
                         "Maken & Lesgeven")
        self.assertIn("Favorieten", tr("launcher.favorites",
                                       language="nl"))


# ------------------------------------------------------------------ theme

class ThemeCase(unittest.TestCase):
    def test_tok_dark_default(self):
        menu = _menu()
        from ui import design
        self.assertEqual(menu._tok("surface"), design.PANEL)

    def test_tok_light_when_appearance_light(self):
        from core.config import load_config, save_config
        cfg = load_config()
        old = cfg.get("appearance")
        cfg["appearance"] = "light"
        save_config(cfg)
        try:
            menu = _menu()
            self.assertEqual(menu._tok("surface"), "#FFFFFF")
            self.assertEqual(menu._tok("text_primary"), "#17212B")
        finally:
            cfg["appearance"] = old or "dark"
            save_config(cfg)


if __name__ == "__main__":
    unittest.main()
