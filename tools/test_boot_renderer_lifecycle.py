"""Headless lifecycle tests for BootRenderer player handling."""
import unittest
from unittest.mock import MagicMock, patch


class FakeEvent:
    width, height = 1920, 1080


class TestBootRendererLifecycle(unittest.TestCase):
    def _make(self):
        from ui.boot_renderer import BootRenderer
        canvas = MagicMock()
        canvas.winfo_width.return_value = 1920
        canvas.winfo_height.return_value = 1080
        canvas.winfo_exists.return_value = True
        with patch("ui.boot_renderer.Canvas", return_value=canvas), \
                patch("ui.boot_renderer.VideoPlayer") as vp:
            vp.return_value.is_valid = False
            r = BootRenderer(MagicMock())
        return r

    def test_on_configure_player_none(self):
        r = self._make()
        r.player = None
        r._on_configure(FakeEvent())  # must not raise

    def test_on_configure_invalid_player(self):
        # MS-06am: Configure forwards size whenever a player object
        # exists — is_valid only flips after the worker probes av, and
        # gating on it left the 1x1 pre-map seed uncorrected (video
        # invisible). Validity must NOT gate the size update.
        r = self._make()
        r.player = MagicMock()
        r.player.is_valid = False
        r._on_configure(FakeEvent())
        r.player.set_target_resolution.assert_called_once_with(1920, 1080)

    def test_on_configure_valid_player(self):
        r = self._make()
        r.player = MagicMock()
        r.player.is_valid = True
        r.player.get_current_frame.return_value = None
        r._on_configure(FakeEvent())
        r.player.set_target_resolution.assert_called_once_with(1920, 1080)

    def test_cleanup_twice_safe(self):
        r = self._make()
        r.cleanup()
        r.cleanup()  # idempotent
        self.assertIsNone(r.player)

    def test_on_configure_after_cleanup(self):
        r = self._make()
        r.cleanup()
        r._on_configure(FakeEvent())  # late event, no crash

    def test_draw_after_cleanup(self):
        r = self._make()
        r.cleanup()
        r.draw()  # canvas is a mock — exercises the player guard path


if __name__ == "__main__":
    unittest.main()
