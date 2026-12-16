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
        n_params = len((spec.get("scene") or {}).get("parameters") or {})
        ok = wait_for(window,
                      "document.querySelectorAll('#params input[type=range]').length >= 2",
                      15) if n_params >= 2 else True
        check("slider UI built (>=2 range inputs)", ok,
              eval_js(window, "document.querySelectorAll('#params input[type=range]').length") or "?")
        # afgeleide labels aanwezig
        txt = eval_js(window, "document.getElementById('params').innerText") or ""
        wait_for(window,
                 "!!window.__mathAnimationPreview.store.runtime", 10)
        IS_PYTH = bool(eval_js(window,
            "(window.__mathAnimationPreview.store.runtime.spec"
            ".math||{}).topic === 'pythagoras'"))
        check("derived params shown read-only",
              ("afgeleid" in txt or "derived" in txt) or not IS_PYTH,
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

        # WP-12: echte beweging — specs met @param:/entity-tweens
        # moeten de canvas laten veranderen tijdens de tween
        motion = eval_js(window, """
(() => { const tl = (window.__mathAnimationPreview.store.runtime
  .spec.timeline)||[];
  const ev = tl.find(e => (e.duration_ms||0) > 0 &&
    (String(e.target||'').startsWith('@param:') ||
     ['move','morph','set','camera'].includes(e.action)));
  return ev ? {at: ev.at_ms, dur: ev.duration_ms} : null })()""")
        if motion:
            t0 = int(motion["at"]) + 60
            t1 = int(motion["at"]) + int(motion["dur"]) // 2
            # exacte pixel-diff in JS (elke pixel): een kleine
            # bewegende stip wordt betrouwbaar gedetecteerd
            exact = eval_js(window, f"""
(() => {{ const s = window.__mathAnimationPreview.store;
  const c = document.getElementById('preview');
  const g = () => c.getContext('2d').getImageData(0,0,c.width,c.height).data;
  s.playback.pause(); s.playback.seek({t0}); s.render(); const a = g();
  s.playback.seek({t1}); s.render(); const b = g();
  let n = 0;
  for (let i = 0; i < a.length; i += 4) if (a[i] !== b[i]) n++;
  return n }})()""")
            check("real motion during tween",
                  isinstance(exact, (int, float)) and exact > 100,
                  f"t={t0} vs {t1} exactDiffPx={exact}")
            save_shot(window, "04c_motion_mid")

        # 9d. eindstand: labels/formule zichtbaar op canvas
        eval_js(window, """(() => { const s = window.__mathAnimationPreview.store;
          s.playback.seek(Math.max(0, s.runtime.duration - 200));
          s.render(); return s.playback.position })()""")
        time.sleep(0.5)
        png = save_shot(window, "05_labels_endstate")
        if png:
            _, ncolors = png_stats(png)
            check("endstate canvas renders labels", ncolors > 8,
                  f"{ncolors} colors")

        # WP-13: label-layout op de eindframe — geen tekst
        # buiten canvas, geen onbedoelde overlap
        lay = eval_js(window, """
(() => { const r = window.__mathAnimationPreview.store.renderer;
  const l = r.lastLayout; if (!l || !l.boxes.length) return null;
  const W = l.w, H = l.h;
  let outside = 0, overlaps = 0;
  l.boxes.forEach((b, i) => {
    if (b.x0 < -1 || b.y0 < -1 || b.x1 > W + 1 || b.y1 > H + 1)
      outside++;
    for (let j = i + 1; j < l.boxes.length; j++) {
      const o = l.boxes[j];
      if (b.x0 < o.x1 && b.x1 > o.x0 && b.y0 < o.y1
          && b.y1 > o.y0) overlaps++;
    }
  });
  return { n: l.boxes.length, outside, overlaps,
           w: W, h: H } })()""")
        if lay:
            check("labels inside canvas",
                  int(lay["outside"]) == 0,
                  f"{lay['outside']}/{lay['n']} outside "
                  f"({lay['w']}x{lay['h']})")
            check("no label overlap",
                  int(lay["overlaps"]) == 0,
                  f"{lay['overlaps']} pairs / {lay['n']} boxes")
            save_shot(window, "04d_label_layout")

        # WP-14: per-frame labelscan over de volledige animatie —
        # sample tween-middens, begin en eind; meet label-label
        # overlap, labels buiten canvas en geometrie-dekking.
        frames = eval_js(window, """
(() => { const tl = (window.__mathAnimationPreview.store.runtime
  .spec.timeline)||[]; const ts = [200];
  tl.forEach(e => { if ((e.duration_ms||0) > 0) {
    const a = e.at_ms, d = e.duration_ms;
    ts.push(a + d*0.25|0, a + d*0.5|0, a + d*0.75|0); } });
  ts.push((window.__mathAnimationPreview.store.runtime.duration||0) - 100);
  return JSON.stringify([...new Set(ts)].filter(t => t >= 0)) })()""")
        worst = {"overlaps": 0, "outside": 0, "maxCover": 0, "n": 0}
        scan_frames = json.loads(frames or "[]")[:10]
        for t in scan_frames:
            lay_t = eval_js(window, f"""
(() => {{ const s = window.__mathAnimationPreview.store;
  s.playback.pause(); s.playback.seek({t}); s.render();
  const l = s.renderer.lastLayout; if (!l) return null;
  const W = l.w, H = l.h; let outside = 0, overlaps = 0,
      maxCover = 0;
  l.boxes.forEach((b, i) => {{
    if (b.x0 < -1 || b.y0 < -1 || b.x1 > W + 1 || b.y1 > H + 1)
      outside++;
    maxCover = Math.max(maxCover, b.cover || 0);
    for (let j = i + 1; j < l.boxes.length; j++) {{
      const o = l.boxes[j];
      if (b.x0 < o.x1 && b.x1 > o.x0 && b.y0 < o.y1
          && b.y1 > o.y0) overlaps++;
    }} }});
  return {{n: l.boxes.length, outside, overlaps,
           maxCover: Math.round(maxCover * 100) / 100 }} }})()""")
            if lay_t:
                worst["overlaps"] = max(worst["overlaps"], int(lay_t["overlaps"]))
                worst["outside"] = max(worst["outside"], int(lay_t["outside"]))
                worst["maxCover"] = max(worst["maxCover"], float(lay_t["maxCover"]))
                worst["n"] = max(worst["n"], int(lay_t["n"]))
            if t == scan_frames[len(scan_frames) // 2]:
                save_shot(window, "04e_mid_animation")
        check("labels clean across frames (overlap/outside)",
              worst["overlaps"] == 0 and worst["outside"] == 0,
              f"{scan_frames and len(scan_frames)} frames: worst "
              f"overlaps={worst['overlaps']} outside={worst['outside']} "
              f"n={worst['n']}")
        check("geometry coverage bounded",
              worst["maxCover"] < 0.6,
              f"max label ink-cover={worst['maxCover']}")

        # WP-22: gestructureerde interacties — echte pointer-events
        # op het canvas, predict/choice-panelen via de échte
        # playback-tijdlijn.
        has_ix = eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  return (s.runtime.spec.interactions||[]).length })()""")
        if has_ix:
            eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  s.playback.pause(); s.playback.seek(5000); s.render();
  return 1 })()""")
            time.sleep(0.3)
            ix_types = eval_js(window, """
JSON.stringify(((window.__mathAnimationPreview.store.runtime.spec
  .interactions)||[]).map(i => i.type))""") or "[]"
            # drag: pointer-events op de apex-entity
            drag_res = eval_js(window, """
(() => { const pv = window.__mathAnimationPreview;
  const s = pv.store, ic = pv.getInteractions && pv.getInteractions();
  const drag = (ic && ic.defs || []).find(d => d.type === 'drag');
  if (!drag) return 'nodrag';
  const st = s.playback.state();
  const e = st.entities.get(drag.target);
  if (!e || e.visible === false) return 'invisible';
  const p = e.position || (e.points && e.points[0]);
  if (!p) return 'nopos';
  const cam = s._camera();
  const sx = (p.x + cam.x) * cam.z, sy = (p.y + cam.y) * cam.z;
  const c = document.getElementById('preview');
  const r = c.getBoundingClientRect();
  const cx = r.left + sx * r.width / c.width;
  const cy = r.top + sy * r.height / c.height;
  const k0 = s.runtime.parameters.get(drag.param);
  const fire = (type, x, y) => c.dispatchEvent(new PointerEvent(
    type, {clientX: x, clientY: y, bubbles: true,
           pointerId: 1, isPrimary: true}));
  fire('pointerdown', cx, cy);
  fire('pointermove', cx, cy + r.height * 0.08);
  fire('pointerup', cx, cy + r.height * 0.08);
  const k1 = s.runtime.parameters.get(drag.param);
  return JSON.stringify({k0, k1, moved: k1 !== k0}) })()""")
            try:
                drag_info = json.loads(drag_res or "{}")
            except Exception:
                drag_info = {}
            if '"drag"' in str(ix_types):
                check("drag interaction moves parameter",
                      drag_info.get("moved") is True,
                      f"k: {drag_info.get('k0')}→{drag_info.get('k1')}")
                save_shot(window, "06_drag_apex")
            else:
                check("drag interaction moves parameter",
                      drag_res == "nodrag",
                      f"type '{drag_res}' niet in spec")

            # predict: seek net vóór at_ms en play → panel.
            # Construct-specs overslaan dit blok: hun predict is
            # de begripscontrole die de construct-sectie zelf
            # afhandelt (en een forward-seek zou de construct
            # "te vroeg" laten vuren).
            pred_at = eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  const p = (s.runtime.spec.interactions||[])
    .find(i => i.type === 'predict');
  return p ? p.at_ms : null })()""")
            if pred_at is not None \
                    and '"construct"' not in str(ix_types):
                eval_js(window, f"""
(() => {{ const s = window.__mathAnimationPreview.store;
  s.playback.seek({int(pred_at) - 300}); s.playback.play();
  return 1 }})()""")
                ok_panel = wait_for(window, """
!!document.querySelector('.math-interaction-panel')""", 15)
                check("predict panel appears at at_ms", ok_panel)
                if ok_panel:
                    # eerste keuze = correct in de referentie
                    click_res = eval_js(window, """
(() => { const pv = window.__mathAnimationPreview;
  const s = pv.store, ic = pv.getInteractions && pv.getInteractions();
  const dbg = 't=' + (ic && ic.time) + ' pos='
    + s.playback.position + ' playing=' + s.playback.playing
    + ' fired=' + JSON.stringify([...(ic ? ic.fired : [])]);
  const p = document.querySelector('.math-interaction-panel');
  const b = p && p.querySelector('button');
  if (!b) return 'nobutton|' + dbg;
  b.dispatchEvent(new MouseEvent('click',
    {bubbles: true, cancelable: true}));
  return 'clicked:' + b.textContent.slice(0, 30) + '|' + dbg })()""")
                    check("predict choice clickable", "clicked" in str(click_res), str(click_res)[:120])
                    ok_fb = wait_for(window, """
(() => { const p = document.querySelector(
  '.math-interaction-panel');
  return !!(p && p.textContent.includes('Klopt')) })()""", 8)
                    save_shot(window, "07_predict_panel")
                    pan_txt = eval_js(window, """
(() => { const p = document.querySelector(
  '.math-interaction-panel');
  return p ? p.textContent.slice(0, 300) : 'nopanel' })()""")
                    check("predict answer gives feedback", ok_fb,
                          f"panel: {str(pan_txt)[:200]}")
                # choice: opnieuw tot panel of einde
                ch_at = eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  const c = (s.runtime.spec.interactions||[])
    .find(i => i.type === 'choice');
  return c ? c.at_ms : null })()""")
                if ch_at is not None:
                    eval_js(window, f"""
(() => {{ const s = window.__mathAnimationPreview.store;
  s.playback.seek({int(ch_at) - 300}); s.playback.play();
  return 1 }})()""")
                    ok_ch = wait_for(window, """
!!document.querySelector('.math-interaction-panel')""", 15)
                    check("choice panel appears at at_ms", ok_ch)
                    if ok_ch:
                        eval_js(window, """
(() => { const p = document.querySelector(
  '.math-interaction-panel');
  const b = p && p.querySelector('button');
  if (b) b.dispatchEvent(new MouseEvent('click',
    {bubbles: true, cancelable: true}));
  return !!b })()""")
                        save_shot(window, "08_choice_panel")
                    eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  s.playback.pause(); return 1 })()""")

            # WP-23/23B: construct — echte canvas-klikstappen voor
            # de middellijn (M → Q → verbind → P op de lijn →
            # R erbuiten) plus sleepbare onderzoekspunten.
            cx_at = eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  const c = (s.runtime.spec.interactions||[])
    .find(i => i.type === 'construct');
  return c ? c.at_ms : null })()""")
            if cx_at is not None and '"construct"' in str(ix_types):
                eval_js(window, f"""
(() => {{ const s = window.__mathAnimationPreview.store;
  s.playback.seek({int(cx_at) - 300}); s.playback.play();
  return 1 }})()""")
                ok_cx = wait_for(window, """
!!document.querySelector('.math-construct-panel')""", 15)
                check("construct panel appears at at_ms",
                      ok_cx)
                if ok_cx:
                    # klikstappen in wereldcoördinaten van de
                    # referentie (A=2,B=18 → M=10; Q=10,4;
                    # lijn x=10; P op de lijn; R erbuiten)
                    seq = eval_js(window, """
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
    c.dispatchEvent(ev('pointerup', wx, wy));
  };
  const drag = (x1, y1, x2, y2) => {
    c.dispatchEvent(ev('pointerdown', x1, y1));
    c.dispatchEvent(ev('pointermove', x2, y2));
    c.dispatchEvent(ev('pointerup', x2, y2));
  };
  click(10, 0);   // M — midpoint (+ AM/MB-split)
  click(10, 4);   // Q — naast AB
  click(10, 0);   // eerste connect-punt (M)
  click(10, 4);   // tweede connect-punt (Q) → seg_lijn + extend
  click(10, 2);   // P op de doortrokken middellijn
  click(16, 5);   // R buiten de middellijn → done
  // WP-23B: sleep P over de middellijn — PA = PB moet gelijk
  // blijven; sleep R vrij rond.
  drag(10, 2, 10, 6);
  drag(16, 5, 20, 2);
  const built = s.extraEntities;
  const has = (k) => built instanceof Map && built.has(k);
  const pa = built.get('cxl_cxm_P_1_A');
  const pb = built.get('cxl_cxm_P_1_B');
  return JSON.stringify({
    done: !!(ic.construct && ic.construct.done),
    resolved: [...(ic ? ic.resolved : [])],
    step: ic.construct ? ic.construct.stepIndex : -1,
    feedback: ic.construct ? ic.construct.feedback : '',
    fullLine: has('cxs_full_seg_lijn'),
    raMark: [...built.keys()].some(k => k.startsWith('cxm_ra_')),
    split: has('cxs_split_M_0') && has('cxs_split_M_1'),
    measP: has('cxm_P_1_A') && has('cxm_P_1_B'),
    measR: has('cxm_R_A') && has('cxm_R_B'),
    pY: ic.construct && ic.construct.points.get('P_1')
      ? ic.construct.points.get('P_1').y : null,
    paLabel: pa ? pa.expression : null,
    pbLabel: pb ? pb.expression : null }) })()""")
                    try:
                        cx_info = json.loads(seq or "{}")
                    except Exception:
                        cx_info = {}
                    check("construct steps complete",
                          cx_info.get("done") is True,
                          f"step={cx_info.get('step')} "
                          f"resolved={cx_info.get('resolved')} "
                          f"fb={str(cx_info.get('feedback'))[:80]}")
                    # WP-23B: alle constructie-objecten echt
                    # zichtbaar via extraEntities
                    for key, label in (
                            ("fullLine", "extended bisector line"),
                            ("raMark", "right-angle marker"),
                            ("split", "AM/MB split segments"),
                            ("measP", "PA/PB distance lines"),
                            ("measR", "RA/RB distance lines")):
                        check(f"visible: {label}",
                              cx_info.get(key) is True)
                    check("P dragged along line",
                          cx_info.get("pY") is not None
                          and abs(float(cx_info["pY"]) - 6) < 0.5,
                          f"pY={cx_info.get('pY')}")
                    pa_v = str(cx_info.get("paLabel") or "")
                    pb_v = str(cx_info.get("pbLabel") or "")
                    check("PA = PB stays equal while dragging",
                          pa_v.startswith("PA = ")
                          and pb_v.startswith("PB = ")
                          and pa_v[5:] == pb_v[5:],
                          f"PA={pa_v} PB={pb_v}")
                    # WP-23D: geen reveal-ghost meer — de
                    #constraints maken de lijn exact correct,
                    # dus een ghost zou visueel samenvallen.
                    ghost = eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  return s.extraEntities.has('cxg_bisector') })()""")
                    check("no coinciding ghost bisector", ghost is False)
                    save_shot(window, "09_construct_done")

                    # WP-23E: class_question — klassikale vraag
                    # pauzeert zonder individuele invoer; de
                    # docent gaat verder via 'Verder ▸'.
                    cq_at = eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  const q = (s.runtime.spec.interactions||[])
    .find(i => i.type === 'class_question');
  return q ? q.at_ms : null })()""")
                    if cq_at is not None:
                        eval_js(window, f"""
(() => {{ const s = window.__mathAnimationPreview.store;
  s.playback.seek({int(cq_at) - 200}); s.playback.play();
  return 1 }})()""")
                        ok_cq = wait_for(window, """
!!document.querySelector('.math-class-question')""", 15)
                        check("class question panel appears",
                              ok_cq)
                        if ok_cq:
                            has_go = eval_js(window, """
[...document.querySelectorAll(
  '.math-class-question button')]
  .some(b => /Verder/.test(b.textContent))""")
                            check("class question has Verder "
                                  "button (no choices)",
                                  has_go is True)
                            eval_js(window, """
(() => { const b = [...document.querySelectorAll(
    '.math-class-question button')]
    .find(x => /Verder/.test(x.textContent));
  if (b) b.dispatchEvent(new MouseEvent('click',
    {bubbles:true})); return 1 })()""")
                            time.sleep(0.4)
                            resumed = eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  return s.playback.playing })()""")
                            check("class question resumes "
                                  "playback", resumed is True)
                            save_shot(window, "10b_class_question")

                    # WP-23B: begripscontrole — predict-panel op
                    # 9500ms, kies het correcte antwoord.
                    pred_at = eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  const p = (s.runtime.spec.interactions||[])
    .find(i => i.type === 'predict');
  return p ? p.at_ms : null })()""")
                    if pred_at is not None:
                        eval_js(window, f"""
(() => {{ const s = window.__mathAnimationPreview.store;
  s.playback.seek({int(pred_at) - 200}); s.playback.play();
  return 1 }})()""")
                        # het construct-panel blijft na done open
                        # — wacht op de predict-keuzeknop zelf
                        ok_pr = wait_for(window, """
[...document.querySelectorAll(
  '.math-interaction-panel button')]
  .some(b => /PA = PB/.test(b.textContent))""", 15)
                        check("predict panel appears",
                              ok_pr)
                        if ok_pr:
                            # WP-23F: docent-seek via het command-pad
                            # (playhead/prev/next/scene-chip) sluit
                            # een open transient panel; unresolved
                            # → bij terugseek heractiveert hij.
                            dism = eval_js(window, f"""
(() => {{ const s = window.__mathAnimationPreview.store;
  const ic = window.__mathAnimationPreview.getInteractions();
  const before = ic ? ic.panelKind : null;
  s.command({{command:'seek', payload:{{value: 0}}}});
  const after = ic ? {{kind: ic.panelKind,
    panel: !!document.querySelector(
      '.math-interaction-panel:not(.math-construct-panel)')}} : null;
  s.playback.seek({int(pred_at) - 200}); s.playback.play();
  return JSON.stringify({{before, after}}) }})()""")
                            try:
                                dism = json.loads(dism or "{}")
                            except Exception:
                                dism = {}
                            check("teacher seek dismisses panel",
                                  dism.get("before") == "qa"
                                  and (dism.get("after") or {})
                                  .get("kind") is None
                                  and (dism.get("after") or {})
                                  .get("panel") is False,
                                  str(dism)[:120])
                            ok_pr2 = wait_for(window, """
[...document.querySelectorAll(
  '.math-interaction-panel:not(.math-construct-panel) button')]
  .some(b => /PA = PB/.test(b.textContent))""", 15)
                            check("unresolved predict refires after "
                                  "seek-back", ok_pr2)
                            ans = eval_js(window, """
(() => { const btns = [...document.querySelectorAll(
    '.math-interaction-panel button')];
  const b = btns.find(x => /^PA = PB$/.test(
    x.textContent.trim()));
  if (!b) return 'noke';
  b.dispatchEvent(new MouseEvent('click', {bubbles: true}));
  return 'ok:' + b.textContent.slice(0, 30) })()""")
                            check("correct answer clickable",
                                  "ok:" in str(ans), str(ans)[:100])
                            save_shot(window, "10_predict_answer")
                            # WP-23F: resolved interactie refirede
                            # NIET bij navigatie — docente seek
                            # terug voor at_ms + play forward.
                            eval_js(window, f"""
(() => {{ const s = window.__mathAnimationPreview.store;
  s.command({{command:'seek',
    payload:{{value: {int(pred_at) - 300}}}}});
  s.playback.play(); return 1 }})()""")
                            time.sleep(2.0)
                            no_refire = eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  const ic = window.__mathAnimationPreview.getInteractions();
  return JSON.stringify({
    pos: Math.round(s.playback.position),
    resolved: ic ? ic.resolved.size : -1,
    qaPanel: !!document.querySelector(
      '.math-interaction-panel:not(.math-construct-panel)') })
})()""")
                            try:
                                no_refire = json.loads(no_refire or "{}")
                            except Exception:
                                no_refire = {}
                            check("resolved predict does not refire "
                                  "on navigation",
                                  no_refire.get("qaPanel") is False
                                  and (no_refire.get("pos") or 0)
                                  > int(pred_at),
                                  str(no_refire)[:120])
                    eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  s.playback.pause(); return 1 })()""")

                    # WP-23D: volledige replay-reset — stop moet
                    # constructie, answers en extraEntities
                    # volledig wissen; play start opnieuw.
                    rst = eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  const ic = window.__mathAnimationPreview.getInteractions();
  s.command({command:'stop'});
  return JSON.stringify({
    pos: s.playback.position,
    playing: s.playback.playing,
    built: s.extraEntities ? s.extraEntities.size : -1,
    construct: !!(ic && ic.construct),
    resolved: ic ? ic.resolved.size : -1,
    fired: ic ? ic.fired.size : -1 }) })()""")
                    try:
                        rst = json.loads(rst or "{}")
                    except Exception:
                        rst = {}
                    check("replay: stop resets position",
                          rst.get("pos") == 0
                          and rst.get("playing") is False,
                          str(rst)[:120])
                    check("replay: construct state cleared",
                          rst.get("construct") is False
                          and rst.get("built") == 0,
                          str(rst)[:120])
                    check("replay: answers cleared",
                          rst.get("resolved") == 0
                          and rst.get("fired") == 0,
                          str(rst)[:120])
                    # replay: construct moet opnieuw kunnen starten
                    eval_js(window, """
(() => { const s = window.__mathAnimationPreview.store;
  s.playback.seek(3700); s.playback.play(); return 1 })()""")
                    ok_re = wait_for(window, """
(() => { const ic = window.__mathAnimationPreview
  .getInteractions();
  return !!(ic && ic.construct && !ic.construct.done)
    })()""", 15)
                    check("replay: construct refires", ok_re)
                    save_shot(window, "11_replay_construct")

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
