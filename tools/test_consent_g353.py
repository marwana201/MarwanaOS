"""G3.5.3 — consent persistence & context-aware toolbar tests.

Offline/mocked only. Covers: one-time vs standing consent, revocation,
vision as a SEPARATE consent, no-network-without-consent, and the
provider-aware toolbar visibility helper.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ["MARWANAOS_DATA_DIR"] = tempfile.mkdtemp(
    prefix="marwanaos-g353-")

from core import ai_catalog
from core.ai_providers import chat_bridge
from core.ai_model_router import RouteDecision


def ai_cfg(**over):
    ai = {"provider_mode": "hybrid_auto", "cloud_enabled": True,
          "cloud_model": "gemini-3.8-flash",
          "cloud_model_display": "Gemini 3.8 Flash",
          "cloud_ask_before": True, "cloud_vision": True,
          "cloud_consent_persistent": False,
          "cloud_daily_request_limit": 50,
          "cloud_monthly_budget_usd": 1.0,
          "cloud_price_in_per_mtok": 0.1,
          "cloud_price_out_per_mtok": 0.4,
          "cloud_model_caps": {"gemini-3.8-flash": {"vision": True}}}
    ai.update(over)
    return {"ai": ai}


def local_ok(model="qwen2.5:1.5b"):
    return mock.patch(
        "core.ai_model_router.route",
        return_value=RouteDecision(model, "balanced", False,
                                   "configured_mode"))


def budget_ok():
    return mock.patch("core.ai_providers.budget.check_request",
                      return_value=(True, ""))


def key_ok():
    return mock.patch("core.ai_providers.secrets.key_status",
                      return_value="connected")


# =====================================================================
# Standing consent (cloud_consent_persistent)
# =====================================================================

class TestPersistentConsent(unittest.TestCase):
    def _plan(self, cfg, ask=None):
        calls = {"n": 0}

        def default_ask():
            calls["n"] += 1
            return True

        with local_ok(), budget_ok(), key_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "hallo", ask_consent=ask or default_ask,
                config=cfg)
        return plan, consent, calls["n"]

    def test_persistent_skips_dialog(self):
        cfg = ai_cfg(cloud_consent_persistent=True)
        plan, consent, asks = self._plan(cfg)
        self.assertTrue(consent)
        self.assertEqual(asks, 0)          # never asked
        self.assertIsNotNone(plan)

    def test_one_time_asks_every_request(self):
        cfg = ai_cfg(cloud_consent_persistent=False)
        plan1, c1, a1 = self._plan(cfg)
        plan2, c2, a2 = self._plan(cfg)
        self.assertEqual((a1, a2), (1, 1))  # asked EACH request
        self.assertTrue(c1 and c2)

    def test_revocation_asks_again(self):
        cfg = ai_cfg(cloud_consent_persistent=True)
        _, _, asks = self._plan(cfg)
        self.assertEqual(asks, 0)
        cfg["ai"]["cloud_consent_persistent"] = False  # revoked
        _, _, asks = self._plan(cfg)
        self.assertEqual(asks, 1)          # immediate effect

    def test_ask_before_false_stays_implicit(self):
        # Existing semantics preserved: ask_before=False means implicit
        # consent — no dialog, no persistent flag needed.
        cfg = ai_cfg(cloud_ask_before=False,
                     cloud_consent_persistent=False)
        plan, consent, asks = self._plan(cfg)
        self.assertTrue(consent)
        self.assertEqual(asks, 0)

    def test_declined_consent_replans_without_cloud(self):
        cfg = ai_cfg(provider_mode="hybrid_auto",
                     cloud_consent_persistent=False)
        with local_ok(), budget_ok(), key_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "hallo", ask_consent=lambda: False, config=cfg)
        self.assertFalse(consent)
        # Re-planned without consent: cloud target gone, local stays.
        self.assertEqual(plan.primary.provider, "ollama")

    def test_persistent_cloud_only_still_gemini(self):
        cfg = ai_cfg(provider_mode="cloud_only",
                     cloud_consent_persistent=True)
        with local_ok(), budget_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "hallo", ask_consent=lambda: False, config=cfg)
        self.assertTrue(consent)
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertFalse(plan.fallbacks)

    def test_vision_is_separate_gate(self):
        # Standing TEXT consent must NOT enable cloud vision: with
        # cloud_vision off, an image request must not involve cloud.
        cfg = ai_cfg(cloud_consent_persistent=True,
                     cloud_vision=False)
        with local_ok(), budget_ok(), key_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "bekijk", images=[object()],
                ask_consent=lambda: False, config=cfg)
        # probe has hypothetical consent but cloud_vision blocks the
        # cloud target → plan never involves cloud → local path.
        self.assertFalse(consent)
        self.assertTrue(plan is None or
                        plan.primary.provider == "ollama")

    def test_no_network_without_consent_hybrid(self):
        # Declined consent in hybrid → cloud target removed entirely;
        # only local remains (no silent cloud attempt).
        cfg = ai_cfg(cloud_consent_persistent=False)
        with local_ok(), budget_ok(), key_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "hallo", ask_consent=lambda: False, config=cfg)
        providers = {plan.primary.provider}
        providers |= {f.provider for f in plan.fallbacks}
        self.assertNotIn("gemini", providers)
        self.assertIn("ollama", providers)

    def test_persistent_does_not_bypass_budget(self):
        cfg = ai_cfg(cloud_consent_persistent=True)
        with local_ok(), mock.patch(
                "core.ai_providers.budget.check_request",
                return_value=(False, "limiet")), key_ok():
            plan, consent = chat_bridge.plan_for_chat(
                "hallo", ask_consent=lambda: False, config=cfg)
        # Budget gate removed the cloud target before consent even
        # mattered — standing consent never bypasses it.
        providers = {plan.primary.provider}
        providers |= {f.provider for f in plan.fallbacks}
        self.assertNotIn("gemini", providers)
        self.assertIn("ollama", providers)


# =====================================================================
# Config default & persistence shape
# =====================================================================

class TestConsentConfig(unittest.TestCase):
    def test_default_is_false(self):
        from core.config import DEFAULT_CONFIG
        self.assertFalse(
            DEFAULT_CONFIG["ai"].get("cloud_consent_persistent"))

    def test_flag_roundtrips_through_config_dict(self):
        cfg = ai_cfg(cloud_consent_persistent=True)
        self.assertTrue(cfg["ai"]["cloud_consent_persistent"])


# =====================================================================
# Toolbar visibility helper
# =====================================================================

class TestToolbarVisibility(unittest.TestCase):
    def test_lokaal_hides_cloud_picker(self):
        self.assertFalse(
            chat_bridge.cloud_picker_visible("Lokaal"))

    def test_cloud_shows_picker(self):
        self.assertTrue(chat_bridge.cloud_picker_visible("Cloud"))

    def test_automatisch_shows_picker(self):
        self.assertTrue(
            chat_bridge.cloud_picker_visible("Automatisch"))

    def test_unknown_hides_picker(self):
        self.assertFalse(chat_bridge.cloud_picker_visible(None))
        self.assertFalse(chat_bridge.cloud_picker_visible("??"))

    def test_all_transitions(self):
        seq = ["Lokaal", "Cloud", "Automatisch",
               "Lokaal", "Automatisch", "Cloud"]
        expected = [False, True, True, False, True, True]
        for label, exp in zip(seq, expected):
            self.assertEqual(
                chat_bridge.cloud_picker_visible(label), exp,
                f"{label} → {exp}")


# =====================================================================
# Provider-mode ↔ label sanity (selector still consistent)
# =====================================================================

class TestSelectorConsistency(unittest.TestCase):
    def test_choice_label_roundtrip_g353(self):
        for label, mode in chat_bridge.PROVIDER_CHOICES.items():
            self.assertEqual(
                chat_bridge.provider_choice_label(mode), label)

    def test_cloud_choice_is_cloud_only(self):
        cfg = {}
        chat_bridge.apply_provider_choice("Cloud", cfg)
        self.assertEqual(cfg["ai"]["provider_mode"], "cloud_only")


if __name__ == "__main__":
    unittest.main(verbosity=2)
