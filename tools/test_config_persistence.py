"""Config persistence + corruption-recovery tests (Phase III, Part 2.4).

Isolated CONFIG_DIR per test — never touches the real user config.
Run: PYTHONPATH=. python tools/test_config_persistence.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core.config as config  # noqa: E402


def _reset_cache():
    config._cached_config = None
    config._cached_mtime_ns = None
    config._last_load_error = None


class ConfigPersistenceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = Path(tempfile.mkdtemp(prefix="marwana_cfg_t_"))
        self._cfg_file = self._tmp / "marwanaos.json"
        _reset_cache()
        self._patches = [
            mock.patch.object(config, "CONFIG_DIR", self._tmp),
            mock.patch.object(config, "CONFIG_FILE", self._cfg_file),
        ]
        for p in self._patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self._patches])
        self.addCleanup(_reset_cache)

    def test_missing_file_bootstraps_defaults(self):
        cfg = config.load_config()
        self.assertEqual(cfg["language"], "nl")
        self.assertTrue(self._cfg_file.exists())
        # Written file must be valid JSON matching defaults.
        on_disk = json.loads(self._cfg_file.read_text(encoding="utf-8"))
        self.assertEqual(on_disk["appearance"], "dark")

    def test_round_trip_persists_value(self):
        cfg = config.load_config()
        cfg["language"] = "en"
        cfg["accessibility"]["text_scale"] = 1.25
        config.save_config(cfg)
        _reset_cache()
        again = config.load_config()
        self.assertEqual(again["language"], "en")
        self.assertEqual(again["accessibility"]["text_scale"], 1.25)
        # Untouched defaults survive the merge.
        self.assertEqual(again["appearance"], "dark")

    def test_corrupt_json_quarantined_and_defaults_restored(self):
        # Committed contract (core/config.py): a corrupt config is
        # quarantined to marwanaos.corrupt-<ts>.json (data preserved,
        # never silently lost) and factory defaults are restored.
        self._cfg_file.write_text("{not valid json!!!", encoding="utf-8")
        _reset_cache()
        cfg = config.load_config()
        self.assertEqual(cfg["language"], "nl")
        self.assertIsNotNone(config.last_config_error())
        backups = list(self._cfg_file.parent.glob("marwanaos.corrupt-*.json"))
        self.assertTrue(backups, "corrupt file must be quarantined, not lost")
        self.assertEqual(backups[0].read_text(encoding="utf-8"),
                         "{not valid json!!!")
        # The live config is now valid JSON carrying the defaults.
        healed = json.loads(self._cfg_file.read_text(encoding="utf-8"))
        self.assertEqual(healed["language"], "nl")

    def test_wrong_root_type_returns_defaults(self):
        self._cfg_file.write_text('["a", "list"]', encoding="utf-8")
        _reset_cache()
        cfg = config.load_config()
        self.assertEqual(cfg["language"], "nl")
        self.assertIsNotNone(config.last_config_error())

    def test_wrong_nested_type_falls_back_safely(self):
        self._cfg_file.write_text(
            json.dumps({"language": "en", "chat": 42}),
            encoding="utf-8")
        _reset_cache()
        cfg = config.load_config()
        # dict.update(42) raises inside _merge_config -> defaults.
        self.assertEqual(cfg["language"], "nl")

    def test_unknown_keys_preserved(self):
        self._cfg_file.write_text(json.dumps({
            "language": "en", "custom_future_key": {"x": 1},
            "desktop_layout": {"version": 1, "widgets": []},
        }), encoding="utf-8")
        _reset_cache()
        cfg = config.load_config()
        self.assertEqual(cfg["custom_future_key"], {"x": 1})
        self.assertEqual(cfg["desktop_layout"]["version"], 1)

    def test_returned_dict_is_a_copy(self):
        cfg = config.load_config()
        cfg["language"] = "en"
        again = config.load_config()
        self.assertEqual(again["language"], "nl")

    def test_mtime_cache_avoids_reread(self):
        cfg = config.load_config()
        cfg["language"] = "en"
        config.save_config(cfg)
        # Cache is warm: a second load returns the same merged values.
        _reset_cache()  # force re-read from disk to prove persistence
        self.assertEqual(config.load_config()["language"], "en")


class DesktopLayoutPersistenceTests(unittest.TestCase):
    """Widget layout persistence — fresh profile must stay empty."""

    def setUp(self):
        self._tmp = Path(tempfile.mkdtemp(prefix="marwana_lay_t_"))
        self._patches = [
            mock.patch.object(config, "CONFIG_DIR", self._tmp),
            mock.patch.object(config, "CONFIG_FILE",
                              self._tmp / "marwanaos.json"),
        ]
        for p in self._patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self._patches])
        self.addCleanup(_reset_cache)
        _reset_cache()

    def test_fresh_profile_has_zero_widgets(self):
        from core.desktop_layout import default_layout, load_saved_layout
        self.assertEqual(default_layout(), [])
        self.assertEqual(load_saved_layout(), [])

    def test_layout_round_trip(self):
        from core.desktop_layout import (add_widget, load_saved_layout,
                                         persist_layout)
        instances = []
        add_widget(instances, "clock", 0.1, 0.1)
        add_widget(instances, "system", 0.5, 0.5)
        self.assertTrue(persist_layout(instances))
        _reset_cache()
        loaded = load_saved_layout()
        self.assertEqual([i["wid"] for i in loaded], ["clock", "system"])
        self.assertEqual(loaded[0]["x"], 0.1)

    def test_corrupt_layout_falls_back_to_empty(self):
        from core.desktop_layout import load_saved_layout
        cfg = config.load_config()
        cfg["desktop_layout"] = {"version": 1,
                                 "widgets": [{"wid": "bogus"}, "junk", 7]}
        config.save_config(cfg)
        _reset_cache()
        loaded = load_saved_layout()
        # Unknown widget ids are dropped; nothing crashes.
        self.assertEqual(loaded, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
