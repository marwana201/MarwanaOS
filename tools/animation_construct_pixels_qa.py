"""WP-23C — diagnostiek: is de middellijn echt ZICHTBAAR?

Object-aanwezigheid in extraEntities is NIET voldoende — deze
tool samplet de échte canvas-pixels na élke constructiestap en
na elk sleep-moment, plus een render-call-teller.

Gebruik: ANIM_QA_SPEC_MSG="animatie over de loodrechte
middellijn" .venv\\Scripts\\python.exe
tools\\animation_construct_pixels_qa.py
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from apps.math_animation_preview import PreviewHost  # noqa: E402
from core import math_animation_gen as mag  # noqa: E402

ART = REPO / "tools" / "qa_artifacts" / "construct_pixels"
ART.mkdir(parents=True, exist_ok=True)

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


def eval_js(window, expr):
    return window.evaluate_js(expr)


def wait_for(window, expr, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if eval_js(window, expr):
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def canvas_png(window):
    data = eval_js(window,
                   "document.getElementById('preview').toDataURL('image/png')")
    if not data or not str(data).startswith("data:image/png"):
        return None
    return base64.b64decode(str(data).split(",", 1)[1])


def save_shot(window, name):
    png = canvas_png(window)
    if png:
        (ART / f"{name}.png").write_bytes(png)
    return png


def color_hits(png, rgb, tol=40):
    """Aantal pixels dat (ongeveer) de gevraagde kleur heeft."""
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGB")
    px = im.load()
    w, h = im.size
    n = 0
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            r, g, b = px[x, y]
            if abs(r - rgb[0]) <= tol and abs(g - rgb[1]) <= tol \
                    and abs(b - rgb[2]) <= tol:
                n += 1
    return n


# verwachte kleuren van de constructie-entities
ORANGE = (251, 146, 60)    # #fb923c full_seg_lijn
TEAL = (45, 212, 191)      # #2dd4bf AM/MB-split
PINK = (244, 114, 182)     # #f472b6 rechthoekmarker
BLUE = (122, 162, 255)     # #7aa2ff student-segment
AMBER = (251, 191, 36)     # #fbbf24 student-punten
GREEN = (52, 211, 153)     # #34d399 ghost


def run_qa(window, host, spec):
    try:
        time.sleep(4)
        ok = wait_for(window, "!!window.__mathAnimationPreview", 40)
        check("preview page loaded", ok)
        if not ok:
            return
        eval_js(window, "window.__qaErrors=[];window.addEventListener('error',e=>__qaErrors.push(String(e.message)))")
        r = None
        import urllib.request
        msg = {"token": host.session.token, "command":
               "initialize_preview", "payload": {"spec": spec}}
        req = urllib.request.Request(
            host.url + "__preview_command",
            data=json.dumps(msg).encode(),
            headers={"Content-Type": "application/json"},
            method="POST")
        r = json.loads(urllib.request.urlopen(req, timeout=5).read())
        check("initialize_preview", r.get("ok"), str(r)[:100])
        time.sleep(1.0)

        # render-teller + camera-dump
        eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  window.__rc = 0;
  const orig = s.render.bind(s);
  s.render = () => { window.__rc++; orig(); };
  return 1 })()""")

        # construct starten
        eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  s.playback.seek(3700); s.playback.play(); return 1 })()""")
        ok = wait_for(window,
                      "!!document.querySelector('.math-construct-panel')",
                      15)
        check("construct panel", ok)
        time.sleep(0.4)

        CLICK_JS = """
(() => { const pv = window.__mathAnimationPreview;
  const s = pv.store, ic = pv.getInteractions && pv.getInteractions();
  const c = document.getElementById('preview');
  const cam = s._camera(); const r = c.getBoundingClientRect();
  const ev = (t, wx, wy) => {
    const sx = (wx + cam.x) * cam.z, sy = (wy + cam.y) * cam.z;
    const cx = r.left + sx * r.width / c.width;
    const cy = r.top + sy * r.height / c.height;
    return new PointerEvent(t, {clientX: cx, clientY: cy,
      bubbles: true, pointerId: 1, isPrimary: true});
  };
  const click = (wx, wy) => {
    c.dispatchEvent(ev('pointerdown', wx, wy));
    c.dispatchEvent(ev('pointerup', wx, wy)); };
  const drag = (x1,y1,x2,y2) => {
    c.dispatchEvent(ev('pointerdown', x1, y1));
    c.dispatchEvent(ev('pointermove', x2, y2));
    c.dispatchEvent(ev('pointerup', x2, y2)); };
  window.__qaClick = click; window.__qaDrag = drag;
  window.__qaInfo = () => JSON.stringify({
    rc: window.__rc,
    step: ic && ic.construct ? ic.construct.stepIndex : -1,
    done: !!(ic && ic.construct && ic.construct.done),
    built: s.extraEntities ? [...s.extraEntities.keys()] : [],
    cam: s._camera(), bw: c.width, bh: c.height,
    bounds: s.bounds,
    full: (() => { const f = ic && ic.construct
      && ic.construct.segs.get('full_seg_lijn');
      return f ? {a:f.a,b:f.b} : null })(),
    playing: s.playback.playing });
  return 1 })()"""
        eval_js(window, CLICK_JS)

        def snap(tag):
            info = eval_js(window, "window.__qaInfo()")
            png = save_shot(window, f"px_{tag}")
            hits = {}
            if png:
                for name, rgb in (("orange", ORANGE),
                                  ("teal", TEAL), ("pink", PINK),
                                  ("blue", BLUE), ("amber", AMBER),
                                  ("green", GREEN)):
                    hits[name] = color_hits(png, rgb)
            print(f"--- {tag}: renders-info={info}")
            print(f"    pixel-hits={hits}")
            return info, hits, png

        snap("00_start")
        eval_js(window, "__qaClick(10,0)"); time.sleep(0.3)
        snap("01_M_placed")
        eval_js(window, "__qaClick(10,4)"); time.sleep(0.3)
        snap("02_Q_placed")
        eval_js(window, "__qaClick(10,0)"); time.sleep(0.2)
        snap("03_connect_pending")
        eval_js(window, "__qaClick(10,4)"); time.sleep(0.3)
        info, hits, _ = snap("04_after_connect")
        # na connect: oranje lijn + rosa marker moeten er zijn
        check("pixels: orange line after connect",
              hits.get("orange", 0) > 20,
              f"orange={hits.get('orange')}")
        check("pixels: pink right-angle after connect",
              hits.get("pink", 0) > 3,
              f"pink={hits.get('pink')}")
        eval_js(window, "__qaClick(10,2)"); time.sleep(0.3)
        snap("05_P_placed")
        eval_js(window, "__qaClick(16,5)"); time.sleep(0.3)
        snap("06_R_done")
        eval_js(window, "__qaDrag(10,2,10,6)"); time.sleep(0.3)
        snap("07_P_dragged")
        eval_js(window, "__qaDrag(16,5,20,2)"); time.sleep(0.3)
        info, hits, _ = snap("08_R_dragged")
        check("pixels: orange line at end",
              hits.get("orange", 0) > 20,
              f"orange={hits.get('orange')}")
        check("pixels: teal split visible",
              hits.get("teal", 0) > 10,
              f"teal={hits.get('teal')}")
        check("pixels: pink marker visible",
              hits.get("pink", 0) > 3,
              f"pink={hits.get('pink')}")
        check("pixels: measure lines visible",
              hits.get("blue", 0) + hits.get("green", 0)
              + hits.get("pink", 0) > 5,
              f"blue={hits.get('blue')} green={hits.get('green')}")

        errs = eval_js(window, "JSON.stringify(window.__qaErrors||[])")
        check("no JS errors", errs in ("[]", None, ""), str(errs)[:150])
    except Exception as e:  # noqa: BLE001
        check("QA worker crashed", False, f"{type(e).__name__}: {e}")
    finally:
        try:
            window.destroy()
        except Exception:
            pass


def main():
    host = PreviewHost().start()
    spec = mag.build_spec(
        os.environ.get("ANIM_QA_SPEC_MSG",
                       "animatie over de loodrechte middellijn"),
        allow_ai=False)
    import webview

    window = webview.create_window(
        "Construct Pixels QA",
        host.url + "?token=" + host.session.token,
        width=980, height=760)
    worker = threading.Thread(
        target=run_qa, args=(window, host, spec), daemon=True)
    worker.start()
    try:
        webview.start()
    finally:
        host.dispose()
        worker.join(timeout=5)

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n=== {len(RESULTS) - len(failed)}/{len(RESULTS)} PASS ===")
    for name, ok, detail in RESULTS:
        if not ok:
            print("FAIL:", name, detail)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
