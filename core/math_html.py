"""Gedeelde HTML-documentrenderer voor Math Studio (Fase 2.5).

Zet een MathDocument om naar een complete, deterministische
HTML-representatie die subsequently door een headless browser
(Edge/Chrome) naar PDF wordt gedrukt. De renderer is strikt
presentatie: hij 읽 het bestaande documentmodel, introduceert
geen alternatieve opslaglaag en muteert nooit brondata.

Verantwoordelijkheden:
    1. contentinterpretatie  → ``_content_html`` (segmenten → HTML)
    2. HTML-generatie         → ``document_to_html``
    3. formuleweergave        → MathLive ``convertLatexToMarkup``
       in de browser, met ``latex_to_text`` als inline fallback
    4. afbeeldingen/figuren   → inline SVG (``_graph_svg``/``_figure_svg``)
    5. PDF-generatie          → ``render_html_pdf`` (headless Edge)

Interne bewerkingstokens (``⟦t:v⟧``) bestaan alleen in editorwidgets
en worden hier nooit gegenereerd; alle gebruikersinvoer wordt
geëchappe't (geen HTML-injectie).
"""
from __future__ import annotations

import html
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from textwrap import wrap

from core.math_content import model as mcontent
from core.math_content import display as mdisplay

ROOT = Path(__file__).resolve().parents[1]
MATHLIVE_DIR = ROOT / "whiteboard" / "app" / "vendor" / "mathlive"


# ---------------------------------------------------------------------------
# Content → inline HTML
# ---------------------------------------------------------------------------

def _esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


def _node_html(content) -> str:
    """ContentNode-dict → inline HTML met latex-segmenten als .fx-spans.

    ``data-latex`` bewaart de originele LaTeX-bron (gerencteerd voor
    het attribute); de span-inhoud is de leesbare ``latex_to_text``-
    fallback die zichtbaar blijft als MathLive faalt of JS uit staat.
    """
    segs = mdisplay._segments_of(content)
    if not segs:
        return _esc(mdisplay.content_display_text(content))
    parts = []
    for seg in segs:
        t = str(seg.get("t", "text"))
        v = str(seg.get("v", ""))
        if t == "latex":
            fallback = mdisplay.latex_to_text(v) or v
            parts.append(
                f'<span class="fx" data-latex="{_esc(v)}">'
                f"{_esc(fallback)}</span>")
        else:
            # text/expr/ref → displaytekst (expr/ref als platte tekst)
            parts.append(_esc(v))
    return "".join(parts)


def _field_html(block: dict, field: str) -> str:
    """Veld (prompt/answer/explanation) → inline HTML."""
    if field == "prompt":
        return _node_html(block.get("content"))
    answer = block.get("answer")
    if isinstance(answer, dict):
        key = "final" if field == "answer" else "explanation"
        return _node_html(answer.get(key))
    # legacy: answer als string / explanation als toplvl-string
    return _esc(mdisplay.block_field_display(block, field))


def _answer_extras_html(block: dict) -> str:
    """Steps/accepted_forms van de answer-node → HTML (optioneel)."""
    answer = block.get("answer")
    if not isinstance(answer, dict):
        return ""
    out = []
    steps = answer.get("steps") or []
    if steps:
        out.append('<div class="steps"><div class="lbl">Stappen:</div><ol>')
        for st in steps:
            if isinstance(st, dict):
                expr = str(st.get("expr") or "")
                expl = str(st.get("explanation") or "")
            else:
                expr = str(getattr(st, "expr", "") or "")
                expl = str(getattr(st, "explanation", "") or "")
            line = _esc(expr)
            if expl:
                line += f' <span class="muted">— {_esc(expl)}</span>'
            out.append(f"<li>{line}</li>")
        out.append("</ol></div>")
    forms = answer.get("accepted_forms") or []
    if forms:
        items = " · ".join(_esc(str(f)) for f in forms)
        out.append(f'<div class="muted">Ook correct: {items}</div>')
    return "".join(out)


# ---------------------------------------------------------------------------
# Grafiek en figuur → inline SVG (port van de Pillow-logica)
# ---------------------------------------------------------------------------

def _graph_svg(block: dict) -> str:
    """Lineaire grafiek y = mx+b als SVG (zelfde geometrie als Pillow)."""
    size = 235
    slope = float(block.get("slope", 1) or 1)
    intercept = float(block.get("intercept", 0) or 0)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" '
        f'height="{size}" viewBox="0 0 {size} {size}" '
        'class="viz">',
        f'<rect x="0" y="0" width="{size}" height="{size}" '
        'fill="none" stroke="#89949D" stroke-width="2"/>']
    for off in range(0, size + 1, 24):
        parts.append(f'<line x1="{off}" y1="0" x2="{off}" y2="{size}" '
                     'stroke="#E1E5E8"/>')
        parts.append(f'<line x1="0" y1="{off}" x2="{size}" y2="{off}" '
                     'stroke="#E1E5E8"/>')
    mid = size / 2
    parts.append(f'<line x1="0" y1="{mid}" x2="{size}" y2="{mid}" '
                 'stroke="#111820" stroke-width="2"/>')
    parts.append(f'<line x1="{mid}" y1="0" x2="{mid}" y2="{size}" '
                 'stroke="#111820" stroke-width="2"/>')
    pts = []
    for px in range(size + 1):
        x = (px - size / 2) / 12
        py = size / 2 - (slope * x + intercept) * 12
        pts.append(f"{px},{py:.1f}")
    parts.append(f'<polyline points="{" ".join(pts)}" fill="none" '
                 'stroke="#245E86" stroke-width="3"/>')
    parts.append("</svg>")
    return "".join(parts)


_FIGURE_SVGS = {
    "rectangle":
        '<rect x="40" y="48" width="220" height="110" fill="none" '
        'stroke="#245E86" stroke-width="4"/>',
    "triangle":
        '<polygon points="40,173 160,48 280,173" fill="none" '
        'stroke="#245E86" stroke-width="4"/>',
    "circle":
        '<ellipse cx="115" cy="123" rx="75" ry="75" fill="none" '
        'stroke="#245E86" stroke-width="4"/>',
    "cuboid": "".join([
        '<rect x="40" y="83" width="170" height="110" fill="none" '
        'stroke="#245E86" stroke-width="3"/>',
        '<rect x="85" y="48" width="170" height="110" fill="none" '
        'stroke="#245E86" stroke-width="3"/>',
        '<line x1="40" y1="83" x2="85" y2="48" stroke="#245E86" '
        'stroke-width="3"/>',
        '<line x1="210" y1="83" x2="255" y2="48" stroke="#245E86" '
        'stroke-width="3"/>',
        '<line x1="210" y1="193" x2="255" y2="158" stroke="#245E86" '
        'stroke-width="3"/>',
    ]),
}


def _figure_svg(block: dict) -> str:
    body = _FIGURE_SVGS.get(str(block.get("figure") or ""))
    if not body:
        return ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="295" '
            f'height="230" viewBox="0 0 295 230" class="viz">{body}'
            "</svg>")


# ---------------------------------------------------------------------------
# Document → HTML
# ---------------------------------------------------------------------------

_CSS = """
@page { size: A4; margin: 16mm 18mm; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", Arial, sans-serif; color: #151A20;
       font-size: 11pt; line-height: 1.45; margin: 0; }
h1 { font-size: 20pt; margin: 0 0 4pt; }
.sub { color: #55636F; font-size: 10pt; margin: 0 0 14pt; }
.q { margin: 0 0 10pt; page-break-inside: avoid; }
.qtext { display: inline; }
.points { color: #55636F; font-size: 9pt; }
.viz { display: block; margin: 6pt 0 10pt; }
.avoid { page-break-inside: avoid; }
.answers .lbl { font-weight: 600; color: #245E86; }
.answers .ex { color: #3C4A57; }
.muted { color: #6B7885; font-size: 9.5pt; }
.steps ol { margin: 2pt 0 6pt 18pt; padding: 0; }
.fx { white-space: nowrap; }
"""

_JS = """
<script type="module">
import { convertLatexToMarkup } from '%(ml)s/mathlive.min.mjs';
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.fx').forEach(el => {
    const latex = el.getAttribute('data-latex') || '';
    try {
      el.innerHTML = convertLatexToMarkup(latex);
    } catch (e) { /* fallback-text blijft zichtbaar */ }
  });
  document.title = 'READY';
});
</script>
"""

_CSS_LINKS = (
    '<link rel="stylesheet" href="%(ml)s/mathlive-static.css">\n'
    '<link rel="stylesheet" href="%(ml)s/mathlive-fonts.css">\n')


def document_to_html(document: dict, answers: bool = False,
                     asset_base: str | None = None) -> str:
    """MathDocument-dict → complete HTML-string.

    ``asset_base`` is een basis-URI (file:// of http) naar de
    vendored MathLive-map; None produceert HTML zonder renderer-
    script (handig voor tests; formules tonen dan de tekstfallback).
    """
    base = (asset_base or "").rstrip("/")
    has_fx = _has_latex(document)
    head = ["<!DOCTYPE html><html><head><meta charset='utf-8'>",
            "<title>", _esc(document.get("title") or "Werkblad"),
            "</title>"]
    if asset_base and has_fx:
        head.append(_CSS_LINKS % {"ml": base})
    head.append(f"<style>{_CSS}</style></head><body>")
    parts = head

    title = str(document.get("title") or "Werkblad").strip()
    if title:
        parts.append(f"<h1>{_esc(title)}</h1>")
    subtitle = str(document.get("subtitle") or "").strip()
    if subtitle:
        parts.append(f'<p class="sub">{_esc(subtitle)}</p>')

    qno = 0
    for idx, block in enumerate(document.get("blocks", []), 1):
        if not isinstance(block, dict):
            continue
        btype = mcontent.block_type(block)
        if btype == "text":
            for para in _field_html(block, "prompt").split("\n"):
                parts.append(f"<p>{para}</p>")
            continue
        qno += 1
        prompt_html = _field_html(block, "prompt")
        pts = mcontent.block_points(block)
        label = (f'<span class="qtext">{qno}. {prompt_html}</span> '
                 f'<span class="points">({pts} pt)</span>')
        inner = [f'<div class="q"><div>{label}</div>']
        if btype == "graph":
            inner.append('<div class="avoid">' + _graph_svg(block)
                         + "</div>")
        figure = str(block.get("figure") or "")
        if figure in _FIGURE_SVGS:
            inner.append('<div class="avoid">' + _figure_svg(block)
                         + "</div>")
        if answers:
            ans_html = _field_html(block, "answer")
            expl_html = _field_html(block, "explanation")
            extras = _answer_extras_html(block)
            if ans_html or expl_html or extras:
                inner.append('<div class="answers avoid">')
                if ans_html:
                    inner.append(f'<div><span class="lbl">Antwoord: '
                                 f'</span>{ans_html}</div>')
                inner.append(extras)
                if expl_html:
                    inner.append(f'<div class="ex"><span class="lbl">'
                                 f'Uitwerking: </span>{expl_html}</div>')
                inner.append("</div>")
        inner.append("</div>")
        parts.append("".join(inner))

    parts.append("</body></html>")
    html_doc = "".join(parts)
    if asset_base and has_fx:
        # script vóór </body> injecteren
        html_doc = html_doc.replace(
            "</body></html>", _JS % {"ml": base} + "</body></html>")
    return html_doc


def _has_latex(document: dict) -> bool:
    """True als het document minstens één latex-segment bevat."""
    for block in (document or {}).get("blocks", []):
        if not isinstance(block, dict):
            continue
        contents = [block.get("content")]
        answer = block.get("answer")
        if isinstance(answer, dict):
            contents += [answer.get("final"), answer.get("explanation")]
        for content in contents:
            for seg in mdisplay._segments_of(content):
                if seg.get("t") == "latex":
                    return True
    return False


# ---------------------------------------------------------------------------
# HTML → PDF via headless Edge/Chrome
# ---------------------------------------------------------------------------

def _edge_executable() -> str | None:
    """Zoek een bruikbare Chromium-browser (Edge heeft voorrang)."""
    for name in ("msedge", "msedge.exe", "chrome", "chrome.exe"):
        found = shutil.which(name)
        if found:
            return found
    pf86 = os.environ.get("ProgramFiles(x86)") or \
        r"C:\Program Files (x86)"
    pf = os.environ.get("ProgramFiles") or r"C:\Program Files"
    la = os.environ.get("LOCALAPPDATA") or ""
    candidates = [
        Path(pf86) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(pf) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(la) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(pf86) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(pf) / "Google" / "Chrome" / "Application" / "chrome.exe",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def render_html_pdf(html_doc: str, pdf_path, timeout: float = 60.0,
                    asset_base: str | None = None) -> Path:
    """Render een HTML-string naar PDF via headless Edge.

    ``asset_base`` (optioneel) overschrijft de MathLive-basis-URI;
    standaard wordt de vendored map als file://-URI gebruikt.
    Werpt RuntimeError bij ontbrekende browser of mislukte export —
    de caller beslist over fallback (nooit dataverlies).
    """
    edge = _edge_executable()
    if not edge:
        raise RuntimeError("edge_onbereikbaar")
    fd, tmp = tempfile.mkstemp(suffix=".html", prefix="ms_pdf_")
    udd = tempfile.mkdtemp(prefix="ms_edge_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(html_doc)
        out = Path(pdf_path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [edge, "--headless=new", "--disable-gpu",
               "--allow-file-access-from-files", "--no-pdf-header-footer",
               "--no-first-run", "--user-data-dir=" + udd,
               "--virtual-time-budget=10000",
               f"--print-to-pdf={out}", Path(tmp).as_uri()]
        subprocess.run(cmd, timeout=timeout, capture_output=True)
        if not out.exists() or out.stat().st_size < 500:
            raise RuntimeError("edge_pdf_leeg")
        return out
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        shutil.rmtree(udd, ignore_errors=True)


def draw_document_pdf_html(document: dict, path, answers: bool = False,
                           timeout: float = 60.0) -> Path:
    """Complete export: document → HTML → headless-Edge PDF.

    Convenience-wrapper; werpt bij onbeschikbaarheid zodat de caller
    kan terugvallen op ``draw_document_pdf`` (Pillow).
    """
    base = MATHLIVE_DIR.resolve().as_uri() if MATHLIVE_DIR.is_dir() \
        else None
    doc = document_to_html(document, answers=answers, asset_base=base)
    # document_to_html embedt %(ml)s-placeholders; render_html_pdf
    # vult die met de file://-URI.
    return render_html_pdf(doc, path, timeout=timeout,
                           asset_base=base)
