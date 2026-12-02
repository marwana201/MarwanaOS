"""Headless tests for the Desktop 3.0 layout engine (core.desktop_layout)."""
import unittest

import core.desktop_layout as dl


class TestRegistry(unittest.TestCase):
    def test_builtins_registered(self):
        self.assertGreaterEqual(len(dl.WIDGETS), 6)
        for wid in ("clock", "agenda", "favorites", "notifications",
                    "recents", "system"):
            self.assertIsNotNone(dl.widget_def(wid))

    def test_duplicate_registration_rejected(self):
        defn = dl.WidgetDef("clock", "x", "y", "c", (0.1, 0.1))
        with self.assertRaises(ValueError):
            dl.register_widget(defn)

    def test_unknown_widget_rejected(self):
        self.assertIsNone(dl.make_instance("does-not-exist", 0, 0))
        self.assertIsNone(dl.add_widget([], "does-not-exist"))


class TestLayoutModel(unittest.TestCase):
    def test_default_layout_is_empty(self):
        # Phase III mandate: fresh installs start with ZERO widgets.
        self.assertEqual(dl.default_layout(), [])

    def test_starter_layout_curated(self):
        lay = dl.starter_layout()
        self.assertEqual(len(lay), 6)
        for inst in lay:
            for key in ("iid", "wid", "x", "y", "w", "h", "cfg", "visible"):
                self.assertIn(key, inst)
            self.assertTrue(0 <= inst["x"] <= 1 and 0 <= inst["y"] <= 1)

    def test_serialize_validate_roundtrip(self):
        lay = dl.starter_layout()
        data = dl.serialize_layout(lay)
        back = dl.validate_layout(data)
        self.assertEqual(len(back), len(lay))
        self.assertEqual([i["wid"] for i in back], [i["wid"] for i in lay])

    def test_add_remove_move_resize_configure(self):
        lay = dl.starter_layout()
        # clock is single-instance: second add rejected
        self.assertIsNone(dl.add_widget(lay, "clock"))
        inst = dl.add_widget(lay, "clock")  # already present -> None
        self.assertIsNone(inst)
        # move
        iid = lay[0]["iid"]
        self.assertTrue(dl.move_widget(lay, iid, 0.5, 0.5))
        self.assertAlmostEqual(lay[0]["x"], 0.5)
        # resize only on resizable widgets
        self.assertFalse(dl.resize_widget(lay, iid, 0.5, 0.5))  # clock fixed
        ag = next(i for i in lay if i["wid"] == "agenda")
        self.assertTrue(dl.resize_widget(lay, ag["iid"], 0.4, 0.4))
        # configure only on configurable widgets
        self.assertTrue(dl.configure_widget(lay, iid, hour24=False))
        self.assertFalse(dl.configure_widget(lay, ag["iid"], hour24=False))
        # remove
        self.assertTrue(dl.remove_widget(lay, iid))
        self.assertFalse(dl.remove_widget(lay, iid))

    def test_untrusted_data_recovery(self):
        for bad in (None, "x", [], {"widgets": "no"}, 42):
            self.assertIsNone(dl.validate_layout(bad))
        # malformed entries are skipped, valid ones kept
        data = {"version": 1, "widgets": [
            {"wid": "evil-payload", "x": 0, "y": 0},
            "garbage",
            {"wid": "clock", "x": -3, "y": 99, "w": 0.3, "h": 0.2,
             "cfg": {"hour24": "yes", "evil": "code"}},
        ]}
        out = dl.validate_layout(data)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["wid"], "clock")
        self.assertEqual(out[0]["x"], 0.0)
        self.assertEqual(out[0]["y"], 1.0)
        # Defaults merge in (hour24 coerced, show_date defaulted); the
        # unknown "evil" key is dropped.
        self.assertEqual(out[0]["cfg"],
                         {"hour24": True, "show_date": True})

    def test_no_code_execution_from_layout(self):
        data = {"widgets": [{"wid": "clock", "x": 0, "y": 0,
                             "cfg": {"hour24": True, "__import__": "os"}}]}
        out = dl.validate_layout(data)
        self.assertNotIn("__import__", out[0]["cfg"])

    def test_single_instance_enforcement(self):
        lay = dl.starter_layout()
        before = len(lay)
        data = dl.serialize_layout(lay)
        data["widgets"] += [
            {"wid": "clock", "x": 0.1, "y": 0.1},
            {"wid": "clock", "x": 0.2, "y": 0.2}]
        out = dl.validate_layout(data)
        clocks = [i for i in out if i["wid"] == "clock"]
        self.assertEqual(len(clocks), 1)  # duplicate single-instance dropped
        self.assertGreaterEqual(before, 1)


if __name__ == "__main__":
    unittest.main()
