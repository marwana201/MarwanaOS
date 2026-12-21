"""MS-06bf-2: tests for the isolated boot-audio helper process."""
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.boot_audio_helper import HelperAudio, run_helper


# ---------------------------------------------------------------- fake pygame

class FakeMusic:
    def __init__(self):
        self.loaded = []
        self.play_calls = []
        self.fadeouts = []
        self.stopped = 0
        self.unloaded = 0
        self.volume = None
        self._busy = False
        self.fail_play = False

    def load(self, path):
        self.loaded.append(path)

    def set_volume(self, v):
        self.volume = v

    def play(self, loops=0, start=0.0, fade_ms=0):
        if self.fail_play:
            raise RuntimeError("play boom")
        self.play_calls.append({"loops": loops, "start": start,
                                "fade_ms": fade_ms})
        self._busy = True

    def get_busy(self):
        return self._busy

    def fadeout(self, ms):
        self.fadeouts.append(ms)
        self._busy = False

    def stop(self):
        self.stopped += 1
        self._busy = False

    def unload(self):
        self.unloaded += 1


class FakeMixer:
    def __init__(self, init_ok=True):
        self.music = FakeMusic()
        self._init = False
        self.init_calls = []
        self.quit_calls = 0
        self._init_ok = init_ok

    def get_init(self):
        return self._init

    def init(self, **kw):
        self.init_calls.append(kw)
        if not self._init_ok:
            raise RuntimeError("no audio endpoint")
        self._init = True

    def quit(self):
        self.quit_calls += 1
        self._init = False


class FakePygame:
    def __init__(self, init_ok=True):
        self.mixer = FakeMixer(init_ok=init_ok)


def make_audio(init_ok=True, pygame_loader=None):
    pg = FakePygame(init_ok=init_ok)
    loader = pygame_loader or (lambda: pg)
    return HelperAudio(pygame_loader=loader), pg


def run(lines, audio):
    """Feed protocol lines through run_helper; return (rc, replies)."""
    inp = io.StringIO("".join(l if l.endswith("\n") else l + "\n"
                              for l in lines))
    out = io.StringIO()
    rc = run_helper(inp, out, audio)
    replies = [json.loads(l) for l in out.getvalue().splitlines()
               if l.strip() and '"mark"' not in l]
    return rc, replies


AUDIO_FILE = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False).name


class HelperAudioTest(unittest.TestCase):
    def test_init_success_ready(self):
        audio, pg = make_audio()
        reply = audio.do_init(AUDIO_FILE)
        self.assertEqual(reply["event"], "ready")
        self.assertEqual(pg.mixer.init_calls,
                         [{"frequency": 44100, "size": -16, "channels": 2,
                           "buffer": 1024}])
        self.assertTrue(audio.mixer_ready)
        self.assertTrue(audio._mixer_initialized_here)

    def test_init_failure_structured(self):
        audio, pg = make_audio(init_ok=False)
        reply = audio.do_init(AUDIO_FILE)
        self.assertEqual(reply["event"], "failed")
        self.assertIn("err", reply)
        self.assertFalse(audio.mixer_ready)
        # play after failed init -> structured error, no crash
        self.assertEqual(audio.do_play(400)["event"], "error")

    def test_init_missing_file(self):
        audio, _ = make_audio()
        reply = audio.do_init("Z:/definitely/not/here.mp3")
        self.assertEqual(reply["event"], "failed")
        self.assertEqual(reply["err"], "audio-file-missing")

    def test_play_after_init(self):
        audio, pg = make_audio()
        audio.do_init(AUDIO_FILE)
        reply = audio.do_play(400)
        self.assertEqual(reply["event"], "ok")
        self.assertEqual(len(pg.mixer.music.play_calls), 1)
        self.assertEqual(pg.mixer.music.play_calls[0]["fade_ms"], 400)
        self.assertEqual(pg.mixer.music.loaded, [AUDIO_FILE])
        self.assertTrue(audio._playing)

    def test_play_before_init_rejected(self):
        audio, pg = make_audio()
        reply = audio.do_play(400)
        self.assertEqual(reply["event"], "error")
        self.assertEqual(reply["err"], "audio-not-ready")
        self.assertEqual(pg.mixer.music.play_calls, [])

    def test_play_idempotent_while_playing(self):
        audio, pg = make_audio()
        audio.do_init(AUDIO_FILE)
        audio.do_play(400)
        audio.do_play(400)
        self.assertEqual(len(pg.mixer.music.play_calls), 1)

    def test_fadeout_and_stop(self):
        audio, pg = make_audio()
        audio.do_init(AUDIO_FILE)
        audio.do_play(400)
        audio.do_fadeout(300)
        self.assertEqual(pg.mixer.music.fadeouts, [300])
        audio.do_stop()
        self.assertEqual(pg.mixer.music.stopped, 1)
        self.assertEqual(pg.mixer.music.unloaded, 1)
        self.assertFalse(audio._playing)

    def test_fadeout_stop_when_not_playing_are_noops(self):
        audio, pg = make_audio()
        audio.do_init(AUDIO_FILE)
        audio.do_fadeout(300)
        audio.do_stop()
        self.assertEqual(pg.mixer.music.fadeouts, [])
        self.assertEqual(pg.mixer.music.stopped, 0)

    def test_shutdown_releases_mixer(self):
        audio, pg = make_audio()
        audio.do_init(AUDIO_FILE)
        audio.do_play(400)
        reply = audio.do_shutdown()
        self.assertEqual(reply["event"], "bye")
        self.assertEqual(pg.mixer.quit_calls, 1)
        self.assertEqual(pg.mixer.music.stopped, 1)
        self.assertTrue(audio._shutdown)
        self.assertFalse(audio.mixer_ready)

    def test_no_playback_after_shutdown(self):
        audio, pg = make_audio()
        audio.do_init(AUDIO_FILE)
        audio.do_shutdown()
        reply = audio.do_play(400)
        self.assertEqual(reply["event"], "error")
        self.assertEqual(reply["err"], "session-closed")
        self.assertEqual(pg.mixer.music.play_calls, [])

    def test_foreign_mixer_not_quit(self):
        """If mixer was already initialized elsewhere, helper must not quit it."""
        pg = FakePygame()
        pg.mixer._init = True  # pre-initialized
        audio = HelperAudio(pygame_loader=lambda: pg)
        audio.do_init(AUDIO_FILE)
        self.assertFalse(audio._mixer_initialized_here)
        audio.do_shutdown()
        self.assertEqual(pg.mixer.quit_calls, 0)

    def test_play_exception_contained(self):
        audio, pg = make_audio()
        audio.do_init(AUDIO_FILE)
        pg.mixer.music.fail_play = True
        reply = audio.do_play(400)
        self.assertEqual(reply["event"], "error")
        self.assertFalse(audio._playing)

    def test_init_delay_hook(self):
        """Controlled stall simulation — proves init blocks only the helper."""
        audio, _ = make_audio()
        os.environ["MARWANAOS_AUDIO_INIT_DELAY_S"] = "0.3"
        try:
            t0 = time.perf_counter()
            audio.do_init(AUDIO_FILE)
            elapsed = time.perf_counter() - t0
        finally:
            os.environ.pop("MARWANAOS_AUDIO_INIT_DELAY_S", None)
        self.assertGreaterEqual(elapsed, 0.3)


class RunHelperProtocolTest(unittest.TestCase):
    def test_shutdown_returns_zero_and_bye(self):
        audio, _ = make_audio()
        rc, replies = run(['{"op": "shutdown"}'], audio)
        self.assertEqual(rc, 0)
        self.assertEqual(replies, [{"event": "bye"}])

    def test_eof_returns_zero(self):
        audio, _ = make_audio()
        rc, replies = run([], audio)
        self.assertEqual(rc, 0)
        self.assertEqual(replies, [])

    def test_fifo_init_then_play(self):
        audio, pg = make_audio()
        rc, replies = run([
            json.dumps({"op": "init", "path": AUDIO_FILE}),
            json.dumps({"op": "play", "fade_ms": 250}),
            json.dumps({"op": "shutdown"}),
        ], audio)
        self.assertEqual(rc, 0)
        self.assertEqual([r["event"] for r in replies],
                         ["ready", "ok", "bye"])
        self.assertEqual(pg.mixer.music.play_calls[0]["fade_ms"], 250)

    def test_play_before_init_gets_error_then_init_ready(self):
        audio, pg = make_audio()
        rc, replies = run([
            json.dumps({"op": "play", "fade_ms": 400}),
            json.dumps({"op": "init", "path": AUDIO_FILE}),
            json.dumps({"op": "shutdown"}),
        ], audio)
        self.assertEqual(rc, 0)
        self.assertEqual(replies[0]["event"], "error")
        self.assertEqual(replies[0]["err"], "audio-not-ready")
        self.assertEqual(replies[1]["event"], "ready")
        self.assertEqual(pg.mixer.music.play_calls, [])

    def test_shutdown_during_pending_init_still_cleans_up(self):
        """init (slow) -> shutdown queued behind it: init completes, then
        shutdown releases the mixer — no late playback possible."""
        audio, pg = make_audio()
        rc, replies = run([
            json.dumps({"op": "init", "path": AUDIO_FILE}),
            json.dumps({"op": "shutdown"}),
        ], audio)
        self.assertEqual(rc, 0)
        self.assertEqual([r["event"] for r in replies], ["ready", "bye"])
        self.assertEqual(pg.mixer.quit_calls, 1)

    def test_malformed_json_and_unknown_op(self):
        audio, _ = make_audio()
        rc, replies = run([
            "{not json",
            json.dumps({"op": "explode"}),
            json.dumps([1, 2, 3]),
            json.dumps({"op": "shutdown"}),
        ], audio)
        self.assertEqual(rc, 0)
        self.assertEqual([r["event"] for r in replies],
                         ["error", "error", "error", "bye"])
        for r in replies[:-1]:
            self.assertIn("err", r)

    def test_init_missing_path_arg(self):
        audio, _ = make_audio()
        rc, replies = run([
            json.dumps({"op": "init"}),
            json.dumps({"op": "shutdown"}),
        ], audio)
        self.assertEqual(rc, 0)
        self.assertEqual(replies[0]["event"], "error")
        self.assertEqual(replies[0]["err"], "init-missing-path")

    def test_stdout_is_pure_json(self):
        audio, _ = make_audio()
        inp = io.StringIO(
            '{"op":"bogus"}\nnot json\n{"op":"shutdown"}\n')
        out = io.StringIO()
        run_helper(inp, out, audio)
        for line in out.getvalue().splitlines():
            json.loads(line)  # raises if anything non-JSON leaked


class RealProcessSmokeTest(unittest.TestCase):
    """End-to-end: real `python -m ui.boot_audio_helper` subprocess."""

    def test_real_helper_ping_shutdown(self):
        try:
            import pygame  # noqa: F401
        except Exception:
            self.skipTest("pygame not installed")
        proc = subprocess.Popen(
            [sys.executable, "-m", "ui.boot_audio_helper"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1,
            cwd=str(ROOT))
        try:
            proc.stdin.write(json.dumps(
                {"op": "init", "path": AUDIO_FILE}) + "\n")
            proc.stdin.flush()
            # init emits async mark events before the command reply —
            # every line must still be valid protocol JSON.
            reply = None
            for _ in range(60):
                line = proc.stdout.readline()
                self.assertTrue(line.strip())
                msg = json.loads(line)
                if msg.get("event") != "mark":
                    reply = msg
                    break
            self.assertIsNotNone(reply)
            self.assertIn(reply["event"], ("ready", "failed"))
            proc.stdin.write(json.dumps({"op": "shutdown"}) + "\n")
            proc.stdin.flush()
            bye = None
            for _ in range(60):
                msg = json.loads(proc.stdout.readline())
                if msg.get("event") != "mark":
                    bye = msg
                    break
            self.assertIsNotNone(bye)
            self.assertEqual(bye["event"], "bye")
            self.assertEqual(proc.wait(timeout=10), 0)
        finally:
            if proc.poll() is None:
                proc.kill()


if __name__ == "__main__":
    unittest.main()
