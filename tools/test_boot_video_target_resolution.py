"""MS-06am — boot video target-resolution race regression tests.

Root cause repaired: ``BootRenderer._on_configure`` gated
``set_target_resolution`` on ``player.is_valid``, which (post-MS-06af)
only flips after the worker probes PyAV (~1s+). The single map-time
Configure carrying real dimensions arrived while invalid, so the 1x1
pre-map seed survived and every frame was cropped to 1x1 — video
invisible while the animation looked perfect.

Tests distinguish MOCKED behavior (geometry plumbing, no decode) from
REAL decoding (fresh interpreter + real asset + real PyAV).
"""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSET = ROOT / "assets" / "boot" / "signature_intro.mp4"


def _run(code: str, timeout: int = 90) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", code], cwd=str(ROOT),
        capture_output=True, text=True, timeout=timeout)


class TestTargetResolutionGuard(unittest.TestCase):
    """Mocked geometry plumbing — no video decode required."""

    def test_degenerate_target_rejected(self):
        code = (
            "from ui.boot_video import VideoPlayer; "
            f"p = VideoPlayer(r'{ASSET}'); "
            "p.set_target_resolution(1, 1); "
            "assert (p.target_w, p.target_h) == (1920, 1080), "
            "'1x1 seed must be ignored'\n"
            "p.set_target_resolution(0, 500); "
            "assert p.target_w == 1920\n"
            "p.set_target_resolution(500, 4); "
            "assert p.target_h == 1080\n"
            "print('ok')")
        r = _run(code)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_valid_target_accepted_and_updated(self):
        code = (
            "from ui.boot_video import VideoPlayer; "
            f"p = VideoPlayer(r'{ASSET}'); "
            "p.set_target_resolution(1920, 1080); "
            "assert (p.target_w, p.target_h) == (1920, 1080)\n"
            "p.set_target_resolution(2560, 1440); "
            "assert (p.target_w, p.target_h) == (2560, 1440)\n"
            "p.set_target_resolution(1280, 720); "
            "assert (p.target_w, p.target_h) == (1280, 720)\n"
            "print('ok')")
        r = _run(code)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_configure_forwards_size_while_invalid(self):
        # Case 1+6 (mocked): _on_configure must update the player target
        # even when is_valid is still False, and repeated events keep
        # working. Uses a real Tk canvas (unmapped is fine — Configure is
        # invoked directly with a synthetic event).
        code = (
            "import tkinter as tk, types; "
            "from ui.boot_renderer import BootRenderer; "
            "root = tk.Tk(); root.withdraw(); "
            f"r = BootRenderer(root); "
            "p = r.player; "
            "assert p.is_valid is False\n"
            "r._on_configure(types.SimpleNamespace(width=1920, height=1080))\n"
            "assert (p.target_w, p.target_h) == (1920, 1080), "
            "'Configure before validity must still set target'\n"
            "r._on_configure(types.SimpleNamespace(width=1280, height=720))\n"
            "assert (p.target_w, p.target_h) == (1280, 720), "
            "'repeated Configure must update target'\n"
            "r._on_configure(types.SimpleNamespace(width=1, height=1))\n"
            "assert (p.target_w, p.target_h) == (1280, 720), "
            "'degenerate Configure must not shrink target'\n"
            "root.destroy(); print('ok')")
        r = _run(code)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)


class TestEndToEndFrameSize(unittest.TestCase):
    """Real PyAV decode — fresh interpreter per test."""

    def _decode_and_measure(self) -> str:
        order = ("p.start()\n"
                 "p.set_target_resolution(1920, 1080)\n")
        code = (
            "import sys, time; from ui.boot_video import VideoPlayer; "
            f"p = VideoPlayer(r'{ASSET}');\n"
            + order +
            "deadline = time.time() + 20\n"
            "while time.time() < deadline and not p.is_valid:\n"
            "    time.sleep(0.05)\n"
            "assert p.is_valid, 'worker probe failed'\n"
            "deadline = time.time() + 10\n"
            "img = None\n"
            "while time.time() < deadline:\n"
            "    img = p.get_current_frame(2.0)\n"
            "    if img is not None and img.size[0] > 100:\n"
            "        break\n"
            "    time.sleep(0.05)\n"
            "assert img is not None, 'no frame delivered'\n"
            "assert img.size == (1920, 1080), "
            "'frame size %r - 1x1 crop regression' % (img.size,)\n"
            "p.stop()\n"
            "print('ok')")
        return code

    def test_configure_before_valid_yields_real_frames(self):
        # Cases 2, 4, 5: start worker (is_valid False), apply the
        # Configure-equivalent resolution update, then let the probe
        # finish — frames must arrive at real size.
        r = _run(self._decode_and_measure(), timeout=90)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_degenerate_seed_cannot_constrain_output(self):
        # Case 3: the exact reported race — 1x1 seed first, real
        # Configure before validity, then decode.
        code = (
            "import sys, time; from ui.boot_video import VideoPlayer; "
            f"p = VideoPlayer(r'{ASSET}');\n"
            "p.set_target_resolution(1, 1)\n"   # ignored by guard
            "p.start()\n"
            "time.sleep(0.2)\n"
            "p.set_target_resolution(1920, 1080)\n"
            "deadline = time.time() + 20\n"
            "while time.time() < deadline and not p.is_valid:\n"
            "    time.sleep(0.05)\n"
            "assert p.is_valid\n"
            "deadline = time.time() + 10\n"
            "img = None\n"
            "while time.time() < deadline:\n"
            "    img = p.get_current_frame(2.0)\n"
            "    if img is not None and img.size[0] > 100:\n"
            "        break\n"
            "    time.sleep(0.05)\n"
            "assert img is not None and img.size == (1920, 1080), "
            "'degenerate seed leaked: %r' % (img.size,)\n"
            "p.stop()\n"
            "print('ok')")
        r = _run(code, timeout=90)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)


class TestFallbackAndShutdown(unittest.TestCase):
    """Mocked/cheap paths — missing asset, fallback, worker stop."""

    def test_missing_video_stays_invalid(self):
        code = (
            "import sys, time, tempfile, os; "
            "from ui.boot_video import VideoPlayer; "
            "p = VideoPlayer(os.path.join(tempfile.gettempdir(), "
            "'ms06am-nope.mp4')); p.start(); time.sleep(0.5)\n"
            "assert p.is_valid is False\n"
            "assert p.get_current_frame(0.0) is None\n"
            "p.stop()\nprint('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_missing_av_falls_back(self):
        code = (
            "import sys, time; sys.modules['av'] = None; "
            "from ui.boot_video import VideoPlayer; "
            f"p = VideoPlayer(r'{ASSET}'); p.start(); time.sleep(1.0)\n"
            "assert p.is_valid is False\n"
            "assert p.get_current_frame(0.0) is None\n"
            "p.stop()\nprint('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_stop_before_valid_is_clean(self):
        # Worker may still be importing av when stop() lands — must not
        # raise, must not block, thread is daemon.
        code = (
            "import sys, time; from ui.boot_video import VideoPlayer; "
            f"p = VideoPlayer(r'{ASSET}'); p.start(); p.stop(); "
            "time.sleep(0.3)\nprint('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_lazy_av_import_intact(self):
        code = (
            "import sys; import ui.boot_video; "
            "assert 'av' not in sys.modules, 'av leaked at module import'\n"
            f"p = ui.boot_video.VideoPlayer(r'{ASSET}'); "
            "assert 'av' not in sys.modules, 'av leaked at construct'\n"
            "print('ok')")
        r = _run(code)
        self.assertEqual(r.returncode, 0, r.stderr)


class TestControllerSeed(unittest.TestCase):
    """BootController.start() must not seed 1x1 from unmapped canvas."""

    def test_seed_uses_screen_geometry(self):
        code = (
            "from unittest.mock import Mock, patch; "
            "from ui.boot_controller import BootController; "
            "app = Mock(); app.bind.return_value = 'x'; "
            "app.after.return_value = 'job'\n"
            "renderer = Mock()\n"
            "canvas = renderer.canvas\n"
            "canvas.winfo_width.return_value = 1\n"
            "canvas.winfo_height.return_value = 1\n"
            "canvas.winfo_screenwidth.return_value = 1920\n"
            "canvas.winfo_screenheight.return_value = 1080\n"
            "with patch('ui.boot_controller.BootAudioPlayer') as bap:\n"
            "    bap.return_value.play.return_value = False\n"
            "    c = BootController(app, renderer, Mock(), None)\n"
            "    c.start()\n"
            "args = renderer.player.set_target_resolution.call_args[0]\n"
            "assert args == (1920, 1080), "
            "'seed must use screen geometry, got %r' % (args,)\n"
            "print('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)


if __name__ == "__main__":
    unittest.main()
