"""G3.3 — provider router & fallback tests (fully mocked, no network).

Fake providers replay scripted event lists; ``ai_model_router.route``
and ``budget.check_request`` are monkeypatched. Backoff sleeps are
patched to ~0 so retry tests stay fast.
"""
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.ai_model_router import RouteDecision
from core.ai_providers import budget
from core.ai_providers.base import (
    ProviderError, ProviderRequest,
)
from core.ai_providers import router


def ai_cfg(**over):
    ai = {
        "provider_mode": "hybrid_auto",
        "cloud_enabled": True,
        "cloud_model": "gemini-test",
        "cloud_ask_before": True,
        "cloud_vision": False,
        "cloud_max_tokens_per_request": 1024,
        "cloud_daily_request_limit": 50,
        "cloud_monthly_budget_usd": 1.0,
    }
    ai.update(over)
    return {"ai": ai}


def local_ok(model="qwen2.5:1.5b"):
    return mock.patch(
        "core.ai_model_router.route",
        return_value=RouteDecision(model, "balanced", False,
                                   "configured_mode"))


def local_fail(reason="ollama_unavailable",
               error="Ollama is niet bereikbaar."):
    return mock.patch(
        "core.ai_model_router.route",
        return_value=RouteDecision(None, "", False, reason, error=error))


def budget_ok():
    return mock.patch.object(budget, "check_request",
                             return_value=(True, ""))


def budget_fail():
    return mock.patch.object(budget, "check_request",
                             return_value=(False, "limiet"))


def req(consent=True, **kw):
    meta = {"cloud_consent": consent} if consent else {}
    base = {"model": "", "messages": [
        {"role": "user", "content": "Wat is 2+2?"}],
        "metadata": meta}
    base.update(kw)
    return ProviderRequest(**base)


class FakeProvider:
    """Replays scripted event lists; records requests.

    ``script`` may be:
      * a flat list of (kind, payload) events — replayed every call, or
      * a list of such lists — consumed one per call (last repeats).
    """

    def __init__(self, script):
        self.calls = []
        if callable(script):
            self._callable = script
            self._scripts = None
        elif script and all(isinstance(s, list) for s in script):
            self._callable = None
            self._scripts = list(script)
        else:
            self._callable = None
            self._scripts = [list(script)]

    def chat_stream(self, request, cancel_event=None):
        self.calls.append(request)
        if self._callable is not None:
            script = self._callable(request, cancel_event)
        else:
            script = self._scripts.pop(0) if len(self._scripts) > 1 \
                else self._scripts[0]
        for kind, payload in script:
            if cancel_event is not None and cancel_event.is_set() \
                    and kind != "error":
                yield ("error", ProviderError(
                    "user_cancel", "Verzoek geannuleerd."))
                return
            yield (kind, payload)


def P(*events):
    return list(events)


def done(model="m"):
    return ("done", {"model": model, "provider": "fake"})


def err(cat, msg="fout", retryable=False):
    return ("error", ProviderError(cat, msg, retryable=retryable))


NO_SLEEP = mock.patch.object(router, "BACKOFF_SECONDS",
                             (0.001, 0.001))


def fake_budget():
    """Patch budget reservation/settle so stream() tests stay offline.

    Returns (reserve_mock, settle_mock, release_mock).
    """
    reserve = mock.patch.object(
        router.budget, "reserve_request",
        return_value=(True, "", "res-test-1"))
    settle = mock.patch.object(router.budget, "settle_request")
    release = mock.patch.object(router.budget, "release_request")
    return reserve, settle, release


class _BudgetPatch:
    """ unittest mixin: start budget patches in setUp. """
    def setUp(self):
        self._bp = fake_budget()
        self.reserve_mock = self._bp[0].start()
        self.settle_mock = self._bp[1].start()
        self.release_mock = self._bp[2].start()
        self.addCleanup(mock.patch.stopall)


# ---------------------------------------------------------------------
# plan_request — modes & gates
# ---------------------------------------------------------------------

class PlanModeTests(unittest.TestCase):
    def test_local_only_always_ollama(self):
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="hallo", config=ai_cfg(provider_mode="local_only"),
                metadata={"cloud_consent": True})
        self.assertEqual(plan.primary.provider, "ollama")
        self.assertEqual(plan.fallbacks, [])
        self.assertEqual(plan.mode, "local_only")

    def test_local_only_never_cloud_even_with_consent(self):
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="hallo", config=ai_cfg(
                    provider_mode="local_only", cloud_enabled=True),
                metadata={"cloud_consent": True}, prefer_cloud=True)
        self.assertEqual(plan.primary.provider, "ollama")
        self.assertEqual(plan.fallbacks, [])

    def test_cloud_only_always_gemini_no_fallback(self):
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="hallo",
                config=ai_cfg(provider_mode="cloud_only",
                              cloud_enabled=False),  # gate ignored at plan
                metadata={})
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertEqual(plan.fallbacks, [])
        self.assertEqual(plan.mode, "cloud_only")

    def test_invalid_mode_falls_back_to_local_only(self):
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="hallo", mode="turbo",
                config=ai_cfg(provider_mode="local_only"))
        self.assertEqual(plan.mode, "local_only")
        self.assertEqual(plan.primary.provider, "ollama")


class PlanHybridTests(unittest.TestCase):
    def test_hybrid_default_local_no_consent_no_fallback(self):
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="hallo", config=ai_cfg(), metadata={})
        self.assertEqual(plan.primary.provider, "ollama")
        self.assertEqual(plan.fallbacks, [])
        self.assertEqual(plan.diagnostics["cloud_reason"], "no_consent")

    def test_hybrid_local_primary_cloud_fallback_with_consent(self):
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="hallo", config=ai_cfg(),
                metadata={"cloud_consent": True})
        self.assertEqual(plan.primary.provider, "ollama")
        self.assertEqual(len(plan.fallbacks), 1)
        self.assertEqual(plan.fallbacks[0].provider, "gemini")
        self.assertEqual(plan.fallbacks[0].model, "gemini-test")

    def test_hybrid_local_unavailable_routes_cloud(self):
        with local_fail(), budget_ok():
            plan = router.plan_request(
                message="hallo", config=ai_cfg(),
                metadata={"cloud_consent": True})
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertEqual(plan.fallbacks, [])
        self.assertIn("local_unavailable",
                      plan.diagnostics["route_reason"])

    def test_hybrid_prefer_cloud_primary_with_local_fallback(self):
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="hallo", config=ai_cfg(),
                metadata={"cloud_consent": True}, prefer_cloud=True)
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertEqual(plan.fallbacks[0].provider, "ollama")
        self.assertTrue(plan.diagnostics["route_reason"].startswith(
            "user_preference_cloud"))

    def test_hybrid_no_provider_is_error_plan(self):
        with local_fail(), budget_fail():
            plan = router.plan_request(
                message="hallo", config=ai_cfg(),
                metadata={"cloud_consent": True})
        self.assertIsNone(plan.primary)
        self.assertIsNotNone(plan.error)

    def test_vision_stays_local_by_default(self):
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="wat is dit", images=["img"], config=ai_cfg(),
                metadata={"cloud_consent": True})
        self.assertEqual(plan.primary.provider, "ollama")
        self.assertTrue(plan.diagnostics["vision"])

    def test_vision_cloud_only_when_enabled_and_local_missing(self):
        with local_fail(), budget_ok():
            plan = router.plan_request(
                message="wat is dit", images=["img"],
                config=ai_cfg(cloud_vision=True,
                              cloud_model="gemini-2.5-flash"),
                metadata={"cloud_consent": True})
        self.assertEqual(plan.primary.provider, "gemini")

    def test_vision_cloud_blocked_when_cloud_vision_off(self):
        with local_fail(), budget_ok():
            plan = router.plan_request(
                message="wat is dit", images=["img"], config=ai_cfg(),
                metadata={"cloud_consent": True})
        self.assertIsNone(plan.primary)  # local gone, cloud vision off

    def test_budget_failure_excludes_cloud_target(self):
        with local_ok(), budget_fail():
            plan = router.plan_request(
                message="hallo", config=ai_cfg(),
                metadata={"cloud_consent": True})
        self.assertEqual(plan.primary.provider, "ollama")
        self.assertEqual(plan.fallbacks, [])
        self.assertEqual(plan.diagnostics["cloud_reason"],
                         "budget_or_limit")

    def test_missing_cloud_model_excludes_cloud(self):
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="hallo", config=ai_cfg(cloud_model=""),
                metadata={"cloud_consent": True})
        self.assertEqual(plan.fallbacks, [])
        self.assertEqual(plan.diagnostics["cloud_reason"],
                         "no_cloud_model")

    def test_diagnostics_are_metadata_only(self):
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="geheime vraag xyz", config=ai_cfg(),
                metadata={"cloud_consent": True})
        blob = repr(plan.diagnostics)
        self.assertNotIn("geheime", blob)
        self.assertIn("mode", plan.diagnostics)
        self.assertIn("consent", plan.diagnostics)


# ---------------------------------------------------------------------
# stream — happy path & diagnostics
# ---------------------------------------------------------------------

class StreamHappyTests(_BudgetPatch, unittest.TestCase):
    def _providers(self, **kw):
        return {k: v for k, v in kw.items()}

    def test_single_done_with_router_diagnostics(self):
        ollama = FakeProvider(P(("chunk", "Hallo "), ("chunk", "wereld"),
                                done("qwen")))
        plan = router.RoutePlan(
            "local_only",
            router.ProviderTarget("ollama", "qwen", "local_configured"))
        events = list(router.stream(plan, req(),
                                     providers={"ollama": ollama}))
        kinds = [e[0] for e in events]
        self.assertEqual(kinds.count("done"), 1)
        self.assertEqual(kinds[-1], "done")
        text = "".join(e[1] for e in events if e[0] == "chunk")
        self.assertEqual(text, "Hallo wereld")
        r = events[-1][1]["router"]
        self.assertEqual(r["provider"], "ollama")
        self.assertEqual(r["fallback"], False)
        self.assertIn("elapsed_s", r)

    def test_think_and_status_events_pass_through(self):
        ollama = FakeProvider(P(("think", " reden"), ("status", "Bezig"),
                                ("chunk", "ok"), done()))
        plan = router.RoutePlan(
            "local_only",
            router.ProviderTarget("ollama", "m", "r"))
        events = list(router.stream(plan, req(),
                                     providers={"ollama": ollama}))
        kinds = [e[0] for e in events]
        self.assertIn("think", kinds)
        self.assertIn("status", kinds)

    def test_request_template_preserves_context_on_fallback(self):
        ollama = FakeProvider(P(err("invalid_response"),))
        gemini = FakeProvider(P(("chunk", "cloud-antwoord"), done("g")))
        plan = router.RoutePlan(
            "hybrid_auto",
            router.ProviderTarget("ollama", "qwen", "local_default"),
            fallbacks=[router.ProviderTarget("gemini", "gemini-x", "c")])
        template = req()
        template.messages.append({"role": "assistant",
                                  "content": "eerdere vraag"})
        template.messages.append({"role": "user", "content": "vervolg"})
        events = list(router.stream(plan, template,
                                     providers={"ollama": ollama,
                                                "gemini": gemini}))
        # fallback went to gemini with the SAME message list
        self.assertEqual(len(gemini.calls), 1)
        self.assertEqual(gemini.calls[0].messages, template.messages)
        self.assertEqual(gemini.calls[0].model, "gemini-x")
        self.assertEqual(gemini.calls[0].metadata.get("cloud_consent"),
                         True)
        # router injects its budget reservation for the cloud attempt
        self.assertEqual(gemini.calls[0].metadata.get(
            "budget_reservation"), "res-test-1")
        self.assertEqual(events[-1][0], "done")


# ---------------------------------------------------------------------
# stream — retries & fallback matrix
# ---------------------------------------------------------------------

class StreamFallbackTests(_BudgetPatch, unittest.TestCase):
    def _hybrid_plan(self):
        return router.RoutePlan(
            "hybrid_auto",
            router.ProviderTarget("ollama", "qwen", "local_default"),
            fallbacks=[router.ProviderTarget("gemini", "gemini-x", "c")])

    def _cloud_plan(self):
        return router.RoutePlan(
            "hybrid_auto",
            router.ProviderTarget("gemini", "gemini-x", "c"),
            fallbacks=[router.ProviderTarget("ollama", "qwen", "l")])

    def test_gemini_429_retries_then_succeeds(self):
        gemini = FakeProvider([
            P(err("rate_limit", retryable=True)),
            P(err("rate_limit", retryable=True)),
            P(("chunk", "ok"), done("g"))])
        ollama = FakeProvider(P(("chunk", "lokaal"), done()))
        plan = self._cloud_plan()
        with NO_SLEEP:
            events = list(router.stream(
                plan, req(), providers={"gemini": gemini,
                                        "ollama": ollama}))
        self.assertEqual(len(gemini.calls), 3)   # 1 + 2 retries
        self.assertEqual(len(ollama.calls), 0)   # no fallback needed
        self.assertEqual(events[-1][0], "done")
        self.assertEqual(events[-1][1]["router"]["retries"], 2)

    def test_gemini_429_exhausted_falls_back_to_ollama(self):
        gemini = FakeProvider([
            P(err("rate_limit", retryable=True)),
            P(err("rate_limit", retryable=True)),
            P(err("rate_limit", retryable=True)),
            P(err("rate_limit", retryable=True))])
        ollama = FakeProvider(P(("chunk", "lokaal-ok"), done("q")))
        with NO_SLEEP:
            events = list(router.stream(
                self._cloud_plan(), req(),
                providers={"gemini": gemini, "ollama": ollama}))
        self.assertEqual(len(gemini.calls), 3)   # initial + 2 retries
        self.assertEqual(len(ollama.calls), 1)
        kinds = [e[0] for e in events]
        self.assertIn("fallback", kinds)
        self.assertIn("status", kinds)
        status = [e[1] for e in events if e[0] == "status"]
        self.assertIn("Lokaal model overgenomen", status[0])
        self.assertEqual(events[-1][0], "done")
        r = events[-1][1]["router"]
        self.assertTrue(r["fallback"])
        self.assertEqual(r["provider"], "ollama")

    def test_503_and_504_are_retryable_server_errors(self):
        for code in ("server",):
            gemini = FakeProvider([
                P(err(code, retryable=True)),
                P(("chunk", "ok"), done())])
            ollama = FakeProvider(P(done()))
            with NO_SLEEP:
                events = list(router.stream(
                    self._cloud_plan(), req(),
                    providers={"gemini": gemini, "ollama": ollama}))
            self.assertEqual(len(gemini.calls), 2)
            self.assertEqual(len(ollama.calls), 0)
            self.assertEqual(events[-1][0], "done")

    def test_401_auth_never_retries_never_falls_back(self):
        gemini = FakeProvider(P(err("auth", "ongeldige key")))
        ollama = FakeProvider(P(("chunk", "x"), done()))
        events = list(router.stream(
            self._cloud_plan(), req(),
            providers={"gemini": gemini, "ollama": ollama}))
        self.assertEqual(len(gemini.calls), 1)
        self.assertEqual(len(ollama.calls), 0)
        self.assertEqual(events[0][0], "error")
        self.assertEqual(events[0][1].category, "auth")

    def test_consent_required_never_falls_back(self):
        gemini = FakeProvider(P(err("consent_required")))
        ollama = FakeProvider(P(done()))
        events = list(router.stream(
            self._cloud_plan(), req(consent=False),
            providers={"gemini": gemini, "ollama": ollama}))
        self.assertEqual(len(ollama.calls), 0)
        self.assertEqual(events[0][1].category, "consent_required")

    def test_budget_exceeded_never_falls_back(self):
        gemini = FakeProvider(P(err("budget_exceeded")))
        ollama = FakeProvider(P(done()))
        events = list(router.stream(
            self._cloud_plan(), req(),
            providers={"gemini": gemini, "ollama": ollama}))
        self.assertEqual(len(ollama.calls), 0)
        self.assertEqual(events[0][1].category, "budget_exceeded")

    def test_user_cancel_never_falls_back(self):
        gemini = FakeProvider(P(err("user_cancel")))
        ollama = FakeProvider(P(done()))
        events = list(router.stream(
            self._cloud_plan(), req(),
            providers={"gemini": gemini, "ollama": ollama}))
        self.assertEqual(len(ollama.calls), 0)
        self.assertEqual(events[0][1].category, "user_cancel")

    def test_error_before_first_token_falls_back(self):
        ollama = FakeProvider(P(err("invalid_response", "kapot")))
        gemini = FakeProvider(P(("chunk", "cloud"), done("g")))
        events = list(router.stream(
            self._hybrid_plan(), req(),
            providers={"ollama": ollama, "gemini": gemini}))
        self.assertEqual(len(gemini.calls), 1)
        kinds = [e[0] for e in events]
        self.assertIn("fallback", kinds)
        # ollama->gemini fallback does NOT show the local-takeover msg
        self.assertNotIn("status", kinds)
        self.assertEqual(events[-1][0], "done")

    def test_error_after_first_token_never_falls_back(self):
        ollama = FakeProvider(P(
            ("chunk", "gedeeltelijk "), err("server", "Cases")))
        gemini = FakeProvider(P(("chunk", "cloud"), done("g")))
        events = list(router.stream(
            self._hybrid_plan(), req(),
            providers={"ollama": ollama, "gemini": gemini}))
        self.assertEqual(len(gemini.calls), 0)   # NO second answer
        self.assertEqual(events[-1][0], "error")
        self.assertIn("onvolledig", events[-1][1].message)
        self.assertEqual(events[-1][1].category, "server")

    def test_error_during_sse_event_after_tokens_same_rule(self):
        # provider emitted think+chunk then a mid-stream error
        ollama = FakeProvider(P(
            ("think", "t"), ("chunk", "abc"),
            err("network", "verbinding weg")))
        gemini = FakeProvider(P(done()))
        events = list(router.stream(
            self._hybrid_plan(), req(),
            providers={"ollama": ollama, "gemini": gemini}))
        self.assertEqual(len(gemini.calls), 0)
        self.assertEqual(events[-1][0], "error")

    def test_timeout_is_retryable_for_cloud(self):
        gemini = FakeProvider([
            P(err("timeout", retryable=True)),
            P(("chunk", "ok"), done())])
        ollama = FakeProvider(P(done()))
        with NO_SLEEP:
            events = list(router.stream(
                self._cloud_plan(), req(),
                providers={"gemini": gemini, "ollama": ollama}))
        self.assertEqual(len(gemini.calls), 2)
        self.assertEqual(events[-1][0], "done")

    def test_network_error_falls_back_after_retries(self):
        gemini = FakeProvider([
            P(err("network", retryable=True)),
            P(err("network", retryable=True)),
            P(err("network", retryable=True)),
            P(err("network", retryable=True))])
        ollama = FakeProvider(P(("chunk", "lokale redding"), done("q")))
        with NO_SLEEP:
            events = list(router.stream(
                self._cloud_plan(), req(),
                providers={"gemini": gemini, "ollama": ollama}))
        self.assertEqual(len(gemini.calls), 3)
        self.assertEqual(len(ollama.calls), 1)
        self.assertEqual(events[-1][0], "done")

    def test_cancel_during_backoff_yields_user_cancel(self):
        ev = threading.Event()

        def script(request, cancel_event):
            ev.set()  # user cancels while router is in backoff
            return P(err("rate_limit", retryable=True))

        gemini = FakeProvider(script)
        ollama = FakeProvider(P(done()))
        events = list(router.stream(
            self._cloud_plan(), req(), cancel_event=ev,
            providers={"gemini": gemini, "ollama": ollama}))
        self.assertEqual(len(ollama.calls), 0)
        self.assertEqual(events[-1][0], "error")
        self.assertEqual(events[-1][1].category, "user_cancel")

    def test_cancel_immediately_before_fallback(self):
        ev = threading.Event()

        def script(request, cancel_event):
            ev.set()
            return P(err("invalid_response", "kapot"))

        ollama = FakeProvider(P(done()))
        gemini = FakeProvider(P(done("g")))
        events = list(router.stream(
            self._hybrid_plan(), req(), cancel_event=ev,
            providers={"ollama": FakeProvider(script),
                       "gemini": gemini}))
        # router checks cancel at top of next attempt -> user_cancel
        self.assertEqual(len(gemini.calls), 0)
        self.assertEqual(events[-1][1].category, "user_cancel")

    def test_local_only_error_never_reaches_cloud(self):
        plan = router.RoutePlan(
            "local_only",
            router.ProviderTarget("ollama", "qwen", "r"))
        ollama = FakeProvider(P(err("server", "x")))
        gemini = FakeProvider(P(done("g")))
        events = list(router.stream(
            plan, req(), providers={"ollama": ollama,
                                    "gemini": gemini}))
        self.assertEqual(len(gemini.calls), 0)
        self.assertEqual(events[0][0], "error")

    def test_cloud_only_error_never_reaches_local(self):
        plan = router.RoutePlan(
            "cloud_only",
            router.ProviderTarget("gemini", "gemini-x", "cloud_only"))
        gemini = FakeProvider([
            P(err("server", "x", retryable=True)),
            P(err("server", "x", retryable=True)),
            P(err("server", "x", retryable=True)),
            P(err("server", "x", retryable=True))])
        ollama = FakeProvider(P(done()))
        with NO_SLEEP:
            events = list(router.stream(
                plan, req(), providers={"gemini": gemini,
                                        "ollama": ollama}))
        self.assertEqual(len(ollama.calls), 0)
        self.assertEqual(events[-1][0], "error")

    def test_empty_plan_yields_unavailable(self):
        plan = router.RoutePlan("hybrid_auto", None, error="niets")
        events = list(router.stream(plan, req(), providers={}))
        self.assertEqual(events[0][0], "error")
        self.assertEqual(events[0][1].category, "unavailable")
        self.assertEqual(events[0][1].message, "niets")

    def test_terminal_error_carries_safe_diagnostics(self):
        ollama = FakeProvider(P(err("auth", "key fout")))
        gemini = FakeProvider(P(done()))
        plan = router.RoutePlan(
            "hybrid_auto",
            router.ProviderTarget("ollama", "qwen", "r"),
            fallbacks=[router.ProviderTarget("gemini", "g", "c")])
        events = list(router.stream(
            plan, req(), providers={"ollama": ollama,
                                    "gemini": gemini}))
        err_ev = events[-1][1]
        self.assertEqual(err_ev.category, "auth")
        diag = getattr(err_ev, "diagnostics", {})
        self.assertIn("elapsed_s", diag)
        self.assertNotIn("Wat is 2+2", repr(diag))

    def test_double_done_impossible(self):
        # provider yields done twice (buggy) — router emits exactly one
        ollama = FakeProvider(P(("chunk", "a"), done(), done()))
        plan = router.RoutePlan(
            "local_only", router.ProviderTarget("ollama", "m", "r"))
        events = list(router.stream(plan, req(),
                                     providers={"ollama": ollama}))
        self.assertEqual([e[0] for e in events].count("done"), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
