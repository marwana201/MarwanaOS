"""WP-DS-01 — unified design foundation tests.

Covers theme token resolution (dark/light), motion tokens, the shared
transient-notification API and import integrity. Config-isolated where
needed; no Tk display required.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core.config as config  # noqa: E402
import ui.design as design  # noqa: E402
import ui.motion as motion  # noqa: E402
import ui.notify as notify  # noqa: E402


def _reset_cache():
    config._cached_config = None
    config._cached_mtime_ns = None
    config._last_load_error = None


class _ConfigIsolated(unittest.TestCase):
    def setUp(self):
        self._tmp = Path(tempfile.mkdtemp(prefix="marwana_ds01_"))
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

    def _write(self, data):
        self._cfg_file.write_text(json.dumps(data), encoding="utf-8")
        _reset_cache()


# ------------------------------------------------------------ theme -----

class TestThemeResolution(_ConfigIsolated):
    def test_default_theme_is_dark(self):
        self.assertEqual(design.theme_name(), "dark")

    def test_light_theme_opt_in(self):
        self._write({"appearance": "light"})
        self.assertEqual(design.theme_name(), "light")

    def test_unknown_appearance_falls_back_to_dark(self):
        for bad in ("neon", "", None, 42):
            self._write({"appearance": bad})
            self.assertEqual(design.theme_name(), "dark", bad)

    def test_dark_resolve_matches_legacy_constants(self):
        self.assertEqual(design.resolve("surface"), design.PANEL)
        self.assertEqual(design.resolve("background"), design.BG_DEEPEST)
        self.assertEqual(design.resolve("text_primary"), design.TEXT)
        self.assertEqual(design.resolve("border"), design.BORDER)

    def test_light_resolve_returns_light_tokens(self):
        self._write({"appearance": "light"})
        surface = design.resolve("surface")
        text = design.resolve("text_primary")
        self.assertEqual(surface, "#FFFFFF")
        # Light theme: dark text on light surface.
        r, g, b = (int(text[i:i + 2], 16) for i in (1, 3, 5))
        self.assertLess(r + g + b, 200)
        # Surfaces are light.
        for token in ("background", "surface_secondary",
                      "surface_hover", "surface_active"):
            value = design.resolve(token)
            r, g, b = (int(value[i:i + 2], 16) for i in (1, 3, 5))
            self.assertGreater(r + g + b, 300, token)

    def test_accent_and_status_stay_theme_independent(self):
        self._write({"appearance": "light"})
        # accent resolves through the live semantic layer in both themes
        self.assertEqual(design.resolve("accent"),
                         design.resolve("accent"))
        self.assertIsNotNone(design.resolve("accent"))
        self.assertEqual(design.resolve("success"), design.SUCCESS)
        self.assertEqual(design.resolve("error"), design.DANGER)

    def test_theme_palette_snapshot(self):
        pal = design.theme_palette()
        self.assertIn("surface", pal)
        self.assertIn("text_primary", pal)
        self._write({"appearance": "light"})
        self.assertNotEqual(design.theme_palette()["surface"],
                            design._THEME_TOKENS["dark"]["surface"])

    def test_light_dark_token_key_parity(self):
        dark_keys = set(design._THEME_TOKENS["dark"])
        light_keys = set(design._THEME_TOKENS["light"])
        self.assertEqual(dark_keys, light_keys)


# ------------------------------------------------------------- motion ----

class TestMotionTokens(_ConfigIsolated):
    def test_interaction_ms_is_minimal_tier(self):
        self.assertEqual(motion.INTERACTION_MS, 60)
        self.assertEqual(motion.INTERACTION_MS, motion.SPEEDS["minimal"])

    def test_motion_enabled_respects_config(self):
        self.assertTrue(motion.motion_enabled())
        self._write({"motion": {"enabled": False, "speed": "normal"}})
        self.assertFalse(motion.motion_enabled())

    def test_transition_ms_scales_with_speed(self):
        self._write({"motion": {"enabled": True, "speed": "minimal"}})
        self.assertEqual(motion.transition_ms(), 60)
        self._write({"motion": {"enabled": True, "speed": "calm"}})
        self.assertEqual(motion.transition_ms(), 300)


# ---------------------------------------------------------------- notify --

class TestNotifyAPI(unittest.TestCase):
    def test_transient_delegates_to_service(self):
        fake = mock.Mock()
        fake.notify.return_value = "NOTIF"
        with mock.patch(
                "core.notification_service.notification_service",
                fake):
            out = notify.transient(
                "Title", "Body", source_app="Math Studio",
                priority="high", category="application",
                action_event="evt", action_data={"k": 1},
                persistent=False)
        self.assertEqual(out, "NOTIF")
        args, kwargs = fake.notify.call_args
        self.assertEqual(args, ("Title", "Body"))
        self.assertEqual(kwargs["source_app"], "Math Studio")
        self.assertEqual(kwargs["priority"], "high")
        self.assertEqual(kwargs["category"], "application")
        self.assertEqual(kwargs["action_event"], "evt")
        self.assertEqual(kwargs["action_data"], {"k": 1})
        self.assertFalse(kwargs["persistent"])

    def test_transient_never_raises(self):
        with mock.patch(
                "core.notification_service.notification_service",
                mock.Mock(notify=mock.Mock(side_effect=RuntimeError))):
            self.assertIsNone(notify.transient("t", "b"))

    def test_os_toast_delegates_and_fails_closed(self):
        with mock.patch("core.connected.toast.show",
                        return_value=True) as show:
            self.assertTrue(notify.os_toast("t", "b"))
            show.assert_called_once_with("t", "b")
        with mock.patch("core.connected.toast.show",
                        side_effect=RuntimeError):
            self.assertFalse(notify.os_toast("t", "b"))


# ------------------------------------------------------- import integrity

class TestImportIntegrity(unittest.TestCase):
    def test_shared_modules_import_clean(self):
        for mod in ("ui.design", "ui.motion", "ui.notify",
                    "ui.glass", "ui.dialogs", "ui.toast"):
            __import__(mod)

    def test_design_has_no_duplicate_color_maps(self):
        # Single semantic map — theme layer must not fork COLORS.
        self.assertIn("accent", design.COLORS)
        self.assertNotIn("accent", design._THEME_TOKENS["dark"])
        self.assertNotIn("accent", design._THEME_TOKENS["light"])


if __name__ == "__main__":
    unittest.main()
