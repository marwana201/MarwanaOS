"""G2.3 tests: chat vision-integration helpers (non-GUI, mocked Ollama)."""
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.ai_lab as lab
from apps.marwana_chat import MarwanaChat
from core.ai_vision import VISION_EXTENSIONS

ROOT = Path(__file__).resolve().parents[1]


def _stub(files):
    return SimpleNamespace(_attached_files=[Path(f) for f in files])


def test_attachment_context_skips_vision_images():
    with tempfile.TemporaryDirectory() as tmp:
        py = Path(tmp) / "code.py"
        py.write_text("print('hi')", encoding="utf-8")
        stub = SimpleNamespace(_attached_files=[Path("foto.png"), py])
        ctx = MarwanaChat._build_attachment_context(stub)
    assert "foto.png" not in ctx
    assert "code.py" in ctx and "print('hi')" in ctx


def test_attachment_context_unsupported_image_note():
    stub = _stub(["animatie.gif"])
    ctx = MarwanaChat._build_attachment_context(stub)
    assert "animatie.gif" in ctx
    assert "vision-pipeline" in ctx


def test_attachment_context_vision_only_returns_empty():
    stub = _stub(["a.png", "b.webp"])
    assert MarwanaChat._build_attachment_context(stub) == ""


def test_attachment_context_no_files():
    assert MarwanaChat._build_attachment_context(_stub([])) == ""


def test_vision_extensions_match_pipeline():
    assert VISION_EXTENSIONS == {".png", ".jpg", ".jpeg", ".webp"}


def _cfg(extra=None):
    return {"ai": dict(extra or {})}


def test_resolve_think_auto_disables_for_thinking_vision_model():
    models = [{"name": "qwen3-vl:2b",
               "capabilities": ["completion", "vision", "thinking"]}]
    with patch.object(lab, "ollama_models_detailed", return_value=models), \
         patch.object(lab, "load_config", return_value=_cfg()):
        # Image request on a thinking model -> think disabled (measured ~8x
        # faster first token on the target CPU-only hardware).
        assert lab._resolve_think("qwen3-vl:2b", [object()], None) is False
        # Text-only requests are never touched.
        assert lab._resolve_think("qwen3-vl:2b", None, None) is None
        # Explicit caller override always wins.
        assert lab._resolve_think("qwen3-vl:2b", [object()], True) is True
        assert lab._resolve_think("qwen3-vl:2b", None, False) is False


def test_resolve_think_non_thinking_vision_model_untouched():
    models = [{"name": "llama3.2-vision:11b", "capabilities": ["vision"]}]
    with patch.object(lab, "ollama_models_detailed", return_value=models), \
         patch.object(lab, "load_config", return_value=_cfg()):
        assert lab._resolve_think("llama3.2-vision:11b", [object()], None) is None


def test_resolve_think_config_override():
    models = [{"name": "qwen3-vl:2b",
               "capabilities": ["vision", "thinking"]}]
    with patch.object(lab, "ollama_models_detailed", return_value=models), \
         patch.object(lab, "load_config", return_value=_cfg({"vision_think": True})):
        assert lab._resolve_think("qwen3-vl:2b", [object()], None) is True
    with patch.object(lab, "load_config", return_value=_cfg({"vision_think": False})):
        assert lab._resolve_think("qwen3-vl:2b", [object()], None) is False


def test_payload_carries_think_and_images():
    models = [{"name": "qwen3-vl:2b",
               "capabilities": ["vision", "thinking"]}]
    with patch.object(lab, "ollama_models_detailed", return_value=models), \
         patch.object(lab, "load_config", return_value=_cfg()):
        payload, _ = lab._ollama_payload(
            "qwen3-vl:2b", [], "Beschrijf de foto", stream=True,
            images=["QUJD"], think=None)
        body = json.loads(payload)
        assert body["think"] is False
        assert body["messages"][-1]["images"] == ["QUJD"]
        assert body["messages"][-1]["role"] == "user"


def test_payload_text_only_has_no_think_key():
    with patch.object(lab, "load_config", return_value=_cfg()):
        payload, _ = lab._ollama_payload(
            "qwen2.5:1.5b", [], "Hallo", stream=True)
        body = json.loads(payload)
        assert "think" not in body
        assert all("images" not in m for m in body["messages"])


def test_payload_explicit_think_true():
    with patch.object(lab, "load_config", return_value=_cfg()):
        payload, _ = lab._ollama_payload(
            "qwen3-vl:2b", [], "Deep think", stream=True,
            images=["QUJD"], think=True)
        assert json.loads(payload)["think"] is True


def test_stream_accepts_timeout_and_think_kwargs():
    import inspect
    sig = inspect.signature(lab.ollama_chat_stream)
    assert "timeout" in sig.parameters and "think" in sig.parameters
    assert "images" in sig.parameters
    sig2 = inspect.signature(lab.ollama_chat)
    assert "think" in sig2.parameters and "images" in sig2.parameters


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"  ok  {fn.__name__}")
        except Exception as exc:
            failed += 1
            print(f"FAIL  {fn.__name__}: {exc}")
    print(f"\n=== {len(tests) - failed} PASS / {failed} FAIL ===")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
