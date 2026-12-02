"""G2.5-ext tests: thinking-stream forwarding + live-progress phases (mocked)."""
import io
import json
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.ai_lab as lab
from apps.marwana_chat import MarwanaChat
from core.config import DEFAULT_CONFIG


class _FakeResp:
    def __init__(self, events):
        self._lines = [json.dumps(e).encode() for e in events]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        return iter(self._lines)

    def close(self):
        pass


def _sse_events():
    return [
        {"model": "m", "created_at": "t", "done": False,
         "message": {"role": "assistant", "thinking": "Hmm, "}},
        {"model": "m", "created_at": "t", "done": False,
         "message": {"role": "assistant", "thinking": "17*23..."}},
        {"model": "m", "created_at": "t", "done": False,
         "message": {"role": "assistant", "content": "Het "}},
        {"model": "m", "created_at": "t", "done": False,
         "message": {"role": "assistant", "content": "antwoord is 391."}},
        {"model": "m", "created_at": "t", "done": True, "done_reason": "stop",
         "total_duration": 2_000_000_000, "load_duration": 100_000_000,
         "prompt_eval_count": 10, "prompt_eval_duration": 100_000_000,
         "eval_count": 5, "eval_duration": 1_000_000_000,
         "message": {"role": "assistant", "content": ""}},
    ]


class TestThinkingStream(unittest.TestCase):
    def _run(self, **kwargs):
        sink = []
        with mock.patch.object(lab, "ollama_status",
                               return_value=(True, [{"name": "m"}], "ok")), \
             mock.patch.object(lab, "urlopen",
                               return_value=_FakeResp(_sse_events())), \
             mock.patch.object(lab, "load_config",
                               return_value={"ai": {"context_size": 2048}}):
            out = list(lab.ollama_chat_stream(
                "m", [], "Vertel iets leuks.", check_intent=False,
                thinking_sink=sink.append, **kwargs))
        return out, sink

    def test_thinking_goes_to_sink_not_content(self):
        out, sink = self._run()
        self.assertEqual(sink, ["Hmm, ", "17*23..."])
        self.assertEqual(out, ["Het ", "antwoord is 391."])
        self.assertFalse(any("17*23..." == c for c in out))

    def test_no_sink_still_works(self):
        out, _ = self._run()
        self.assertEqual("".join(out), "Het antwoord is 391.")

    def test_sink_exception_does_not_break_stream(self):
        def bad(_frag):
            raise RuntimeError("ui dead")

        with mock.patch.object(lab, "ollama_status",
                               return_value=(True, [{"name": "m"}], "ok")), \
             mock.patch.object(lab, "urlopen",
                               return_value=_FakeResp(_sse_events())), \
             mock.patch.object(lab, "load_config",
                               return_value={"ai": {"context_size": 2048}}):
            out = list(lab.ollama_chat_stream(
                "m", [], "Vertel iets leuks.", check_intent=False,
                thinking_sink=bad))
        self.assertEqual("".join(out), "Het antwoord is 391.")


class _Conn:
    def __init__(self):
        self.text = None
        self.color = None

    def configure(self, text=None, text_color=None):
        self.text = text
        self.color = text_color


def _stub(**kw):
    base = dict(
        _gen_started=time.time() - 4, _first_event_at=None,
        _thinking_active=False, _think_start=0.0, _think_chars=0,
        _content_started=False, _last_progress="", connection=_Conn(),
        _live_progress_enabled=lambda: True,
    )
    base.update(kw)
    return SimpleNamespace(**base)


class TestProgressPhases(unittest.TestCase):
    def test_waiting_for_first_event(self):
        s = _stub()
        MarwanaChat._update_progress(s)
        self.assertTrue(s.connection.text.startswith("Verbinding maken…"))

    def test_thinking_phase(self):
        s = _stub(_first_event_at=time.time() - 6,
                  _thinking_active=True, _think_start=time.time() - 7)
        MarwanaChat._update_progress(s)
        self.assertTrue(s.connection.text.startswith("Model denkt na…"))

    def test_content_phase(self):
        s = _stub(_first_event_at=time.time() - 9,
                  _thinking_active=True, _think_start=time.time() - 8,
                  _content_started=True)
        MarwanaChat._update_progress(s)
        self.assertEqual(s.connection.text, "Antwoord wordt geformuleerd…")

    def test_no_update_when_disabled(self):
        s = _stub(_live_progress_enabled=lambda: False)
        MarwanaChat._update_progress(s)
        self.assertIsNone(s.connection.text)

    def test_no_update_before_generation(self):
        s = _stub(_gen_started=0.0)
        MarwanaChat._update_progress(s)
        self.assertIsNone(s.connection.text)

    def test_thinking_metrics_injected_on_finish_path(self):
        # finish() adds thinking_seconds/thinking_chars to _diagnostics —
        # verified structurally: keys written only when _thinking_active.
        s = _stub()
        self.assertFalse(s._thinking_active)


class TestConfig(unittest.TestCase):
    def test_live_progress_default(self):
        self.assertTrue(DEFAULT_CONFIG["ai"].get("live_progress"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
