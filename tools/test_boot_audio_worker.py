"""MS-06bf-3 — boot audio subprocess-façade tests.

Verifies the subprocess-backed ``BootAudioPlayer`` contract: the UI
process never imports pygame; all mixer ownership lives in the helper
child process; commands are non-blocking JSON-lines writes; ``init_done``
is set on every terminal path; the ``audio_*`` trace marks are forwarded
with the parent pid; and a deliberately delayed helper init cannot stall
the parent.

Two test levels:
- FakeProc injection (``_spawn_fn``) for deterministic protocol/lifecycle.
- Real ``python -m ui.boot_audio_helper`` subprocess for spawn/EOF/delay.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import startup_trace
from ui.boot_audio import BootAudioPlayer, _helper_command

ASSET = ROOT / "assets" / "boot" / "signature_audio.mp3"


def _reset_trace():
    startup_trace._enabled_cache = None
    startup_trace._t0 = None
    startup_trace._handle = None


# ---------------------------------------------------------------- FakeProc

class _FakeStdin:
    def __init__(self, broken=False):
        self.lines = []
        self.broken = broken
        self.closed = False

    def write(self, s):
        if self.broken or self.closed:
            raise BrokenPipeError("fake stdin closed")
        self.lines.append(s)
        return len(s)

    def flush(self):
        if self.broken or self.closed:
            raise BrokenPipeError("fake stdin closed")

    def close(self):
        self.closed = True

    def ops(self):
        return [json.loads(l)["op"] for l in self.lines]


class _FakeStream:
    """Iterable stdout/stderr: yields preloaded lines, then BLOCKS (stays
    "alive") until close() releases the gate -> EOF. ``eof=True`` gives an
    instantly-closing stream for crash/EOF tests."""

    def __init__(self, lines=(), eof=False):
        self._lines = list(lines)
        self._gate = threading.Event()
        if eof:
            self._gate.set()

    def __iter__(self):
        for line in self._lines:
            yield line
        # Stay alive after the scripted lines — real helpers don't EOF
        # until shutdown. Bounded so a leaked test can't hang forever.
        self._gate.wait(timeout=30)

    def close(self):
        self._gate.set()


class FakeProc:
    def __init__(self, out_lines=(), stdin_broken=False, hang=False,
                 eof=False):
        self.stdin = _FakeStdin(broken=stdin_broken)
        self.stdout = _FakeStream(out_lines, eof=eof)
        self.stderr = _FakeStream(eof=True)
        self.pid = 424242
        self.hang = hang
        self.terminated = False
        self.killed = False
        self.wait_calls = []

    def wait(self, timeout=None):
        self.wait_calls.append(timeout)
        if self.hang:
            if self.terminated or self.killed:
                self.hang = False
                return 0
            raise subprocess.TimeoutExpired("fake", timeout)
        return 0

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True

    def poll(self):
        return 0 if (self.terminated or self.killed or not self.hang) else None


def make_player(out_lines=(), audio_path=None, eof=False, **kw):
    proc = FakeProc(out_lines=out_lines, eof=eof, **kw)
    player = BootAudioPlayer(
        audio_path=str(audio_path or ASSET),
        _spawn_fn=lambda: proc)
    return player, proc


def wait_event(ev, timeout=5.0):
    return ev.wait(timeout=timeout)


# ------------------------------------------------------- spawn / dispatch

class SpawnDispatchTest(unittest.TestCase):
    def test_dev_command_uses_module_entry(self):
        cmd = _helper_command()
        self.assertEqual(cmd[0], sys.executable)
        if not getattr(sys, "frozen", False):
            self.assertEqual(cmd[1:], ["-m", "ui.boot_audio_helper"])
        else:
            self.assertEqual(cmd[1:], ["--boot-audio-helper"])

    def test_main_process_never_imports_pygame(self):
        """BootAudioPlayer must not pull pygame into sys.modules."""
        sys.modules.pop("pygame", None)
        player, _ = make_player(out_lines=[
            '{"event":"ready"}\n'])
        player.cleanup()
        self.assertNotIn("pygame", sys.modules)

    def test_spawn_failure_is_safe(self):
        def boom():
            raise RuntimeError("no helper")
        player = BootAudioPlayer(audio_path=str(ASSET), _spawn_fn=boom)
        self.assertFalse(player.is_available)
        self.assertTrue(player.init_done.is_set())
        # API still safe after spawn failure
        player.play(); player.stop(); player.fadeout_and_stop()
        player.end_session(); player.cleanup()


# ------------------------------------------------------------- lifecycle

class LifecycleTest(unittest.TestCase):
    def test_init_command_sent_on_construct(self):
        player, proc = make_player()
        ops = proc.stdin.ops()
        self.assertEqual(ops[0], "init")
        init_msg = json.loads(proc.stdin.lines[0])
        self.assertEqual(init_msg["path"], str(ASSET))
        player.cleanup()

    def test_ready_sets_available_and_init_done(self):
        player, _ = make_player(out_lines=[
            '{"event":"mark","name":"audio_init_enter"}\n',
            '{"event":"mark","name":"audio_init_done"}\n',
            '{"event":"ready"}\n'])
        self.assertTrue(wait_event(player.init_done))
        self.assertTrue(player.is_available)
        player.cleanup()

    def test_failed_init_fallback(self):
        player, _ = make_player(out_lines=[
            '{"event":"failed","err":"no audio endpoint"}\n'])
        self.assertTrue(wait_event(player.init_done))
        self.assertFalse(player.is_available)
        player.cleanup()

    def test_commands_written_fifo_before_ready(self):
        player, proc = make_player()  # no replies yet
        player.play(250)
        player.fadeout_and_stop(300)
        player.stop()
        self.assertEqual(proc.stdin.ops(),
                         ["init", "play", "fadeout", "stop"])
        play_msg = json.loads(proc.stdin.lines[1])
        self.assertEqual(play_msg["fade_ms"], 250)
        player.cleanup()

    def test_end_session_sends_shutdown_idempotent(self):
        player, proc = make_player()
        player.end_session()
        player.end_session()
        self.assertEqual(proc.stdin.ops().count("shutdown"), 1)
        player.cleanup()

    def test_no_playback_commands_after_cancel(self):
        player, proc = make_player()
        player.end_session()
        player.play()
        player.fadeout_and_stop()
        player.stop()
        self.assertNotIn("play", proc.stdin.ops())
        self.assertNotIn("fadeout", proc.stdin.ops())
        self.assertNotIn("stop", proc.stdin.ops())
        player.cleanup()

    def test_session_cancel_before_ready(self):
        """end_session while init still in flight: shutdown queued, API safe."""
        player, proc = make_player()
        self.assertFalse(player.init_done.is_set())
        player.end_session()
        self.assertIn("shutdown", proc.stdin.ops())
        player.cleanup()

    def test_helper_crash_eof_terminal(self):
        """Immediate EOF (helper died) -> init_done set, unavailable."""
        player, _ = make_player(out_lines=[], eof=True)  # instant EOF
        self.assertTrue(wait_event(player.init_done))
        self.assertFalse(player.is_available)
        player.cleanup()

    def test_eof_after_ready_marks_unavailable(self):
        player, _ = make_player(out_lines=[
            '{"event":"ready"}\n'], eof=True)  # EOF right after
        self.assertTrue(wait_event(player.init_done))
        deadline = time.time() + 3
        while time.time() < deadline and player.is_available:
            time.sleep(0.02)
        self.assertFalse(player.is_available)
        player.cleanup()

    def test_malformed_protocol_lines_ignored(self):
        player, _ = make_player(out_lines=[
            'this is not json\n',
            '{"event":"bogus"}\n',
            '[1,2,3]\n',
            '{"event":"ready"}\n'])
        self.assertTrue(wait_event(player.init_done))
        self.assertTrue(player.is_available)
        player.cleanup()

    def test_broken_stdin_detected(self):
        player, proc = make_player(stdin_broken=True)
        # _send fails -> EOF path -> init_done set
        deadline = time.time() + 3
        while time.time() < deadline and not player.init_done.is_set():
            time.sleep(0.02)
        self.assertTrue(player.init_done.is_set())
        self.assertFalse(player.is_available)

    def test_bounded_cleanup_of_hung_helper(self):
        player, proc = make_player(hang=True)
        proc.hang = True
        t0 = time.perf_counter()
        player.cleanup()
        elapsed = time.perf_counter() - t0
        self.assertTrue(proc.terminated or proc.killed)
        self.assertLess(elapsed, 4.0)

    def test_cleanup_idempotent(self):
        player, proc = make_player()
        player.cleanup()
        player.cleanup()  # must not raise or hang
        self.assertFalse(player.is_available)


# ------------------------------------------------------------- trace marks

class TraceForwardingTest(unittest.TestCase):
    def setUp(self):
        _reset_trace()
        self._tmp = tempfile.TemporaryDirectory()
        self.trace_file = Path(self._tmp.name) / "trace.jsonl"
        self._env = mock.patch.dict(os.environ, {}, clear=False)
        self._env.start()
        os.environ["MARWANAOS_STARTUP_TRACE_FILE"] = str(self.trace_file)

    def tearDown(self):
        startup_trace.close()
        _reset_trace()
        self._env.stop()
        self._tmp.cleanup()

    def _names(self):
        if not self.trace_file.is_file():
            return []
        return [json.loads(l)["name"] for l in
                self.trace_file.read_text(encoding="utf-8").splitlines()
                if l.strip()]

    def test_helper_marks_forwarded_with_parent_pid(self):
        player, _ = make_player(out_lines=[
            '{"event":"mark","name":"audio_init_enter"}\n',
            '{"event":"mark","name":"audio_pygame_import_begin"}\n',
            '{"event":"mark","name":"audio_pygame_import_done"}\n',
            '{"event":"mark","name":"audio_mixer_init_begin"}\n',
            '{"event":"mark","name":"audio_mixer_init_done"}\n',
            '{"event":"mark","name":"audio_init_done"}\n',
            '{"event":"ready"}\n'])
        deadline = time.time() + 5
        while time.time() < deadline and "audio_init_done" not in self._names():
            time.sleep(0.02)
        player.cleanup()
        names = self._names()
        for expected in ("audio_worker_loop_enter", "audio_init_enter",
                         "audio_pygame_import_begin",
                         "audio_pygame_import_done",
                         "audio_mixer_init_begin",
                         "audio_mixer_init_done",
                         "audio_init_done"):
            self.assertIn(expected, names)
        # parent pid ownership: every row carries THIS process pid
        rows = [json.loads(l) for l in
                self.trace_file.read_text(encoding="utf-8").splitlines()
                if l.strip()]
        pids = {r["pid"] for r in rows}
        self.assertEqual(pids, {os.getpid()})

    def test_audio_init_done_guaranteed_on_helper_death(self):
        """Helper EOF before any marks -> parent still emits init_done."""
        player, _ = make_player(out_lines=[], eof=True)
        deadline = time.time() + 5
        while time.time() < deadline and "audio_init_done" not in self._names():
            time.sleep(0.02)
        player.cleanup()
        self.assertIn("audio_init_done", self._names())

    def test_invalid_mark_names_rejected(self):
        player, _ = make_player(out_lines=[
            '{"event":"mark","name":"window_shown"}\n',
            '{"event":"mark","name":"../evil"}\n',
            '{"event":"mark","name":"audio_init_done"}\n',
            '{"event":"ready"}\n'])
        deadline = time.time() + 5
        while time.time() < deadline and "audio_init_done" not in self._names():
            time.sleep(0.02)
        player.cleanup()
        names = self._names()
        self.assertNotIn("window_shown", names)
        self.assertIn("audio_init_done", names)


# ------------------------------------------------- real subprocess tests

class RealHelperTest(unittest.TestCase):
    """Actual `python -m ui.boot_audio_helper` child process."""

    def test_real_spawn_and_missing_asset(self):
        player = BootAudioPlayer(audio_path="Z:/no/such/audio.mp3")
        try:
            self.assertTrue(wait_event(player.init_done, timeout=30))
            self.assertFalse(player.is_available)
        finally:
            player.cleanup()

    def test_real_init_with_asset(self):
        if not ASSET.is_file():
            self.skipTest("boot audio asset missing")
        player = BootAudioPlayer()
        try:
            self.assertTrue(wait_event(player.init_done, timeout=30))
            # ready or failed are both acceptable — device-dependent;
            # the contract is a terminal init state, never a crash.
            player.play(10)
            player.fadeout_and_stop(50)
            player.stop()
        finally:
            player.cleanup()

    def test_parent_responsive_during_helper_init_delay(self):
        """THE eight-second test: helper init delayed 8s via env hook;
        parent Python must keep executing throughout."""
        if not ASSET.is_file():
            self.skipTest("boot audio asset missing")
        os.environ["MARWANAOS_AUDIO_INIT_DELAY_S"] = "8"
        try:
            player = BootAudioPlayer()
        finally:
            os.environ.pop("MARWANAOS_AUDIO_INIT_DELAY_S", None)
        try:
            self.assertFalse(player.init_done.is_set())
            # Parent-side work during the helper's ~8s init stall:
            ticks = 0
            deadline = time.perf_counter() + 1.0
            while time.perf_counter() < deadline:
                ticks += 1
            self.assertGreater(ticks, 100_000)  # unimpeded Python loop
            # Command path still works while init is pending:
            player.play(100)
            # init_done must arrive after the delay, not before:
            t0 = time.perf_counter()
            self.assertTrue(wait_event(player.init_done, timeout=30))
            elapsed = time.perf_counter() - t0
            self.assertGreaterEqual(elapsed, 5.0)  # delay really applied
        finally:
            player.cleanup()


if __name__ == "__main__":
    unittest.main()
