"""M6-6 Fase 4 — math_render cache, validatie, crop, HTML-pagina.

Unit-niveau: géén Edge-launches (behalve optioneel live-test via
``M66_F4_LIVE=1``). De echte Edge+GUI-acceptatie staat in
``tests/_m66_gui_fase4.py``.
"""
from __future__ import annotations

import os
import sys
import tkinter as tk
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import math_render
from ui.chat_formatting import insert_markdown


def _tiny_png() -> bytes:
    """Minimale geldige PNG (1x1 wit) zonder PIL-afhankelijkheid."""
    import base64
    return base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4"
        "2mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


class TestCacheKey:
    def test_deterministic(self):
        assert math_render.cache_key("x^2", False) == \
            math_render.cache_key("x^2", False)

    def test_inline_display_differ(self):
        assert math_render.cache_key("x^2", False) != \
            math_render.cache_key("x^2", True)

    def test_latex_differ(self):
        assert math_render.cache_key("x^2", False) != \
            math_render.cache_key("x^3", False)

    def test_whitespace_normalised(self):
        assert math_render.cache_key(" x^2 ", False) == \
            math_render.cache_key("x^2", False)


class TestCacheStore:
    def test_roundtrip(self, tmp_path, monkeypatch):
        monkeypatch.setattr(math_render, "_cache_dir", lambda: tmp_path)
        src = tmp_path / "src.png"
        # cached_png eist >100 bytes; pad de mini-PNG (magie blijft
        # intact — cached_png valideert alleen header+grootte).
        src.write_bytes(_tiny_png() + b"\0" * 200)
        key = math_render.cache_key("y=1", True)
        dst = math_render._cache_store(key, src)
        assert dst is not None and dst.is_file()
        assert math_render.cached_png("y=1", True) == dst

    def test_corrupt_cache_rejected(self, tmp_path, monkeypatch):
        monkeypatch.setattr(math_render, "_cache_dir", lambda: tmp_path)
        d = tmp_path
        d.mkdir(parents=True, exist_ok=True)
        key = math_render.cache_key("bad", False)
        (d / f"{key}.png").write_bytes(b"not-a-png" * 20)
        assert math_render.cached_png("bad", False) is None

    def test_lru_bound(self, tmp_path, monkeypatch):
        monkeypatch.setattr(math_render, "_cache_dir", lambda: tmp_path)
        monkeypatch.setattr(math_render, "MAX_CACHE_FILES", 3)
        tmp_path.mkdir(parents=True, exist_ok=True)
        src = tmp_path / "src.png"
        src.write_bytes(_tiny_png())
        import time
        for i in range(5):
            math_render._cache_store(f"key{i}", src)
            time.sleep(0.01)  #.distincte mtime voor LRU-volgorde
        pngs = list(tmp_path.glob("*.png"))
        assert len(pngs) <= 3


class TestPageHtml:
    def test_latex_json_escaped(self):
        html = math_render._page_html("x</script><script>", False)
        assert "</script><script>" not in html.split("<script", 1)[-1]
        # de kwade string mag alleen escaped in JSON voorkomen
        assert "<\\/script>" in html

    def test_display_adds_displaystyle(self):
        html = math_render._page_html("x^2", True)
        assert "displaystyle" in html

    def test_inline_no_displaystyle(self):
        html = math_render._page_html("x^2", False)
        assert "displaystyle" not in html

    def test_font_profiles(self):
        i = math_render._page_html("x", False)
        d = math_render._page_html("x", True)
        assert "font-size:18px" in i
        assert "font-size:30px" in d

    def test_mathlive_assets_referenced(self):
        html = math_render._page_html("x", False)
        assert "mathlive.min.mjs" in html
        assert "mathlive-static.css" in html
        assert "mathlive-fonts.css" in html


class TestValidation:
    @pytest.mark.parametrize("bad", ["", "   ", "x" * 5000, "a\x00b"])
    def test_invalid_latex_returns_none_fast(self, bad):
        # Valideert vóór Edge-launch — deze calls zijn snel.
        assert math_render._render_png(bad, False) is None


class TestCropPng:
    def test_crops_to_content(self, tmp_path):
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (200, 200), (255, 255, 255))
        ImageDraw.Draw(img).rectangle([50, 60, 120, 100], fill=(0, 0, 0))
        shot = tmp_path / "shot.png"
        img.save(shot)
        out = math_render._crop_png(shot)
        assert out is not None
        crop = Image.open(out)
        # bbox 50..121 x 60..101 (exclusief) + 3px pad → 77x47
        assert crop.size == (77, 47)

    def test_blank_returns_none(self, tmp_path):
        from PIL import Image
        shot = tmp_path / "shot.png"
        Image.new("RGB", (100, 100), (255, 255, 255)).save(shot)
        assert math_render._crop_png(shot) is None


@pytest.fixture(scope="module")
def tk_root():
    """Eén gedeelde Tk-root per module — voorkomt transiente
    Tcl-init races (OneDrive file locking) tussen fixtures."""
    root = tk.Tk()
    root.withdraw()
    yield root
    root.destroy()


class TestAsyncPlumbing:
    def test_register_drain_unregister(self, tk_root):
        math_render._DONE = __import__("queue").Queue()
        label = tk.Label(tk_root)
        try:
            rid = "reqtest1"
            math_render.register_visual(rid, label)
            assert math_render.pending_count() == 1
            math_render._DONE.put((rid, None))
            results = math_render.drain_results()
            assert results == [(rid, None)]
            widgets = math_render._PENDING_LABELS.pop(rid, [])
            assert widgets == [label]
        finally:
            math_render.unregister_visual("reqtest1", label)
            label.destroy()

    def test_request_cache_hit_returns_path(self, tmp_path, monkeypatch):
        monkeypatch.setattr(math_render, "_cache_dir", lambda: tmp_path)
        tmp_path.mkdir(parents=True, exist_ok=True)
        src = tmp_path / "src.png"
        src.write_bytes(_tiny_png() + b"\0" * 200)
        math_render._cache_store(math_render.cache_key("hit", False), src)
        rid, path = math_render.request("hit", False)
        assert path is not None and path.is_file()

    def test_request_miss_submits_job(self, monkeypatch):
        submitted = []
        monkeypatch.setattr(math_render._POOL, "submit",
                            lambda *a: submitted.append(a))
        rid, path = math_render.request("nope-miss", False)
        assert path is None
        assert len(submitted) == 1


class TestOffMode:
    """MARWANA_MATH_RENDER=off → tekst-pad zonder window-widgets."""

    def test_off_mode_plain_text(self, tmp_path, monkeypatch, tk_root):
        monkeypatch.setenv("MARWANA_MATH_RENDER", "off")
        text = tk.Text(tk_root)
        insert_markdown(text, "Bereken $x^2+1$ nu.",
                        body_tag="body")
        content = text.get("1.0", "end-1c")
        assert "x²" in content or "x^2" in content
        assert not text.winfo_children()  # geen window-widgets
        text.destroy()


@pytest.mark.skipif(os.environ.get("M66_F4_LIVE") != "1",
                    reason="live Edge-render; draai met M66_F4_LIVE=1")
class TestLiveRender:
    def test_real_edge_png(self):
        p = math_render._render_png(r"\frac{a}{b}", False)
        assert p is not None and p.stat().st_size > 200
        assert p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
