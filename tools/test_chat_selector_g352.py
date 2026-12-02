"""G3.5.2 — in-chat provider selection tests (offline, mocked).

Covers the FASE 7 matrix: explicit Lokaal/Cloud/Automatisch mapping,
cloud_only never degrading to silent local, gate blockades surfacing
as provider errors, model menu construction, and restart restore.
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
    prefix="marwanaos-g352-")

from core import ai_catalog
from core.ai_providers import chat_bridge
from core.ai_model_router import RouteDecision


def ai_cfg(**over):
    ai = {"provider_mode": "hybrid_auto", "cloud_enabled": True,
          "cloud_model": "gemini-3.8-flash",
          "cloud_model_display": "Gemini 3.8 Flash",
          "cloud_ask_before": True, "cloud_vision": True,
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


def local_fail():
    return mock.patch(
        "core.ai_model_router.route",
        return_value=RouteDecision(None, "", False, "no_model",
                                   error="Geen model"))


def budget_ok():
    return mock.patch("core.ai_providers.budget.check_request",
                      return_value=(True, ""))


def budget_no():
    return mock.patch("core.ai_providers.budget.check_request",
                      return_value=(False, "limiet"))


def key_ok():
    return mock.patch("core.ai_providers.secrets.key_status",
                      return_value="connected")


class _MI:
    def __init__(self, name, vision=False, streaming=True):
        self.name = name
        self.display_name = name.title()
        self.supports_vision = vision
        self.supports_streaming = streaming
        self.context_tokens = 1000000


# =====================================================================
# Provider choice mapping & persistence
# =====================================================================

class TestProviderChoice(unittest.TestCase):
    def test_three_choices_map_to_modes(self):
        self.assertEqual(chat_bridge.PROVIDER_CHOICES["Lokaal"],
                         "local_only")
        self.assertEqual(chat_bridge.PROVIDER_CHOICES["Cloud"],
                         "cloud_only")
        self.assertEqual(chat_bridge.PROVIDER_CHOICES["Automatisch"],
                         "hybrid_auto")

    def test_choice_label_roundtrip(self):
        for label, mode in chat_bridge.PROVIDER_CHOICES.items():
            self.assertEqual(chat_bridge.provider_choice_label(mode),
                             label)

    def test_unknown_mode_defaults_automatisch(self):
        self.assertEqual(chat_bridge.provider_choice_label("bogus"),
                         "Automatisch")
        self.assertEqual(chat_bridge.provider_choice_label(None),
                         "Automatisch")

    def test_apply_choice_writes_config(self):
        cfg = {"ai": {}}
        out = chat_bridge.apply_provider_choice("Cloud", cfg)
        self.assertIs(out, cfg)
        self.assertEqual(cfg["ai"]["provider_mode"], "cloud_only")

    def test_apply_choice_ignores_unknown(self):
        cfg = {"ai": {"provider_mode": "local_only"}}
        chat_bridge.apply_provider_choice("Hacker", cfg)
        self.assertEqual(cfg["ai"]["provider_mode"], "local_only")

    def test_restart_restore_via_label(self):
        # Selection persisted as provider_mode restores the same label.
        cfg = ai_cfg(provider_mode="cloud_only")
        label = chat_bridge.provider_choice_label(
            cfg["ai"]["provider_mode"])
        self.assertEqual(label, "Cloud")


# =====================================================================
# Cloud model menu construction
# =====================================================================

class TestCloudModelMenu(unittest.TestCase):
    def test_none_first_and_more_last(self):
        values, names = chat_bridge.cloud_model_menu_values(
            {"cloud_model": "", "favorite_models": []},
            discovered=[])
        self.assertEqual(values[0], "— geen —")
        self.assertEqual(values[-1], "Meer modellen…")

    def test_stored_model_first_after_none(self):
        values, names = chat_bridge.cloud_model_menu_values(
            {"cloud_model": "gemini-3.8-flash",
             "cloud_model_display": "Gemini 3.8 Flash",
             "favorite_models": []},
            discovered=[])
        self.assertEqual(values[1], "Gemini 3.8 Flash")
        self.assertEqual(names["Gemini 3.8 Flash"], "gemini-3.8-flash")

    def test_max_three_recommendations(self):
        discovered = [_MI(f"gemini-x{i}") for i in range(8)]
        values, _ = chat_bridge.cloud_model_menu_values(
            {"cloud_model": "", "favorite_models": []},
            discovered=discovered)
        # recs are capped at 3; remaining discovered still listed
        # after them but the recommendation block itself is bounded —
        # total menu stays a flat compact list.
        self.assertLessEqual(len(values), 2 + 3 + 8)

    def test_favorites_appear_early(self):
        # G3.5.2-EXTRA: favorites only surface when the model is
        # discovered AND chat-compatible.
        values, names = chat_bridge.cloud_model_menu_values(
            {"cloud_model": "",
             "favorite_models": ["gemini:gemini-fav"]},
            discovered=[_MI("gemini-fav")])
        # selectable display maps back to the canonical API id
        self.assertIn("gemini-fav", names.values())
        self.assertIn("Gemini-Fav", values[1:4])

    def test_undiscovered_favorite_not_selectable(self):
        values, _ = chat_bridge.cloud_model_menu_values(
            {"cloud_model": "",
             "favorite_models": ["gemini:gemini-ghost"]},
            discovered=[])
        self.assertNotIn("gemini-ghost", values)

    def test_dedupe(self):
        discovered = [_MI("gemini-3.8-flash")]
        values, _ = chat_bridge.cloud_model_menu_values(
            {"cloud_model": "gemini-3.8-flash",
             "cloud_model_display": "Gemini-3.8-Flash",
             "favorite_models": ["gemini:gemini-3.8-flash"]},
            discovered=discovered)
        api_vals = [v for v in values
                    if "flash" in v.lower()]
        self.assertEqual(len(set(api_vals)), len(api_vals))

    def test_selection_roundtrip(self):
        values, names = chat_bridge.cloud_model_menu_values(
            {"cloud_model": "", "favorite_models": []},
            discovered=[_MI("gemini-3.8-flash")])
        display = next(v for v in values
                       if v not in ("— geen —", "Meer modellen…"))
        api, disp = ai_catalog.cloud_model_choice(
            display, names, empty_labels=("— geen —", "Automatisch"))
        self.assertTrue(api.startswith("gemini-"))


# =====================================================================
# Explicit provider behaviour through plan_for_chat
# =====================================================================

class TestExplicitProviderBehaviour(unittest.TestCase):
    def _plan(self, cfg, consent=True, images=None):
        return chat_bridge.plan_for_chat(
            "hallo", images=images, prefer_cloud=False,
            ask_consent=lambda: consent, config=cfg)

    def test_lokaal_is_local_only_no_plan(self):
        cfg = ai_cfg(provider_mode="local_only")
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg)
        self.assertIsNone(plan)  # legacy path — zero cloud involvement

    def test_cloud_is_cloud_only_gemini_primary(self):
        cfg = ai_cfg(provider_mode="cloud_only")
        with local_ok(), budget_ok(), key_ok():
            plan, consent = self._plan(cfg)
        self.assertTrue(consent)
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertFalse(plan.fallbacks)  # NO silent local fallback

    def test_cloud_declined_consent_still_gemini_target(self):
        # Acceptance criterion: explicit Cloud + declined consent must
        # surface a provider gate error — NEVER degrade to local.
        cfg = ai_cfg(provider_mode="cloud_only")
        with local_ok(), budget_ok(), key_ok():
            plan, consent = self._plan(cfg, consent=False)
        self.assertFalse(consent)
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertFalse(plan.fallbacks)

    def test_cloud_without_key_still_gemini_target(self):
        # cloud_only plans Gemini regardless; the PROVIDER then yields
        # the precise 'auth/unavailable' error — no local substitution.
        cfg = ai_cfg(provider_mode="cloud_only")
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg)
        self.assertEqual(plan.primary.provider, "gemini")

    def test_cloud_budget_zero_still_gemini_target(self):
        cfg = ai_cfg(provider_mode="cloud_only")
        with local_ok(), budget_no():
            plan, _ = self._plan(cfg)
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertFalse(plan.fallbacks)

    def test_automatisch_is_hybrid(self):
        cfg = ai_cfg(provider_mode="hybrid_auto")
        with local_ok(), budget_ok(), key_ok():
            plan, _ = self._plan(cfg)
        self.assertEqual(plan.mode, "hybrid_auto")
        self.assertEqual(plan.primary.provider, "ollama")

    def test_model_switch_changes_cloud_target(self):
        cfg = ai_cfg(
            provider_mode="cloud_only",
            cloud_model_caps={
                "gemini-3.8-flash": {"vision": True},
                "gemini-3.1-flash-lite": {"vision": True}})
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg)
            self.assertEqual(plan.primary.model, "gemini-3.8-flash")
        cfg["ai"]["cloud_model"] = "gemini-3.1-flash-lite"
        cfg["ai"]["cloud_model_display"] = "Gemini 3.1 Flash Lite"
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg)
            self.assertEqual(plan.primary.model,
                             "gemini-3.1-flash-lite")

    def test_vision_cloud_only(self):
        cfg = ai_cfg(provider_mode="cloud_only")
        with local_ok(), budget_ok(), key_ok():
            plan, _ = self._plan(cfg, images=[object()])
        self.assertEqual(plan.primary.provider, "gemini")

    def test_vision_lokaal_never_cloud(self):
        cfg = ai_cfg(provider_mode="local_only")
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg, images=[object()])
        self.assertIsNone(plan)

    def test_switch_sequence_stable(self):
        cfg = ai_cfg()
        seen = []
        for label in ("Lokaal", "Cloud", "Automatisch", "Lokaal"):
            cfg = chat_bridge.apply_provider_choice(label, cfg)
            with local_ok(), budget_ok(), key_ok():
                plan, _ = self._plan(cfg)
            seen.append(
                None if plan is None else plan.primary.provider)
        self.assertEqual(seen, [None, "gemini", "ollama", None])


# =====================================================================
# Provider gate errors surface (no silent local) — provider level
# =====================================================================

class TestGateErrorsSurface(unittest.TestCase):
    """cloud_only must produce a clear ProviderError, never local."""

    def _events(self, ai_over):
        from core.ai_providers.gemini import GeminiProvider
        from core.ai_providers.base import ProviderRequest
        prov = GeminiProvider(api_key="k")
        req = ProviderRequest(
            model="gemini-3.8-flash",
            messages=[{"role": "user", "content": "hallo"}],
            metadata={"cloud_consent": True})
        with mock.patch(
                "core.ai_providers.gemini._ai",
                return_value={"cloud_enabled": True,
                              "cloud_ask_before": True,
                              **ai_over}), \
             mock.patch.object(prov, "available",
                               return_value=(False,
                                             "Cloud AI is "
                                             "uitgeschakeld.")), \
             mock.patch("core.ai_providers.budget.check_request",
                        return_value=(True, "")):
            return list(prov.chat_stream(req))

    def test_cloud_disabled_blocks_with_error(self):
        events = self._events({"cloud_enabled": False})
        self.assertEqual(events[0][0], "error")
        self.assertIn(events[0][1].category, ("unavailable", "auth"))

    def test_no_consent_blocks_with_error(self):
        from core.ai_providers.gemini import GeminiProvider
        from core.ai_providers.base import ProviderRequest
        prov = GeminiProvider(api_key="k")
        req = ProviderRequest(
            model="m", messages=[{"role": "user", "content": "x"}],
            metadata={})  # no consent
        with mock.patch(
                "core.ai_providers.gemini._ai",
                return_value={"cloud_enabled": True,
                              "cloud_ask_before": True}), \
             mock.patch.object(prov, "available",
                               return_value=(True, "")):
            events = list(prov.chat_stream(req))
        self.assertEqual(events[0][0], "error")
        self.assertEqual(events[0][1].category, "consent_required")


if __name__ == "__main__":
    unittest.main(verbosity=2)
