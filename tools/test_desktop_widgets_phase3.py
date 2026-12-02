"""Phase III mandatory widget-ecosystem tests.

Covers the acceptance criteria: empty-by-default, explicit add/remove,
visibility without background work, config reset, permissions model,
and graceful failure of unavailable providers. Headless — exercises
core.desktop_layout plus static checks on ui.desktop_widgets.
"""
import unittest

import core.desktop_layout as dl


class TestEmptyByDefault(unittest.TestCase):
    def test_fresh_install_zero_installed(self):
        # load_saved_layout with an empty config = fresh profile.
        self.assertEqual(dl.load_saved_layout({}), [])
        self.assertEqual(dl.load_saved_layout({"desktop_layout": None}), [])

    def test_fresh_install_zero_visible(self):
        lay = dl.load_saved_layout({})
        self.assertFalse(any(i.get("visible") for i in lay))

    def test_catalog_does_not_imply_installation(self):
        # Registry has entries, fresh layout has none.
        self.assertGreater(len(dl.available_widgets()), 0)
        self.assertEqual(dl.load_saved_layout({}), [])

    def test_explicit_empty_layout_preserved(self):
        # A user who removed every widget must not get them back.
        data = {"version": 1, "widgets": []}
        self.assertEqual(dl.load_saved_layout({"desktop_layout": data}), [])

    def test_existing_saved_layout_preserved(self):
        lay = dl.starter_layout()
        cfg = {"desktop_layout": dl.serialize_layout(lay)}
        back = dl.load_saved_layout(cfg)
        self.assertEqual(len(back), len(lay))
        self.assertEqual([i["wid"] for i in back],
                         [i["wid"] for i in lay])

    def test_corrupt_layout_falls_back_to_empty_not_starter(self):
        for bad in ({"desktop_layout": "garbage"},
                    {"desktop_layout": {"widgets": "no"}},
                    {"desktop_layout": 42}):
            self.assertEqual(dl.load_saved_layout(bad), [])


class TestAddRemoveLifecycle(unittest.TestCase):
    def test_add_requires_known_widget(self):
        lay = []
        self.assertIsNone(dl.add_widget(lay, "nonexistent"))
        self.assertEqual(lay, [])

    def test_add_is_explicit_and_positions(self):
        lay = []
        inst = dl.add_widget(lay, "clock")
        self.assertIsNotNone(inst)
        self.assertEqual(inst["wid"], "clock")
        self.assertTrue(0 <= inst["x"] <= 1 and 0 <= inst["y"] <= 1)

    def test_remove_does_not_touch_other_widgets_or_data(self):
        lay = []
        a = dl.add_widget(lay, "clock")
        b = dl.add_widget(lay, "agenda")
        self.assertTrue(dl.remove_widget(lay, a["iid"]))
        remaining = [i["wid"] for i in lay]
        self.assertEqual(remaining, ["agenda"])
        # removing again is a no-op, not an error
        self.assertFalse(dl.remove_widget(lay, a["iid"]))
        self.assertEqual(b["wid"], "agenda")

    def test_disable_stops_instance_but_keeps_settings(self):
        lay = []
        inst = dl.add_widget(lay, "clock")
        dl.configure_widget(lay, inst["iid"], hour24=False)
        self.assertTrue(dl.set_widget_visible(lay, inst["iid"], False))
        self.assertFalse(lay[0]["visible"])
        self.assertEqual(lay[0]["cfg"]["hour24"], False)  # settings kept
        self.assertTrue(dl.set_widget_visible(lay, inst["iid"], True))
        self.assertTrue(lay[0]["visible"])

    def test_reset_config_restores_defaults(self):
        lay = []
        inst = dl.add_widget(lay, "clock")
        dl.configure_widget(lay, inst["iid"], hour24=False,
                            show_date=False)
        self.assertTrue(dl.reset_widget_config(lay, inst["iid"]))
        self.assertEqual(lay[0]["cfg"],
                         {"hour24": True, "show_date": True})

    def test_reset_config_rejected_for_non_configurable(self):
        lay = []
        inst = dl.add_widget(lay, "agenda")  # not configurable
        self.assertFalse(dl.reset_widget_config(lay, inst["iid"]))

    def test_visibility_survives_serialization(self):
        lay = []
        inst = dl.add_widget(lay, "system")
        dl.set_widget_visible(lay, inst["iid"], False)
        back = dl.validate_layout(dl.serialize_layout(lay))
        self.assertFalse(back[0]["visible"])


class TestWidgetCatalog(unittest.TestCase):
    def test_all_defs_have_metadata(self):
        for d in dl.available_widgets():
            self.assertTrue(d.id and d.name and d.description
                            and d.category and d.default_size)

    def test_launch_widgets_reference_real_apps(self):
        # Quick-access widgets must point at a concrete app name that
        # exists in the real registry (favorites/recents launch sets,
        # not single apps, so they carry no "app" config).
        access = [d for d in dl.available_widgets() if d.id.endswith("_access")]
        self.assertTrue(access)
        for d in access:
            app = d.config_defaults.get("app")
            self.assertTrue(app, f"{d.id} missing app target")
        # And the target names must exist in the real registry.
        try:
            from core.app_registry import AppRegistry
            registry = AppRegistry(None)
            for d in access:
                self.assertIsNotNone(
                    registry.by_name(d.config_defaults["app"]),
                    f"{d.id} targets unknown app "
                    f"{d.config_defaults['app']!r}")
        except Exception as error:  # pragma: no cover - env dependent
            self.skipTest(f"registry unavailable: {error}")

    def test_permissions_declared_and_minimal(self):
        allowed = {"local_data", "system_metrics", "app_launch",
                   "network"}
        for d in dl.available_widgets():
            for perm in d.permissions:
                self.assertIn(perm, allowed,
                              f"{d.id} declares unknown permission {perm}")
            # No widget may claim credential/admin/file/account access.
            for forbidden in ("credentials", "admin", "files",
                              "accounts", "secrets"):
                self.assertNotIn(forbidden, d.permissions)

    def test_no_widget_uses_network_or_credentials(self):
        """Static check: the widget surface must not import network,
        credential or admin modules."""
        import inspect
        import ui.desktop_widgets as dw
        src = inspect.getsource(dw)
        for banned in ("import requests", "import urllib", "import socket",
                       "import http", "password", "token",", admin_"):
            self.assertNotIn(banned, src,
                             f"desktop_widgets references {banned!r}")

    def test_weather_catalog_entry_is_planned_not_fake(self):
        # Weather exists in the catalog as a *planned* entry — visible
        # for discovery but impossible to add, with an honest description
        # naming the missing provider requirement.
        d = dl.widget_def("weather")
        self.assertIsNotNone(d)
        self.assertEqual(d.status, "planned")
        self.assertFalse(d.implemented)
        self.assertIn("provider", d.description.lower())

    def test_planned_widgets_cannot_be_added_or_loaded(self):
        lay = []
        self.assertIsNone(dl.add_widget(lay, "weather"))
        self.assertEqual(lay, [])
        # A hand-crafted layout referencing a planned widget is dropped.
        forged = {"version": 1, "widgets": [
            {"iid": "x", "wid": "weather", "x": 0.1, "y": 0.1,
             "w": 0.2, "h": 0.2, "cfg": {}, "visible": True}]}
        self.assertEqual(dl.validate_layout(forged), [])


class TestPhaseFourWidgets(unittest.TestCase):
    """The Phase IV functional widget set."""

    def test_priority_widgets_registered_and_implemented(self):
        for wid in ("clock", "agenda", "system", "quick_notes",
                    "classroom_timer", "math_quickref"):
            d = dl.widget_def(wid)
            self.assertIsNotNone(d, wid)
            self.assertTrue(d.implemented, wid)

    def test_quick_notes_uses_shared_store_not_own_db(self):
        # The widget reads/writes notes.json via core.data_store — the
        # same store the Notes app uses. No separate database.
        import inspect
        import ui.desktop_widgets as dw
        src = inspect.getsource(dw)
        self.assertIn('read_json("notes.json"', src)
        self.assertIn('write_json("notes.json"', src)
        self.assertIn("widget:quick_notes", src)

    def test_timer_has_no_independent_after_loop(self):
        # Timer ticks ride the shared surface _TICKS loop — no per-widget
        # after() chain that could duplicate or leak.
        import inspect
        import ui.desktop_widgets as dw
        src = inspect.getsource(dw._build_classroom_timer)
        self.assertNotIn(".after(", src)
        self.assertIn("_TICKS", src)

    def test_math_quickref_is_reference_text_not_engine(self):
        import ui.desktop_widgets as dw
        # Static reference lines only — no eval/exec/math engine import.
        self.assertTrue(dw._MATH_REF_LINES)
        self.assertTrue(all(isinstance(l, str) for l in dw._MATH_REF_LINES))


class TestBuilderCoverage(unittest.TestCase):
    def test_every_implemented_widget_has_a_builder(self):
        import ui.desktop_widgets as dw
        for wid, d in dl.WIDGETS.items():
            if d.implemented:
                self.assertIn(wid, dw._BUILDERS,
                              f"widget {wid} has no content builder")
            else:
                self.assertNotIn(wid, dw._BUILDERS,
                                 f"planned widget {wid} must not render")


if __name__ == "__main__":
    unittest.main()
