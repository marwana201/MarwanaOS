"""G3.5.1 — model catalog, provider switching & status tests (offline).

Covers: local/cloud catalog normalization, categorization, hardware
warnings, filtering, favorites, cloud model display/api mapping,
provider status snapshots, and provider-switching sequences through
plan_for_chat. All mocked — no API calls, isolated data dir.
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
    prefix="marwanaos-g351-")

from core import ai_catalog
from core.ai_providers import chat_bridge, router
from core.ai_model_router import RouteDecision


def local_model(name, size_gb, caps=()):
    return {"name": name, "size": int(size_gb * 1024 ** 3),
            "capabilities": list(caps)}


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


MODELS = [
    local_model("qwen2.5:0.5b", 0.4),
    local_model("qwen2.5:1.5b", 1.0),
    local_model("qwen3:1.7b", 1.4),
    local_model("qwen3-vl:4b", 2.5, caps=["vision", "completion"]),
    local_model("qwen2.5-coder:7b", 4.7, caps=["completion"]),
    local_model("llama3.3:70b", 42.0, caps=["completion"]),
]


# =====================================================================
# Catalog — local
# =====================================================================

class TestLocalCatalog(unittest.TestCase):
    def test_entry_normalization(self):
        e = ai_catalog.local_entry(MODELS[3])
        self.assertEqual(e["provider"], "ollama")
        self.assertTrue(e["vision"])
        self.assertIn("vision", e["categories"])
        self.assertFalse(e["ram_warning"])

    def test_ram_warning_over_9gb(self):
        e = ai_catalog.local_entry(MODELS[5])
        self.assertTrue(e["ram_warning"])
        self.assertIn("krachtig", e["categories"])

    def test_small_model_is_snel(self):
        e = ai_catalog.local_entry(MODELS[0])
        self.assertIn("snel", e["categories"])

    def test_code_model_flagged(self):
        e = ai_catalog.local_entry(MODELS[4])
        self.assertIn("code", e["categories"])

    def test_recommended_only_installed(self):
        rec = ai_catalog.recommended_local(MODELS)
        self.assertIn("vision", rec)
        self.assertIn("code", rec)
        # every recommendation must be an installed model name
        names = {m["name"] for m in MODELS}
        for v in rec.values():
            self.assertIn(v, names)

    def test_recommended_empty_when_offline(self):
        self.assertEqual(ai_catalog.recommended_local(None), {})
        self.assertEqual(ai_catalog.recommended_local([]), {})

    def test_no_invented_capabilities(self):
        # A model without reported vision caps must NOT be vision.
        e = ai_catalog.local_entry(MODELS[1])
        self.assertFalse(e["vision"])
        self.assertNotIn("vision", e["capabilities"])


# =====================================================================
# Catalog — cloud
# =====================================================================

class _MI:
    def __init__(self, name, vision=False, streaming=True,
                 ctx=1000000):
        self.name = name
        self.display_name = name.title()
        self.supports_vision = vision
        self.supports_streaming = streaming
        self.context_tokens = ctx


class TestCloudCatalog(unittest.TestCase):
    def test_entry_fields(self):
        e = ai_catalog.cloud_entry(_MI("gemini-3.8-flash",
                                       vision=True))
        self.assertEqual(e["provider"], "gemini")
        self.assertTrue(e["vision"])
        self.assertIn("streaming", e["capabilities"])
        self.assertEqual(e["context_tokens"], 1000000)

    def test_free_tier_table_not_discovery(self):
        # G3.5.2-EXTRA: free tier comes ONLY from the verified table —
        # discovery itself never upgrades an unknown model.
        self.assertEqual(
            ai_catalog.cloud_entry(
                _MI("gemini-3.8-flash"))["free_tier"], "free")
        self.assertEqual(
            ai_catalog.cloud_entry(
                _MI("gemini-3.5-flash-lite"))["free_tier"], "free")
        self.assertEqual(
            ai_catalog.cloud_entry(
                _MI("gemini-9.9-mystery"))["free_tier"], "unknown")
        self.assertEqual(
            ai_catalog.cloud_entry(
                _MI("gemini-4-argon"))["free_tier"], "paid")

    def test_non_vision_model(self):
        e = ai_catalog.cloud_entry(_MI("gemini-3.1-flash-lite"))
        self.assertFalse(e["vision"])


# =====================================================================
# Filtering & favorites
# =====================================================================

class TestCatalogFilter(unittest.TestCase):
    def setUp(self):
        self.entries = (ai_catalog.local_catalog(MODELS)
                        + ai_catalog.cloud_catalog(
                            [_MI("gemini-3.8-flash", vision=True),
                             _MI("gemini-3.1-flash-lite")]))

    def test_query_filter(self):
        out = ai_catalog.filter_catalog(self.entries, query="coder")
        self.assertEqual(len(out), 1)
        self.assertIn("coder", out[0]["name"])

    def test_provider_filter(self):
        out = ai_catalog.filter_catalog(self.entries, provider="gemini")
        self.assertTrue(all(e["provider"] == "gemini" for e in out))
        self.assertEqual(len(out), 2)

    def test_category_filter(self):
        out = ai_catalog.filter_catalog(self.entries, category="vision")
        self.assertTrue(all("vision" in e["categories"] for e in out))

    def test_vision_only(self):
        out = ai_catalog.filter_catalog(self.entries, vision_only=True)
        self.assertTrue(all(e["vision"] for e in out))
        self.assertGreaterEqual(len(out), 2)

    def test_sort_by_size(self):
        out = ai_catalog.filter_catalog(
            self.entries, provider="ollama", sort="size")
        sizes = [e["size_gb"] for e in out]
        self.assertEqual(sizes, sorted(sizes))

    def test_favorites_roundtrip(self):
        ai = {}
        self.assertTrue(ai_catalog.toggle_favorite(ai, "ollama", "m1"))
        self.assertTrue(ai_catalog.is_favorite(ai, "ollama", "m1"))
        self.assertFalse(ai_catalog.is_favorite(ai, "ollama", "m2"))
        self.assertFalse(ai_catalog.toggle_favorite(ai, "ollama", "m1"))
        self.assertEqual(ai_catalog.get_favorites(ai), [])

    def test_favorites_scoped_per_provider(self):
        ai = {}
        ai_catalog.toggle_favorite(ai, "ollama", "x")
        self.assertFalse(ai_catalog.is_favorite(ai, "gemini", "x"))


# =====================================================================
# Cloud model choice mapping
# =====================================================================

class TestCloudModelChoice(unittest.TestCase):
    NAMES = {"Gemini 3.8 Flash": "gemini-3.8-flash",
             "Gemini 3.1 Flash Lite": "gemini-3.1-flash-lite"}

    def test_display_maps_to_api(self):
        api, disp = ai_catalog.cloud_model_choice(
            "Gemini 3.8 Flash", self.NAMES,
            empty_labels=("— geen —",))
        self.assertEqual(api, "gemini-3.8-flash")
        self.assertEqual(disp, "Gemini 3.8 Flash")

    def test_empty_label_clears(self):
        api, disp = ai_catalog.cloud_model_choice(
            "— geen —", self.NAMES, empty_labels=("— geen —",))
        self.assertEqual((api, disp), ("", ""))

    def test_unknown_display_kept_as_api(self):
        # A stale/unknown label must never map to a wrong model.
        api, disp = ai_catalog.cloud_model_choice(
            "Gemini 9 Ultra", self.NAMES, empty_labels=("— geen —",))
        self.assertEqual(api, "Gemini 9 Ultra")
        self.assertEqual(disp, "Gemini 9 Ultra")

    def test_api_name_roundtrip_via_display(self):
        # What settings stores must restore the same menu selection.
        api, disp = ai_catalog.cloud_model_choice(
            "Gemini 3.1 Flash Lite", self.NAMES,
            empty_labels=("— geen —",))
        reverse = {v: k for k, v in self.NAMES.items()}
        self.assertEqual(reverse[api], disp)


# =====================================================================
# Provider status snapshot
# =====================================================================

class TestStatusSnapshot(unittest.TestCase):
    def test_local_only_effective_ollama(self):
        snap = ai_catalog.provider_status_snapshot(
            {"provider_mode": "local_only"})
        self.assertEqual(snap["effective_provider"], "ollama")
        self.assertEqual(snap["mode"], "local_only")

    def test_cloud_only_effective_gemini(self):
        snap = ai_catalog.provider_status_snapshot(
            {"provider_mode": "cloud_only", "cloud_enabled": True})
        self.assertEqual(snap["effective_provider"], "gemini")

    def test_cloud_only_disabled_is_none(self):
        snap = ai_catalog.provider_status_snapshot(
            {"provider_mode": "cloud_only", "cloud_enabled": False})
        self.assertEqual(snap["effective_provider"], "none")

    def test_hybrid_without_key_stays_ollama(self):
        snap = ai_catalog.provider_status_snapshot(
            {"provider_mode": "hybrid_auto", "cloud_enabled": True},
            key_status="missing")
        self.assertEqual(snap["effective_provider"], "ollama")
        self.assertFalse(snap["cloud_ready"])

    def test_hybrid_with_key_shows_cloud_possible(self):
        snap = ai_catalog.provider_status_snapshot(
            {"provider_mode": "hybrid_auto", "cloud_enabled": True},
            key_status="connected")
        self.assertEqual(snap["effective_provider"], "gemini?")
        self.assertTrue(snap["cloud_ready"])

    def test_enabled_without_key_not_ready(self):
        # 'Enabled' alone must never look 'ready'.
        snap = ai_catalog.provider_status_snapshot(
            {"provider_mode": "hybrid_auto", "cloud_enabled": True},
            key_status="missing")
        self.assertFalse(snap["cloud_ready"])

    def test_invalid_mode_falls_back_local(self):
        snap = ai_catalog.provider_status_snapshot(
            {"provider_mode": "bogus"})
        self.assertEqual(snap["mode"], "local_only")


# =====================================================================
# Provider switching sequences (config = single source of truth)
# =====================================================================

class TestProviderSwitching(unittest.TestCase):
    """Simulate Local→Cloud→Local etc. by mutating the config dict that
    plan_for_chat reads — exactly what happens when Settings saves."""

    def _plan(self, cfg):
        return chat_bridge.plan_for_chat(
            "hallo", images=None, prefer_cloud=False,
            ask_consent=lambda: True, config=cfg)

    def test_local_to_cloud_to_local(self):
        cfg = ai_cfg()
        # Start local_only
        cfg["ai"]["provider_mode"] = "local_only"
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg)
            self.assertIsNone(plan)  # legacy local path
        # Switch to hybrid
        cfg["ai"]["provider_mode"] = "hybrid_auto"
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg)
            self.assertEqual(plan.primary.provider, "ollama")
            self.assertTrue(chat_bridge.plan_involves_cloud(plan))
        # Back to local_only — cloud must vanish entirely
        cfg["ai"]["provider_mode"] = "local_only"
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg)
            self.assertIsNone(plan)

    def test_cloud_only_no_local_fallback(self):
        cfg = ai_cfg(provider_mode="cloud_only")
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg)
        self.assertEqual(plan.primary.provider, "gemini")
        self.assertFalse(plan.fallbacks)

    def test_model_switch_changes_cloud_target(self):
        cfg = ai_cfg(cloud_model_caps={
            "gemini-3.8-flash": {"vision": True},
            "gemini-3.1-flash-lite": {"vision": True}})
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg)
            cloud_targets = [t for t in
                             [plan.primary] + plan.fallbacks
                             if t.provider == "gemini"]
            self.assertEqual(cloud_targets[0].model,
                             "gemini-3.8-flash")
        cfg["ai"]["cloud_model"] = "gemini-3.1-flash-lite"
        cfg["ai"]["cloud_model_display"] = "Gemini 3.1 Flash Lite"
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg)
            cloud_targets = [t for t in
                             [plan.primary] + plan.fallbacks
                             if t.provider == "gemini"]
            self.assertEqual(cloud_targets[0].model,
                             "gemini-3.1-flash-lite")

    def test_repeated_switches_stable(self):
        cfg = ai_cfg()
        for mode in ("hybrid_auto", "local_only", "cloud_only",
                     "local_only", "hybrid_auto"):
            cfg["ai"]["provider_mode"] = mode
            with local_ok(), budget_ok():
                plan, _ = self._plan(cfg)
            if mode == "local_only":
                self.assertIsNone(plan)
            else:
                self.assertIsNotNone(plan)

    def test_running_request_unaffected_by_later_switch(self):
        # A plan is a snapshot: mutating config after planning cannot
        # change the in-flight request's targets.
        cfg = ai_cfg(provider_mode="hybrid_auto")
        with local_ok(), budget_ok():
            plan, _ = self._plan(cfg)
        primary_before = plan.primary.provider
        cfg["ai"]["provider_mode"] = "cloud_only"
        self.assertEqual(plan.primary.provider, primary_before)
        self.assertEqual(plan.mode, "hybrid_auto")


# =====================================================================
# Advanced-limits validation (save_adv logic, pure equivalent)
# =====================================================================

class TestLimitSanitization(unittest.TestCase):
    """Mirror of settings.save_adv clamps — budget 0 stays fail-closed,
    garbage input falls back to defaults, never enables cloud."""

    def _num(self, var_get, default, lo=None, hi=None):
        try:
            v = float(var_get())
        except (TypeError, ValueError):
            return default
        if lo is not None:
            v = max(lo, v)
        if hi is not None:
            v = min(hi, v)
        return v

    def test_budget_zero_stays_zero(self):
        self.assertEqual(self._num(lambda: "0", 0.0, 0.0), 0.0)

    def test_garbage_budget_defaults_zero(self):
        self.assertEqual(self._num(lambda: "abc", 0.0, 0.0), 0.0)

    def test_daily_limit_clamped(self):
        self.assertEqual(self._num(lambda: "-5", 50, 0, 100000), 0)
        self.assertEqual(self._num(lambda: "999999", 50, 0, 100000),
                         100000)

    def test_tokens_min_one(self):
        self.assertEqual(self._num(lambda: "0", 1024, 1, 100000), 1)

    def test_context_window_bounds(self):
        self.assertEqual(self._num(lambda: "500", 12, 0, 100), 100)


if __name__ == "__main__":
    unittest.main(verbosity=2)
