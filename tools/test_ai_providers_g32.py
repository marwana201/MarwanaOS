"""G3.2 — provider abstraction & Gemini integration tests (all mocked).

NO real API calls, NO paid requests. Gemini HTTP is intercepted via the
injectable ``opener``; config/budget seams are monkeypatched.
"""
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Isolate the usage ledger & credential paths BEFORE core modules read
# the environment — tests must never touch the real profile data.
import os as _os
_os.environ.setdefault(
    "MARWANAOS_DATA_DIR",
    tempfile.mkdtemp(prefix="marwanaos-g32-"))

from core.ai_providers import budget, secrets
from core.ai_providers.base import (
    ModelInfo, ProviderError, ProviderRequest,
)
from core.ai_providers.gemini import GeminiProvider
from core.ai_providers.local_ollama import OllamaProvider


def sse_lines(events):
    """events: list of dicts -> iterator of bytes lines like SSE."""
    out = []
    for ev in events:
        out.append(b"data: " + json.dumps(ev).encode() + b"\n\n")
    out.append(b"data: [DONE]\n\n")
    return out


class FakeResp:
    def __init__(self, lines):
        self._lines = lines

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        return iter(self._lines)

    def read(self):
        return b"".join(self._lines)

    def close(self):
        pass


def chunk_event(text, thought=False):
    part = {"text": text}
    if thought:
        part["thought"] = True
    return {"candidates": [{"content": {"parts": [part]}}]}


def done_event(prompt=10, cand=5):
    return {"candidates": [{"content": {"parts": []}}],
            "usageMetadata": {"promptTokenCount": prompt,
                              "candidatesTokenCount": cand,
                              "totalTokenCount": prompt + cand}}


def make_provider(lines=None, api_key="TESTKEY-1234", ai_cfg=None,
                  raise_exc=None):
    cfg = {"cloud_enabled": True, "cloud_ask_before": True,
           "cloud_model": "gemini-test", "cloud_max_tokens_per_request":
           1024, "cloud_daily_request_limit": 50,
           "cloud_monthly_budget_usd": 1.0,
           "cloud_price_in_per_mtok": 0.1,
           "cloud_price_out_per_mtok": 0.4}
    cfg.update(ai_cfg or {})

    def opener(req, timeout=None):
        if raise_exc is not None:
            raise raise_exc
        return FakeResp(lines if lines is not None else
                        sse_lines([chunk_event("Hallo "),
                                   chunk_event("wereld"),
                                   done_event()]))

    p = GeminiProvider(api_key=api_key, opener=opener)
    return p, cfg


def req(**kw):
    base = {"model": "gemini-test",
            "messages": [{"role": "user", "content": "Hallo"}],
            "metadata": {"cloud_consent": True}}
    base.update(kw)
    return ProviderRequest(**base)


class GeminiStreamTests(unittest.TestCase):
    def _run(self, provider, request):
        return list(provider.chat_stream(request))

    def test_text_stream_chunks_and_done(self):
        p, cfg = make_provider()
        with mock.patch.object(p, "_key", return_value="K"):
            # patch _ai to enable cloud
            with mock.patch("core.ai_providers.gemini._ai",
                            return_value=cfg), \
                 mock.patch("core.ai_providers.budget.load_config",
                            return_value={"ai": cfg}):
                events = self._run(p, req())
        kinds = [e[0] for e in events]
        self.assertIn("chunk", kinds)
        self.assertEqual(kinds[-1], "done")
        text = "".join(e[1] for e in events if e[0] == "chunk")
        self.assertEqual(text, "Hallo wereld")
        done = events[-1][1]
        self.assertEqual(done["provider"], "gemini")
        self.assertEqual(done["prompt_tokens"], 10)

    def test_thought_parts_become_think_events(self):
        p, cfg = make_provider(lines=sse_lines([
            chunk_event("internal reasoning", thought=True),
            chunk_event("Antwoord"),
            done_event()]))
        with mock.patch.object(p, "_key", return_value="K"), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value=cfg), \
             mock.patch("core.ai_providers.budget.load_config",
                        return_value={"ai": cfg}):
            events = self._run(p, req())
        thinks = [e[1] for e in events if e[0] == "think"]
        self.assertEqual(thinks, ["internal reasoning"])
        chunks = "".join(e[1] for e in events if e[0] == "chunk")
        self.assertNotIn("internal", chunks)  # CoT never in content

    def test_sse_fragmentation_tolerated(self):
        # JSON split across multiple 'data:'-less fragments / noise lines
        good = sse_lines([chunk_event("A"), done_event()])
        noisy = [b": keep-alive\n\n", b"\n",
                 b"data: {\"candidates\": [{\"content\": {\"parts\": "
                 b"[{\"text\": \"A\"}]}}]}\n\n",
                 b"data: not-json\n\n",
                 b"data: [DONE]\n\n"]
        p, cfg = make_provider(lines=noisy)
        with mock.patch.object(p, "_key", return_value="K"), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value=cfg), \
             mock.patch("core.ai_providers.budget.load_config",
                        return_value={"ai": cfg}):
            events = self._run(p, req())
        chunks = "".join(e[1] for e in events if e[0] == "chunk")
        self.assertIn("A", chunks)

    def test_blocked_prompt_is_error(self):
        p, cfg = make_provider(lines=[
            b'data: {"promptFeedback": {"blockReason": "SAFETY"}}\n\n'])
        with mock.patch.object(p, "_key", return_value="K"), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value=cfg), \
             mock.patch("core.ai_providers.budget.load_config",
                        return_value={"ai": cfg}):
            events = self._run(p, req())
        self.assertEqual(events[0][0], "error")
        self.assertEqual(events[0][1].category, "invalid_response")


class GeminiErrorTests(unittest.TestCase):
    def _events(self, exc=None, lines=None, ai_cfg=None, key="K"):
        p, cfg = make_provider(lines=lines, raise_exc=exc,
                               ai_cfg=ai_cfg)
        with mock.patch.object(p, "_key", return_value=key), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value=cfg), \
             mock.patch("core.ai_providers.budget.load_config",
                        return_value={"ai": cfg}):
            return list(p.chat_stream(req()))

    def test_http_429_rate_limit_retryable(self):
        err = urllib.error.HTTPError("u", 429, "x", {}, None)
        events = self._events(exc=err)
        self.assertEqual(events[0][0], "error")
        self.assertEqual(events[0][1].category, "rate_limit")
        self.assertTrue(events[0][1].retryable)

    def test_http_503_server(self):
        err = urllib.error.HTTPError("u", 503, "x", {}, None)
        events = self._events(exc=err)
        self.assertEqual(events[0][1].category, "server")

    def test_http_401_auth(self):
        err = urllib.error.HTTPError("u", 401, "x", {}, None)
        events = self._events(exc=err)
        self.assertEqual(events[0][1].category, "auth")

    def test_network_error(self):
        events = self._events(exc=urllib.error.URLError("down"))
        self.assertEqual(events[0][1].category, "network")

    def test_missing_key_fails_closed(self):
        p = GeminiProvider(api_key="")  # no key anywhere
        with mock.patch.object(p, "_key", return_value=None), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value={"cloud_enabled": True,
                                      "cloud_ask_before": True}), \
             mock.patch("core.ai_providers.budget.load_config",
                        return_value={"ai": {}}):
            events = list(p.chat_stream(req()))
        self.assertEqual(events[0][0], "error")
        self.assertEqual(events[0][1].category, "unavailable")

    def test_missing_consent_blocks_before_network(self):
        p, cfg = make_provider()
        with mock.patch.object(p, "_key", return_value="K"), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value=cfg), \
             mock.patch("core.ai_providers.budget.load_config",
                        return_value={"ai": cfg}):
            events = list(p.chat_stream(
                req(metadata={})))  # no cloud_consent
        self.assertEqual(events[0][1].category, "consent_required")

    def test_budget_zero_blocks_before_network(self):
        p, cfg = make_provider(ai_cfg={
            "cloud_monthly_budget_usd": 0.0})
        with mock.patch.object(p, "_key", return_value="K"), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value=cfg), \
             mock.patch("core.ai_providers.budget.load_config",
                        return_value={"ai": cfg}), \
             mock.patch("core.ai_providers.budget._load",
                        return_value={"days": {}, "month": "2026-11"}):
            events = list(p.chat_stream(req()))
        self.assertEqual(events[0][1].category, "budget_exceeded")

    def test_cancel_yields_user_cancel(self):
        import threading
        ev = threading.Event()
        ev.set()
        p, cfg = make_provider()
        # stream that would produce chunks; cancel checked per line
        with mock.patch.object(p, "_key", return_value="K"), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value=cfg), \
             mock.patch("core.ai_providers.budget.load_config",
                        return_value={"ai": cfg}):
            events = list(p.chat_stream(req(), cancel_event=ev))
        cats = [e[1].category for e in events if e[0] == "error"]
        self.assertIn("user_cancel", cats)


class GeminiModelTests(unittest.TestCase):
    def test_list_models_filters_and_maps(self):
        payload = {"models": [
            {"name": "models/gemini-3.5-flash-lite",
             "displayName": "Gemini 3.5 Flash-Lite",
             "supportedGenerationMethods": ["generateContent",
                                             "streamGenerateContent"],
             "inputTokenLimit": 1000000,
             "outputTokenLimit": 8192},
            {"name": "models/gemini-3.1-flash-tts",
             "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-embedding-001",
             "supportedGenerationMethods": ["embedContent"]},
            {"name": "models/gemini-3.1-pro-preview",
             "supportedGenerationMethods": ["generateContent"]},
        ]}

        def opener(req, timeout=None):
            return FakeResp([json.dumps(payload).encode()])

        p = GeminiProvider(api_key="K", opener=opener)
        models = p.list_models()
        names = [m.name for m in models]
        self.assertIn("gemini-3.5-flash-lite", names)
        self.assertIn("gemini-3.1-pro-preview", names)
        self.assertNotIn("gemini-3.1-flash-tts", names)
        self.assertNotIn("gemini-embedding-001", names)
        lite = next(m for m in models if "lite" in m.name)
        self.assertTrue(lite.supports_vision)
        self.assertTrue(lite.supports_streaming)
        self.assertEqual(lite.context_tokens, 1000000)


class SecretsTests(unittest.TestCase):
    def test_key_roundtrip_dpapi_file(self):
        with tempfile.TemporaryDirectory() as td:
            path = str(Path(td) / "k.bin")
            self.assertTrue(secrets.save_api_key("SECRET-KEY-XYZ",
                                                 path=path))
            self.assertEqual(secrets.load_api_key(path=path),
                             "SECRET-KEY-XYZ")
            self.assertEqual(secrets.key_status(path=path),
                             "connected")
            self.assertTrue(secrets.clear_api_key(path=path))
            self.assertIsNone(secrets.load_api_key(path=path))
            self.assertEqual(secrets.key_status(path=path), "missing")

    def test_masked_hint_never_full_key(self):
        with tempfile.TemporaryDirectory() as td:
            path = str(Path(td) / "k.bin")
            secrets.save_api_key("AIzaSyDUMMYKEY1234567890", path=path)
            hint = secrets.masked_hint(path=path)
            self.assertNotIn("DUMMY", hint)
            self.assertTrue(hint.startswith("••••"))


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = __import__("os").environ.get("MARWANAOS_DATA_DIR")
        __import__("os").environ["MARWANAOS_DATA_DIR"] = self._tmp.name

    def tearDown(self):
        __import__("os").environ.pop("MARWANAOS_DATA_DIR", None)
        if self._old:
            __import__("os").environ["MARWANAOS_DATA_DIR"] = self._old
        self._tmp.cleanup()

    def _cfg(self, **over):
        cfg = {"ai": {"cloud_max_tokens_per_request": 100,
                      "cloud_daily_request_limit": 2,
                      "cloud_monthly_budget_usd": 1.0,
                      "cloud_price_in_per_mtok": 0.1,
                      "cloud_price_out_per_mtok": 0.4}}
        cfg["ai"].update(over)
        return cfg

    def test_daily_limit_blocks(self):
        cfg = self._cfg(cloud_daily_request_limit=1)
        with mock.patch("core.ai_providers.budget.load_config",
                        return_value=cfg):
            ok, _ = budget.check_request()
            self.assertTrue(ok)
            budget.record_usage("gemini", "m",
                                {"promptTokenCount": 10,
                                 "candidatesTokenCount": 5})
            ok, reason = budget.check_request()
            self.assertFalse(ok)
            self.assertIn("Dagelijkse", reason)

    def test_budget_zero_fail_closed(self):
        cfg = self._cfg(cloud_monthly_budget_usd=0.0)
        with mock.patch("core.ai_providers.budget.load_config",
                        return_value=cfg):
            ok, reason = budget.check_request()
            self.assertFalse(ok)
            self.assertIn("budget", reason.lower())

    def test_unknown_usage_not_zero_cost(self):
        cfg = self._cfg()
        with mock.patch("core.ai_providers.budget.load_config",
                        return_value=cfg):
            budget.record_usage("gemini", "m", None)
            summary = budget.usage_summary()
            self.assertEqual(summary["month_unpriced_requests"], 1)
            self.assertEqual(summary["month_cost_usd"], 0.0)
            # and the request still counted
            self.assertEqual(summary["today_requests"], 1)

    def test_known_usage_estimates_cost(self):
        cfg = self._cfg()
        with mock.patch("core.ai_providers.budget.load_config",
                        return_value=cfg):
            # 1M in + 1M out @ 0.1/0.4 = $0.50 — under $1 budget
            budget.record_usage("gemini", "m",
                                {"promptTokenCount": 1000000,
                                 "candidatesTokenCount": 1000000})
            summary = budget.usage_summary()
            self.assertAlmostEqual(summary["month_cost_usd"], 0.5,
                                   places=4)


class OllamaAdapterTests(unittest.TestCase):
    def test_adapter_maps_events(self):
        provider = OllamaProvider()
        req = ProviderRequest(
            model="qwen2.5:1.5b",
            messages=[{"role": "user", "content": "Hallo"}])

        def fake_stream(model, history, message, **kw):
            yield "Hoi"
            yield " daar"

        with mock.patch("core.ai_lab.ollama_chat_stream",
                        side_effect=lambda *a, **k: fake_stream(*a, **k)), \
             mock.patch("core.ai_lab.ollama_status",
                        return_value=(True, [], "")):
            events = list(provider.chat_stream(req))
        kinds = [e[0] for e in events]
        self.assertEqual(kinds, ["chunk", "chunk", "done"])
        self.assertEqual(events[-1][1]["provider"], "ollama")

    def test_adapter_think_sink_forwarded(self):
        provider = OllamaProvider()
        req = ProviderRequest(
            model="m", messages=[{"role": "user", "content": "x"}])
        seen = {}

        def fake_stream(model, history, message, thinking_sink=None,
                        **kw):
            if thinking_sink:
                thinking_sink("denkt na…")
            yield "antwoord"

        with mock.patch("core.ai_lab.ollama_chat_stream",
                        side_effect=fake_stream):
            events = list(provider.chat_stream(req))
        kinds = [e[0] for e in events]
        self.assertIn("think", kinds)
        self.assertIn("chunk", kinds)

    def test_adapter_empty_request_is_error(self):
        provider = OllamaProvider()
        events = list(provider.chat_stream(ProviderRequest(
            model="m", messages=[])))
        self.assertEqual(events[0][0], "error")
        self.assertEqual(events[0][1].category, "invalid_response")


if __name__ == "__main__":
    unittest.main(verbosity=2)
