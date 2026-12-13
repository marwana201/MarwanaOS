"""VLOEIENDHEID Increment 1.0 — motion/reduced-motion unification tests.

Covers F-01 (single motion authority + legacy migration), the shared
motion API, and F-04 (single timing table). Isolated CONFIG_DIR per
test — never touches the real user config.

Run: PYTHONPATH=. python tools/test_motion_unification.py
"""
import inspect
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core.config as config  # noqa: E402
import ui.motion as motion  # noqa: E402
import ui.animation_engine as anim_engine  # noqa: E402


def _reset_cache():
    config._cached_config = None
    config._cached_mtime_ns = None
    config._last_load_error = None


class MotionConfigTests(unittest.TestCase):
    """F-01: merge-time normalization makes motion.enabled canonical."""

    def setUp(self):
        self._tmp = Path(tempfile.mkdtemp(prefix="marwana_motion_t_"))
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

    def _write(self, data: dict):
        self._cfg_file.write_text(json.dumps(data), encoding="utf-8")
        _reset_cache()

    def test_defaults_motion_enabled(self):
        cfg = config.load_config()
        self.assertTrue(cfg["motion"]["enabled"])
        self.assertEqual(cfg["motion"]["speed"], "normal")
        self.assertFalse(cfg["boot"]["reduced_motion"])

    def test_legacy_reduced_motion_disables_interface_motion(self):
        """boot.reduced_motion=True must fold into motion.enabled."""
        self._write({
            "motion": {"enabled": True, "speed": "normal"},
            "boot": {"enabled": True, "reduced_motion": True},
        })
        cfg = config.load_config()
        self.assertFalse(cfg["motion"]["enabled"])
        # Raw legacy flag preserved for deterministic re-merge.
        self.assertTrue(cfg["boot"]["reduced_motion"])

    def test_disabled_motion_stays_disabled_with_legacy_flag(self):
        self._write({
            "motion": {"enabled": False},
            "boot": {"reduced_motion": True},
        })
        cfg = config.load_config()
        self.assertFalse(cfg["motion"]["enabled"])

    def test_reduced_motion_alone_with_default_motion(self):
        """Only the legacy flag present -> still reduced."""
        self._write({"boot": {"reduced_motion": True}})
        cfg = config.load_config()
        self.assertFalse(cfg["motion"]["enabled"])

    def test_conflicting_flags_resolve_to_reduced(self):
        """enabled=True + reduced_motion=True -> reduced wins
        (fail-safe toward accessibility)."""
        self._write({
            "motion": {"enabled": True},
            "boot": {"reduced_motion": True},
        })
        cfg = config.load_config()
        self.assertFalse(cfg["motion"]["enabled"])

    def test_explicit_disable_without_legacy_flag(self):
        self._write({"motion": {"enabled": False}, "boot": {}})
        cfg = config.load_config()
        self.assertFalse(cfg["motion"]["enabled"])

    def test_invalid_values_fall_back_to_defaults(self):
        self._write({
            "motion": {"enabled": "yes", "speed": "ludicrous"},
            "boot": {"reduced_motion": "maybe"},
        })
        cfg = config.load_config()
        self.assertTrue(cfg["motion"]["enabled"])
        self.assertEqual(cfg["motion"]["speed"], "normal")
        self.assertFalse(cfg["boot"]["reduced_motion"])

    def test_legacy_flag_survives_unrelated_save(self):
        """load->modify->save must not silently re-enable motion."""
        self._write({
            "motion": {"enabled": True},
            "boot": {"reduced_motion": True},
        })
        cfg = config.load_config()
        self.assertFalse(cfg["motion"]["enabled"])
        cfg["language"] = "en"
        config.save_config(cfg)
        _reset_cache()
        again = config.load_config()
        self.assertFalse(again["motion"]["enabled"])
        self.assertEqual(again["language"], "en")

    def test_convergence_write_clears_legacy_flag(self):
        """Settings/QuickSettings pattern: enable + clear legacy."""
        self._write({
            "motion": {"enabled": True},
            "boot": {"reduced_motion": True},
        })
        cfg = config.load_config()
        cfg["motion"] = {"enabled": True, "speed": "normal"}
        cfg.setdefault("boot", {})["reduced_motion"] = False
        config.save_config(cfg)
        _reset_cache()
        again = config.load_config()
        self.assertTrue(again["motion"]["enabled"])
        self.assertFalse(again["boot"]["reduced_motion"])


class MotionApiTests(unittest.TestCase):
    """Shared motion API surface (F-01 + F-04)."""

    def setUp(self):
        self._tmp = Path(tempfile.mkdtemp(prefix="marwana_motionapi_t_"))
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

    def _write(self, data: dict):
        self._cfg_file.write_text(json.dumps(data), encoding="utf-8")
        _reset_cache()

    def test_motion_enabled_reflects_merged_config(self):
        self.assertTrue(motion.motion_enabled())
        self._write({"boot": {"reduced_motion": True}})
        self.assertFalse(motion.motion_enabled())

    def test_motion_speed_normalized(self):
        self._write({"motion": {"speed": "calm"}})
        self.assertEqual(motion.motion_speed(), "calm")
        self.assertEqual(motion.transition_ms(), 300)
        self._write({"motion": {"speed": "fast"}})
        self.assertEqual(motion.transition_ms(), 120)
        self._write({"motion": {"speed": "bogus"}})
        self.assertEqual(motion.motion_speed(), "normal")
        self.assertEqual(motion.transition_ms(), 190)

    def test_engine_uses_shared_speed_table(self):
        """F-04: AnimationEngine must not keep a private SPEEDS copy."""
        self.assertIs(anim_engine.AnimationEngine.SPEEDS, motion.SPEEDS)
        for key in ("fast", "normal", "calm"):
            self.assertEqual(
                anim_engine.AnimationEngine.SPEEDS[key],
                motion.SPEEDS[key])

    def test_slide_helpers_accept_derived_step_ms(self):
        """F-14: slide_rise/slide_drop default step_ms=None derives
        timing from the configured speed instead of a hardcoded value."""
        for fn in (motion.slide_rise, motion.slide_drop):
            param = inspect.signature(fn).parameters["step_ms"]
            self.assertIsNone(param.default)


if __name__ == "__main__":
    unittest.main(verbosity=2)
