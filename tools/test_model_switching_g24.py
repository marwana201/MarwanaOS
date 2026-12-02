"""G2.4 tests: model switching, lifecycle guard, vision config (mocked)."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.ai_lab as lab
from core import ai_model_router as router
from core.config import DEFAULT_CONFIG


MODELS = [
    {"name": "qwen2.5:1.5b", "capabilities": ["completion"]},
    {"name": "qwen3-vl:2b", "capabilities": ["completion", "vision", "thinking"]},
    {"name": "qwen3-vl:4b", "capabilities": ["completion", "vision", "thinking"]},
]


class TestConfigDefaults(unittest.TestCase):
    def test_vision_keys_present(self):
        ai = DEFAULT_CONFIG["ai"]
        self.assertIn("vision_model", ai)
        self.assertEqual(ai["vision_model"], "")
        self.assertIn("vision_think", ai)
        self.assertIsNone(ai["vision_think"])


class TestRouterPreference(unittest.TestCase):
    def _route(self, cfg):
        with mock.patch.object(lab, "ollama_models_detailed",
                               return_value=MODELS):
            return router.route("beschrijf", [object()], mode_label=None,
                                config=cfg, ram_available_mb=16000)

    def test_auto_picks_first_vision_mode(self):
        d = self._route({"ai": {}})
        self.assertEqual(d.model, "qwen3-vl:2b")
        self.assertEqual(d.mode_name, "Vision (snel)")
        self.assertIsNone(d.error)

    def test_vision_model_config_preferred(self):
        d = self._route({"ai": {"vision_model": "Vision (kwaliteit)"}})
        self.assertEqual(d.model, "qwen3-vl:4b")
        self.assertEqual(d.mode_name, "Vision (kwaliteit)")

    def test_vision_model_unknown_falls_back_to_auto(self):
        d = self._route({"ai": {"vision_model": "Bestaat niet"}})
        self.assertEqual(d.model, "qwen3-vl:2b")

    def test_last_vision_mode_still_supported(self):
        d = self._route({"ai": {"last_vision_mode": "Vision (kwaliteit)"}})
        self.assertEqual(d.model, "qwen3-vl:4b")


class TestModelLifecycle(unittest.TestCase):
    def setUp(self):
        lab._ACTIVE_REQUESTS.clear()

    def tearDown(self):
        lab._ACTIVE_REQUESTS.clear()

    def test_acquire_release(self):
        self.assertFalse(lab.model_is_active("m"))
        lab._acquire_model("m")
        self.assertTrue(lab.model_is_active("m"))
        lab._acquire_model("m")
        lab._release_model("m")
        self.assertTrue(lab.model_is_active("m"))
        lab._release_model("m")
        self.assertFalse(lab.model_is_active("m"))

    def test_unload_refused_while_active(self):
        lab._acquire_model("qwen3-vl:2b")
        with mock.patch.object(lab, "urlopen",
                               side_effect=AssertionError("mag niet callen")):
            self.assertFalse(lab.unload_ollama_model("qwen3-vl:2b"))
        lab._release_model("qwen3-vl:2b")

    def test_unload_proceeds_when_idle(self):
        resp = mock.MagicMock()
        resp.__enter__ = mock.MagicMock(return_value=resp)
        resp.__exit__ = mock.MagicMock(return_value=False)
        with mock.patch.object(lab, "urlopen", return_value=resp) as u:
            self.assertTrue(lab.unload_ollama_model("qwen3-vl:2b"))
            u.assert_called_once()

    def test_stream_marks_model_active_during_iteration(self):
        seen = {}

        def fake_impl(model, *a, **kw):
            seen["active_during"] = lab.model_is_active(model)
            yield "tekst"

        with mock.patch.object(lab, "_ollama_chat_stream_impl", fake_impl):
            out = list(lab.ollama_chat_stream(
                "qwen3-vl:2b", [], " hoi ", check_intent=False))
        self.assertEqual(out, ["tekst"])
        self.assertTrue(seen["active_during"])
        self.assertFalse(lab.model_is_active("qwen3-vl:2b"))

    def test_stream_releases_on_error(self):
        def fake_impl(model, *a, **kw):
            raise RuntimeError("boom")
            yield

        with mock.patch.object(lab, "_ollama_chat_stream_impl", fake_impl):
            with self.assertRaises(RuntimeError):
                list(lab.ollama_chat_stream(
                    "qwen3-vl:2b", [], " hoi ", check_intent=False))
        self.assertFalse(lab.model_is_active("qwen3-vl:2b"))

    def test_chat_marks_model_active(self):
        seen = {}

        def fake_impl(model, *a, **kw):
            seen["active"] = lab.model_is_active(model)
            return "ok"

        with mock.patch.object(lab, "_ollama_chat_impl", fake_impl):
            self.assertEqual(
                lab.ollama_chat("qwen2.5:1.5b", [], " hoi ",
                                check_intent=False), "ok")
        self.assertTrue(seen["active"])
        self.assertFalse(lab.model_is_active("qwen2.5:1.5b"))


class TestModeMetadata(unittest.TestCase):
    def test_vision_modes_keep_alive_and_flag(self):
        for name in ("Vision (snel)", "Vision (kwaliteit)"):
            mode = lab.MODEL_MODES[name]
            self.assertTrue(mode.get("vision"))
            self.assertEqual(mode["keep_alive"], "3m")
            self.assertIn(mode["model"], {"qwen3-vl:2b", "qwen3-vl:4b"})

    def test_available_model_modes_expose_vision(self):
        modes = lab.available_model_modes(MODELS)
        by_name = {m["name"]: m for m in modes}
        self.assertTrue(by_name["Vision (snel)"]["vision"])
        self.assertTrue(by_name["Vision (snel)"]["available"])
        self.assertTrue(by_name["Vision (kwaliteit)"]["vision"])
        self.assertTrue(by_name["Vision (kwaliteit)"]["available"])
        self.assertNotIn("vision", by_name["Balanced+ Mode"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
