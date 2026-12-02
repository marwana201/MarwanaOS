"""G3.4 — privacy, security & cost-control tests (fully mocked/offline).

Covers: DPAPI key handling edge cases, content scrubbing, context
minimisation, atomic budget reservations, retry/fallback cost safety
and diagnostics hygiene. NO network, NO real API keys.
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.ai_providers import budget, privacy, secrets
from core.ai_providers.base import ProviderError, ProviderRequest
from core.ai_providers.gemini import GeminiProvider
from core.ai_providers import router


# ---------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------

def ai_cfg(**over):
    ai = {"cloud_enabled": True, "cloud_ask_before": True,
          "cloud_model": "gemini-test", "cloud_vision": False,
          "cloud_max_tokens_per_request": 1024,
          "cloud_daily_request_limit": 50,
          "cloud_monthly_budget_usd": 1.0,
          "cloud_price_in_per_mtok": 0.1,
          "cloud_price_out_per_mtok": 0.4,
          "cloud_max_context_messages": 12}
    ai.update(over)
    return {"ai": ai}


def budget_cfg(**over):
    return mock.patch("core.ai_providers.budget.load_config",
                      return_value=ai_cfg(**over))


class TempDataDir(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.environ.get("MARWANAOS_DATA_DIR")
        os.environ["MARWANAOS_DATA_DIR"] = self._tmp.name
        # clear in-memory reservations between tests
        budget._pending.clear()

    def tearDown(self):
        os.environ.pop("MARWANAOS_DATA_DIR", None)
        if self._old:
            os.environ["MARWANAOS_DATA_DIR"] = self._old
        budget._pending.clear()
        self._tmp.cleanup()


# ---------------------------------------------------------------------
# 1. API-key security
# ---------------------------------------------------------------------

class KeySecurityTests(unittest.TestCase):
    def test_missing_key_returns_none(self):
        with tempfile.TemporaryDirectory() as td:
            p = str(Path(td) / "k.bin")
            self.assertIsNone(secrets.load_api_key(path=p))
            self.assertEqual(secrets.key_status(path=p), "missing")

    def test_corrupt_blob_treated_as_missing(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "k.bin"
            p.write_bytes(b"NOT-VALID-DPAPI-BLOB")
            self.assertIsNone(secrets.load_api_key(path=str(p)))
            self.assertEqual(secrets.key_status(path=str(p)), "missing")

    def test_non_json_decrypted_payload_treated_as_missing(self):
        # Simulate a blob that decrypts but isn't our JSON shape —
        # craft via the store directly.
        from core.connected.credentials import DpapiFileStore
        with tempfile.TemporaryDirectory() as td:
            p = str(Path(td) / "k.bin")
            store = DpapiFileStore(p)
            self.assertTrue(store.save(b"plain-not-json"))
            self.assertIsNone(secrets.load_api_key(path=p))

    def test_key_replacement_and_clear(self):
        with tempfile.TemporaryDirectory() as td:
            p = str(Path(td) / "k.bin")
            secrets.save_api_key("FIRST-KEY-AAAA", path=p)
            secrets.save_api_key("SECOND-KEY-BBBB", path=p)
            self.assertEqual(secrets.load_api_key(path=p),
                             "SECOND-KEY-BBBB")
            self.assertTrue(secrets.clear_api_key(path=p))
            self.assertIsNone(secrets.load_api_key(path=p))

    def test_empty_key_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = str(Path(td) / "k.bin")
            self.assertFalse(secrets.save_api_key("   ", path=p))
            self.assertFalse(secrets.save_api_key("", path=p))

    def test_masked_hint_never_contains_key_material(self):
        with tempfile.TemporaryDirectory() as td:
            p = str(Path(td) / "k.bin")
            secrets.save_api_key("AIzaSySUPERSECRETKEY1234567890ab",
                                 path=p)
            hint = secrets.masked_hint(path=p)
            self.assertNotIn("SUPERSECRET", hint)
            self.assertNotIn("AIza", hint)
            self.assertTrue(hint.endswith("7890") or "•" in hint)

    def test_keys_isolated_per_data_dir(self):
        # MARWANAOS_DATA_DIR isolation: a key saved under one dir is
        # invisible under another.
        with tempfile.TemporaryDirectory() as d1, \
                tempfile.TemporaryDirectory() as d2:
            p1 = str(Path(d1) / "k.bin")
            p2 = str(Path(d2) / "k.bin")
            secrets.save_api_key("KEY-ONE", path=p1)
            self.assertIsNone(secrets.load_api_key(path=p2))
            self.assertEqual(secrets.load_api_key(path=p1), "KEY-ONE")

    def test_provider_error_never_contains_key(self):
        err = ProviderError("auth", "Gemini API-key ongeldig.")
        self.assertNotIn("AIza", str(err))
        self.assertNotIn("key=", str(err))


# ---------------------------------------------------------------------
# 2. Privacy scrubbing & context minimisation
# ---------------------------------------------------------------------

class ScrubTests(unittest.TestCase):
    def test_google_api_key_redacted(self):
        out = privacy.scrub_sensitive(
            "mijn key is AIzaSyD4iE2xVSpkLLOXoyq2jwnuUiTq7bN9eQ")
        self.assertNotIn("AIza", out)
        self.assertIn("[API-sleutel verwijderd]", out)

    def test_openai_style_key_redacted(self):
        out = privacy.scrub_sensitive("token sk-abc123def456ghi789jkl")
        self.assertNotIn("sk-abc", out)

    def test_windows_path_redacted(self):
        out = privacy.scrub_sensitive(
            r"bekijk C:\Users\marwa\ secret.txt alstublieft")
        self.assertNotIn("marwa", out)
        self.assertIn("[lokaal pad]", out)

    def test_unc_path_redacted(self):
        out = privacy.scrub_sensitive(r"zie \\server\share\file.docx")
        self.assertNotIn("server", out)

    def test_posix_home_path_redacted(self):
        out = privacy.scrub_sensitive("lees /home/marwa/documenten/x.txt")
        self.assertNotIn("/home/marwa", out)

    def test_normal_text_untouched(self):
        text = "Wat is de afgeleide van x^2 + 3x?"
        self.assertEqual(privacy.scrub_sensitive(text), text)

    def test_empty_and_none_safe(self):
        self.assertEqual(privacy.scrub_sensitive(""), "")
        self.assertIsNone(privacy.scrub_sensitive(None))


class MinimizeTests(unittest.TestCase):
    def _msgs(self, n):
        return [{"role": "user" if i % 2 == 0 else "assistant",
                 "content": f"m{i}"} for i in range(n)]

    def test_window_keeps_recent_turns(self):
        msgs = self._msgs(20)
        out = privacy.minimize_messages(msgs, 12)
        self.assertEqual(len(out), 12)
        self.assertEqual(out[-1]["content"], "m19")
        self.assertEqual(out[0]["content"], "m8")

    def test_short_history_untouched(self):
        msgs = self._msgs(5)
        self.assertEqual(len(privacy.minimize_messages(msgs, 12)), 5)

    def test_invalid_entries_dropped(self):
        msgs = [{"role": "user", "content": "ok"},
                {"role": "tool", "content": "x"},
                "garbage", {"role": "user"}]
        out = privacy.minimize_messages(msgs, 12)
        # tool-role, non-dict and non-str-content entries are dropped;
        # a user message with empty content is harmless (no parts emitted)
        self.assertEqual(len(out), 2)
        self.assertTrue(all(m.get("role") in ("user", "assistant",
                                               "system")
                            for m in out))

    def test_zero_or_negative_disables_window(self):
        msgs = self._msgs(30)
        self.assertEqual(len(privacy.minimize_messages(msgs, 0)), 30)
        self.assertEqual(len(privacy.minimize_messages(msgs, -1)), 30)


class ToContentsPrivacyTests(unittest.TestCase):
    """The provider itself must scrub/window — bypass-proof."""

    def _provider(self):
        return GeminiProvider(api_key="K")

    def test_contents_are_scrubbed_and_windowed(self):
        p = self._provider()
        msgs = ([{"role": "user", "content": f"oud bericht {i}"}
                 for i in range(30)]
                + [{"role": "user",
                    "content": r"check C:\Users\marwa\bestand.xlsx"}])
        _c, body = p._to_contents(ProviderRequest(
            model="m", messages=msgs))
        sent = json.dumps(body)
        self.assertNotIn("marwa", sent)
        self.assertNotIn("oud bericht 0\"", sent)  # windowed out
        self.assertIn("[lokaal pad]", sent)
        # window = 12 most recent
        contents = body["contents"]
        self.assertLessEqual(len(contents), 12)

    def test_system_instruction_scrubbed(self):
        p = self._provider()
        _c, body = p._to_contents(ProviderRequest(
            model="m",
            messages=[{"role": "user", "content": "hoi"}],
            system="key AIzaSyD4iE2xVSpkLLOXoyq2jwnuUiTq7bN9eQ"))
        sent = json.dumps(body)
        self.assertNotIn("AIza", sent)


# ---------------------------------------------------------------------
# 3. Budget reservations
# ---------------------------------------------------------------------

class ReservationTests(TempDataDir):
    def test_reserve_success_returns_token(self):
        with budget_cfg():
            ok, reason, token = budget.reserve_request(500)
        self.assertTrue(ok)
        self.assertTrue(token)
        self.assertTrue(budget.reservation_open(token))

    def test_budget_zero_denies_reservation(self):
        with budget_cfg(cloud_monthly_budget_usd=0.0):
            ok, reason, token = budget.reserve_request(100)
        self.assertFalse(ok)
        self.assertIsNone(token)
        self.assertIn("budget", reason.lower())

    def test_daily_limit_counts_pending_reservations(self):
        with budget_cfg(cloud_daily_request_limit=2):
            ok1, _, t1 = budget.reserve_request(10)
            ok2, _, t2 = budget.reserve_request(10)
            ok3, reason3, t3 = budget.reserve_request(10)
        self.assertTrue(ok1 and ok2)
        self.assertFalse(ok3)          # 2 pending == limit reached
        self.assertIsNone(t3)

    def test_month_budget_includes_pending_estimates(self):
        # budget $0.000001 — tiny; any reservation estimate exceeds it
        with budget_cfg(cloud_monthly_budget_usd=0.000001):
            ok, reason, _t = budget.reserve_request(1024)
        self.assertFalse(ok)

    def test_settle_records_usage_once(self):
        with budget_cfg():
            ok, _, token = budget.reserve_request(100)
            self.assertTrue(ok)
            budget.settle_request(token, {"prompt_tokens": 10,
                                          "candidates_tokens": 5})
            # second settle is a no-op — never double-counts
            budget.settle_request(token, {"prompt_tokens": 999})
            s = budget.usage_summary()
        self.assertEqual(s["today_requests"], 1)
        self.assertEqual(s["today_tokens_in"], 10)

    def test_settle_unknown_usage_is_unpriced(self):
        with budget_cfg():
            _ok, _, token = budget.reserve_request(100)
            budget.settle_request(token, None)
            s = budget.usage_summary()
        self.assertEqual(s["today_requests"], 1)
        self.assertEqual(s["month_unpriced_requests"], 1)
        self.assertEqual(s["month_cost_usd"], 0.0)

    def test_release_frees_slot_without_recording(self):
        with budget_cfg(cloud_daily_request_limit=1):
            ok, _, token = budget.reserve_request(10)
            self.assertTrue(ok)
            budget.release_request(token)
            ok2, _, _ = budget.reserve_request(10)
            self.assertTrue(ok2)   # slot was freed
            s = budget.usage_summary()
        self.assertEqual(s["today_requests"], 0)

    def test_unknown_token_is_noop(self):
        budget.settle_request("no-such-token", {"prompt_tokens": 1})
        budget.release_request(None)
        self.assertFalse(budget.reservation_open(None))

    def test_stale_reservation_expires(self):
        with budget_cfg():
            ok, _, token = budget.reserve_request(10)
            self.assertTrue(ok)
            budget._pending[token]["ts"] = 0  # force stale
            self.assertFalse(budget.reservation_open(token))

    def test_concurrent_reserves_never_exceed_limit(self):
        with budget_cfg(cloud_daily_request_limit=5):
            results = []

            def worker():
                results.append(budget.reserve_request(10)[0])

            threads = [threading.Thread(target=worker)
                       for _ in range(20)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(sum(results), 5)   # exactly the limit
        self.assertEqual(len(budget._pending), 5)


# ---------------------------------------------------------------------
# 4. Router + reservation integration
# ---------------------------------------------------------------------

class FakeProvider:
    def __init__(self, script):
        self.script = script
        self.calls = []

    def chat_stream(self, request, cancel_event=None):
        self.calls.append(request)
        for kind, payload in self.script:
            yield (kind, payload)


def _req(consent=True):
    return ProviderRequest(
        model="", messages=[{"role": "user", "content": "hoi"}],
        metadata={"cloud_consent": consent} if consent else {})


def _plan():
    return router.RoutePlan(
        "hybrid_auto",
        router.ProviderTarget("gemini", "gemini-x", "c"),
        fallbacks=[router.ProviderTarget("ollama", "qwen", "l")])


class RouterBudgetTests(TempDataDir):
    def test_reservation_injected_and_settled_with_usage(self):
        gemini = FakeProvider([
            ("chunk", "antwoord"),
            ("done", {"model": "g", "provider": "gemini",
                      "usage": {"promptTokenCount": 10,
                                "candidatesTokenCount": 5,
                                "totalTokenCount": 15}})])
        with budget_cfg():
            events = list(router.stream(
                _plan(), _req(), providers={"gemini": gemini,
                                            "ollama": FakeProvider([])}))
            s = budget.usage_summary()
        self.assertEqual(events[-1][0], "done")
        # reservation key reached the provider
        self.assertIn("budget_reservation",
                      gemini.calls[0].metadata)
        # settled exactly once with real usage
        self.assertEqual(s["today_requests"], 1)
        self.assertEqual(s["today_tokens_in"], 10)
        self.assertFalse(budget._pending)

    def test_terminal_error_settles_unpriced(self):
        gemini = FakeProvider([("error", ProviderError(
            "server", "server fout", retryable=True))])
        # exhaust retries quickly
        with mock.patch.object(router, "BACKOFF_SECONDS",
                               (0.001, 0.001)), budget_cfg():
            events = list(router.stream(
                _plan(), _req(), providers={"gemini": gemini,
                                            "ollama": FakeProvider([])}))
            s = budget.usage_summary()
        # one logical request -> ONE ledger entry, unpriced
        self.assertEqual(s["today_requests"], 1)
        self.assertEqual(s["month_unpriced_requests"], 1)
        self.assertFalse(budget._pending)

    def test_retries_share_single_reservation(self):
        calls = []

        class CountingProvider:
            def chat_stream(self, request, cancel_event=None):
                calls.append(request.metadata.get(
                    "budget_reservation"))
                yield ("error", ProviderError(
                    "rate_limit", "limiet", retryable=True))

        ollama = FakeProvider([("chunk", "lokaal"),
                               ("done", {"model": "q"})])
        with mock.patch.object(router, "BACKOFF_SECONDS",
                               (0.001, 0.001)), budget_cfg():
            events = list(router.stream(
                _plan(), _req(),
                providers={"gemini": CountingProvider(),
                           "ollama": ollama}))
            s = budget.usage_summary()
        # 3 cloud attempts, ONE reservation token, ONE ledger request
        self.assertEqual(len(set(calls)), 1)
        self.assertEqual(s["today_requests"], 1)

    def test_reserve_denied_blocks_before_provider(self):
        gemini = FakeProvider([("chunk", "x"), ("done", {})])
        with budget_cfg(cloud_monthly_budget_usd=0.0):
            events = list(router.stream(
                _plan(), _req(), providers={"gemini": gemini,
                                            "ollama": FakeProvider([])}))
        self.assertEqual(len(gemini.calls), 0)   # never invoked
        self.assertEqual(events[0][1].category, "budget_exceeded")

    def test_local_only_never_reserves(self):
        ollama = FakeProvider([("chunk", "lokaal"),
                               ("done", {"model": "q"})])
        plan = router.RoutePlan(
            "local_only", router.ProviderTarget("ollama", "q", "r"))
        with budget_cfg():
            list(router.stream(plan, _req(),
                               providers={"ollama": ollama}))
            s = budget.usage_summary()
        self.assertEqual(s["today_requests"], 0)
        self.assertFalse(budget._pending)


# ---------------------------------------------------------------------
# 5. Gemini provider reservation path
# ---------------------------------------------------------------------

class FakeResp:
    def __init__(self, lines):
        self._lines = lines

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        return iter(self._lines)

    def close(self):
        pass


def gemini_provider(lines=None, raise_exc=None):
    def opener(req, timeout=None):
        if raise_exc is not None:
            raise raise_exc
        return FakeResp(lines if lines is not None else
                        [b'data: {"candidates":[{"content":{"parts":'
                        b'[{"text":"ok"}]}}],"usageMetadata":'
                        b'{"promptTokenCount":3,"candidatesTokenCount":1,'
                        b'"totalTokenCount":4}}\n\n',
                        b"data: [DONE]\n\n"])
    return GeminiProvider(api_key="K", opener=opener)


def gemini_req(**meta):
    base = {"cloud_consent": True}
    base.update(meta)
    return ProviderRequest(
        model="gemini-test",
        messages=[{"role": "user", "content": "hoi"}],
        metadata=base)


class GeminiReservationTests(TempDataDir):
    def _cfg(self):
        return mock.patch.multiple(
            "core.ai_providers.gemini",
            _ai=mock.DEFAULT)  # placeholder, replaced below

    def test_valid_reservation_skips_check_request(self):
        p = gemini_provider()
        cfg = ai_cfg()
        with budget_cfg(), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value=cfg["ai"]), \
             mock.patch.object(budget, "check_request",
                               side_effect=AssertionError(
                                   "check_request must not run")):
            ok, _, token = budget.reserve_request(100)
            self.assertTrue(ok)
            req = gemini_req(budget_reservation=token)
            events = list(p.chat_stream(req))
        self.assertEqual(events[-1][0], "done")
        # router would settle; here reservation stays pending for it
        self.assertTrue(budget.reservation_open(token))

    def test_invalid_reservation_blocked(self):
        p = gemini_provider()
        cfg = ai_cfg()
        with budget_cfg(), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value=cfg["ai"]):
            events = list(p.chat_stream(
                gemini_req(budget_reservation="bogus-token")))
        self.assertEqual(events[0][1].category, "budget_exceeded")

    def test_consent_error_releases_reservation(self):
        p = gemini_provider()
        cfg = ai_cfg()
        with budget_cfg(), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value=cfg["ai"]):
            ok, _, token = budget.reserve_request(100)
            req = ProviderRequest(
                model="gemini-test",
                messages=[{"role": "user", "content": "hoi"}],
                metadata={"budget_reservation": token})  # NO consent
            events = list(p.chat_stream(req))
        self.assertEqual(events[0][1].category, "consent_required")
        self.assertFalse(budget.reservation_open(token))

    def test_http_error_with_reservation_leaves_pending(self):
        # server responded -> router owns settle; provider must NOT
        # release (request was sent)
        err = urllib.error.HTTPError("u", 503, "x", {}, None)
        p = gemini_provider(raise_exc=err)
        cfg = ai_cfg()
        with budget_cfg(), \
             mock.patch("core.ai_providers.gemini._ai",
                        return_value=cfg["ai"]):
            ok, _, token = budget.reserve_request(100)
            events = list(p.chat_stream(
                gemini_req(budget_reservation=token)))
        self.assertEqual(events[0][1].category, "server")
        self.assertTrue(budget.reservation_open(token))


# ---------------------------------------------------------------------
# 6. Diagnostics & logging hygiene
# ---------------------------------------------------------------------

class DiagnosticsHygieneTests(unittest.TestCase):
    def test_http_error_mapping_has_no_content(self):
        for code in (400, 401, 403, 429, 500, 503):
            err = urllib.error.HTTPError("u", code, "x", {}, None)
            mapped = GeminiProvider._map_http_error(err)
            text = str(mapped) + mapped.message
            self.assertNotIn("prompt", text.lower())
            self.assertNotIn("AIza", text)
            self.assertNotIn("C:\\", text)

    def test_router_diagnostics_contain_no_content(self):
        plan = router.plan_request(
            message="GEHEIME-BERICHT-INHOUD-123",
            config=ai_cfg(provider_mode="local_only"),
            metadata={})
        # patch local router to avoid ollama call
        with mock.patch("core.ai_model_router.route",
                        return_value=mock.Mock(
                            model="m", reason="configured_mode",
                            error=None)):
            plan = router.plan_request(
                message="GEHEIME-BERICHT-INHOUD-123",
                config=ai_cfg(provider_mode="local_only"),
                metadata={})
        blob = repr(plan.diagnostics)
        self.assertNotIn("GEHEIME", blob)

    def test_error_categories_are_fixed_vocabulary(self):
        for cat in router.NEVER_FALLBACK | router.RETRYABLE | {
                "consent_required", "budget_exceeded", "unavailable",
                "invalid_response", "user_cancel", "quota", "auth"}:
            self.assertIn(cat, router_mod_categories())


def router_mod_categories():
    from core.ai_providers.base import ERROR_CATEGORIES
    return ERROR_CATEGORIES


if __name__ == "__main__":
    unittest.main(verbosity=2)
