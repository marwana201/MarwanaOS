"""M6-6 Fase 4 — high-quality math rendering voor de MarwanAI-chat.

Route: LaTeX-bron → MathLive ``convertLatexToMarkup`` (bestaande
vendored 0.111.4-assets) in een temporary HTML-pagina → headless
Microsoft Edge ``--screenshot`` → PIL-autocrop op de formularis bbox
→ PNG in een begrensde LRU-cache onder ``%LOCALAPPDATA%\\MarwanaOS``.

Waarom PNG en geen SVG: MathLive produceert HTML/CSS-markup, geen
SVG. Edge's eigen SVG-rasterisatie is niet als API beschikbaar; de
screenshot-route is de enige betrouwbare offline route en PNG is
volledig toereikend voor Tkinter ``PhotoImage``.

Async contract: ``request()`` levert direct een ``req_id``; het
renderresultaat komt later via ``drain_results()`` op de UI-thread
(bijv. een ``window.after``-poller). De UI-thread raakt Tk-widgets
nooit vanuit de worker.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MATHLIVE_DIR = (Path(__file__).resolve().parent.parent
                / "whiteboard" / "app" / "vendor" / "mathlive")

RENDER_VERSION = "m66f4.v2"          # bump bij font-/markup-/alpha-wijzigingen
MAX_LATEX_LEN = 4000
MAX_CACHE_FILES = 300
EDGE_TIMEOUT_S = 30.0
SHOT_W, SHOT_H = 2400, 1600          # ruim viewport; PIL cropt Exact

# Renderprofielen (CSS-px font-size ≈ leesbare chatgrootte; de
# screenshot is 1 CSS-px = 1 device-px).
_PROFILES = {
    "inline": {"font_px": 18, "max_w": 520},
    "display": {"font_px": 30, "max_w": 680},
}

_DONE: "queue.Queue[tuple[str, str | None]]" = queue.Queue()
_PENDING_LABELS: dict[str, list] = {}   # req_id -> tk-widgets (zwak zou
                                        # netter zijn, maar labels leven
                                        # hooguit zo lang als het bericht)
_INFLIGHT: dict[str, list] = {}          # cache_key -> [req_id, ...]
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="math-rnd")
_POOL_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------

def _cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "MarwanaOS" / "math_render_cache"


def cache_key(latex: str, display: bool) -> str:
    profile = "display" if display else "inline"
    raw = f"{RENDER_VERSION}|{profile}|{latex.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cache_path(key: str) -> Path:
    return _cache_dir() / f"{key}.png"


def cached_png(latex: str, display: bool) -> Path | None:
    """Pad naar een geldige gecachte PNG, of None."""
    try:
        p = _cache_path(cache_key(latex, display))
        if p.is_file() and p.stat().st_size > 100:
            with p.open("rb") as f:
                if f.read(8) == b"\x89PNG\r\n\x1a\n":
                    return p
            # Corrupt cache-bestand: weghalen zodat een volgende
            # request opnieuw rendert i.p.v. eeuwig te falen.
            try:
                p.unlink()
            except OSError:
                pass
    except OSError:
        pass
    return None


def _cache_store(key: str, src: Path) -> Path | None:
    """PNG atomair in cache plaatsen + LRU-afbraak."""
    try:
        d = _cache_dir()
        d.mkdir(parents=True, exist_ok=True)
        dst = _cache_path(key)
        tmp = dst.with_suffix(".tmp.png")
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
    except OSError:
        return None
    try:  # begrensd: oudste bestanden weg als we over de limiet zijn
        files = sorted(d.glob("*.png"),
                       key=lambda p: p.stat().st_mtime)
        for old in files[:max(0, len(files) - MAX_CACHE_FILES)]:
            old.unlink(missing_ok=True)
    except OSError:
        pass
    return dst


# ---------------------------------------------------------------------------
# Async API
# ---------------------------------------------------------------------------

def register_visual(req_id: str, widget) -> None:
    """Registreer een placeholder-widget die het resultaat moet krijgen."""
    _PENDING_LABELS.setdefault(req_id, []).append(widget)


def unregister_visual(req_id: str, widget=None) -> None:
    try:
        if widget is None:
            _PENDING_LABELS.pop(req_id, None)
        else:
            lst = _PENDING_LABELS.get(req_id) or []
            lst[:] = [w for w in lst if w is not widget]
            if not lst:
                _PENDING_LABELS.pop(req_id, None)
    except Exception:
        pass


def pending_count() -> int:
    return len(_PENDING_LABELS)


def request(latex: str, display: bool) -> tuple[str, Path | None]:
    """Vraag een render aan.

    Retourneert ``(req_id, cached_path)``. ``cached_path`` is niet-None
    bij een cache-hit — de caller kan dan synchroon laden. Bij miss
    komt het resultaat later via ``drain_results()``.
    """
    req_id = uuid.uuid4().hex[:16]
    hit = cached_png(latex, display)
    if hit is not None:
        return req_id, hit
    key = cache_key(latex, display)
    with _POOL_LOCK:
        # In-flight dedup: identieke formules in één antwoord delen
        # één Edge-render i.p.v. elk een eigen proces.
        if key in _INFLIGHT:
            _INFLIGHT[key].append(req_id)
            return req_id, None
        _INFLIGHT[key] = [req_id]
        _POOL.submit(_render_job, req_id, latex, display, key)
    return req_id, None


def drain_results() -> list[tuple[str, str | None]]:
    """Haal voltooide renders op (UI-thread). ``None`` = renderfout →
    caller valt terug op de tekstuele weergave."""
    out = []
    try:
        while True:
            out.append(_DONE.get_nowait())
    except queue.Empty:
        pass
    return out


def _render_job(req_id: str, latex: str, display: bool,
                key: str | None = None) -> None:
    try:
        path = _render_png(latex, display)
        key = key or cache_key(latex, display)
        stored = _cache_store(key, path) if path else None
        result = str(stored) if stored else None
    except Exception:
        result = None
    # Lever het resultaat aan álle req_ids die op deze cachekey
    # wachtten (in-flight dedup).
    ids = _INFLIGHT.pop(key, [req_id]) if key else [req_id]
    for rid in ids:
        _DONE.put((rid, result))


# ---------------------------------------------------------------------------
# Edge + MathLive rendering
# ---------------------------------------------------------------------------

def _page_html(latex: str, display: bool) -> str:
    """Self-contained renderpagina met vendored MathLive via file://."""
    from core.math_html import MATHLIVE_DIR as _MLD  # zelfde bron
    base = _MLD.as_uri().rstrip("/") + "/"
    prof = _PROFILES["display" if display else "inline"]
    # LaTeX als JSON in <script>: '</' escapen zodat de bron de
    # script-tag nooit kan verbreken.
    latex_js = json.dumps(latex).replace("</", "<\\/")
    if display and "\\displaystyle" not in latex:
        latex_js = json.dumps("\\displaystyle " + latex).replace("</", "<\\/")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{base}mathlive-static.css">
<link rel="stylesheet" href="{base}mathlive-fonts.css">
<style>
html,body{{margin:0;padding:0;background:#fff;}}
#f{{display:inline-block;transform-origin:0 0;
    font-size:{prof['font_px']}px;line-height:1.2;color:#111;}}
</style></head><body>
<div id="f"></div>
<script type="module">
import {{ convertLatexToMarkup }} from '{base}mathlive.min.mjs';
document.addEventListener('DOMContentLoaded', async () => {{
  const el = document.getElementById('f');
  try {{
    el.innerHTML = convertLatexToMarkup({latex_js});
  }} catch (e) {{ el.textContent = {latex_js}; }}
  // Brede formules proportioneel verkleinen tot max_w — nooit
  // afkappen; aspectratio blijft EXACT behouden.
  const r = el.getBoundingClientRect();
  if (r.width > {prof['max_w']}) {{
    el.style.transform = 'scale(' + ({prof['max_w']} / r.width) + ')';
  }}
  try {{ await document.fonts.ready; }} catch (e) {{}}
  document.title = 'READY';
}});
</script></body></html>"""


def _render_png(latex: str, display: bool) -> Path | None:
    """Render één formule naar eentemporary PNG; None bij elke fout."""
    from core.math_html import (_edge_executable, _sweep_stale_udd_dirs,
                                _schedule_udd_cleanup)
    latex = (latex or "").strip()
    if not latex or len(latex) > MAX_LATEX_LEN or "\x00" in latex:
        return None
    edge = _edge_executable()
    if not edge:
        return None
    _sweep_stale_udd_dirs()
    tmpdir = Path(tempfile.mkdtemp(prefix="ms_math_"))
    html_path = tmpdir / "render.html"
    shot = tmpdir / "shot.png"
    udd = tempfile.mkdtemp(prefix="ms_edge_")
    try:
        html_path.write_text(_page_html(latex, display), encoding="utf-8")
        cmd = [edge, "--headless=new", "--disable-gpu",
               "--allow-file-access-from-files", "--no-first-run",
               "--hide-scrollbars", "--force-device-scale-factor=1",
               "--user-data-dir=" + udd,
               "--virtual-time-budget=20000",
               f"--window-size={SHOT_W},{SHOT_H}",
               f"--screenshot={shot}", html_path.as_uri()]
        # Windows: detached launcher + poll op het screenshotbestand
        # (zelfde patroon als render_html_pdf: Edge's launcher exit
        # vóór de renderer klaar is).
        proc = subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=(subprocess.DETACHED_PROCESS |
                           subprocess.CREATE_NEW_PROCESS_GROUP))
        deadline = time.time() + EDGE_TIMEOUT_S
        stable_since = None
        last_size = -1
        while time.time() < deadline:
            if shot.exists():
                size = shot.stat().st_size
                if size > 500 and size == last_size:
                    if stable_since is None:
                        stable_since = time.time()
                    elif time.time() - stable_since > 0.6:
                        break
                else:
                    stable_since = None
                    last_size = size
            if proc.poll() is not None and shot.exists() and \
                    shot.stat().st_size > 500:
                break
            time.sleep(0.2)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
            except Exception:
                pass
        if not shot.exists() or shot.stat().st_size <= 500:
            return None
        return _crop_png(shot)
    except Exception:
        return None
    finally:
        # Render is klaar (of gefaald): terminate directe restkinderen
        # die --user-data-dir in hun cmdline hebben — headless Edge
        # laat crashpad/utility-processen anders tot ~60s naplainen.
        try:
            from core.math_html import _udd_lingering_pids
            import psutil
            for pid in _udd_lingering_pids(udd):
                try:
                    psutil.Process(pid).terminate()
                except Exception:
                    pass
        except Exception:
            pass
        shutil.rmtree(udd, ignore_errors=True)
        if os.path.exists(udd):
            _schedule_udd_cleanup(udd)
        try:
            html_path.unlink(missing_ok=True)
        except OSError:
            pass
        # tmpdir (shot.png + formula.png) deferred opruimen: de
        # caller kopieert formula.png direct na return naar de
        # cache; 120s is ruim voldoende en dekt ook foutpaden.
        try:
            t = threading.Timer(120.0, shutil.rmtree,
                                args=(str(tmpdir),),
                                kwargs={"ignore_errors": True})
            t.daemon = True
            t.start()
        except Exception:
            pass


def _crop_png(shot: Path) -> Path | None:
    """Crop de screenshot tot de formularis bbox (witte achtergrond).

    MathLive-markup is zwart op wit; drempel <250 als "inhoud". Padding
    van 3px voorkomt dat randgliefen afgekapt worden. Geeft een nieuw
    bestand in dezelfde temp-map terug."""
    try:
        from PIL import Image, ImageChops
        img = Image.open(shot).convert("RGB")
        # Inhoud = pixels die afwijken van pure wit.
        bg = Image.new("RGB", img.size, (255, 255, 255))
        diff = ImageChops.difference(img, bg).convert("L")
        mask = diff.point(lambda p: 255 if p > 12 else 0)
        bbox = mask.getbbox()
        if not bbox:
            return None
        x0, y0, x1, y1 = bbox
        pad = 3
        box = (max(0, x0 - pad), max(0, y0 - pad),
               min(img.width, x1 + pad), min(img.height, y1 + pad))
        if box[2] - box[0] < 4 or box[3] - box[1] < 4:
            return None
        out = shot.with_name("formula.png")
        rgba = img.crop(box).convert("RGBA")
        # Wit → transparant: de chat heeft een donkere achtergrond;
        # een ondoorzichtig wit vak zou een visueel defect zijn.
        # alpha = "inksterkte" (255 − min-kanaal): negroide glyphen
        # worden dekkend, anti-aliased randen  transparant.
        r, g, b, _ = rgba.split()
        ink = ImageChops.invert(
            ImageChops.darker(r, ImageChops.darker(g, b)))
        alpha = ink.point(lambda p: 0 if p < 8 else p)
        rgba.putalpha(alpha)
        rgba.save(out, "PNG", optimize=True)
        return out
    except Exception:
        return None
