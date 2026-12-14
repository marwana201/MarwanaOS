"""ANIMATION-06 — echte browser-QA van animation-preview.html in WebView2.

Opent de échte PreviewHost + animation-preview.html in pywebview
(Edge WebView2), stuurt de spec via het echte command-protocol
(`initialize_preview`) en verifieert sliders, parameters, canvas-
pixels en/js-fouten. Schrijft screenshots als artefacten.

Gebruik: .venv\\Scripts\\python.exe tools/animation_preview_qa.py
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
# ANIMATION_08A: specs bevatten unicode (², →) — console is cp1252.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from apps.math_animation_preview import PreviewHost  # noqa: E402
from core import math_animation_gen as mag  # noqa: E402

ARTIFACTS = REPO / "tools" / "qa_artifacts" / "animation_preview"
ARTIFACTS.mkdir(parents=True, exist_ok=True)

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


def post(host, command, payload=None):
    msg = {"token": host.session.token, "command": command,
           "payload": payload or {}}
    req = urllib.request.Request(
        host.url + "__preview_command",
        data=json.dumps(msg).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    return json.loads(urllib.request.urlopen(req, timeout=5).read())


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
        (ARTIFACTS / f"{name}.png").write_bytes(png)
    return png


def png_stats(png):
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGB")
    colors = im.getcolors(maxcolors=1 << 24) or []
    return im.size, len(colors)


def set_slider(window, param, value):
    return eval_js(window, f"""
(() => {{
  const inp = [...document.querySelectorAll('#params input[type=range]')]
    .find(i => i.dataset.param === '{param}');
  if (!inp) return 'missing';
  inp.value = {value};
  inp.dispatchEvent(new Event('input', {{bubbles: true}}));
  return inp.value;
}})()""")


def param_value(window, name):
    return eval_js(window, f"""
window.__mathAnimationPreview.store.runtime.parameters.get('{name}')""")


def run_qa(window, host, spec):
    """Wordt in een worker-thread uitgevoerd terwijl webview.start()
    de GUI-loop draait."""
    try:
        # 1. pagina geladen + bridge up (webview.start() initialiséert
        # de GUI asynchroon — even geduld)
        time.sleep(4)
        ok = wait_for(window, "!!window.__mathAnimationPreview", 40)
        check("preview page loaded + store available", ok)
        if not ok:
            try:
                print("debug:", eval_js(window, "document.readyState + '|' + location.href"))
            except Exception as e:
                print("debug-eval-failed:", e)
            return
        # console-errors: hook nu retrospectief niet mogelijk; we
        # Detecteer falen via functionaliteit + window.onerror-hook
        # voor latere interacties.
        eval_js(window, "window.__qaErrors=[];window.addEventListener('error',e=>__qaErrors.push(String(e.message)))")

        # 2. spec via échte command-queue (initialize_preview)
        r = post(host, "initialize_preview", {"spec": spec})
        check("initialize_preview command accepted", r.get("ok"), str(r)[:120])
        ok = wait_for(window,
                      "document.querySelectorAll('#params input[type=range]').length >= 2",
                      15)
        check("slider UI built (>=2 range inputs)", ok,
              eval_js(window, "document.querySelectorAll('#params input[type=range]').length") or "?")
        # afgeleide labels aanwezig
        txt = eval_js(window, "document.getElementById('params').innerText") or ""
        IS_PYTH = bool(eval_js(window,
            "!!document.querySelector('#params input[data-param=\"a\"]')"))
        check("derived params shown read-only",
              "afgeleid" in txt or not IS_PYTH,
              txt[:160].replace("\n", " | "))

        # 3. canvas initieel niet-blank na timeline-eindstand
        time.sleep(1.0)
        png = save_shot(window, "01_initial_t0")
        if png:
            size, ncolors = png_stats(png)
            check("canvas renders non-blank", ncolors > 8,
                  f"{size[0]}x{size[1]}, {ncolors} colors")
        else:
            check("canvas renders non-blank", False, "no png")

        # ANIMATION_08A: pythagoras-specifieke sectie — andere
        # designs hebben eigen parameters; generieke checks
        # (canvas, sliders, geen JS-fouten) gelden voor elk spec.
        if IS_PYTH:
            # 4. slider a=3, b=4 → 3-4-5
            set_slider(window, "a", 3)
            set_slider(window, "b", 4)
            time.sleep(0.4)
            ca = param_value(window, "c")
            check("a=3,b=4 → c=5", abs(float(ca) - 5) < 1e-6, f"c={ca}")
            check("a2=9,b2=16,c2=25",
                  abs(float(param_value(window, "a2")) - 9) < 1e-6
                  and abs(float(param_value(window, "b2")) - 16) < 1e-6
                  and abs(float(param_value(window, "c2")) - 25) < 1e-6)
            lab = eval_js(window,
                          "[...document.querySelectorAll('canvas')].length")
            png = save_shot(window, "02_a3_b4")
            if png:
                _, ncolors = png_stats(png)
                check("canvas still renders after slider", ncolors > 8,
                      f"{ncolors} colors")
            # label-text via runtime state
            st = eval_js(window, """
    JSON.stringify([...window.__mathAnimationPreview.store.runtime
      .stateAt(9000).entities.values()]
      .filter(e => e.id && e.id.startsWith('lab_'))
      .map(e => e.expression))""")
            check("labels live-update (a = 3)", '"a = 3"' in (st or ""), (st or "")[:160])

            # 5. combo 8-15-17
            set_slider(window, "a", 8); set_slider(window, "b", 15)
            time.sleep(0.3)
            check("a=8,b=15 → c=17", abs(float(param_value(window, "c")) - 17) < 1e-6,
                  f"c={param_value(window,'c')}")
            save_shot(window, "03_a8_b15")

            # 5b. combo 6-8-10
            set_slider(window, "a", 6); set_slider(window, "b", 8)
            time.sleep(0.3)
            check("a=6,b=8 → c=10", abs(float(param_value(window, "c")) - 10) < 0.01,
                  f"c={param_value(window,'c')}")
            save_shot(window, "03b_a6_b8")

            # 6. non-integer 5.5/12 → c≈13.2
            set_slider(window, "a", 5.5); set_slider(window, "b", 12)
            time.sleep(0.3)
            c = float(param_value(window, "c"))
            check("a=5.5,b=12 → c≈13.2", abs(c - 13.2) < 0.02, f"c={c}")
            save_shot(window, "04_a5_5_b12")

            # 7. derived readonly: set_parameter op c moet falen
            err = eval_js(window, """
    try { window.__mathAnimationPreview.store.runtime.setParameter('c', 99); 'accepted' }
    catch(e) { 'rejected:' + e.message }""")
            check("derived c readonly", isinstance(err, str) and "afgeleid" in err, str(err))

            # 8. playback-positie behouden tijdens slider
            eval_js(window, "window.__mathAnimationPreview.store.playback.seek(4500)")
            pos0 = eval_js(window, "window.__mathAnimationPreview.store.playback.position")
            set_slider(window, "a", 6)
            time.sleep(0.3)
            pos1 = eval_js(window, "window.__mathAnimationPreview.store.playback.position")
            check("playback position preserved", pos0 == pos1, f"{pos0}→{pos1}")
            check("geometry follows a=6", abs(float(param_value(window, "a")) - 6) < 1e-6)

            # 9. timeline/labels op eindstand
            st = eval_js(window, """
    JSON.stringify([...window.__mathAnimationPreview.store.runtime
      .stateAt(9000).entities.values()]
      .filter(e => e.id === 'formula').map(e => e.expression))""")
            check("formula live", "c²" in (st or "") and "=" in (st or ""), (st or "")[:160])

            # 9b. grenswaarden: setParameter(klem) + bullpen conditioner
            eval_js(window, """
    window.__mathAnimationPreview.store.runtime.setParameter('a', 99);
    window.__mathAnimationPreview.store.runtime.setParameter('b', -50);
    window.__mathAnimationPreview.store.runtime.setParameter('a', 0.1)""")
            time.sleep(0.2)
            av = float(param_value(window, "a")); bv = float(param_value(window, "b"))
            check("out-of-range clamped (a<=20, b>=1)", av <= 20 and bv >= 1,
                  f"a={av} b={bv}")
            # 9c. snelle opeenvolgende wijzigingen — geen vastloper, eindwaarde correct
            eval_js(window, """
    for (let i=0;i<12;i++){
      window.__mathAnimationPreview.store.runtime.setParameter('a', 3+i);
      window.__mathAnimationPreview.store.runtime.setParameter('b', 4+i*0.5);
    }""")
            time.sleep(0.3)
            av = float(param_value(window, "a")); bv = float(param_value(window, "b"))
            cv = float(param_value(window, "c"))
            import math as _m
            check("rapid succession consistent",
                  abs(av - 14) < 1e-6 and abs(bv - 9.5) < 1e-6
                  and abs(cv - _m.hypot(av, bv)) < 0.01,  # c afgerond op 2 decimalen
                  f"a={av} b={bv} c={cv}")
            errs2 = eval_js(window, "JSON.stringify(window.__qaErrors||[])")
            check("no JS errors after stress", errs2 in ("[]", None, ""), str(errs2)[:200])
            set_slider(window, "a", 5); set_slider(window, "b", 12)
            time.sleep(0.2)

        else:
            # generiek design: eerste param simuleren + canvas levend
            first = eval_js(window, """
[...document.querySelectorAll('#params input[type=range]')]
  .map(i => i.dataset.param)[0] || null""")
            if first:
                eval_js(window, f"""
(() => {{ const inp = document.querySelector(
  '#params input[data-param="{first}"]');
  if (inp) {{ inp.value = inp.max; inp.dispatchEvent(
    new Event('input', {{bubbles:true}})); }} return 1 }})()""")
                time.sleep(0.4)
            png = save_shot(window, "02_generic_param")
            if png:
                _, ncolors = png_stats(png)
                check("canvas renders after param change", ncolors > 8,
                      f"{ncolors} colors")
            errs_g = eval_js(window, "JSON.stringify(window.__qaErrors||[])")
            check("no JS errors (generic design)",
                  errs_g in ("[]", None, ""), str(errs_g)[:200])

        # WP-10: scene-navigatie — didactische scene-chips
        # (alleen voor specs met scene-markeringen; AI-specs
        # zonder marks krijgen geen balk en skippen dit blok)
        n_scenes = eval_js(window,
            "document.querySelectorAll('#scenes .scene').length")
        if n_scenes:
            check("scene chips built", int(n_scenes) >= 3,
                  str(n_scenes))
            eval_js(window,
                "window.__mathAnimationPreview.store.playback.pause()")
            last_at = eval_js(window, """
(() => { const bs = document.querySelectorAll('#scenes .scene');
  return bs.length ? bs[bs.length-1].dataset.at : null })()""")
            # echte chip-klik → bridge seek → poll → store
            eval_js(window, """
(() => { const bs = document.querySelectorAll('#scenes .scene');
  if (bs.length) bs[bs.length-1].click(); return 1 })()""")
            ok_seek = wait_for(window, f"""
Math.abs((window.__mathAnimationPreview.store.playback.position||0)
  - {float(last_at)}) < 60""", 10)
            check("scene click seeks playback", ok_seek,
                  f"pos={eval_js(window, 'window.__mathAnimationPreview.store.playback.position')} at={last_at}")
            active = eval_js(window,
                "document.querySelectorAll('#scenes .scene.active').length")
            check("active scene highlighted", int(active or 0) == 1,
                  str(active))
            save_shot(window, "04b_scene_bar")

        # 9d. eindstand: labels/formule zichtbaar op canvas
        eval_js(window, """(() => { const s = window.__mathAnimationPreview.store;
          s.playback.seek(8950); s.render(); return s.playback.position })()""")
        time.sleep(0.5)
        png = save_shot(window, "05_labels_endstate")
        if png:
            _, ncolors = png_stats(png)
            check("endstate canvas renders labels", ncolors > 8,
                  f"{ncolors} colors")

        # 10. console-fouten tijdens interacties
        errs = eval_js(window, "JSON.stringify(window.__qaErrors||[])")
        check("no JS errors during interaction", errs in ("[]", None, ""), str(errs)[:200])

        # 11. status-regel showing bridge ready
        status = eval_js(window, "document.getElementById('status').textContent")
        check("bridge status ready", status == "ready", str(status))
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
                       "animatie over de stelling van pythagoras"),
        allow_ai=False)
    import webview

    window = webview.create_window(
        "Animation Preview QA",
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
