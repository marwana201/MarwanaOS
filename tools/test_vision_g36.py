"""G3.6 — Vision & Mathematical Vision integration tests (offline, mocked).

Covers: Gemini inline-image payload construction, model vision-capability
gating, router vision decisions in all provider modes, privacy/consent
gates for image requests, Math Verifier integration for cloud answers,
and the chat_bridge helpers used by marwana_chat.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Isolate config/ledger/credentials BEFORE core.config resolves paths.
os.environ["MARWANAOS_DATA_DIR"] = tempfile.mkdtemp(
    prefix="marwanaos-g36-")

from core.ai_providers import chat_bridge, router
from core.ai_providers.base import ProviderRequest
from core.ai_providers.gemini import GeminiProvider, model_supports_vision
from core.ai_model_router import RouteDecision


def ai_cfg(**over):
    ai = {"provider_mode": "hybrid_auto", "cloud_enabled": True,
          "cloud_model": "gemini-2.5-flash", "cloud_ask_before": True,
          "cloud_vision": True, "cloud_include_identity": False,
          "cloud_max_context_messages": 12,
          "cloud_daily_request_limit": 50,
          "cloud_monthly_budget_usd": 1.0,
          "cloud_price_in_per_mtok": 0.1,
          "cloud_price_out_per_mtok": 0.4}
    ai.update(over)
    return {"ai": ai}


def img(b64="aGVsbG8=", mime="image/png", name="a.png"):
    return SimpleNamespace(base64=b64, media_type=mime, name=name)


def local_ok(model="qwen2.5-vl:3b"):
    return mock.patch(
        "core.ai_model_router.route",
        return_value=RouteDecision(model, "vision", False,
                                   "vision_model"))


def local_fail():
    return mock.patch(
        "core.ai_model_router.route",
        return_value=RouteDecision(None, "", False, "no_vision_model",
                                   error="Geen vision-model"))


def budget_ok():
    return mock.patch("core.ai_providers.budget.check_request",
                      return_value=(True, ""))


def budget_no():
    return mock.patch("core.ai_providers.budget.check_request",
                      return_value=(False, "limiet"))


# =====================================================================
# 1. Gemini payload — inline images
# =====================================================================

class TestGeminiImagePayload(unittest.TestCase):
    def _contents(self, request):
        prov = GeminiProvider(api_key="k")
        return prov._to_contents(request)[0]

    def test_image_attached_to_last_user_turn(self):
        req = ProviderRequest(
            model="m",
            messages=[{"role": "user", "content": "vorige"},
                      {"role": "assistant", "content": "antwoord"},
                      {"role": "user", "content": "wat zie je?"}],
            images=[img()])
        contents = self._contents(req)
        user_turns = [c for c in contents if c["role"] == "user"]
        self.assertEqual(len(user_turns), 2)
        # only the LAST user turn carries image parts
        self.assertNotIn("inline_data",
                         str(user_turns[0]["parts"]))
        kinds = [list(p.keys())[0] for p in user_turns[1]["parts"]]
        self.assertIn("inline_data", kinds)

    def test_multiple_images_all_attached(self):
        req = ProviderRequest(
            model="m",
            messages=[{"role": "user", "content": "vergelijk"}],
            images=[img(b64="AAA"), img(b64="BBB", mime="image/jpeg")])
        contents = self._contents(req)
        inlines = [p["inline_data"] for p in contents[0]["parts"]
                   if "inline_data" in p]
        self.assertEqual(len(inlines), 2)
        self.assertEqual(inlines[0]["data"], "AAA")
        self.assertEqual(inlines[1]["mime_type"], "image/jpeg")

    def test_no_images_no_inline_parts(self):
        req = ProviderRequest(model="m", messages=[
            {"role": "user", "content": "hallo"}])
        contents = self._contents(req)
        self.assertNotIn("inline_data", str(contents))

    def test_non_prepared_image_dropped_failclosed(self):
        # A bare string (e.g. a file path) must NEVER be sent as image
        # data — dropped silently, text still goes through.
        req = ProviderRequest(
            model="m",
            messages=[{"role": "user", "content": "beschrijf"}],
            images=["C:\\Users\\marwa\\secret.png",
                    img(b64="VALID")])
        contents = self._contents(req)
        blob = str(contents)
        self.assertNotIn("secret.png", blob)
        self.assertIn("VALID", blob)

    def test_missing_media_type_dropped(self):
        bad = SimpleNamespace(base64="QUJD", media_type=None)
        req = ProviderRequest(model="m", messages=[
            {"role": "user", "content": "x"}], images=[bad])
        contents = self._contents(req)
        self.assertNotIn("inline_data", str(contents))

    def test_inline_image_cap(self):
        many = [img(b64=f"a{i}") for i in range(12)]
        req = ProviderRequest(model="m", messages=[
            {"role": "user", "content": "x"}], images=many)
        contents = self._contents(req)
        inlines = [p for p in contents[0]["parts"]
                   if "inline_data" in p]
        self.assertEqual(len(inlines), 8)  # MAX_INLINE_IMAGES

    def test_text_still_scrubbed_with_images(self):
        req = ProviderRequest(
            model="m",
            messages=[{"role": "user",
                       "content": "bekijk C:\\Users\\marwa\\x.png "
                                  "key AIza" + "A" * 35}],
            images=[img()])
        contents = self._contents(req)
        blob = str(contents)
        self.assertNotIn("marwa", blob)
        self.assertNotIn("AIza", blob)

    def test_images_only_attach_to_user_role(self):
        req = ProviderRequest(
            model="m",
            messages=[{"role": "assistant", "content": "laat maar"}],
            images=[img()])
        contents = self._contents(req)
        self.assertNotIn("inline_data", str(contents))


# =====================================================================
# 2. Model capability discovery
# =====================================================================

class TestVisionCapability(unittest.TestCase):
    def test_caps_recorded_by_discovery_win(self):
        ai = {"cloud_model_caps": {
            "gemini-x": {"vision": False, "streaming": True}}}
        self.assertFalse(model_supports_vision("gemini-x", ai))
        ai["cloud_model_caps"]["gemini-x"]["vision"] = True
        self.assertTrue(model_supports_vision("gemini-x", ai))

    def test_heuristic_fallback_flash(self):
        self.assertTrue(model_supports_vision(
            "gemini-2.5-flash", {}))
        self.assertTrue(model_supports_vision("gemini-2.5-pro", {}))

    def test_heuristic_excludes_non_chat(self):
        self.assertFalse(model_supports_vision(
            "gemini-embedding-001", {}))
        self.assertFalse(model_supports_vision("", {}))
        self.assertFalse(model_supports_vision(None, {}))

    def test_unknown_model_uses_heuristic(self):
        # No caps entry -> name heuristic decides; never assumed True
        # for arbitrary names.
        self.assertFalse(model_supports_vision("my-custom-model", {}))

    def test_caps_lookup_uses_passed_ai_not_global(self):
        # The router passes its config snapshot; global config must not
        # leak in.
        self.assertTrue(model_supports_vision(
            "gemini-2.5-flash",
            {"cloud_model_caps": {"gemini-2.5-flash":
                                  {"vision": True}}}))


# =====================================================================
# 3. Router — cloud_target vision gates
# =====================================================================

class TestCloudTargetVision(unittest.TestCase):
    def _target(self, cfg, images=None, consent=True):
        return router.cloud_target(
            images, {"cloud_consent": consent}, cfg)

    def test_vision_disabled_blocks_images(self):
        with budget_ok():
            t, reason = self._target(
                ai_cfg(cloud_vision=False), images=[img()])
        self.assertIsNone(t)
        self.assertEqual(reason, "cloud_vision_disabled")

    def test_model_without_vision_capability_blocked(self):
        cfg = ai_cfg(cloud_model_caps={
            "gemini-2.5-flash": {"vision": False}})
        with budget_ok():
            t, reason = self._target(cfg, images=[img()])
        self.assertIsNone(t)
        self.assertEqual(reason, "cloud_model_no_vision")

    def test_vision_capable_model_passes(self):
        cfg = ai_cfg(cloud_model_caps={
            "gemini-2.5-flash": {"vision": True}})
        with budget_ok():
            t, reason = self._target(cfg, images=[img()])
        self.assertIsNotNone(t)
        self.assertEqual(t.provider, "gemini")
        self.assertEqual(reason, "")

    def test_text_request_unaffected_by_vision_caps(self):
        cfg = ai_cfg(cloud_model_caps={
            "gemini-2.5-flash": {"vision": False}},
            cloud_vision=False)
        with budget_ok():
            t, reason = self._target(cfg, images=None)
        self.assertIsNotNone(t)

    def test_no_consent_blocks_images(self):
        with budget_ok():
            t, reason = self._target(ai_cfg(), images=[img()],
                                     consent=False)
        self.assertIsNone(t)
        self.assertEqual(reason, "no_consent")

    def test_budget_blocks_images(self):
        with budget_no():
            t, reason = self._target(ai_cfg(), images=[img()])
        self.assertIsNone(t)
        self.assertEqual(reason, "budget_or_limit")


# =====================================================================
# 4. Router — plan_request vision scenarios
# =====================================================================

class TestPlanVisionRouting(unittest.TestCase):
    def test_local_only_never_cloud_with_images(self):
        cfg = ai_cfg(provider_mode="local_only")
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="wat is dit", images=[img()],
                metadata={"cloud_consent": True}, config=cfg)
        self.assertEqual(plan.primary.provider, "ollama")
        self.assertFalse(plan.fallbacks)

    def test_hybrid_local_vision_preferred(self):
        cfg = ai_cfg()
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="wat is dit", images=[img()],
                metadata={"cloud_consent": True}, config=cfg)
        self.assertEqual(plan.primary.provider, "ollama")
        # cloud may exist as fallback only when vision gates pass
        for fb in plan.fallbacks:
            self.assertEqual(fb.provider, "gemini")

    def test_hybrid_no_local_vision_cloud_primary(self):
        cfg = ai_cfg()
        with local_fail(), budget_ok():
            plan = router.plan_request(
                message="wat is dit", images=[img()],
                metadata={"cloud_consent": True}, config=cfg)
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertIn("local_unavailable", plan.diagnostics
                      ["route_reason"])

    def test_hybrid_no_local_no_cloud_vision_error(self):
        cfg = ai_cfg(cloud_vision=False)
        with local_fail(), budget_ok():
            plan = router.plan_request(
                message="wat is dit", images=[img()],
                metadata={"cloud_consent": True}, config=cfg)
        self.assertIsNone(plan.primary)
        self.assertTrue(plan.error)

    def test_prefer_cloud_with_images(self):
        cfg = ai_cfg()
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="wat is dit", images=[img()],
                metadata={"cloud_consent": True}, config=cfg,
                prefer_cloud=True)
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertEqual(plan.fallbacks[0].provider, "ollama")

    def test_prefer_cloud_vision_disabled_stays_local(self):
        cfg = ai_cfg(cloud_vision=False)
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="wat is dit", images=[img()],
                metadata={"cloud_consent": True}, config=cfg,
                prefer_cloud=True)
        self.assertEqual(plan.primary.provider, "ollama")

    def test_cloud_only_with_images(self):
        cfg = ai_cfg(provider_mode="cloud_only")
        with budget_ok():
            plan = router.plan_request(
                message="wat is dit", images=[img()],
                metadata={"cloud_consent": True}, config=cfg)
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertFalse(plan.fallbacks)

    def test_vision_flag_in_diagnostics(self):
        cfg = ai_cfg()
        with local_ok(), budget_ok():
            plan = router.plan_request(
                message="x", images=[img()], config=cfg)
        self.assertTrue(plan.diagnostics["vision"])


# =====================================================================
# 5. stream() — images survive fallback, cancel honoured
# =====================================================================

class _FakeProvider:
    def __init__(self, events):
        self._events = events
        self.requests = []

    def chat_stream(self, request, cancel_event=None):
        self.requests.append(request)
        yield from self._events


class TestStreamVision(unittest.TestCase):
    def _budget(self):
        # Stream tests bypass plan_request; the router lazily reserves
        # one budget slot for gemini targets — mock the reservation API.
        return (mock.patch(
                    "core.ai_providers.budget.reserve_request",
                    return_value=(True, "", "res-1")),
                mock.patch("core.ai_providers.budget.settle_request"),
                mock.patch("core.ai_providers.budget.release_request"),
                mock.patch(
                    "core.ai_providers.budget.reservation_open",
                    return_value=True))

    def _plan(self, primary="gemini", fallback="ollama"):
        targets = [router.ProviderTarget(primary, "m1", "r")]
        if fallback:
            targets.append(router.ProviderTarget(fallback, "m2", "r"))
        return router.RoutePlan(
            "hybrid_auto", targets[0], fallbacks=targets[1:],
            diagnostics={"vision": True})

    def _req(self):
        return ProviderRequest(
            model="", messages=[{"role": "user", "content": "x"}],
            images=[img()], metadata={"cloud_consent": True})

    def test_fallback_preserves_images(self):
        gem = _FakeProvider([("error", router.ProviderError(
            "unavailable", "weg"))])
        oll = _FakeProvider([("chunk", "ok"), ("done", {"model": "m2"})])
        r, s, rel, ro = self._budget()
        with r, s, rel, ro:
            events = list(router.stream(
                self._plan(), self._req(),
                providers={"gemini": gem, "ollama": oll}))
        self.assertEqual(len(oll.requests), 1)
        self.assertEqual(len(oll.requests[0].images), 1)
        kinds = [k for k, _ in events]
        self.assertIn("fallback", kinds)
        self.assertEqual(kinds.count("done"), 1)

    def test_cancel_before_cloud_no_request(self):
        import threading
        ev = threading.Event()
        ev.set()
        gem = _FakeProvider([("chunk", "x"), ("done", {})])
        events = list(router.stream(
            self._plan(fallback=None), self._req(),
            providers={"gemini": gem}, cancel_event=ev))
        self.assertEqual(events[0][0], "error")
        self.assertEqual(events[0][1].category, "user_cancel")
        self.assertEqual(len(gem.requests), 0)

    def test_single_done_with_vision_diag(self):
        gem = _FakeProvider([("chunk", "a"), ("done", {"model": "m1"})])
        r, s, rel, ro = self._budget()
        with r, s, rel, ro:
            events = list(router.stream(
                self._plan(fallback=None), self._req(),
                providers={"gemini": gem}))
        dones = [p for k, p in events if k == "done"]
        self.assertEqual(len(dones), 1)
        self.assertTrue(dones[0]["router"]["mode"] == "hybrid_auto")


# =====================================================================
# 6. Privacy — vision_cloud_possible & consent text
# =====================================================================

class TestVisionPrivacy(unittest.TestCase):
    def test_possible_false_when_cloud_disabled(self):
        cfg = ai_cfg(cloud_enabled=False)
        self.assertFalse(chat_bridge.vision_cloud_possible(cfg["ai"]))

    def test_possible_false_when_vision_off(self):
        cfg = ai_cfg(cloud_vision=False)
        self.assertFalse(chat_bridge.vision_cloud_possible(cfg["ai"]))

    def test_possible_false_local_only(self):
        cfg = ai_cfg(provider_mode="local_only")
        self.assertFalse(chat_bridge.vision_cloud_possible(cfg["ai"]))

    def test_possible_false_without_key(self):
        cfg = ai_cfg()
        with mock.patch("core.ai_providers.secrets.key_status",
                        return_value="missing"):
            self.assertFalse(
                chat_bridge.vision_cloud_possible(cfg["ai"]))

    def test_possible_true_all_gates(self):
        cfg = ai_cfg()
        with mock.patch("core.ai_providers.secrets.key_status",
                        return_value="connected"):
            self.assertTrue(
                chat_bridge.vision_cloud_possible(cfg["ai"]))

    def test_consent_text_mentions_image_upload(self):
        text = chat_bridge.cloud_consent_text(has_images=True)
        self.assertIn("afbeelding", text.lower())
        self.assertIn("Google", text)

    def test_consent_text_plain_variant(self):
        text = chat_bridge.cloud_consent_text(has_images=False)
        self.assertIn("Afbeeldingen blijven lokaal", text)

    def test_provider_gate_blocks_image_without_consent(self):
        # Even with a valid plan, the provider itself refuses to send
        # images without metadata consent — defence in depth.
        prov = GeminiProvider(api_key="k")
        req = ProviderRequest(
            model="gemini-2.5-flash",
            messages=[{"role": "user", "content": "x"}],
            images=[img()], metadata={})
        with mock.patch(
                "core.ai_providers.gemini._ai",
                return_value={"cloud_ask_before": True,
                              "cloud_enabled": True}), \
             mock.patch.object(prov, "available",
                               return_value=(True, "")), \
             mock.patch("core.ai_providers.budget.check_request",
                        return_value=(True, "")):
            events = list(prov.chat_stream(req))
        self.assertEqual(events[0][0], "error")
        self.assertEqual(events[0][1].category, "consent_required")


# =====================================================================
# 7. plan_for_chat — image consent flow
# =====================================================================

class TestPlanForChatVision(unittest.TestCase):
    def _patches(self, cfg):
        return (local_fail(), budget_ok(),
                mock.patch("core.ai_providers.secrets.key_status",
                           return_value="connected"))

    def test_images_consent_accepted_reaches_cloud(self):
        cfg = ai_cfg()
        lf, bo, ks = self._patches(cfg)
        with lf, bo, ks:
            plan, consent = chat_bridge.plan_for_chat(
                "wat zie je", images=[img()], prefer_cloud=False,
                ask_consent=lambda: True, config=cfg)
        self.assertTrue(consent)
        self.assertEqual(plan.primary.provider, "gemini")

    def test_images_consent_declined_no_cloud(self):
        cfg = ai_cfg()
        lf, bo, ks = self._patches(cfg)
        with lf, bo, ks:
            plan, consent = chat_bridge.plan_for_chat(
                "wat zie je", images=[img()], prefer_cloud=False,
                ask_consent=lambda: False, config=cfg)
        self.assertFalse(consent)
        # Without consent and without local vision there is no target.
        self.assertTrue(plan.primary is None or
                        plan.primary.provider != "gemini")

    def test_ask_before_off_skips_dialog(self):
        cfg = ai_cfg(cloud_ask_before=False)
        lf, bo, ks = self._patches(cfg)
        asked = []
        with lf, bo, ks:
            plan, consent = chat_bridge.plan_for_chat(
                "wat zie je", images=[img()],
                ask_consent=lambda: asked.append(1) or True,
                config=cfg)
        self.assertEqual(asked, [])
        self.assertTrue(consent)

    def test_local_only_mode_no_plan_for_images(self):
        cfg = ai_cfg(provider_mode="local_only")
        plan, consent = chat_bridge.plan_for_chat(
            "wat zie je", images=[img()], config=cfg)
        self.assertIsNone(plan)
        self.assertFalse(consent)


# =====================================================================
# 8. Math Verifier — cloud answer verification
# =====================================================================

class TestMathVerifierCloud(unittest.TestCase):
    def test_ollama_provider_never_post_verified(self):
        # Ollama answers are verified inline already.
        self.assertIsNone(chat_bridge.verify_math_answer(
            "integreer f(x)=2x van 0 tot 3",
            "Het antwoord is $\\boxed{9}$.", "ollama"))

    def test_empty_answer_no_check(self):
        self.assertIsNone(chat_bridge.verify_math_answer(
            "integreer f(x)=2x van 0 tot 3", "", "gemini"))

    def test_non_math_answer_no_check(self):
        self.assertIsNone(chat_bridge.verify_math_answer(
            "vertel een grap", "Een grap over dentisten.", "gemini"))

    def test_verified_integral_gets_badge(self):
        out = chat_bridge.verify_math_answer(
            "Hoe integreer je f(x)=2x van 0 tot 3?",
            "De integraal is $\\boxed{9}$.", "gemini")
        self.assertIsNotNone(out)
        self.assertEqual(out["status"], "VERIFIED")
        self.assertIn("Math Verifier", out["badge"])
        self.assertTrue(out["verified"])

    def test_incorrect_integral_gets_correction(self):
        out = chat_bridge.verify_math_answer(
            "Hoe integreer je f(x)=2x van 0 tot 3?",
            "De integraal is $\\boxed{8}$.", "gemini")
        self.assertIsNotNone(out)
        self.assertEqual(out["status"], "INCORRECT")
        self.assertIn("Correctie", out["badge"])
        self.assertFalse(out["verified"])

    def test_diagnostics_string_present(self):
        out = chat_bridge.verify_math_answer(
            "Hoe integreer je f(x)=2x van 0 tot 3?",
            "De integraal is $\\boxed{9}$.", "gemini")
        self.assertTrue(out["diagnostics"])

    def test_vision_prompt_still_verified(self):
        # A math question asked about an image still goes through the
        # same independent verifier — recognition != correctness.
        out = chat_bridge.verify_math_answer(
            "Bereken de integraal getoond op de foto: "
            "integreer f(x)=2x van 0 tot 3",
            "Het resultaat is $\\boxed{9}$.", "gemini")
        self.assertIsNotNone(out)
        self.assertIn(out["status"].upper(), ("VERIFIED", "INCORRECT",
                                      "UNSUPPORTED"))


# =====================================================================
# 9. build_provider_request — images passthrough
# =====================================================================

class TestRequestBuilding(unittest.TestCase):
    def test_images_passed_through(self):
        pics = [img(), img(b64="BBB")]
        req = chat_bridge.build_provider_request(
            [{"role": "user", "content": "hallo"}],
            "en nu dit", images=pics)
        self.assertEqual(len(req.images), 2)
        self.assertEqual(req.images[0].base64, "aGVsbG8=")

    def test_messages_appended_user_turn(self):
        req = chat_bridge.build_provider_request(
            [{"role": "user", "content": "a"},
             {"role": "assistant", "content": "b"}], "c")
        self.assertEqual(req.messages[-1],
                         {"role": "user", "content": "c"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
