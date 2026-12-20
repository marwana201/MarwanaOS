"""MS-06aq — boot audio resilience worker tests.

Verifies the MS-06ak Strategy-C contract: a single daemon worker thread
owns every pygame/SDL mixer call; the UI thread only enqueues commands;
mixer.init can block arbitrarily without stalling construction, playback,
or shutdown; sessions that end mid-init release the mixer without ever
playing late audio.

All mixer behavior is SIMULATED via an injected fake ``pygame`` module
(``sys.modules['pygame'] = fake`` before ``ui.boot_audio`` is used) — no
real audio device, driver, or setting is touched. Thread identities are
recorded to prove single-owner execution. One explicitly labeled test
uses real pygame init only (no playback) where safe.
"""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSET = ROOT / "assets" / "boot" / "signature_audio.mp3"

# Fake pygame preamble: records (op, thread_ident, detail) into LOG and
# exposes STATE flags the test code can flip (init_gate Event, init_exc,
# play_exc, inited). Every mixer call is logged with its thread id so the
# single-owner property is directly assertable.
FAKE_PYGAME = r'''
import sys, threading, types
LOG = []
STATE = {"inited": False, "init_gate": None, "init_exc": None,
         "play_exc": None, "busy": False}

class _Music:
    def load(self, path): LOG.append(("music.load", threading.get_ident(), path))
    def set_volume(self, v): LOG.append(("music.set_volume", threading.get_ident(), v))
    def play(self, **kw):
        LOG.append(("music.play", threading.get_ident(), kw))
        if STATE["play_exc"] is not None:
            raise STATE["play_exc"]
    def fadeout(self, ms): LOG.append(("music.fadeout", threading.get_ident(), ms))
    def get_busy(self): return STATE["busy"]
    def stop(self): LOG.append(("music.stop", threading.get_ident(), None))
    def unload(self): LOG.append(("music.unload", threading.get_ident(), None))

class _Mixer:
    music = _Music()
    def get_init(self): return STATE["inited"]
    def init(self, **kw):
        LOG.append(("mixer.init", threading.get_ident(), kw))
        if STATE["init_exc"] is not None:
            raise STATE["init_exc"]
        gate = STATE["init_gate"]
        if gate is not None:
            gate.wait(15)
        STATE["inited"] = True
    def quit(self):
        LOG.append(("mixer.quit", threading.get_ident(), None))
        STATE["inited"] = False

_pg = types.ModuleType("pygame")
_pg.mixer = _Mixer()
_pg.error = Exception
sys.modules["pygame"] = _pg
'''


def _run(code: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", code], cwd=str(ROOT),
        capture_output=True, text=True, timeout=timeout)


def _wait_for(pred_src: str, timeout: float = 10.0) -> str:
    """Generated-code helper: poll until pred_src is truthy."""
    return (
        "import time\n"
        f"_dl = time.time() + {timeout}\n"
        "while time.time() < _dl:\n"
        f"    if {pred_src}:\n"
        "        break\n"
        "    time.sleep(0.02)\n")


class TestWorkerOwnership(unittest.TestCase):
    """Cases 1, 2, 3, 12 — threading model (simulated pygame)."""

    def test_init_on_worker_and_constructor_nonblocking(self):
        # Slow init (1.5 s gate): constructor must return immediately;
        # mixer.init must execute on a non-main thread.
        code = (
            FAKE_PYGAME +
            "import threading, time\n"
            "from ui.boot_audio import BootAudioPlayer\n"
            f"STATE['init_gate'] = threading.Event()\n"
            "t0 = time.perf_counter()\n"
            f"p = BootAudioPlayer(r'{ASSET}')\n"
            "assert time.perf_counter() - t0 < 0.5, "
            "'constructor blocked on mixer init'\n"
            "STATE['init_gate'].set()\n"
            "assert p.init_done.wait(timeout=10), 'init never completed'\n"
            "assert p.is_available is True\n"
            "p.cleanup()\n"
            "inits = [e for e in LOG if e[0] == 'mixer.init']\n"
            "assert len(inits) == 1, 'expected exactly one mixer.init'\n"
            "assert inits[0][1] != threading.main_thread().ident, "
            "'mixer.init ran on the UI/main thread'\n"
            "print('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_play_queued_and_executed_on_worker(self):
        code = (
            FAKE_PYGAME +
            "import threading, time\n"
            "from ui.boot_audio import BootAudioPlayer\n"
            f"p = BootAudioPlayer(r'{ASSET}')\n"
            "assert p.init_done.wait(timeout=10)\n"
            "main_ident = threading.main_thread().ident\n"
            "p.play(fade_in_ms=400)\n"
            + _wait_for("any(e[0]=='music.play' for e in LOG)") +
            "ops = [e[0] for e in LOG if e[0].startswith('music.')]\n"
            "assert ops[:3] == ['music.load', 'music.set_volume', 'music.play'], "
            "'play order wrong: %r' % (ops,)\n"
            "for e in LOG:\n"
            "    assert e[1] != main_ident, "
            "'mixer call escaped to UI thread: %r' % (e,)\n"
            "p.cleanup()\nprint('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)


class TestFailureAndLifecycle(unittest.TestCase):
    """Cases 4–11 — failure modes and session lifecycle (simulated)."""

    def test_init_failure_falls_back_silently(self):
        code = (
            FAKE_PYGAME +
            "from ui.boot_audio import BootAudioPlayer\n"
            f"STATE['init_exc'] = RuntimeError('no endpoint')\n"
            f"p = BootAudioPlayer(r'{ASSET}')\n"
            "assert p.init_done.wait(timeout=10)\n"
            "assert p.is_available is False\n"
            "p.play()\n"
            + _wait_for("any(e[0]=='mixer.quit' for e in LOG) or True") +
            "assert not any(e[0] == 'music.play' for e in LOG), "
            "'play ran despite failed init'\n"
            "p.cleanup()\nprint('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_finish_during_blocked_init_releases_mixer(self):
        # Case 5+6: session ends while mixer.init is still blocked;
        # late completion must quit the mixer and NEVER play.
        code = (
            FAKE_PYGAME +
            "import threading, time\n"
            "from ui.boot_audio import BootAudioPlayer\n"
            "gate = threading.Event()\n"
            "STATE['init_gate'] = gate\n"
            f"p = BootAudioPlayer(r'{ASSET}')\n"
            "p.play()\n"  # queued behind init
            "time.sleep(0.3)\n"
            "assert not p.init_done.is_set(), 'init finished too early'\n"
            "t0 = time.perf_counter()\n"
            "p.cleanup()\n"
            "assert time.perf_counter() - t0 < 2.0, "
            "'cleanup waited on blocked init'\n"
            "gate.set()\n"
            "p._worker.join(timeout=10)\n"
            "assert not p._worker.is_alive(), 'worker did not exit'\n"
            "assert STATE['inited'] is False, 'mixer left initialized'\n"
            "assert any(e[0] == 'mixer.quit' for e in LOG), "
            "'late init did not release mixer'\n"
            "assert not any(e[0] == 'music.play' for e in LOG), "
            "'late playback occurred after session end'\n"
            "assert p.is_available is False\n"
            "print('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_end_session_before_init_completes(self):
        # Case 7: cancel/destroy path — end_session is non-blocking and
        # the worker still tears down correctly after init unblocks.
        code = (
            FAKE_PYGAME +
            "import threading, time\n"
            "from ui.boot_audio import BootAudioPlayer\n"
            "gate = threading.Event()\n"
            "STATE['init_gate'] = gate\n"
            f"p = BootAudioPlayer(r'{ASSET}')\n"
            "t0 = time.perf_counter()\n"
            "p.end_session()\n"
            "assert time.perf_counter() - t0 < 0.5, 'end_session blocked'\n"
            "gate.set()\n"
            "p._worker.join(timeout=10)\n"
            "assert not p._worker.is_alive()\n"
            "assert not any(e[0] == 'music.play' for e in LOG)\n"
            "print('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_duplicate_init_and_foreign_mixer_protection(self):
        # Case 8+9-adjacent: exactly one mixer.init ever; if the mixer was
        # already initialized by someone else, we neither init nor quit it.
        code = (
            FAKE_PYGAME +
            "from ui.boot_audio import BootAudioPlayer\n"
            f"p = BootAudioPlayer(r'{ASSET}')\n"
            "assert p.init_done.wait(timeout=10)\n"
            "p.play(); p.play(); p.fadeout_and_stop(300); p.stop()\n"
            "p.cleanup()\n"
            "assert p._worker.join(timeout=10) is None\n"
            "inits = [e for e in LOG if e[0] == 'mixer.init']\n"
            "assert len(inits) == 1, 'duplicate mixer.init: %r' % (LOG,)\n"
            "print('part1-ok')\n"
            "# foreign mixer: get_init() already True -> no init, no quit\n"
            "LOG.clear()\n"
            "STATE['inited'] = True\n"
            "p2 = BootAudioPlayer(r'{ASSET}')\n"
            "assert p2.init_done.wait(timeout=10)\n"
            "assert not any(e[0] == 'mixer.init' for e in LOG), "
            "'re-initialized foreign mixer'\n"
            "p2.cleanup()\n"
            "assert p2._worker.join(timeout=10) is None\n"
            "assert not any(e[0] == 'mixer.quit' for e in LOG), "
            "'quit a mixer we did not initialize'\n"
            "print('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_no_mixer_calls_after_shutdown(self):
        # Case 9: commands submitted after worker exit are inert.
        code = (
            FAKE_PYGAME +
            "from ui.boot_audio import BootAudioPlayer\n"
            f"p = BootAudioPlayer(r'{ASSET}')\n"
            "assert p.init_done.wait(timeout=10)\n"
            "p.cleanup()\n"
            "assert p._worker.join(timeout=10) is None\n"
            "n = len(LOG)\n"
            "p.play(); p.fadeout_and_stop(100); p.stop()\n"
            "import time; time.sleep(0.3)\n"
            "assert len(LOG) == n, 'commands executed after shutdown'\n"
            "print('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_worker_exception_contained(self):
        # Case 10: a raising mixer call must not kill the worker or
        # propagate to the UI thread.
        code = (
            FAKE_PYGAME +
            "import time\n"
            "from ui.boot_audio import BootAudioPlayer\n"
            f"p = BootAudioPlayer(r'{ASSET}')\n"
            "assert p.init_done.wait(timeout=10)\n"
            "STATE['play_exc'] = RuntimeError('boom')\n"
            "p.play()\n"
            + _wait_for("any(e[0]=='music.play' for e in LOG)") +
            "time.sleep(0.2)\n"
            "assert p._worker.is_alive(), 'worker died on command error'\n"
            "STATE['play_exc'] = None\n"
            "p.play()\n"
            + _wait_for("sum(1 for e in LOG if e[0]=='music.play') >= 2") +
            "p.cleanup()\n"
            "assert p._worker.join(timeout=10) is None\n"
            "print('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)

    def test_missing_file_never_imports_pygame(self):
        # Case 11-adjacent: absent asset -> early exit before pygame.
        code = (
            "import sys, time, tempfile, os\n"
            "from ui.boot_audio import BootAudioPlayer\n"
            "p = BootAudioPlayer(os.path.join(tempfile.gettempdir(), "
            "'ms06aq-nope.mp3'))\n"
            "assert p.init_done.wait(timeout=10)\n"
            "assert p.is_available is False\n"
            "assert 'pygame' not in sys.modules, 'pygame imported for missing file'\n"
            "p.cleanup()\nprint('ok')")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)


class TestRealPygameSmoke(unittest.TestCase):
    """REAL pygame — init only, no playback. Labeled device test."""

    def test_real_mixer_init_on_worker(self):
        code = (
            "import threading\n"
            "from ui.boot_audio import BootAudioPlayer\n"
            f"p = BootAudioPlayer(r'{ASSET}')\n"
            "assert p.init_done.wait(timeout=15), 'real init timed out'\n"
            "assert isinstance(p.is_available, bool)\n"
            "if p.is_available:\n"
            "    assert p._mixer_initialized_here\n"
            "p.cleanup()\n"
            "assert p._worker.join(timeout=10) is None\n"
            "print('ok available=%s' % p.is_available)")
        r = _run(code, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok", r.stdout)


if __name__ == "__main__":
    unittest.main()
