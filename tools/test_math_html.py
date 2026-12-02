"""Fase 2.5 — gedeelde HTML-documentrenderer + headless-PDF-export.

Test de HTML-generatie deterministisch; de Edge-PDF-route wordt
één echte integratietest onderworpen (ARM64 heeft Edge).
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="ms_html_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.math_html import (document_to_html, _has_latex, _graph_svg,  # noqa: E402
                            _figure_svg, render_html_pdf,
                            draw_document_pdf_html, _edge_executable)
from core.math_studio import new_block, blank_document  # noqa: E402


def _rich_doc():
    doc = blank_document()
    doc["title"] = "Werkblad <b>test</b>"
    doc["subtitle"] = "Onder&titel"
    doc["blocks"].append(new_block("text", "Inleiding.\nTweede alinea."))
    q = new_block("question", "Los op: ", "x=3", "Werk na.", points=4)
    q["content"] = {"format": "inline", "segments": [
        {"t": "text", "v": "Los op: "},
        {"t": "latex", "v": r"\frac{x+1}{2} = 2"},
        {"t": "text", "v": " en "},
        {"t": "latex", "v": r"\sqrt{9}"},
        {"t": "text", "v": "."}]}
    q["answer"] = {
        "final": {"format": "inline",
                  "segments": [{"t": "latex", "v": r"x=3"}]},
        "explanation": {"format": "inline",
                        "segments": [{"t": "text", "v": "Controleer."}]},
        "steps": [{"expr": "x+1 = 4", "explanation": "×2"}]}
    doc["blocks"].append(q)
    doc["blocks"].append(new_block("graph", "Teken.", "y=2x-1",
                                   slope=2, intercept=-1))
    doc["blocks"].append(new_block("question", "Figuur.", "16", "",
                                   figure="triangle", points=2))
    return doc


class TestHtmlGeneration:
    def test_structure_and_escaping(self):
        html_doc = document_to_html(_rich_doc())
        assert html_doc.startswith("<!DOCTYPE html>")
        # gebruikersinvoer geëscaped — geen injectie
        assert "<b>test</b>" not in html_doc
        assert "&lt;b&gt;test&lt;/b&gt;" in html_doc
        assert "Onder&amp;titel" in html_doc

    def test_latex_spans_with_fallback(self):
        html_doc = document_to_html(_rich_doc(), answers=True,
                                    asset_base="http://x/ml")
        assert html_doc.count('class="fx"') == 3  # 2 prompt + 1 answer
        assert 'data-latex="\\frac{x+1}{2} = 2"' in html_doc
        # fallback = latex_to_text, geen tokens
        assert "(x+1)/(2) = 2" in html_doc
        assert "√(9)" in html_doc
        assert "⟦" not in html_doc and "⟧" not in html_doc
        # MathLive-script embedded
        assert "convertLatexToMarkup" in html_doc
        assert "mathlive-static.css" in html_doc

    def test_no_asset_base_means_no_script(self):
        html_doc = document_to_html(_rich_doc())
        assert "convertLatexToMarkup" not in html_doc
        assert 'class="fx"' in html_doc  # fallback blijft

    def test_answers_flag(self):
        without = document_to_html(_rich_doc(), answers=False)
        with_ans = document_to_html(_rich_doc(), answers=True)
        assert "Antwoord:" not in without
        assert "Antwoord:" in with_ans
        assert "Stappen:" in with_ans
        assert "x+1 = 4" in with_ans

    def test_graph_and_figure_svg(self):
        html_doc = document_to_html(_rich_doc())
        assert "<svg" in html_doc and "polyline" in html_doc
        assert "polygon" in html_doc  # driehoek
        g = _graph_svg({"slope": 1, "intercept": 0})
        assert "<svg" in g and "stroke" in g
        f = _figure_svg({"figure": "circle"})
        assert "ellipse" in f
        assert _figure_svg({"figure": "onbekend"}) == ""

    def test_has_latex(self):
        assert _has_latex(_rich_doc())
        plain = blank_document()
        plain["blocks"].append(new_block("question", "Gewoon?", "1"))
        assert not _has_latex(plain)

    def test_text_block_paragraphs(self):
        html_doc = document_to_html(_rich_doc())
        assert "<p>Inleiding.</p>" in html_doc
        assert "<p>Tweede alinea.</p>" in html_doc

    def test_invalid_latex_keeps_fallback(self):
        doc = blank_document()
        b = new_block("question", "p")
        b["content"] = {"format": "inline", "segments": [
            {"t": "latex", "v": r"\frac{1}{"}]}
        doc["blocks"].append(b)
        html_doc = document_to_html(doc, asset_base="http://x/ml")
        # ongeldige latex → fallback-text of raw, maar nooit crash
        assert 'class="fx"' in html_doc


class TestPdfRoute:
    def test_edge_detection(self):
        # ARM64-testmachine heeft Edge; test is softly skipped als niet
        edge = _edge_executable()
        if edge is None:
            pytest.skip("geen Edge/Chrome gevonden")
        assert Path(edge).exists()

    def test_render_html_pdf_real(self, tmp_path):
        edge = _edge_executable()
        if edge is None:
            pytest.skip("geen Edge/Chrome gevonden")
        doc = _rich_doc()
        out = tmp_path / "doc.pdf"
        result = draw_document_pdf_html(doc, str(out), answers=True)
        assert result.exists() and result.stat().st_size > 1000
        raw = result.read_bytes()
        assert raw.startswith(b"%PDF")
        # vector fonts embedded (MathLive/KaTeX), geen raster vereist
        assert b"/FontFile" in raw

    def test_render_pdf_no_browser_fallback(self, monkeypatch,
                                            tmp_path):
        import core.math_html as mh
        monkeypatch.setattr(mh, "_edge_executable", lambda: None)
        with pytest.raises(RuntimeError, match="edge_onbereikbaar"):
            render_html_pdf("<html><body>x</body></html>",
                            tmp_path / "x.pdf")

    def test_export_fallback_never_loses_data(self, tmp_path):
        """engine='html' zonder browser → Pillow-export wordt gebruikt."""
        import core.math_html as mh
        doc = _rich_doc()
        # forceer falen
        monkeypatch_target = mh._edge_executable
        orig = monkeypatch_target
        mh._edge_executable = lambda: None
        try:
            out = tmp_path / "fb.pdf"
            with pytest.raises(RuntimeError):
                mh.draw_document_pdf_html(doc, str(out))
            # caller-vangst → Pillow
            from core.math_studio import draw_document_pdf
            draw_document_pdf(doc, str(out))
            assert out.exists() and out.stat().st_size > 500
        finally:
            mh._edge_executable = orig
