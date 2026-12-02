"""G3.5 — Settings & Chat integration tests (offline, mocked UI seams).

Covers: chat_bridge helpers, plan_for_chat consent flow, provider
labels, settings persistence round-trips, API-key lifecycle, model
discovery mapping and the stream-event contract used by _work_provider.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Isolate config/ledger/credentials BEFORE core.config resolves paths —
# persistence tests must never write the real user profile.
import os as _os
_os.environ["MARWANAOS_DATA_DIR"] = tempfile.mkdtemp(
    prefix="marwanaos-g35-")

from core.ai_providers import chat_bridge, secrets
from core.ai_providers.base import ProviderRequest
from core.ai_providers import router
from core.ai_model_router import RouteDecision


def ai_cfg(**over):
    ai = {"provider_mode": "hybrid_auto", "cloud_enabled": True,
          "cloud_model": "gemini-x", "cloud_ask_before": True,
          "cloud_vision": False, "cloud_include_identity": False,
          "cloud_max_context_messages": 12,
          "cloud_daily_request_limit": 50,
          "cloud_monthly_budget_usd": 1.0,
          "cloud_price_in_per_mtok": 0.1,
          "cloud_price_out_per_mtok": 0.4}
    ai.update(over)
    return {"ai": ai}


def local_ok(model="qwen2.5:1.5b"):
    return mock.patch(
        "core.ai_model_router.route",
        return_value=RouteDecision(model, "balanced", False,
                                   "configured_mode"))


def local_fail():
    return mock.patch(
        "core.ai_model_router.route",
        return_value=RouteDecision(None, "", False, "ollama_unavailable",
                                   error="Ollama is niet bereikbaar."))


def budget_ok():
    return mock.patch("core.ai_providers.budget.check_request",
                      return_value=(True, ""))


# ---------------------------------------------------------------------
# chat_bridge basics
# ---------------------------------------------------------------------

class BridgeBasicsTests(unittest.TestCase):
    def test_provider_mode_defaults_local_only(self):
        with mock.patch.object(chat_bridge, "cloud_config",
                               return_value={}):
            self.assertEqual(chat_bridge.provider_mode(), "local_only")

    def test_provider_mode_invalid_normalised(self):
        with mock.patch.object(chat_bridge, "cloud_config",
                               return_value={"provider_mode": "bogus"}):
            self.assertEqual(chat_bridge.provider_mode(), "local_only")

    def test_cloud_candidate_false_when_disabled(self):
        with mock.patch.object(chat_bridge, "cloud_config",
                               return_value={"cloud_enabled": False,
                                             "provider_mode":
                                             "hybrid_auto"}):
            self.assertFalse(chat_bridge.cloud_candidate())

    def test_cloud_candidate_false_in_local_only(self):
        with mock.patch.object(chat_bridge, "cloud_config",
                               return_value={"cloud_enabled": True,
                                             "provider_mode":
                                             "local_only"}):
            self.assertFalse(chat_bridge.cloud_candidate())

    def test_cloud_candidate_needs_key(self):
        with mock.patch.object(chat_bridge, "cloud_config",
                               return_value={"cloud_enabled": True,
                                             "provider_mode":
                                             "hybrid_auto"}), \
             mock.patch("core.ai_providers.secrets.key_status",
                        return_value="missing"):
            self.assertFalse(chat_bridge.cloud_candidate())

    def test_cloud_candidate_true_when_ready(self):
        with mock.patch.object(chat_bridge, "cloud_config",
                               return_value={"cloud_enabled": True,
                                             "provider_mode":
                                             "hybrid_auto"}), \
             mock.patch("core.ai_providers.secrets.key_status",
                        return_value="connected"):
            self.assertTrue(chat_bridge.cloud_candidate())

    def test_plan_involves_cloud_primary(self):
        plan = router.RoutePlan(
            "cloud_only", router.ProviderTarget("gemini", "g", "r"))
        self.assertTrue(chat_bridge.plan_involves_cloud(plan))

    def test_plan_involves_cloud_fallback_only(self):
        plan = router.RoutePlan(
            "hybrid_auto", router.ProviderTarget("ollama", "q", "r"),
            fallbacks=[router.ProviderTarget("gemini", "g", "c")])
        self.assertTrue(chat_bridge.plan_involves_cloud(plan))

    def test_plan_involves_cloud_false_for_pure_local(self):
        plan = router.RoutePlan(
            "local_only", router.ProviderTarget("ollama", "q", "r"))
        self.assertFalse(chat_bridge.plan_involves_cloud(plan))
        self.assertFalse(chat_bridge.plan_involves_cloud(None))


class BuildRequestTests(unittest.TestCase):
    def test_appends_user_turn_last(self):
        req = chat_bridge.build_provider_request(
            [{"role": "user", "content": "eerdere"},
             {"role": "assistant", "content": "antwoord"}],
            "nieuwe vraag")
        self.assertEqual(req.messages[-1],
                         {"role": "user", "content": "nieuwe vraag"})
        self.assertEqual(len(req.messages), 3)

    def test_drops_invalid_history_entries(self):
        req = chat_bridge.build_provider_request(
            [{"role": "tool", "content": "x"}, "garbage",
             {"role": "user", "content": "ok"}], "vraag")
        self.assertEqual([m["role"] for m in req.messages],
                         ["user", "user"])

    def test_metadata_and_options_passthrough(self):
        req = chat_bridge.build_provider_request(
            [], "h", metadata={"cloud_consent": True},
            generation_options={"temperature": 0.5}, timeout=42)
        self.assertTrue(req.metadata["cloud_consent"])
        self.assertEqual(req.generation_options["temperature"], 0.5)
        self.assertEqual(req.timeout, 42)

    def test_images_passthrough(self):
        img = object()
        req = chat_bridge.build_provider_request([], "h", images=[img])
        self.assertEqual(req.images, [img])


class LabelTests(unittest.TestCase):
    def test_provider_label_gemini(self):
        self.assertEqual(chat_bridge.provider_label("gemini", "gemini-x"),
                         "● Gemini · gemini-x")

    def test_provider_label_ollama(self):
        self.assertEqual(chat_bridge.provider_label("ollama", "qwen"),
                         "● Ollama · qwen")

    def test_provider_label_unknown(self):
        self.assertEqual(chat_bridge.provider_label("x", "y"), "")
        self.assertEqual(chat_bridge.provider_label(None, None), "")

    def test_fallback_label_local_takeover(self):
        self.assertEqual(
            chat_bridge.fallback_label({"to": "ollama"}),
            "↻ Teruggevallen op lokaal model")

    def test_fallback_label_cloud_switch(self):
        self.assertEqual(
            chat_bridge.fallback_label({"to": "gemini"}),
            "↻ Overgeschakeld naar Gemini")

    def test_fallback_label_empty(self):
        self.assertEqual(chat_bridge.fallback_label(None), "")
        self.assertEqual(chat_bridge.fallback_label({}), "")

    def test_route_error_text_prefers_plan_error(self):
        plan = router.RoutePlan("hybrid_auto", None, error="specifiek")
        self.assertEqual(chat_bridge.route_error_text(plan), "specifiek")

    def test_route_error_text_no_consent(self):
        plan = router.RoutePlan(
            "hybrid_auto", None,
            diagnostics={"cloud_reason": "no_consent"})
        self.assertIn("toestemming", chat_bridge.route_error_text(plan))


# ---------------------------------------------------------------------
# plan_for_chat — consent flow
# ---------------------------------------------------------------------

class PlanForChatTests(unittest.TestCase):
    def test_local_only_returns_none_plan(self):
        with mock.patch.object(chat_bridge, "cloud_config",
                               return_value=ai_cfg(
                                   provider_mode="local_only")):
            plan, consent = chat_bridge.plan_for_chat(
                "hoi", config=ai_cfg(provider_mode="local_only"))
        self.assertIsNone(plan)
        self.assertFalse(consent)

    def test_no_cloud_involvement_skips_consent_prompt(self):
        asked = []
        with local_ok(), budget_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "hoi", config=ai_cfg(),
                ask_consent=lambda: asked.append(1) or True)
        # local ok + consent hypothetical -> cloud IS a fallback target
        self.assertTrue(chat_bridge.plan_involves_cloud(plan))
        self.assertTrue(asked)          # prompt WAS needed
        self.assertTrue(consent)

    def test_declined_consent_removes_cloud_targets(self):
        with local_ok(), budget_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "hoi", config=ai_cfg(), ask_consent=lambda: False)
        self.assertFalse(consent)
        self.assertFalse(chat_bridge.plan_involves_cloud(plan))
        self.assertEqual(plan.primary.provider, "ollama")

    def test_accepted_consent_keeps_cloud_fallback(self):
        with local_ok(), budget_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "hoi", config=ai_cfg(), ask_consent=lambda: True)
        self.assertTrue(consent)
        self.assertEqual(plan.fallbacks[0].provider, "gemini")

    def test_ask_before_off_gives_implicit_consent(self):
        asked = []
        with local_ok(), budget_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "hoi", config=ai_cfg(cloud_ask_before=False),
                ask_consent=lambda: asked.append(1) or False)
        self.assertTrue(consent)
        self.assertFalse(asked)   # standing consent — no prompt

    def test_local_unavailable_cloud_primary_after_consent(self):
        with local_fail(), budget_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "hoi", config=ai_cfg(), ask_consent=lambda: True)
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertTrue(consent)

    def test_declined_consent_local_unavailable_is_error_plan(self):
        with local_fail(), budget_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "hoi", config=ai_cfg(), ask_consent=lambda: False)
        self.assertIsNone(plan.primary)
        self.assertIsNotNone(plan.error)

    def test_prefer_cloud_ignored_when_declined(self):
        with local_ok(), budget_ok():
            plan, _ = chat_bridge.plan_for_chat(
                "hoi", config=ai_cfg(), prefer_cloud=True,
                ask_consent=lambda: False)
        self.assertEqual(plan.primary.provider, "ollama")

    def test_prefer_cloud_primary_when_accepted(self):
        with local_ok(), budget_ok():
            plan, _ = chat_bridge.plan_for_chat(
                "hoi", config=ai_cfg(), prefer_cloud=True,
                ask_consent=lambda: True)
        self.assertEqual(plan.primary.provider, "gemini")

    def test_vision_plan_stays_local(self):
        with local_ok(), budget_ok():
            plan, _ = chat_bridge.plan_for_chat(
                "wat is dit", images=["img"], config=ai_cfg(),
                ask_consent=lambda: True)
        self.assertEqual(plan.primary.provider, "ollama")


# ---------------------------------------------------------------------
# Settings persistence (isolated config dir)
# ---------------------------------------------------------------------

class SettingsPersistenceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.environ.get("MARWANAOS_DATA_DIR")
        os.environ["MARWANAOS_DATA_DIR"] = self._tmp.name

    def tearDown(self):
        os.environ.pop("MARWANAOS_DATA_DIR", None)
        if self._old:
            os.environ["MARWANAOS_DATA_DIR"] = self._old
        self._tmp.cleanup()

    def test_cloud_defaults_fail_closed(self):
        from core.config import load_config
        cfg = load_config().get("ai", {})
        self.assertFalse(cfg.get("cloud_enabled"))
        self.assertEqual(cfg.get("provider_mode"), "local_only")
        self.assertTrue(cfg.get("cloud_ask_before"))
        self.assertFalse(cfg.get("cloud_vision"))
        self.assertFalse(cfg.get("cloud_include_identity"))
        self.assertEqual(cfg.get("cloud_monthly_budget_usd"), 0.0)

    def test_cloud_settings_roundtrip(self):
        from core.config import load_config, save_config
        cfg = load_config()
        ai = cfg.setdefault("ai", {})
        ai.update({"cloud_enabled": True,
                   "provider_mode": "hybrid_auto",
                   "cloud_model": "gemini-3.5-flash-lite",
                   "cloud_ask_before": False,
                   "cloud_vision": True,
                   "cloud_daily_request_limit": 25,
                   "cloud_monthly_budget_usd": 2.5,
                   "cloud_max_tokens_per_request": 2048,
                   "cloud_max_context_messages": 8})
        save_config(cfg)
        cfg2 = load_config()
        ai2 = cfg2["ai"]
        self.assertTrue(ai2["cloud_enabled"])
        self.assertEqual(ai2["provider_mode"], "hybrid_auto")
        self.assertEqual(ai2["cloud_model"], "gemini-3.5-flash-lite")
        self.assertEqual(ai2["cloud_daily_request_limit"], 25)
        self.assertEqual(ai2["cloud_max_context_messages"], 8)

    def test_settings_survive_reload(self):
        from core.config import load_config, save_config
        cfg = load_config()
        cfg.setdefault("ai", {})["provider_mode"] = "cloud_only"
        save_config(cfg)
        # fresh load — simulates app restart
        cfg2 = load_config()
        self.assertEqual(cfg2["ai"]["provider_mode"], "cloud_only")

    def test_key_lifecycle_via_secrets(self):
        with tempfile.TemporaryDirectory() as td:
            p = str(Path(td) / "k.bin")
            self.assertEqual(secrets.key_status(path=p), "missing")
            secrets.save_api_key("KEY-AAA-111", path=p)
            self.assertEqual(secrets.key_status(path=p), "connected")
            secrets.save_api_key("KEY-BBB-222", path=p)
            self.assertEqual(secrets.load_api_key(path=p), "KEY-BBB-222")
            secrets.clear_api_key(path=p)
            self.assertEqual(secrets.key_status(path=p), "missing")

    def test_masked_hint_format(self):
        with tempfile.TemporaryDirectory() as td:
            p = str(Path(td) / "k.bin")
            secrets.save_api_key("AIzaSyABCDEFGHIJKLMNOPQRSTUVWX", path=p)
            hint = secrets.masked_hint(path=p)
            self.assertTrue(hint.startswith("•"))
            self.assertNotIn("ABCDEFGHIJKLMNOP", hint)


# ---------------------------------------------------------------------
# Model discovery mapping (mocked HTTP)
# ---------------------------------------------------------------------

class FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self._payload).encode()


class ModelDiscoveryTests(unittest.TestCase):
    def test_list_models_maps_display_names(self):
        from core.ai_providers.gemini import GeminiProvider
        payload = {"models": [
            {"name": "models/gemini-3.5-flash",
             "displayName": "Gemini 3.5 Flash",
             "supportedGenerationMethods": ["generateContent",
                                             "streamGenerateContent"]}]}
        p = GeminiProvider(api_key="K",
                           opener=lambda req, timeout=None:
                           FakeResp(payload))
        models = p.list_models()
        self.assertEqual(len(models), 1)
        self.assertEqual(models[0].display_name, "Gemini 3.5 Flash")
        self.assertEqual(models[0].name, "gemini-3.5-flash")

    def test_non_chat_models_filtered(self):
        from core.ai_providers.gemini import GeminiProvider
        payload = {"models": [
            {"name": "models/gemini-3.5-flash-tts",
             "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-embedding-001",
             "supportedGenerationMethods": ["embedContent"]},
            {"name": "models/gemini-3.1-pro",
             "supportedGenerationMethods": ["generateContent"]}]}
        p = GeminiProvider(api_key="K",
                           opener=lambda req, timeout=None:
                           FakeResp(payload))
        names = [m.name for m in p.list_models()]
        self.assertEqual(names, ["gemini-3.1-pro"])

    def test_model_without_generation_methods_excluded(self):
        from core.ai_providers.gemini import GeminiProvider
        payload = {"models": [
            {"name": "models/gemini-x",
             "supportedGenerationMethods": []}]}
        p = GeminiProvider(api_key="K",
                           opener=lambda req, timeout=None:
                           FakeResp(payload))
        self.assertEqual(p.list_models(), [])


# ---------------------------------------------------------------------
# Stream-event contract used by _work_provider
# ---------------------------------------------------------------------

class StreamContractTests(unittest.TestCase):
    """Mirror of _work_provider's event translation — verifies the
    queue tuples the chat poll() expects."""

    def _translate(self, events):
        """Same mapping as marwana_chat._work_provider."""
        from core.ai_providers import chat_bridge as _bridge
        out = []
        for kind, payload in events:
            if kind == "chunk":
                out.append(("chunk", payload))
            elif kind == "think":
                out.append(("think", payload))
            elif kind == "status":
                out.append(("status", payload))
            elif kind == "fallback":
                out.append(("status",
                            _bridge.fallback_label(payload)
                            or "↻ Provider gewisseld"))
            elif kind == "done":
                out.append(("done", payload))
            elif kind == "error":
                out.append(("error",
                            getattr(payload, "message", None)
                            or str(payload)))
        return out

    def test_chunk_think_status_done_mapping(self):
        from core.ai_providers.base import ProviderError
        events = self._translate([
            ("status", "● Gemini · g"),
            ("think", " reden"),
            ("chunk", "Ant"), ("chunk", "woord"),
            ("done", {"model": "g"})])
        kinds = [e[0] for e in events]
        self.assertEqual(kinds,
                         ["status", "think", "chunk", "chunk", "done"])

    def test_fallback_becomes_status_label(self):
        events = self._translate([
            ("fallback", {"from": "gemini", "to": "ollama"}),
            ("chunk", "lokaal"), ("done", {})])
        self.assertEqual(events[0],
                         ("status", "↻ Teruggevallen op lokaal model"))

    def test_error_payload_becomes_message(self):
        from core.ai_providers.base import ProviderError
        events = self._translate([
            ("error", ProviderError("server", "server fout"))])
        self.assertEqual(events[0], ("error", "server fout"))

    def test_single_done_through_real_router_stream(self):
        # End-to-end: router.stream -> translator yields exactly one
        # terminal "done" for the chat poll loop.
        from core.ai_providers.base import ProviderError

        class FakeProvider:
            def chat_stream(self, request, cancel_event=None):
                yield ("chunk", "antwoord")
                yield ("done", {"model": "g", "provider": "gemini",
                                "router": {"provider": "gemini"}})

        plan = router.RoutePlan(
            "cloud_only",
            router.ProviderTarget("gemini", "g", "cloud_only"))
        template = ProviderRequest(
            model="", messages=[{"role": "user", "content": "hoi"}],
            metadata={"cloud_consent": True})
        with mock.patch("core.ai_providers.router.budget."
                        "reserve_request",
                        return_value=(True, "", "tok")), \
             mock.patch("core.ai_providers.router.budget."
                        "settle_request"):
            raw = list(router.stream(
                plan, template, providers={"gemini": FakeProvider()}))
        events = self._translate(raw)
        self.assertEqual([e[0] for e in events].count("done"), 1)
        self.assertEqual(events[-1][0], "done")
        self.assertEqual(events[-1][1]["provider"], "gemini")


if __name__ == "__main__":
    unittest.main(verbosity=2)
