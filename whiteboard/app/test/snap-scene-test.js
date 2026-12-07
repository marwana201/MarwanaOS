// Unified scene-snapping tests (3C.9S1) — één resolver, twee
// providers (math + Quickdraw) in pagina-coördinaten.
// Boot de echte App via src/main.js (window.__wb).

import '../src/main.js'
import { createObject, mathObjects, mutateMath } from '../src/math/objects.js'
import { setMathConfig, mathConfig } from '../src/math/config.js'
import { snapResolve } from '../src/math/snap.js'
import { buildSceneSnapData, snapPageResolve } from '../src/snap.js'
import { mathToPage } from '../src/math/transform.js'

const results = document.getElementById('results')
const summary = document.getElementById('summary')
let passed = 0, failed = 0

function report(name, ok, detail = '') {
  if (ok) passed++; else failed++
  const d = document.createElement('div')
  d.className = ok ? 'pass' : 'fail'
  d.textContent = `${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  — ' + detail : ''}`
  results.appendChild(d)
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  — ' + detail : ''}`)
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const near = (a, b, eps = 1e-6) => Math.abs(a - b) <= eps
const ptEq = (p, x, y, eps = 1e-6) => p && near(p.x, x, eps) && near(p.y, y, eps)

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

// ---------- helpers ----------
const ISO_CFG = {
  enabled: true, showGrid: true, showAxesX: true, showAxesY: true,
  origin: { x: 0, y: 0 }, scale: { x: 48, y: 48 },
  gridStep: 0, snap: true, snapTolerance: 10,
}
const ANISO_CFG = { ...ISO_CFG, scale: { x: 4, y: 96 } }

function qdShape(id, type, x, y, props = {}, extra = {}) {
  return { id, typeName: 'shape', type, x, y, rot: 0, z: 1, props, ...extra }
}
const geoRect = (id, x, y, w, h) =>
  qdShape(id, 'geo', x, y, { geo: 'rectangle', w, h, color: 'black', size: 'm', dash: 'solid', fill: 'none' })
const qdLine = (id, x, y, dx, dy) =>
  qdShape(id, 'line', x, y, { dx, dy, color: 'black', size: 'm', dash: 'solid' })

// stub-editor: buildSceneSnapData heeft alleen store.shapes() nodig
const stubEditor = (shapes) => ({ store: { shapes: () => shapes } })
const stubPage = (objects = []) => ({
  extensions: { math: { objects, cfg: { ...ISO_CFG } } },
})

function sceneData(objects, qdShapes, cfg = ISO_CFG) {
  return buildSceneSnapData({
    page: stubPage(objects), editor: stubEditor(qdShapes), cfg, view: null,
  })
}

// ---------- pointer-simulatie (echte app) ----------
function ptr(type, target, x, y, opts = {}) {
  const ev = new PointerEvent(type, {
    bubbles: true, cancelable: true, pointerId: 1, pointerType: 'mouse',
    button: 0, buttons: type === 'pointerup' ? 0 : 1,
    clientX: x, clientY: y,
    altKey: !!opts.altKey, ctrlKey: !!opts.ctrlKey, shiftKey: !!opts.shiftKey,
  })
  target.dispatchEvent(ev)
}
function clientOfMath(app, m) {
  const mo = app.mathOverlay
  const r = mo.canvas.getBoundingClientRect()
  const [sx, sy] = mo._toScreen(m)
  return { x: r.left + sx, y: r.top + sy }
}
// sleep-object (whole-object drag) van math-punt mp0 naar mp1
async function dragObject(app, o, fromMath, toMath, opts = {}) {
  const mo = app.mathOverlay
  mo.selection.clear(); mo.selection.add(o.id)
  const a = clientOfMath(app, fromMath)
  const b = clientOfMath(app, toMath)
  ptr('pointerdown', mo.canvas, a.x, a.y, opts)
  await sleep(10)
  ptr('pointermove', mo.canvas, b.x, b.y, opts)
  await sleep(10)
  window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1, altKey: !!opts.altKey, ctrlKey: !!opts.ctrlKey }))
  await sleep(20)
}
// QD-shape op de echte pagina.store zetten
function putQd(app, rec) { app.active.store.put(rec) }
function qdCount(app, type) {
  return app.active.store.shapes().filter((s) => s.type === type).length
}
// client-coördinaten voor een QD-paginapunt
function clientOfPage(app, px, py) {
  const ed = app.qd.editor
  const s = ed.pageToScreen(px, py)
  const r = ed.container.getBoundingClientRect()
  return { x: r.left + s.x, y: r.top + s.y }
}

let app = null

async function main() {
  app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  const mo = app.mathOverlay
  const page = app.active
  const ed = app.qd.editor

  // determinisme
  {
    page.extensions = page.extensions || {}
    const bag = page.extensions.math || (page.extensions.math = {})
    bag.objects = []
    bag.cfg = undefined // configureer vers
    setMathConfig(page, { snap: true, enabled: true, gridStep: 0, snapTolerance: 10 })
    mo.setMode('none')
  }

  // ---------- 1. resolver: axes + guide + excludeIds + preferOid ----------
  {
    const data = {
      pts: [{ x: 5, y: 5, kind: 'point', oid: 'm1' }],
      xs: [], gs: 0,
      axes: {
        v: [{ x: 10, oid: 'q:a' }, { x: 20, oid: 'q:b' }],
        h: [{ y: 30, oid: 'q:a' }, { y: 40, oid: 'q:b' }],
      },
    }
    const z = { toPx: (dx, dy) => [dx, dy] }
    // expliciete verticale lijn x=10
    let r = snapResolve({ x: 10.3, y: 99 }, data, { ...z, tolPx: 10 })
    report('resolver: axisX expliciet', r && r.kind === 'axisX' && near(r.x, 10) && r.guide?.v === 10 && r.guide?.h == null, JSON.stringify(r))
    // axisXY: x=20 én y=40
    r = snapResolve({ x: 20.2, y: 40.3 }, data, { ...z, tolPx: 10 })
    report('resolver: axisXY + guide', r && r.kind === 'axisXY' && near(r.x, 20) && near(r.y, 40) && r.guide?.v === 20 && r.guide?.h === 40, JSON.stringify(r))
    // punt wint van as (5,5 is exact én binnen as-tol? x=5 ver van 10/20 → alleen y=30 as)
    r = snapResolve({ x: 5.1, y: 5.1 }, data, { ...z, tolPx: 10 })
    report('resolver: punt-prioriteit', r && r.kind === 'point' && ptEq(r, 5, 5), JSON.stringify(r))
    // excludeIds
    r = snapResolve({ x: 10.2, y: 99 }, data, { ...z, tolPx: 10, excludeIds: ['q:a'] })
    report('resolver: excludeIds', r === null || near(r.x, 20) === false || r.kind !== 'axisX' || r.x !== 10, JSON.stringify(r))
    // preferOid hysterese: x=10 (q:a) en x=10.5 (q:b) — m op 10.4:
    // afstanden 0.4 vs 0.1 → q:b wint strikt; met prefer q:a wint
    // q:a binnen 0.6px hysterese-band
    const data2 = { pts: [], xs: [], gs: 0, axes: { v: [{ x: 10, oid: 'q:a' }, { x: 10.5, oid: 'q:b' }], h: [] } }
    r = snapResolve({ x: 10.4, y: 0 }, data2, { ...z, tolPx: 10 })
    report('resolver: dichtstbijzijnde wint', r && near(r.x, 10.5), JSON.stringify(r))
    r = snapResolve({ x: 10.4, y: 0 }, data2, { ...z, tolPx: 10, preferOid: 'q:a' })
    report('resolver: preferOid hysterese', r && near(r.x, 10) , JSON.stringify(r))
    // anisotrope gs {x,y}
    r = snapResolve({ x: 4.04, y: 7.9 }, { pts: [], xs: [], gs: { x: 1, y: 8 } }, { toPx: (dx, dy) => [dx * 4, dy * 96], tolPx: 10 })
    report('resolver: anisotrope raster', r && r.kind === 'grid' && near(r.x, 4) && near(r.y, 8), JSON.stringify(r))
  }

  // ---------- 2. QD-provider: kanddetectie ----------
  {
    const shapes = [
      geoRect('r1', 100, 50, 40, 20),       // x:100-140, y:50-70
      qdLine('l1', 200, 200, 50, 0),        // (200,200)-(250,200)
      geoRect('r2', 300, 300, 10, 10),
    ]
    const data = sceneData([], shapes)
    report('qd: data.space=page', data.space === 'page')
    const hasV = (x) => data.axes.v.some((a) => near(a.x, x))
    const hasH = (y) => data.axes.h.some((a) => near(a.y, y))
    report('qd: rand-assen x=100/120/140', hasV(100) && hasV(120) && hasV(140))
    report('qd: rand-assen y=50/60/70', hasH(50) && hasH(60) && hasH(70))
    report('qd: center-punt (120,60)', data.pts.some((p) => p.kind === 'center' && ptEq(p, 120, 60)))
    report('qd: hoekpunten', data.pts.filter((p) => p.kind === 'corner').length >= 8)
    report('qd: lijn-eindpunten', data.pts.some((p) => p.kind === 'point' && ptEq(p, 200, 200)) &&
      data.pts.some((p) => p.kind === 'point' && ptEq(p, 250, 200)))
    report('qd: oid-prefix', data.axes.v.every((a) => String(a.oid).startsWith('q:')))
  }

  // ---------- 3. math-provider: transform + bounds-assen ----------
  {
    const objs = [
      createObject('point', [{ x: 1, y: 1 }]),                    // page (48,-48)
      createObject('segment', [{ x: 2, y: 0 }, { x: 2, y: 2 }]), // page x=96
    ]
    const data = sceneData(objs, [])
    report('math: pt→page transform', data.pts.some((p) => ptEq(p, 48, -48)),
      JSON.stringify(data.pts.slice(0, 3)))
    // segment-bounds: x0=x1=96 (page), y van 0..96 → h-assen op page-y 0,-48,-96
    const hasV96 = data.axes.v.some((a) => near(a.x, 96))
    const hasH0 = data.axes.h.some((a) => near(a.y, 0))
    const hasH96 = data.axes.h.some((a) => near(a.y, -96))
    report('math: bounds-assen segment', hasV96 && hasH0 && hasH96,
      `v96=${hasV96} h0=${hasH0} h-96=${hasH96}`)
    // function: geen bounds-assen (viewport-gebonden)
    const objs2 = [createObject('function', [{ x: 0, y: 0 }], { expr: 'x' })]
    const data2 = sceneData(objs2, [])
    report('math: function geen rand-assen', data2.axes.v.filter((a) => a.kind === 'edge').length === 0)
  }

  // ---------- 4. snapPageResolve: h/v uitlijning + zoom ----------
  {
    const shapes = [geoRect('r1', 100, 50, 40, 20)] // rechterrand x=140, midden y=60
    const data = sceneData([], shapes)
    const Z = { toPx: null }
    // verticale uitlijning op rechterrand x=140
    let r = snapPageResolve({ x: 138.5, y: -500 }, data, { tolPx: 10, z: 1 })
    report('scene: axisX op qd-rand', r && r.kind === 'axisX' && near(r.x, 140) && r.guide?.v === 140, JSON.stringify(r))
    // horizontale uitlijning op midden y=60
    r = snapPageResolve({ x: -500, y: 61.5 }, data, { tolPx: 10, z: 1 })
    report('scene: axisY op qd-midden', r && r.kind === 'axisY' && near(r.y, 60) && r.guide?.h === 60, JSON.stringify(r))
    // center-snapping (pass 1 wint)
    r = snapPageResolve({ x: 121.5, y: 58.5 }, data, { tolPx: 10, z: 1 })
    report('scene: center-snapping', r && r.kind === 'center' && ptEq(r, 120, 60), JSON.stringify(r))
    // zoom-invariantie: offset 8px bij z=0.25/1/4 → altijd snap;
    // offset 12px → nooit
    const edgeX = 140
    for (const z of [0.25, 1, 4]) {
      const off8 = 8 / z, off12 = 12 / z
      const r8 = snapPageResolve({ x: edgeX + off8, y: -900 }, data, { tolPx: 10, z })
      const r12 = snapPageResolve({ x: edgeX + off12, y: -900 }, data, { tolPx: 10, z })
      report(`scene: zoom z=${z} 8px snapt`, r8 && near(r8.x, edgeX), `z=${z} r8=${JSON.stringify(r8)}`)
      report(`scene: zoom z=${z} 12px niet`, r12 === null || r12.guide?.v !== edgeX, `z=${z} r12=${JSON.stringify(r12)}`)
    }
    // anisotrope math-schaal: candidate op page-positie uit math-punt
    const dataA = sceneData([createObject('point', [{ x: 1, y: 1 }])], [], ANISO_CFG)
    // math (1,1) → page (4, -96); 8px eronder → snap exact
    r = snapPageResolve({ x: 4, y: -88 }, dataA, { tolPx: 10, z: 1 })
    report('scene: anisotrope scale px-correct', r && ptEq(r, 4, -96), JSON.stringify(r))
    // meerdere aten + hysterese op scene-niveau
    // a: x=90 w=20 → rechterrand 110; b: x=102 w=10 → rechterrand 112.
    // m.x=111 → equidistant 1px; y ver van alle h-refs
    const dataH = sceneData([], [geoRect('a', 90, 0, 20, 10), geoRect('b', 102, 0, 10, 10)])
    r = snapPageResolve({ x: 111, y: -800 }, dataH, { tolPx: 10, z: 1 })
    const firstX = r && r.x
    r = snapPageResolve({ x: 111, y: -800 }, dataH, { tolPx: 10, z: 1, preferOid: 'q:b' })
    report('scene: preferOid breekt equidistantie', r && near(r.x, 112), `default=${firstX} prefer=${r && r.x}`)
    void Z
  }

  // ---------- 4b. B1 (3C.9S3): enabled=false → geen math-kandidaten ----------
  {
    const objs = [createObject('point', [{ x: 1.3, y: 1.7 }])] // page ~(62.4,-81.6)
    const shapes = [geoRect('q1', 500, 500, 40, 40)]
    const on = sceneData(objs, shapes, ISO_CFG)
    const off = sceneData(objs, shapes, { ...ISO_CFG, enabled: false })
    const mp = mathToPage(1.3, 1.7, ISO_CFG)
    report('B1: enabled → math-punt in pts', on.pts.some((p) => ptEq(p, mp.x, mp.y, 1e-6)),
      `mp=${JSON.stringify(mp)}`)
    report('B1: disabled → math-punt NIET in pts', !off.pts.some((p) => ptEq(p, mp.x, mp.y, 1e-6)))
    report('B1: disabled → math-assen NIET in axes',
      !off.axes.v.some((a) => near(a.x, mp.x, 1e-6)) && !off.axes.h.some((a) => near(a.y, mp.y, 1e-6)))
    report('B1: disabled → qd-kandidaten blijven',
      off.pts.some((p) => p.kind === 'center' && ptEq(p, 520, 520)) &&
      off.axes.v.some((a) => near(a.x, 500)) && off.axes.h.some((a) => near(a.y, 500)))
    // math-gridStep (gs) hoort bij het coördinatenstelsel → valt mee weg
    const gsOn = sceneData(objs, [], { ...ISO_CFG, gridStep: 1 })
    const gsOff = sceneData(objs, [], { ...ISO_CFG, gridStep: 1, enabled: false })
    report('B1: enabled → math-raster gs aanwezig', !!gsOn.gs && gsOn.gs.x > 0, JSON.stringify(gsOn.gs))
    report('B1: disabled → gs=0', gsOff.gs === 0, JSON.stringify(gsOff.gs))
    // resolve-niveau: disabled → math-punt is geen doel, qd-punt wél
    const rOff = snapPageResolve({ x: mp.x + 2, y: mp.y + 2 }, off, { tolPx: 10, z: 1 })
    report('B1: resolve negeert math-punt (disabled)', !(rOff && ptEq(rOff, mp.x, mp.y, 0.6)), JSON.stringify(rOff))
    const rQd = snapPageResolve({ x: 522, y: 518 }, off, { tolPx: 10, z: 1 })
    report('B1: resolve snapt op qd (disabled)', !!rQd, JSON.stringify(rQd))
    // legacy-document compat: cfg zonder extensions/math → defaults
    const legacy = mathConfig({})
    report('B1: legacy cfg → snap disabled default', legacy.snap === false && legacy.enabled === false,
      JSON.stringify({ snap: legacy.snap, enabled: legacy.enabled }))
    // toggle tussen "gestures" (elke buildWave is een eigen cache):
    // enabled→disabled verandert de kandidaatset deterministisch
    const again = sceneData(objs, shapes, ISO_CFG)
    report('B1: her-build enabled = zelfde set', again.pts.length === on.pts.length &&
      again.pts.some((p) => ptEq(p, mp.x, mp.y, 1e-6)))
  }

  // ---------- 5. integratie: whole-object-sleep snapt op QD-rand ----------
  {
    // schone math-laag + QD-rect op de echte pagina
    const bag = page.extensions.math
    bag.objects = []
    setMathConfig(page, { snap: true, enabled: true, gridStep: 0, snapTolerance: 10 })
    page._contentV++
    putQd(app, { id: 'snap-rect', typeName: 'shape', type: 'geo', x: 100, y: 300, rot: 0, z: 999,
      props: { geo: 'rectangle', w: 40, h: 40, color: 'black', size: 'm', dash: 'solid', fill: 'none' } })
    const cfg = mathConfig(page)
    const targetPageX = 140 // QD-rect rechterrand (x=100 + w=40)
    // Verticale segment: sleep-punt is het MIDPOINT (ver van de
    // vertex-handles → whole-object drag, niet vdrag). bbox-centrum
    // = midpoint → snapt op de QD-rechterrand x=140.
    const segX = (targetPageX - 3) / cfg.scale.x // page-x ≈ 137
    let o = null
    mutateMath(page, (objs) => {
      o = createObject('segment', [{ x: segX, y: 0 }, { x: segX, y: 2 }])
      objs.push(o)
    })
    mo.setMode('select')
    const midFrom = { x: segX, y: 1 }
    const midTo = { x: (targetPageX + 1) / cfg.scale.x, y: 1 }
    await dragObject(app, o, midFrom, midTo)
    const after = mathObjects(page).find((x) => x.id === o.id)
    const landedPageX = after.pts[0].x * cfg.scale.x + cfg.origin.x
    report('integ: object-sleep snapt op QD-rand', near(landedPageX, targetPageX, 0.6),
      `landed=${landedPageX.toFixed(2)} verwacht=${targetPageX}`)
    report('integ: snap bezorgde echte coords', Math.abs(after.pts[0].x - midTo.x) > 1e-6 || near(landedPageX, targetPageX, 0.6))
    // QD-kandidaat stond op de echte pagina (put revisie-id's:
    // length-delta is niet robust tegen gepersistede docs)
    report('integ: scene had QD-kandidaat', page.store.get('snap-rect')?.type === 'geo')
    // indicator/guide opgeruimd na pointerup
    report('integ: guide gewist na drag', mo._snapGuide === null && mo._snapInd === null)
  }

  // ---------- 6. Ctrl = universele bypass; Alt = math-legacy ----------
  {
    const bag = page.extensions.math
    bag.objects = []
    page._contentV++
    const cfg = mathConfig(page)
    const targetPageX = 140 // zelfde QD-rect-rechterrand als §5
    const mkSeg = (y0) => {
      let t = null
      const segX = (targetPageX - 3) / cfg.scale.x
      mutateMath(page, (objs) => {
        t = createObject('segment', [{ x: segX, y: y0 }, { x: segX, y: y0 + 2 }])
        objs.push(t)
      })
      return { o: t, mid: { x: segX, y: y0 + 1 }, to: { x: (targetPageX + 1) / cfg.scale.x, y: y0 + 1 } }
    }
    // elke test-segment weghalen na de assert: op raw x≈141 achtergebleven
    // segmenten zijn zelf snap-kandidaten en zouden de volgende test
    // (on)bedoeld naar 141 trekken i.p.v. 140. _contentV++ ververst de
    // snap-cache (app-wrapper doet dit normaliter via _mathSceneChanged).
    const drop = (s) => {
      mutateMath(page, (objs) => {
        const i = objs.findIndex((x) => x.id === s.o.id)
        if (i >= 0) objs.splice(i, 1)
      })
      mo.selection.delete(s.o.id)
      page._contentV++
    }
    // Ctrl: geen snap → landt op ruwe pointerpositie
    const s1 = mkSeg(2)
    await dragObject(app, s1.o, s1.mid, s1.to, { ctrlKey: true })
    let after = mathObjects(page).find((x) => x.id === s1.o.id)
    let landed = after.pts[0].x * cfg.scale.x + cfg.origin.x
    report('integ: Ctrl omzeilt scene-snap', !near(landed, targetPageX, 0.6), `landed=${landed.toFixed(2)}`)
    drop(s1)
    // Alt: idem (math-conventie)
    const s2 = mkSeg(6)
    await dragObject(app, s2.o, s2.mid, s2.to, { altKey: true })
    after = mathObjects(page).find((x) => x.id === s2.o.id)
    landed = after.pts[0].x * cfg.scale.x + cfg.origin.x
    report('integ: Alt omzeilt scene-snap', !near(landed, targetPageX, 0.6), `landed=${landed.toFixed(2)}`)
    drop(s2)
    // zonder modifiers: wél snap (zelfde opstelling als §5)
    const s3 = mkSeg(10)
    await dragObject(app, s3.o, s3.mid, s3.to)
    after = mathObjects(page).find((x) => x.id === s3.o.id)
    landed = after.pts[0].x * cfg.scale.x + cfg.origin.x
    report('integ: snap zonder modifier', near(landed, targetPageX, 0.6), `landed=${landed.toFixed(2)}`)
    drop(s3)
  }

  // ---------- 7. QD Alt-copy-drag intact ----------
  {
    mo.setMode('none') // overlay uit de weg → events bereiken QD-canvas
    // fill 'solid': centre is dan een geldige hit (fill 'none' hit
    // alleen de rand — dan was de drag een marquee i.p.v. translate)
    const rec = { id: 'qd-drag-1', typeName: 'shape', type: 'geo', x: 500, y: 500, rot: 0, z: 1000,
      props: { geo: 'rectangle', w: 40, h: 40, color: 'black', size: 'm', dash: 'solid', fill: 'solid' } }
    app.active.store.put(rec)
    const n0 = app.active.store.shapes().length
    ed.setTool('select')
    ed.setSelection(['qd-drag-1'])
    const a = clientOfPage(app, 520, 520)   // midden van de rect
    const b = clientOfPage(app, 580, 520)   // +60px pagina-x
    ptr('pointerdown', ed.canvas, a.x, a.y, { altKey: true })
    await sleep(10)
    ptr('pointermove', ed.canvas, b.x, b.y, { altKey: true })
    await sleep(10)
    ptr('pointerup', ed.canvas, b.x, b.y, { altKey: true })
    await sleep(30)
    const shapes = app.active.store.shapes().filter((s) => s.type === 'geo')
    const orig = shapes.find((s) => s.id === 'qd-drag-1')
    const copies = shapes.filter((s) => s.id !== 'qd-drag-1' && s.x >= 500 && s.y >= 500)
    report('qd: Alt-drag dupliceert (aantal)', app.active.store.shapes().length === n0 + 1, `n=${app.active.store.shapes().length} vs ${n0}+1`)
    report('qd: origineel blijft staan', orig && near(orig.x, 500) && near(orig.y, 500), JSON.stringify(orig && { x: orig.x, y: orig.y }))
    report('qd: kopie versleept', copies.length >= 1 && copies.some((s) => s.x > 540), JSON.stringify(copies.map((s) => ({ id: s.id, x: s.x }))))
    ed.setSelection([])
    void qdCount
  }

  // ---------- 8. guides staan niet in opslag/export ----------
  {
    // na alle drags: geen guide-state, geen serialized ruis
    report('opslag: _snapGuide runtime-only', mo._snapGuide === null)
    const snap = JSON.stringify(page.store.getSnapshot())
    report('opslag: snapshot zonder guide/snap-ruis', !snap.includes('snapGuide') && !snap.includes('_snapOid'))
    const ext = JSON.stringify(page.extensions || {})
    report('opslag: extensions zonder snap-state', !ext.includes('snapOid') && !ext.includes('centerOff'))
    // thumbnails renderen de store+math-laag, niet de overlay:
    // refresher mag niet crashen met gesnapte state
    let ok = true
    try { app.sidebar.refreshThumb(page) } catch (e) { ok = false }
    report('opslag: thumbnail-refresh overleeft snap-state', ok)
  }

  finish()
}

function finish() {
  summary.textContent = `${passed} passed, ${failed} failed`
  console.log(`SUMMARY ${passed}/${passed + failed}`)
}

main().catch((e) => {
  report('fatal', false, `${e?.message || e}\n${e?.stack || ''}`.slice(0, 400))
  finish()
})
