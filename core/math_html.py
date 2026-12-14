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
import threading
import time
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
# MathVisualization via gen_spec (Fase 2.6C)
# ---------------------------------------------------------------------------

_VIZ_GENS = {"function_graph", "geometry_triangle", "fraction_model",
             "statistics_chart", "cube_net", "axes", "cuboid",
             "clock", "transform"}


def _block_visualization(block: dict):
    """``gen_spec`` op een block → MathVisualization of None.

    Deterministische regeneratie via ``core.math_visualizer`` — hetzelfde
    patroon als ``lesson_whiteboard._regen_visualization``. Onbekende of
    ongeldige specs deliveren stilletjes geen visualisatie (fallback =
    gewone blokweergave); de opgeslagen brondata blijft onaangeroerd.
    """
    spec = block.get("gen_spec")
    if not isinstance(spec, dict):
        return None
    gen = spec.get("gen")
    if gen not in _VIZ_GENS:
        return None
    try:
        from core import math_visualizer as mv
        if gen == "function_graph":
            exprs = spec.get("expressions")
            if not isinstance(exprs, list) or not exprs:
                return None
            v = mv.gen_function_graph(
                [str(e) for e in exprs[:3]],
                detail=str(spec.get("detail") or "standaard"))
        elif gen == "geometry_triangle":
            sides = spec.get("sides")
            if not isinstance(sides, (list, tuple)) or len(sides) != 3:
                return None
            v = mv.gen_geometry_triangle(
                sides=tuple(float(s) for s in sides))
        elif gen == "fraction_model":
            v = mv.gen_fraction_model(int(spec["numerator"]),
                                      int(spec["denominator"]))
        elif gen == "cube_net":
            v = mv.gen_cube_net(int(spec.get("variant") or 0),
                                bool(spec.get("invalid")))
        elif gen == "axes":
            v = mv.gen_axes(
                points=spec.get("points"),
                segments=spec.get("segments"),
                vectors=spec.get("vectors"),
                bounds=spec.get("bounds"))
        elif gen == "cuboid":
            v = mv.gen_cuboid(float(spec["length"]),
                              float(spec["width"]),
                              float(spec["height"]),
                              str(spec.get("unit") or "dm"))
        elif gen == "clock":
            v = mv.gen_clock(int(spec["hour"]),
                             int(spec.get("minute") or 0))
        elif gen == "transform":
            v = mv.gen_transform(
                str(spec.get("kind") or "translate"),
                spec.get("points") or [],
                spec.get("params") or {},
                title=str(spec.get("title") or "Transformatie"))
        else:  # statistics_chart
            data = spec.get("data")
            if not isinstance(data, list):
                return None
            v = mv.gen_statistics_chart(
                str(spec.get("kind") or "bar"),
                [(str(k), float(x)) for k, x in data])
        if not (getattr(v, "validation", None) or {}).get("valid"):
            return None
        return v
    except Exception:
        return None


def _block_viz_svg(block: dict) -> str:
    """gen_spec-visualisatie als inline SVG; '' bij afwezigheid/fout."""
    v = _block_visualization(block)
    if v is None:
        return ""
    try:
        from core.math_visualizer import to_svg
        svg = to_svg(v)
        return svg if isinstance(svg, str) and svg.startswith("<svg") \
            else ""
    except Exception:
        return ""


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
       font-size: 11pt; line-height: 1.45; margin: 0;
       padding-top: 7mm; padding-bottom: 7mm; }
.pghead, .pgfoot { position: fixed; left: 0; right: 0;
       font-size: 8pt; color: #8A97A3; }
.pghead { top: 4mm; border-bottom: 0.4pt solid #E3E8EC;
       padding-bottom: 1.5pt; }
.pgfoot { bottom: 4mm; border-top: 0.4pt solid #E3E8EC;
       padding-top: 1.5pt; display: flex;
       justify-content: space-between; }
h1 { font-size: 20pt; margin: 0 0 4pt; }
.sub { color: #55636F; font-size: 10pt; margin: 0 0 14pt; }
.q { margin: 0 0 10pt; page-break-inside: avoid; }
.qtext { display: inline; }
.points { color: #55636F; font-size: 9pt; }
.viz { display: block; margin: 6pt 0 10pt; }
.avoid { page-break-inside: avoid; }
.vopts { display: flex; gap: 8pt; flex-wrap: wrap; margin: 4pt 0; }
.vopt { display: inline-flex; align-items: center; gap: 4pt;
        border: 1px solid #D5DCE4; border-radius: 6px; padding: 4pt; }
.voptl { font-weight: 700; color: #245E86; padding: 0 2pt; }
.vopt svg { max-width: 140px; height: auto; }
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
        parts.append(f'<div class="pghead">{_esc(title)}</div>')
        parts.append(f'<div class="pgfoot"><span>{_esc(title)}</span>'
                     "<span>MarwanaOS Math Studio</span></div>")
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
        viz_svg = _block_viz_svg(block)
        if viz_svg:
            inner.append('<div class="avoid">' + viz_svg + "</div>")
        opts_html = _visual_options_html(block)
        if opts_html:
            inner.append(opts_html)
        elif btype == "graph" and not viz_svg:
            inner.append('<div class="avoid">' + _graph_svg(block)
                         + "</div>")
        figure = str(block.get("figure") or "")
        if not viz_svg and figure in _FIGURE_SVGS:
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


def _visual_options_html(block: dict) -> str:
    """Visuele meerkeuzeopties (``visual_options``) als rij figuren
    met letters A-D (MS20). Elke optie is een gen_spec-dict; ongeldige
    specs worden overgeslagen — bij geen bruikbare opties is er geen
    fallback-afbeelding (de tekstprompt blijft de universale weergave).
    """
    vopts = block.get("visual_options")
    if not isinstance(vopts, list) or not vopts:
        return ""
    cells = []
    for i, opt in enumerate(vopts[:4]):
        if not isinstance(opt, dict):
            continue
        spec = {"gen": opt.get("gen")}
        spec.update({k: v for k, v in opt.items() if k != "gen"})
        svg = _block_viz_svg({"gen_spec": spec})
        if not svg:
            continue
        letter = "ABCD"[i] if i < 4 else str(i + 1)
        cells.append(
            f'<div class="vopt"><span class="voptl">{letter}</span>'
            f'<div class="avoid">{svg}</div></div>')
    if not cells:
        return ""
    return '<div class="vopts avoid">' + "".join(cells) + "</div>"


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


def _udd_lingering_pids(udd: str) -> list:
    """PIDs van processen met ons ``--user-data-dir`` in hun cmdline.

    Headless Edge laat soms nut-/crashpad-kinderen na die de map
    nog vasthouden — deze helper vindt ze strikt op pad-string,
    nooit op image-naam (de gebruikersbrowser mag nooit geraakt
    worden).
    """
    try:
        import psutil
    except Exception:
        return []
    needle = os.path.normcase(os.path.abspath(udd))
    pids = []
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            for arg in (proc.info.get("cmdline") or []):
                if arg and needle in os.path.normcase(arg):
                    pid = proc.info.get("pid")
                    if pid:
                        pids.append(pid)
                    break
        except Exception:
            continue
    return pids


_UDD_SWEPT = False


def _sweep_stale_udd_dirs(min_age_s: float = 600.0) -> None:
    """Verwijder ``ms_edge_*``-resten van eerdere renders ouder dan
    ``min_age_s`` seconden. Eenmalig per proces: de deferred
    background-cleanup dekt de eerste minuten; deze sweep haalt
    hardnekkige restleet op bij een volgende export."""
    global _UDD_SWEPT
    if _UDD_SWEPT:
        return
    _UDD_SWEPT = True
    tmp = Path(tempfile.gettempdir())
    cutoff = time.time() - min_age_s
    for d in tmp.glob("ms_edge_*"):
        try:
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            continue


def _schedule_udd_cleanup(udd: str) -> None:
    """Ruim een Edge ``--user-data-dir`` deferred op.

    Headless-Edge-kinderen (o.a. crashpad) houden bestanden nog
    minuten vast; een daemon-thread beëindigt strikt op dit udd
    gevfilterde restprocessen en herhaalt ``rmtree`` met backoff,
    zodat de export niet blokkeert en geen restleet in %TEMP%
    achterblijft.
    """
    def _run():
        deadline = time.time() + 60
        attempts = 0
        terminated = False
        while time.time() < deadline:
            shutil.rmtree(udd, ignore_errors=True)
            if not os.path.exists(udd):
                return
            attempts += 1
            # pas na ~8s geduld kinderen beëindigen — direct na
            # PDF-detectie kan de browser nog flushen
            if not terminated and attempts >= 8:
                terminated = True
                for pid in _udd_lingering_pids(udd):
                    try:
                        import psutil
                        psutil.Process(pid).terminate()
                    except Exception:
                        pass
            time.sleep(1.0)
    threading.Thread(target=_run, daemon=True,
                     name="ms-edge-udd-cleanup").start()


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
    _sweep_stale_udd_dirs()  # eenmalig per proces: oude restleet
    fd, tmp = tempfile.mkstemp(suffix=".html", prefix="ms_pdf_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(html_doc)
        out = Path(pdf_path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        existed_before = out.exists()  # nooit een bestaand bestand wissen
        last_error = None
        for _attempt in range(2):  # één retry voor transienten
            udd = tempfile.mkdtemp(prefix="ms_edge_")
            cmd = [edge, "--headless=new", "--disable-gpu",
                   "--allow-file-access-from-files", "--no-pdf-header-footer",
                   "--no-first-run", "--user-data-dir=" + udd,
                   "--virtual-time-budget=10000",
                   f"--print-to-pdf={out}", Path(tmp).as_uri()]
            try:
                if os.name == "nt":
                    # Windows: headless Edge exit stilletjes (rc=0, geen
                    # PDF) als console-child; detach + poll op het
                    # uitvoerbestand want Edge's launcher exit vóór de
                    # renderer klaar is.
                    proc = subprocess.Popen(
                        cmd, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=(subprocess.DETACHED_PROCESS |
                                       subprocess.CREATE_NEW_PROCESS_GROUP))
                    deadline = time.time() + timeout
                    dead_at = None
                    while time.time() < deadline:
                        if out.exists() and out.stat().st_size >= 500:
                            break
                        if proc.poll() is not None:
                            # launcher kan exits renderer-kinderen
                            # writes later — grace van 10s
                            if dead_at is None:
                                dead_at = time.time()
                            elif time.time() - dead_at > 10:
                                break
                        time.sleep(0.25)
                    else:
                        raise subprocess.TimeoutExpired(cmd, timeout)
                    if proc.poll() is None:
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                else:
                    subprocess.run(cmd, timeout=timeout,
                                   capture_output=True)
            except subprocess.TimeoutExpired as e:
                last_error = e
                continue
            finally:
                # Edge-kinderen houden user-data-bestanden nog even
                # vast; synchroon proberen, daarna ALTID deferred
                # opruimen — de thread returnt direct als de map al
                # weg is en dekt damit ook locks die pas later
                # opduiken (crashpad/fs-monitor).
                shutil.rmtree(udd, ignore_errors=True)
                _schedule_udd_cleanup(udd)
            if out.exists() and out.stat().st_size >= 500:
                return out
            last_error = RuntimeError("edge_pdf_leeg")
            if not existed_before:
                try:
                    out.unlink()
                except OSError:
                    pass
        # Opruimen van een deel-PDF die deze call zelf achterliet;
        # een vooraf bestaand bestand blijft altijd ongemoeid.
        if not existed_before and out.exists():
            try:
                out.unlink()
            except OSError:
                pass
        raise last_error or RuntimeError("edge_pdf_mislukt")
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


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
