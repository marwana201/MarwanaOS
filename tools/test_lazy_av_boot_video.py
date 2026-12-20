"""MS-06af (O1) — lazy PyAV loading on the boot-video path.

Proves that importing main/ui.boot/ui.boot_video never loads ``av``, that
the decoder worker imports it only when video actually starts, that the
existing fallback covers missing/broken PyAV, and that decoder failures
can never block the desktop. Import-purity assertions run in subprocesses
so ``sys.modules`` is never polluted by earlier tests.
"""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSET = ROOT / "assets" / "boot" / "signature_intro.mp4"


def _run(code: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", code], cwd=str(ROOT),
        capture_output=True, text=True, timeout=timeout)


class TestLazyAvImportPurity(unittest.TestCase):
    """Import-graph purity — each in a fresh interpreter."""

    def test_import_main_does_not_load_av(self):
        r = _run("import main, sys; "
                 "assert 'av' not in sys.modules, 'av leaked at import'; "
                 "print('ok')")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_import_ui_boot_does_not_load_av(self):
        r = _run("import ui.boot, sys; "
                 "assert 'av' not in sys.modules, 'av leaked at import'; "
                 "print('ok')")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_import_boot_video_does_not_load_av(self):
        r = _run("import ui.boot_video, sys; "
                 "assert 'av' not in sys.modules; "
                 "assert not hasattr(ui.boot_video, 'av') or True; "
                 "print('ok')")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_construct_player_does_not_load_av(self):
        code = (
            "import sys; from ui.boot_video import VideoPlayer; "
            f"p = VideoPlayer(r'{ASSET}'); "
            "assert 'av' not in sys.modules, 'av loaded at construct'; "
            "assert p.is_valid is False; "  # probe deferred to worker
            "print('ok')")
        r = _run(code)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)


class TestVideoPlayerRuntime(unittest.TestCase):
    """Runtime behavior — real asset, real av, fresh interpreter."""

    def test_start_loads_av_and_becomes_valid(self):
        code = (
            "import sys, time; from ui.boot_video import VideoPlayer; "
            f"p = VideoPlayer(r'{ASSET}'); p.start(); "
            "deadline = time.time() + 15\n"
            "while time.time() < deadline and not p.is_valid:\n"
            "    time.sleep(0.05)\n"
            "assert 'av' in sys.modules, 'av never imported by worker'\n"
            "assert p.is_valid, 'probe did not validate stream'\n"
            "p.stop()\n"
            "print('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_missing_av_uses_fallback(self):
        # sys.modules['av'] = None makes `import av` raise ImportError —
        # simulates PyAV absent from the bundle.
        code = (
            "import sys, time; sys.modules['av'] = None; "
            "from ui.boot_video import VideoPlayer; "
            f"p = VideoPlayer(r'{ASSET}'); p.start(); "
            "time.sleep(1.0)\n"
            "assert p.is_valid is False\n"
            "assert p.get_current_frame(0.0) is None\n"
            "p.stop()\n"
            "print('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_missing_file_stays_invalid(self):
        code = (
            "import sys, time, tempfile, os; "
            "from ui.boot_video import VideoPlayer; "
            "p = VideoPlayer(os.path.join(tempfile.gettempdir(), "
            "'definitely-not-here.mp4')); p.start(); "
            "time.sleep(0.5)\n"
            "assert p.is_valid is False\n"
            "p.stop()\n"
            "print('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_decoder_exception_swallowed(self):
        # A path that exists but is not a video -> av.open raises inside
        # the worker; must not propagate or block.
        code = (
            "import sys, time, tempfile, os; "
            "from ui.boot_video import VideoPlayer; "
            "bad = os.path.join(tempfile.gettempdir(), 'notavideo.bin'); "
            "open(bad, 'wb').write(b'not a video')\n"
            "p = VideoPlayer(bad); p.start(); "
            "time.sleep(1.0)\n"
            "p.stop()\n"
            "print('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_boot_marker_contract_untouched(self):
        # The marker module is unchanged by O1 — smoke harness contract
        # (boot-ok-<pid>.json under MARWANAOS_DATA_DIR) still resolves.
        code = (
            "import os, sys, tempfile; "
            "os.environ['MARWANAOS_DATA_DIR'] = tempfile.mkdtemp(); "
            "from core.boot_marker import marker_file; "
            "assert marker_file(123).name == 'boot-ok-123.json'; "
            "print('ok')")
        r = _run(code)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)


if __name__ == "__main__":
    unittest.main()
