"""Isolated tests for core.ai_vision — image preparation for MarwanAI.

All tests use synthetic in-memory/temp images; no Ollama calls.
"""
from pathlib import Path
import base64
import io
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import ai_vision
from core.ai_vision import (MAX_EDGE_PX, MAX_IMAGE_BYTES, PreparedImage,
                            VisionError, prepare_image, prepare_images)


def _png(path, size=(64, 48), mode="RGB", color=(200, 30, 30)):
    from PIL import Image
    Image.new(mode, size, color).save(path, format="PNG")
    return path


def _jpg(path, size=(64, 48)):
    from PIL import Image
    Image.new("RGB", size, (30, 200, 60)).save(path, format="JPEG")
    return path


class FormatTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_png(self):
        p = _png(self.dir / "a.png")
        img = prepare_image(p)
        self.assertIsInstance(img, PreparedImage)
        self.assertEqual(img.media_type, "image/png")
        self.assertEqual((img.width, img.height), (64, 48))
        # base64 decodes back to a real PNG
        raw = base64.b64decode(img.base64)
        self.assertTrue(raw.startswith(b"\x89PNG"))
        self.assertNotIn("data:", img.base64)

    def test_valid_jpeg(self):
        p = _jpg(self.dir / "a.jpg")
        img = prepare_image(p)
        self.assertEqual(img.media_type, "image/jpeg")
        raw = base64.b64decode(img.base64)
        self.assertTrue(raw.startswith(b"\xff\xd8"))

    def test_valid_webp(self):
        from PIL import Image
        p = self.dir / "a.webp"
        Image.new("RGB", (32, 32), (0, 0, 200)).save(p, format="WEBP")
        img = prepare_image(p)
        self.assertEqual(img.media_type, "image/png")  # re-encoded
        self.assertEqual(img.width, 32)

    def test_reject_gif(self):
        from PIL import Image
        p = self.dir / "a.gif"
        Image.new("RGB", (16, 16)).save(p, format="GIF")
        with self.assertRaises(VisionError):
            prepare_image(p)

    def test_reject_svg_and_unknown(self):
        (self.dir / "a.svg").write_text("<svg></svg>", encoding="utf-8")
        (self.dir / "a.bmp").write_bytes(b"BM" + b"\x00" * 100)
        (self.dir / "a.txt").write_text("hi", encoding="utf-8")
        for name in ("a.svg", "a.bmp", "a.txt"):
            with self.assertRaises(VisionError, msg=name):
                prepare_image(self.dir / name)

    def test_missing_file(self):
        with self.assertRaises(VisionError):
            prepare_image(self.dir / "nope.png")

    def test_corrupt_image(self):
        p = self.dir / "bad.png"
        p.write_bytes(b"\x89PNG" + b"\x00" * 200)  # plausible magic, bad body
        with self.assertRaises(VisionError):
            prepare_image(p)

    def test_size_limit(self):
        p = self.dir / "big.png"
        p.write_bytes(b"\x00" * (MAX_IMAGE_BYTES + 1))
        with self.assertRaises(VisionError) as ctx:
            prepare_image(p)
        self.assertIn("te groot", str(ctx.exception))

    def test_resize_longest_edge(self):
        p = _png(self.dir / "wide.png", size=(2048, 512))
        img = prepare_image(p)
        self.assertEqual(img.width, MAX_EDGE_PX)
        self.assertEqual(img.height, 256)  # aspect preserved

    def test_small_image_not_upscaled(self):
        p = _png(self.dir / "tiny.png", size=(100, 80))
        img = prepare_image(p)
        self.assertEqual((img.width, img.height), (100, 80))

    def test_exif_orientation(self):
        from PIL import Image
        p = self.dir / "exif.jpg"
        img = Image.new("RGB", (40, 20), (10, 10, 10))
        exif = img.getexif()
        exif[0x0112] = 6  # rotate 90 CW -> stored 40x20 becomes 20x40
        img.save(p, format="JPEG", exif=exif.tobytes())
        out = prepare_image(p)
        self.assertEqual((out.width, out.height), (20, 40))

    def test_prepare_images_collects_errors(self):
        good = _png(self.dir / "ok.png")
        bad = self.dir / "bad.png"
        bad.write_bytes(b"nope")
        ok, errors = prepare_images([good, bad, self.dir / "missing.png"])
        self.assertEqual(len(ok), 1)
        self.assertEqual(len(errors), 2)

    def test_no_base64_in_repr_or_errors(self):
        p = _png(self.dir / "a.png")
        img = prepare_image(p)
        self.assertNotIn(img.base64[:40], repr(img))


class PayloadContractTests(unittest.TestCase):
    """The base64 string must match Ollama's /api/chat images contract."""

    def test_ollama_images_property(self):
        p = _png(Path(tempfile.mkdtemp()) / "a.png")
        img = prepare_image(p)
        images = img.ollama_images
        self.assertEqual(len(images), 1)
        self.assertTrue(images[0])
        base64.b64decode(images[0])  # must be valid base64


class OllamaPayloadTests(unittest.TestCase):
    """_ollama_payload / chat functions with mocked Ollama — no network."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _payload(self, images):
        from core import ai_lab
        return ai_lab._ollama_payload(
            "qwen3-vl:2b", [], "Beschrijf", stream=False, images=images)

    def test_images_on_last_user_message(self):
        import json
        raw, _profile = self._payload(["aGk="])
        body = json.loads(raw)
        last = body["messages"][-1]
        self.assertEqual(last["role"], "user")
        self.assertEqual(last["images"], ["aGk="])
        # earlier messages never carry images
        for m in body["messages"][:-1]:
            self.assertNotIn("images", m)

    def test_prepared_image_objects_accepted(self):
        import json
        p = _png(self.dir / "a.png")
        img = prepare_image(p)
        raw, _ = self._payload([img])
        self.assertEqual(json.loads(raw)["messages"][-1]["images"],
                         [img.base64])

    def test_no_images_unchanged(self):
        import json
        with_img, _ = self._payload(None)
        without, _ = self._payload([])
        self.assertNotIn("images", json.loads(with_img)["messages"][-1])
        self.assertEqual(with_img, without)

    def test_stream_and_nonstream_signatures(self):
        import inspect
        from core import ai_lab
        for fn in (ai_lab.ollama_chat, ai_lab.ollama_chat_stream):
            self.assertIn("images", inspect.signature(fn).parameters)

    def test_social_intent_skipped_with_images(self):
        """'hoi' + image must reach the model, not the local responder."""
        from unittest import mock
        from core import ai_lab
        captured = {}

        class FakeResp:
            def read(self):
                return b'{"message":{"content":"Gezien."}}'
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake_urlopen(req, timeout=0):
            captured["body"] = json.loads(req.data.decode())
            return FakeResp()

        with mock.patch.object(ai_lab, "ollama_status",
                               return_value=(True, [{"name": "qwen3-vl:2b"}], "ok")), \
             mock.patch.object(ai_lab, "urlopen", fake_urlopen):
            out = ai_lab.ollama_chat("qwen3-vl:2b", [], "hoi",
                                     images=["aGk="], check_intent=True)
        self.assertEqual(out, "Gezien.")
        self.assertEqual(captured["body"]["messages"][-1]["images"], ["aGk="])

    def test_text_only_still_uses_social_intent(self):
        from unittest import mock
        from core import ai_lab
        with mock.patch.object(ai_lab, "urlopen") as u:
            u.side_effect = AssertionError("must not call Ollama")
            out = ai_lab.ollama_chat("qwen2.5:1.5b", [], "hoi",
                                     check_intent=True)
        self.assertTrue(out)  # local social response
        u.assert_not_called()


if __name__ == "__main__":
    unittest.main()
