"""WP-SHARE-02 — conceptmap-rendering in de publieke share-viewer.

Headless MiniRacer-test: laadt de MEETGECOMMITTEerde shareapp-modules
(backend/app/static/shareapp/wb/app/src/conceptmap/{model,render}.js)
plus de canonieke converter (whiteboard/app/src/share/canonical.js)
en verifieert:

- renderConceptMaps tekent nodes + verbindingscurves op een fake ctx;
- degradatie op lege/deeltelijke/onbekende data (nooit crash);
- text-wrap op lange labels;
- canonieke converter behoudt extensions.conceptmap ongewijzigd;
- canonicalPageToPageJson restoring Page-JSON incl. extensions.

Geen browser, canvas of netwerk nodig — ctx is een recorder.
"""

from __future__ import annotations

import re
from pathlib import Path

import json

import pytest

def _jsexec(ctx, expr):
    out = ctx.eval(expr)
    if isinstance(out, str):
        try:
            return json.loads(out)
        except Exception:
            return out
    return out


ROOT = Path(__file__).resolve().parent.parent
SHAREAPP = ROOT / "backend" / "app" / "static" / "shareapp" / "wb" / "app" / "src"
CANON = ROOT / "whiteboard" / "app" / "src" / "share" / "canonical.js"


def _load(path: Path) -> str:
    src = path.read_text(encoding="utf-8")
    # import ... from '...'; (incl. multi-line lijsten)
    src = re.sub(r"^import\b[^;]*?from\s*['\"][^'\"]*['\"];?\s*\n",
                 "", src, flags=re.M | re.S)
    src = re.sub(r"^import\s*['\"][^'\"]*['\"];?\s*\n", "", src, flags=re.M)
    src = re.sub(r"^export\s+(?=(async\s+)?(function|class|const|let))",
                 "", src, flags=re.M)
    src = re.sub(r"^export\s*\{[^}]*\};?\s*$", "", src, flags=re.M | re.S)
    return src


def _ctx() -> "MiniRacer":
    from py_mini_racer import MiniRacer
    ctx = MiniRacer()
    ctx.eval(r"""
var __calls = [];
function __rec(name) { return function() { __calls.push(name); }; }
var __ctx = {
  save: __rec('save'), restore: __rec('restore'),
  beginPath: __rec('beginPath'), closePath: __rec('closePath'),
  moveTo: __rec('moveTo'), lineTo: __rec('lineTo'),
  bezierCurveTo: __rec('bezierCurveTo'),
  quadraticCurveTo: __rec('quadraticCurveTo'),
  arc: __rec('arc'), arcTo: __rec('arcTo'), rect: __rec('rect'),
  roundRect: __rec('roundRect'), ellipse: __rec('ellipse'),
  fill: __rec('fill'), stroke: __rec('stroke'), clip: __rec('clip'),
  fillText: __rec('fillText'), strokeText: __rec('strokeText'),
  measureText: function(s) { return { width: String(s).length * 7 }; },
  fillStyle: '', strokeStyle: '', lineWidth: 1, font: '',
  textAlign: '', textBaseline: '', lineJoin: '', lineCap: '',
};
function __count(name) { return __calls.filter(function(c){return c===name;}).length; }
function __reset() { __calls = []; }
""")
    return ctx


@pytest.fixture(scope="module")
def js():
    ctx = _ctx()
    stubs = """
var newId = function() { return 'n' + Math.random().toString(36).slice(2,10); };
var FONTS = { sans: 'sans-serif' };
var document = undefined;
"""
    model = _load(SHAREAPP / "conceptmap" / "model.js")
    render = _load(SHAREAPP / "conceptmap" / "render.js")
    canon = _load(CANON)
    ctx.eval(stubs + model + "\n" + render + "\n" + canon + """
;globalThis.__api = {
  renderConceptMaps: renderConceptMaps,
  sanitizeConceptMaps: sanitizeConceptMaps,
  nodeWrappedLines: nodeWrappedLines,
  canonicalPageToPageJson: canonicalPageToPageJson,
  validateCanonical: validateCanonical,
  KIND_MATH: KIND_MATH,
};
""")
    return ctx


def _map(nodes, connections=None, mid="m1"):
    return {"id": mid, "nodes": nodes,
            "connections": connections or [], "settings": {}}


def _node(nid, x, y, text="knoop", **kw):
    n = {"id": nid, "text": text, "x": x, "y": y,
         "w": kw.pop("w", 120), "h": kw.pop("h", 40),
         "color": kw.pop("color", "blue")}
    n.update(kw)
    return n


def test_simple_map_draws_nodes_and_connection(js):
    js.eval("__reset()")
    maps = js.eval("""JSON.stringify([__api_placeholder])""".replace(
        "__api_placeholder", "null"))  # placeholder, real call below
    r = _jsexec(js, """
(() => {
  const maps = [{ id:'m1', settings:{},
    nodes: [
      { id:'a', text:'Start', x:0, y:0, w:120, h:44, color:'blue' },
      { id:'b', text:'Einde', x:300, y:200, w:120, h:44, color:'green' },
    ],
    connections: [{ id:'c1', from:'a', to:'b' }] }];
  __api.renderConceptMaps(__ctx, {x:0,y:0,z:1}, 800, 600, 1, maps);
  return JSON.stringify({ beziers: __count('bezierCurveTo'), texts: __count('fillText'),
           fills: __count('fill'), strokes: __count('stroke') });
})()
""")
    assert r["beziers"] >= 1, "verbindingscurve niet getekend"
    assert r["texts"] >= 2, "node-labels niet getekend"
    assert r["fills"] >= 2 and r["strokes"] >= 3


def test_empty_and_partial_maps_safe(js):
    for maps_json in ["[]", "[{}]",
                      "[{id:'m', nodes:[], connections:[]}]",
                      "[{id:'m', nodes:[{id:'a'}], connections:[{from:'a',to:'ghost'}]}]"]:
        r = _jsexec(js, f"""
        (() => {{
          __reset();
          const maps = {maps_json};
          try {{
            __api.renderConceptMaps(__ctx, {{x:0,y:0,z:1}}, 800, 600, 1, maps);
            return JSON.stringify({{ ok: true, texts: __count('fillText') }});
          }} catch (e) {{ return JSON.stringify({{ ok: false, err: String(e) }}); }}
        }})()
        """)
        assert r["ok"], f"crash op {maps_json}: {r.get('err')}"


def test_long_labels_wrap(js):
    r = _jsexec(js, """
(() => {
  __reset();
  const long = 'Een zeer lange conceptual label die over meerdere ' +
               'regels moet worden gebroken omdat hij te breed is';
  const maps = [{ id:'m', nodes:[{ id:'a', text:long, x:0, y:0,
    w:110, h:200, color:'rose', font:13 }], connections:[] }];
  __api.renderConceptMaps(__ctx, {x:0,y:0,z:1}, 800, 600, 1, maps);
  return JSON.stringify({ texts: __count('fillText') });
})()
""")
    assert r["texts"] >= 3, "wrap leverde te weinig regels op"


def test_large_map_renders(js):
    r = _jsexec(js, """
(() => {
  __reset();
  const nodes = [], conns = [];
  for (let i = 0; i < 120; i++) {
    nodes.push({ id:'n'+i, text:'knoop '+i, x:(i%12)*160, y:((i/12)|0)*90,
                 w:130, h:44, color:'purple' });
    if (i > 0) conns.push({ id:'c'+i, from:'n'+(i-1), to:'n'+i });
  }
  const maps = [{ id:'big', nodes, connections: conns }];
  __api.renderConceptMaps(__ctx, {x:0,y:0,z:1}, 1600, 1200, 1, maps);
  return JSON.stringify({ texts: __count('fillText'), beziers: __count('bezierCurveTo') });
})()
""")
    assert r["texts"] >= 100 and r["beziers"] >= 100


def test_zoom_scaling_uses_camera(js):
    # cam.z=2 → font/cirkelใหญ่; we tellen fillTextCalls, niet pixels —
    # controleer dat cam.wel wordt gebruikt (geen crash bij z<1 en z>1)
    for z in (0.25, 1, 4):
        r = _jsexec(js, f"""
        (() => {{
          __reset();
          const maps = [{{ id:'m', nodes:[{{ id:'a', text:'x', x:0,y:0,w:80,h:36,color:'yellow' }}], connections:[] }}];
          try {{
            __api.renderConceptMaps(__ctx, {{x:0,y:0,z:{z}}}, 800, 600, 1, maps);
            return JSON.stringify({{ ok: __count('fillText') >= 1 }});
          }} catch(e) {{ return JSON.stringify({{ ok:false, err:String(e) }}); }}
        }})()
        """)
        assert r["ok"], f"zoom {z} faalde: {r.get('err')}"


def test_canonical_preserves_conceptmap(js):
    r = _jsexec(js, """
(() => {
  const cpage = { id:'p1', name:'S1',
    viewport:{x:0,y:0,z:1}, background:{}, format:{},
    extensions: { conceptmap: { version:1, maps:[{ id:'m',
      nodes:[{id:'a',text:'Begrip',x:1,y:2,w:80,h:30,color:'blue'}],
      connections:[{id:'c',from:'a',to:'a'}] }] } },
    objects: [] };
  const pj = __api.canonicalPageToPageJson(cpage);
  const cm = pj.extensions && pj.extensions.conceptmap;
  return cm && cm.maps && cm.maps[0].nodes[0].text === 'Begrip';
})()
""")
    assert r is True


def test_sanitize_drops_broken_records(js):
    r = _jsexec(js, """
(() => {
  const clean = __api.sanitizeConceptMaps({ version:1, maps:[
    { id:'m1', nodes:[{id:'a',text:'ok',x:0,y:0,w:80,h:30}],
      connections:[{id:'c1',from:'a',to:'missing'}] },
    'garbage', null,
  ]});
  const m = clean.maps[0];
  return JSON.stringify({ maps: clean.maps.length,
           conns: m.connections.length,
           nodes: m.nodes.length });
})()
""")
    assert r["maps"] == 1 and r["nodes"] == 1 and r["conns"] == 0
