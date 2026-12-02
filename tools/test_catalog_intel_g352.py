"""G3.5.2-EXTRA — Gemini catalog intelligence tests (offline).

Classification, API-method/streaming compatibility, dedupe, agent &
media filtering, vision/preview/gemma categories, free-tier table,
chat-menu restriction to compatible models, and the free-tier-only
router gate.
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
    prefix="marwanaos-g352x-")

from core import ai_catalog
from core.ai_providers import chat_bridge, router
from core.ai_model_router import RouteDecision


class _MI:
    """Minimal ModelInfo stand-in (name/display/caps/streaming)."""
    def __init__(self, name, vision=False, streaming=True,
                 display=None, ctx=1000000):
        self.name = name
        self.display_name = display or name.title()
        self.supports_vision = vision
        self.supports_streaming = streaming
        self.context_tokens = ctx


RAW = [
    _MI("gemini-3.8-flash", vision=True),
    _MI("gemini-3.5-flash-lite"),
    _MI("gemini-3.6-flash", vision=True),
    _MI("gemini-3.1-flash-lite"),
    _MI("gemini-3.1-pro-preview", vision=True),
    _MI("gemini-4-argon", vision=True),
    _MI("gemma-3-27b-it"),
    _MI("gemini-2.5-flash-image"),          # media
    _MI("gemini-robotics-er-1.5"),          # agent
    _MI("gemini-live-2.5-flash"),           # agent/live
    _MI("gemini-old-nostream", streaming=False),  # not chat-compatible
    _MI("gemini-mystery-9"),                # unknown tier
]


class TestClassification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cats = ai_catalog.classify_gemini(RAW)

    def test_chat_only_streaming_models(self):
        chat_names = {e["name"] for e in self.cats["chat"]}
        self.assertIn("gemini-3.8-flash", chat_names)
        self.assertNotIn("gemini-old-nostream", chat_names)
        self.assertNotIn("gemini-robotics-er-1.5", chat_names)
        self.assertNotIn("gemini-2.5-flash-image", chat_names)

    def test_agents_and_media_separated(self):
        agent_names = {e["name"] for e in self.cats["agents"]}
        media_names = {e["name"] for e in self.cats["media"]}
        self.assertIn("gemini-robotics-er-1.5", agent_names)
        self.assertIn("gemini-live-2.5-flash", agent_names)
        self.assertIn("gemini-2.5-flash-image", media_names)

    def test_non_streaming_in_overig(self):
        self.assertEqual(
            {e["name"] for e in self.cats["overig"]},
            {"gemini-old-nostream"})

    def test_vision_category(self):
        vision_names = {e["name"] for e in self.cats["vision"]}
        self.assertIn("gemini-3.8-flash", vision_names)
        self.assertNotIn("gemini-3.5-flash-lite", vision_names)

    def test_preview_category(self):
        prev = {e["name"] for e in self.cats["experimenteel"]}
        self.assertIn("gemini-3.1-pro-preview", prev)
        self.assertNotIn("gemini-3.8-flash", prev)

    def test_gemma_category(self):
        gemma = {e["name"] for e in self.cats["gemma"]}
        self.assertIn("gemma-3-27b-it", gemma)

    def test_dedupe_by_canonical_id(self):
        dup = [_MI("gemini-3.8-flash", vision=True),
               _MI("gemini-3.8-flash", vision=False)]
        cats = ai_catalog.classify_gemini(dup)
        self.assertEqual(len(cats["all"]), 1)

    def test_chat_entries_have_chat_category(self):
        for e in self.cats["chat"]:
            self.assertIn("chat", e["categories"])


class TestFreeTier(unittest.TestCase):
    def test_verified_free_models(self):
        for n in ("gemini-3.8-flash", "gemini-3.5-flash-lite",
                  "gemini-3.6-flash", "gemini-3.1-flash-lite"):
            self.assertEqual(ai_catalog.gemini_free_tier(n), "free", n)

    def test_paid_families(self):
        for n in ("gemini-4-argon", "gemini-4-carbon",
                  "gemini-3.1-pro-preview", "gemini-2.5-flash-image"):
            self.assertEqual(ai_catalog.gemini_free_tier(n), "paid", n)

    def test_unknown_default(self):
        self.assertEqual(
            ai_catalog.gemini_free_tier("gemini-mystery-9"),
            "unknown")
        self.assertEqual(ai_catalog.gemini_free_tier(""), "unknown")

    def test_argon_not_free(self):
        # Spec example: Gemini 4 Argon must NOT be recommended free.
        e = next(e for e in self_entry() if e["name"] == "gemini-4-argon")
        self.assertEqual(e["free_tier"], "paid")


def self_entry():
    return ai_catalog.classify_gemini(RAW)["all"]


class TestRecommendedChat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chat = ai_catalog.classify_gemini(RAW)["chat"]
        cls.recs = ai_catalog.recommended_chat(cls.chat, 3)

    def test_max_three(self):
        self.assertLessEqual(len(self.recs), 3)

    def test_free_verified_ranked_first(self):
        names = [e["name"] for e in self.recs]
        self.assertTrue(all(
            ai_catalog.gemini_free_tier(n) == "free" for n in names))

    def test_no_unknown_capability_models_recommended(self):
        # gemini-mystery-9 (unknown tier) and preview models must not
        # displace verified-free flash models in top-3.
        names = {e["name"] for e in self.recs}
        self.assertNotIn("gemini-mystery-9", names)
        self.assertNotIn("gemini-3.1-pro-preview", names)


class TestChatMenuFiltering(unittest.TestCase):
    def _menu(self, ai_over=None, discovered=RAW):
        ai = {"cloud_model": "", "favorite_models": []}
        ai.update(ai_over or {})
        return chat_bridge.cloud_model_menu_values(
            ai, discovered=discovered)

    def test_only_chat_models_selectable(self):
        values, names = self._menu()
        blob = " | ".join(values)
        for bad in ("robotics", " Robotics", "image", "live",
                    "nostream", "Nostream"):
            self.assertNotIn(bad, blob)
        # api ids of non-chat models never appear as selectable values
        for api in ("gemini-robotics-er-1.5", "gemini-2.5-flash-image",
                    "gemini-live-2.5-flash", "gemini-old-nostream"):
            self.assertNotIn(api, names.values())

    def test_recommendations_capped_three(self):
        values, _ = self._menu()
        # "— geen —" + recs(<=3) + rest-of-chat + "Meer modellen…"
        chat_count = len(ai_catalog.classify_gemini(RAW)["chat"])
        self.assertLessEqual(len(values), 2 + chat_count)

    def test_display_api_mapping_preserved(self):
        values, names = self._menu()
        pick = next(v for v in values
                    if "3.8" in v or "3-8" in v.lower()
                    or "Flash" in v)
        api = names.get(pick, "")
        self.assertTrue(api.startswith("gemini-"))


# =====================================================================
# Free-tier-only router gate
# =====================================================================

def _cfg(**over):
    ai = {"provider_mode": "cloud_only", "cloud_enabled": True,
          "cloud_model": "gemini-4-argon",
          "cloud_ask_before": True, "cloud_vision": False,
          "cloud_daily_request_limit": 50,
          "cloud_monthly_budget_usd": 1.0,
          "cloud_price_in_per_mtok": 0.1,
          "cloud_price_out_per_mtok": 0.4}
    ai.update(over)
    return {"ai": ai}


class TestFreeTierOnlyGate(unittest.TestCase):
    def _plan(self, cfg):
        with mock.patch("core.ai_model_router.route",
                        return_value=RouteDecision(
                            "qwen", "balanced", False, "x")), \
             mock.patch("core.ai_providers.budget.check_request",
                        return_value=(True, "")), \
             mock.patch("core.ai_providers.secrets.key_status",
                        return_value="connected"):
            return router.plan_request(message="hallo", config=cfg,
                                       metadata={"cloud_consent": True})

    def test_paid_model_blocked_cloud_only(self):
        cfg = _cfg(cloud_free_tier_only=True)
        plan = self._plan(cfg)
        self.assertIsNone(plan.primary)
        self.assertIn("gratis", plan.error or "")

    def test_paid_model_blocked_hybrid(self):
        cfg = _cfg(provider_mode="hybrid_auto",
                   cloud_free_tier_only=True)
        plan = self._plan(cfg)
        providers = {plan.primary.provider} if plan.primary else set()
        providers |= {f.provider for f in plan.fallbacks}
        self.assertNotIn("gemini", providers)

    def test_free_model_allowed(self):
        cfg = _cfg(cloud_model="gemini-3.8-flash",
                   cloud_free_tier_only=True)
        plan = self._plan(cfg)
        self.assertIsNotNone(plan.primary)
        self.assertEqual(plan.primary.provider, "gemini")

    def test_unknown_model_blocked_when_strict(self):
        cfg = _cfg(cloud_model="gemini-mystery-9",
                   cloud_free_tier_only=True)
        plan = self._plan(cfg)
        self.assertIsNone(plan.primary)

    def test_gate_off_allows_paid_selection(self):
        # Strict mode is OPT-IN — default off, paid selection works
        # when the user hasn't enabled free-only.
        cfg = _cfg(cloud_free_tier_only=False)
        plan = self._plan(cfg)
        self.assertIsNotNone(plan.primary)
        self.assertEqual(plan.primary.provider, "gemini")

    def test_default_config_off(self):
        from core.config import DEFAULT_CONFIG
        self.assertFalse(
            DEFAULT_CONFIG["ai"].get("cloud_free_tier_only"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
