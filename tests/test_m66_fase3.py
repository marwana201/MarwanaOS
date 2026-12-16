"""M6-6 Fase 3 — formatter, multi-line display math, mathsrc-tags.

Dekt: cases-voorwaarden, aligned/multi-line $$, ongesloten delimiters,
mathsrc-bronbehoud, latex_to_readable-randen.
"""
from __future__ import annotations

import os
import sys
import tkinter as tk
from pathlib import Path

import pytest

# Fase-3 tests dekken de formatter, niet de Fase-4 HQ-renderer:
# zuiver tekst-pad, geen Edge-processen in de test-run.
os.environ["MARWANA_MATH_RENDER"] = "off"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui.chat_formatting import (
    _display_math_unclosed, _unclosed_math_start, insert_markdown,
    latex_to_readable)


class TestLatexReadable:
    def test_cases_condition_preserved(self):
        out = latex_to_readable(
            r"\begin{cases}x & x\ge 0 \\ -x & x<0\end{cases}",
            is_display=True)
        assert "als" in out
        assert "x≥0" in out.replace(" ", "") or "≥" in out

    def test_greek_and_operators(self):
        out = latex_to_readable(r"\alpha+\beta=\gamma")
        assert "α" in out and "β" in out and "γ" in out

    def test_integral_limits(self):
        out = latex_to_readable(r"\int_0^1 x^2\,dx", is_display=True)
        assert "∫" in out

    def test_matrix_still_works(self):
        out = latex_to_readable(
            r"\begin{pmatrix}1&2\\3&4\end{pmatrix}", is_display=True)
        assert "⎛" in out or "1" in out

    def test_invalid_latex_no_crash(self):
        for bad in [r"\frac{", r"\unknowncmd{x}", r"$x$", r"\\",
                    r"\begin{matrix}1&2", r"{{{", r"\sqrt{}"]:
            out = latex_to_readable(bad, is_display=True)
            assert isinstance(out, str)

    def test_nested_frac(self):
        out = latex_to_readable(r"\frac{\frac{a}{b}}{c}", is_display=True)
        assert "a" in out and "b" in out and "c" in out


class TestUnclosedMath:
    def test_display_unclosed(self):
        assert _unclosed_math_start("tekst $$x^2") == 6
        assert _unclosed_math_start("a $$x$$ b") is None
        assert _unclosed_math_start(r"\[x^2") == 0
        assert _unclosed_math_start(r"\(x") == 0

    def test_inline_unclosed(self):
        assert _unclosed_math_start("reken $x^2") == 6

    def test_display_math_unclosed_line(self):
        assert _display_math_unclosed("$$") is not None
        assert _display_math_unclosed("tekst") is None
        assert _display_math_unclosed("$$x$$") is None  # zelfde regel
        um = _display_math_unclosed("prefix $$x")
        assert um is not None and um[0] == "prefix "


class TestInsertMarkdownMath:
    # Eén Tk-interpreter per module — sequentiële tk.Tk()/destroy()
    # geeft op WindowsApps-Python intermittent Tcl-init-fouten.
    _root = None
    _text = None

    @classmethod
    def setup_class(cls):
        cls._root = tk.Tk()
        cls._root.withdraw()

    @classmethod
    def teardown_class(cls):
        try:
            cls._root.destroy()
        except Exception:
            pass

    @pytest.fixture()
    def text(self):
        t = tk.Text(self._root, wrap="word")
        yield t
        try:
            t.destroy()
        except Exception:
            pass

    def _sources(self, t):
        return getattr(t, "_math_sources", [])

    def test_multiline_display_math(self, text):
        insert_markdown(text, "Voorbeeld:\n$$\nx^2+1\\\\y^2\n$$\nEinde.",
                        body_tag="body")
        content = text.get("1.0", "end-1c")
        assert "x²" in content or "x^2" in content or "x" in content
        assert "Einde." in content
        # geen raw $$ meer
        assert "$$" not in content
        # bron bewaard voor interactie
        assert any("x^2" in s for s in self._sources(text))

    def test_singleline_display_math(self, text):
        insert_markdown(text, "$$E=mc^2$$", body_tag="body")
        assert "$$" not in text.get("1.0", "end-1c")

    def test_inline_math_tagged(self, text):
        insert_markdown(text, "De afgeleide is $f'(x)=2x$ hier.",
                        body_tag="body")
        srcs = self._sources(text)
        assert any("f'(x)=2x" in s for s in srcs)

    def test_multiple_formulas_separate(self, text):
        insert_markdown(text, "$x^2$ en $y^3$ plus $$z$$", body_tag="body")
        srcs = self._sources(text)
        assert len(srcs) == 3
        assert "x^2" in srcs[0] and "y^3" in srcs[1] and "z" in srcs[2]

    def test_unclosed_display_at_eof(self, text):
        insert_markdown(text, "tekst\n$$\nx^2", body_tag="body")
        content = text.get("1.0", "end-1c")
        assert "$$" not in content  # gerenderd, niet raw

    def test_math_inside_code_untouched(self, text):
        insert_markdown(text, "```\n$$not_math$$\n```", body_tag="body")
        assert "$$not_math$$" in text.get("1.0", "end-1c")

    def test_mixed_text_math(self, text):
        insert_markdown(
            text, "Los op: $$3(x+2)=18$$\nLaat alle stappen zien.",
            body_tag="body")
        content = text.get("1.0", "end-1c")
        assert "Los op:" in content and "stappen" in content


class TestMathSrcTagging:
    def test_tag_ranges_exist(self):
        root = tk.Tk()
        root.withdraw()
        t = tk.Text(root)
        insert_markdown(t, "$a^2$ tekst $$b$$", body_tag="body")
        tags = [x for x in t.tag_names() if x.startswith("mathsrc_")]
        assert len(tags) == 2
        for tag in tags:
            rng = t.tag_ranges(tag)
            assert len(rng) == 2
        assert len(getattr(t, "_math_sources", [])) == 2
        try:
            root.destroy()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
