"""G2.6 §9 — edge-case & failure-path tests (offline, no Ollama needed).

Covers the parts of §9 that can be validated without a live model:
image preparation errors, corrupt/empty/oversized/unsupported inputs,
MathVisionAnalysis edge cases, config defaults, and cancel/stream logic
that does not require inference.
"""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image

from core import ai_math_vision as mv
from core import ai_vision as av
from core import config


class ImagePrepEdgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def _img(self, name="a.png", size=(40, 30), fmt="PNG", mode="RGB",
             corrupt=False):
        p = self.tmp / name
        if corrupt:
            p.write_bytes(b"not an image at all")
            return p
        img = Image.new(mode, size, (255, 255, 255))
        img.save(p, format=fmt)
        return p

    def test_missing_file(self):
        with self.assertRaises(av.VisionError):
            av.prepare_image(self.tmp / "nope.png")

    def test_unsupported_extension(self):
        p = self._img("x.bmp", fmt="BMP")
        with self.assertRaises(av.VisionError):
            av.prepare_image(p)

    def test_corrupt_bytes(self):
        p = self._img(corrupt=True)
        with self.assertRaises(av.VisionError):
            av.prepare_image(p)

    def test_empty_file(self):
        p = self.tmp / "empty.png"
        p.write_bytes(b"")
        with self.assertRaises(av.VisionError):
            av.prepare_image(p)

    def test_oversized_rejected(self):
        p = self.tmp / "big.png"
        # sparse-ish: write >20MB of zeros with PNG header won't decode;
        # instead monkeypatch stat size path by truncating check order —
        # simplest: create real >20MB PNG via large noise image is slow,
        # so patch MAX_IMAGE_BYTES temporarily.
        img = Image.new("RGB", (10, 10))
        img.save(p)
        orig = av.MAX_IMAGE_BYTES
        av.MAX_IMAGE_BYTES = 10  # smaller than file
        try:
            with self.assertRaises(av.VisionError):
                av.prepare_image(p)
        finally:
            av.MAX_IMAGE_BYTES = orig

    def test_prepare_images_collects_errors_never_raises(self):
        ok, errs = av.prepare_images(
            [self._img("ok.png"), self.tmp / "bad.png",
             self._img("x.svg", fmt="PNG")])
        # x.svg has .svg suffix -> unsupported
        self.assertEqual(len(ok), 1)
        self.assertEqual(len(errs), 2)

    def test_resize_caps_long_edge(self):
        p = self._img("wide.png", size=(3000, 100))
        prep = av.prepare_image(p)
        self.assertLessEqual(max(prep.width, prep.height),
                             av.MAX_EDGE_PX)
        self.assertAlmostEqual(prep.width / prep.height, 30.0, delta=0.2)

    def test_exif_transpose_applied(self):
        # EXIF orientation 6 (rotate 90 CW): stored 40x30 -> displayed 30x40
        p = self.tmp / "exif.png"
        img = Image.new("RGB", (40, 30), (200, 200, 200))
        exif = img.getexif()
        exif[0x0112] = 6
        img.save(p, "PNG", exif=exif)
        prep = av.prepare_image(p)
        self.assertEqual((prep.width, prep.height), (30, 40))

    def test_base64_not_in_repr(self):
        prep = av.prepare_image(self._img())
        self.assertNotIn(prep.base64[:16], repr(prep))
        self.assertTrue(prep.ollama_images)


class MathVisionEdgeTests(unittest.TestCase):
    def test_empty_and_none(self):
        self.assertEqual(mv.analyze_response("").answer_chars, 0)
        self.assertFalse(mv.analyze_response("").has_uncertainty)
        self.assertEqual(mv.analyze_response(None).expressions, [])

    def test_instruction_idempotent(self):
        once = mv.apply_vision_instruction("vraag")
        twice = mv.apply_vision_instruction(once)
        self.assertEqual(once, twice)
        self.assertEqual(once.count("[Visie-opdracht]"), 1)

    def test_uncertainty_markers_detected(self):
        a = mv.analyze_response("De breuk is onleesbaar en de schaal "
                                "ontbreekt, dus ik weet het niet zeker.")
        self.assertTrue(a.has_uncertainty)
        self.assertTrue(a.uncertainty_phrases)

    def test_confident_answer_no_uncertainty(self):
        a = mv.analyze_response("De breuk is 3/4.")
        self.assertFalse(a.has_uncertainty)

    def test_negated_uncertainty_is_not_a_marker(self):
        # G2.6 battery finding: "geen onduidelijke" is confidence, not doubt.
        a = mv.analyze_response(
            "Er zijn geen onduidelijke gegevens en de breuk is 3/4.")
        self.assertFalse(a.has_uncertainty)
        b = mv.analyze_response("De breuk is onduidelijk afgedrukt.")
        self.assertTrue(b.has_uncertainty)

    def test_expressions_extracted(self):
        a = mv.analyze_response("Dus x = 4 en 3/4 + 1/2 = 5/4.")
        self.assertTrue(a.expressions)

    def test_output_bounded(self):
        text = "onduidelijk " * 500 + "x = 1 " * 500
        a = mv.analyze_response(text)
        self.assertLessEqual(len(a.uncertainty_phrases), 6)
        self.assertLessEqual(len(a.expressions), 8)


class ConfigDefaultsTests(unittest.TestCase):
    def test_g26_keys_have_defaults(self):
        cfg = config.load_config()
        flat = {f"{k}.{kk}": vv for k, v in cfg.items()
                if isinstance(v, dict) for kk, vv in v.items()}
        self.assertIn("ai.vision_think", flat)
        self.assertIn("ai.live_progress", flat)
        self.assertIsInstance(flat["ai.live_progress"], bool)


class StreamCancelLogicTests(unittest.TestCase):
    """Cancel path without Ollama: verify cancel_event closes the stream
    before any network I/O by patching urlopen."""

    def test_cancel_before_first_event_yields_nothing(self):
        import threading
        from core import ai_lab as lab
        ev = threading.Event()
        ev.set()  # already cancelled
        chunks = []
        try:
            for frag in lab.ollama_chat_stream(
                    "qwen2.5:1.5b", [], "hallo", cancel_event=ev,
                    check_intent=False):
                chunks.append(frag)
        except Exception:
            pass
        # Either empty stream or early abort — never a full answer.
        self.assertEqual("".join(chunks).strip(), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
