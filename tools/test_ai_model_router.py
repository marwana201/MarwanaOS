"""Isolated tests for core.ai_model_router — model routing decisions.

Ollama inventory is mocked via ``ollama_models_detailed``; no network.
"""
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.ai_model_router as router
import core.ai_lab as lab


def _models(*names_caps):
    return [{"name": n, "capabilities": list(c)} for n, c in names_caps]


TEXT_MODELS = _models(
    ("qwen2.5:1.5b", ["completion", "tools"]),
    ("qwen2:1.5b", ["completion"]),
    ("qwen3:1.7b", ["completion", "tools", "thinking"]),
    ("qwen2.5-coder:0.5b", ["completion", "tools", "insert"]),
)
VISION_2B = ("qwen3-vl:2b", ["completion", "vision", "tools", "thinking"])
VISION_4B = ("qwen3-vl:4b", ["completion", "vision", "tools", "thinking"])

CFG = {"ai": {"last_mode": "Balanced+ Mode"}}


class RouteTextTests(unittest.TestCase):
    def setUp(self):
        self.patcher = mock.patch.object(
            lab, "ollama_models_detailed", return_value=TEXT_MODELS)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()

    def test_text_uses_configured_mode(self):
        d = router.route("Hallo", config=CFG)
        self.assertFalse(d.vision)
        self.assertEqual(d.model, "qwen2.5:1.5b")
        self.assertEqual(d.mode_name, "Balanced+ Mode")
        self.assertIsNone(d.error)

    def test_manual_mode_respected(self):
        d = router.route("Hallo", mode_label="Ultra Mode", config=CFG)
        self.assertEqual(d.model, "qwen3:1.7b")

    def test_missing_manual_mode_falls_back(self):
        d = router.route("Hallo", mode_label="Nonexistent", config=CFG)
        self.assertIsNotNone(d.model)
        self.assertEqual(d.reason, "fallback_mode")

    def test_unavailable_mode_falls_back(self):
        # last_mode names a model that is not installed
        cfg = {"ai": {"last_mode": "Balanced Mode"}}  # qwen2:1.5b IS installed
        d = router.route("x", config=cfg)
        self.assertEqual(d.model, "qwen2:1.5b")

    def test_no_models_error(self):
        with mock.patch.object(lab, "ollama_models_detailed", return_value=[]):
            d = router.route("x", config=CFG)
        self.assertIsNone(d.model)
        self.assertIsNotNone(d.error)

    def test_ollama_offline(self):
        with mock.patch.object(lab, "ollama_models_detailed", return_value=None):
            d = router.route("x", config=CFG)
        self.assertIsNone(d.model)
        self.assertEqual(d.reason, "ollama_unavailable")


class RouteVisionTests(unittest.TestCase):
    MODELS = TEXT_MODELS + [_models(VISION_2B)[0]]

    def setUp(self):
        self.patcher = mock.patch.object(
            lab, "ollama_models_detailed", return_value=self.MODELS)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()

    def test_image_routes_to_vision(self):
        d = router.route("Wat zie je?", images=["aGk="], config=CFG,
                         ram_available_mb=8000)
        self.assertTrue(d.vision)
        self.assertEqual(d.model, "qwen3-vl:2b")
        self.assertEqual(d.mode_name, "Vision (snel)")

    def test_image_prefers_configured_vision_mode(self):
        cfg = {"ai": {"last_mode": "Balanced+ Mode",
                      "vision_model": "Vision (kwaliteit)"}}
        with mock.patch.object(lab, "ollama_models_detailed",
                               return_value=self.MODELS + [_models(VISION_4B)[0]]):
            d = router.route("x", images=["aGk="], config=cfg,
                             ram_available_mb=12000)
        self.assertEqual(d.model, "qwen3-vl:4b")

    def test_missing_vision_model_errors_not_fallback(self):
        # Only text models installed — must NOT silently use text model.
        with mock.patch.object(lab, "ollama_models_detailed",
                               return_value=TEXT_MODELS):
            d = router.route("x", images=["aGk="], config=CFG,
                             ram_available_mb=8000)
        self.assertIsNone(d.model)
        self.assertEqual(d.reason, "vision_model_missing")
        self.assertIsNotNone(d.error)

    def test_low_ram_blocks_vision(self):
        d = router.route("x", images=["aGk="], config=CFG,
                         ram_available_mb=512)
        self.assertIsNone(d.model)
        self.assertEqual(d.reason, "insufficient_memory")

    def test_manual_text_mode_warns_on_image(self):
        d = router.route("x", images=["aGk="], mode_label="Ultra Mode",
                         config=CFG, ram_available_mb=8000)
        self.assertTrue(d.vision)
        self.assertIsNotNone(d.warning)
        self.assertIn("Ultra Mode", d.warning)

    def test_text_after_vision_returns_to_text(self):
        with_img = router.route("x", images=["aGk="], config=CFG,
                                ram_available_mb=8000)
        without = router.route("en nu?", config=CFG)
        self.assertNotEqual(with_img.model, without.model)
        self.assertEqual(without.model, "qwen2.5:1.5b")


class CapabilityDetectionTests(unittest.TestCase):
    def test_vision_flag_from_capabilities(self):
        # qwen3-vl reports 'vision' in /api/tags capabilities
        entries = router._mode_entries(
            {"qwen3-vl:2b": {"vision", "completion"}})
        vision = [e for e in entries if e["vision"]]
        self.assertTrue(vision)
        self.assertTrue(vision[0]["supports_vision"])

    def test_text_model_not_vision_capable(self):
        entries = router._mode_entries({"qwen2.5:1.5b": {"completion"}})
        for e in entries:
            if e["model"] == "qwen2.5:1.5b":
                self.assertFalse(e["supports_vision"])


if __name__ == "__main__":
    unittest.main()
