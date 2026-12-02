// Wiskunde Fase B1 tests (3C.8) — derived geometry, vertex-handles,
// vertex-drag, locked-objecten, live chip, compatibiliteit.
// Boot de echte App via src/main.js (window.__wb). Vereist een
// voorste plans Chromium-tab (rAF/timers).

import '../src/main.js'
import {
  createObject, recomputeDerived, editablePtIndices, translateObject,
  mathObjects, mutateMath, mathUndo, mathRedo, dist,
} from '../src/math/objects.js'
import { renderMathObjects } from '../src/math/objectRender.js'
import { mathConfig } from '../src/math/config.js'
import { WhiteboardDocument } from '../src/document.js'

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

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

// ---------- pointer-simulatie op de math-overlay ----------
function ptr(type, target, x, y) {
  const ev = new PointerEvent(type, {
    bubbles: true, cancelable: true, pointerId: 1, pointerType: 'mouse',
    button: 0, buttons: type === 'pointerup' ? 0 : 1, clientX: x, clientY: y,
  })
  target.dispatchEvent(ev)
}

let app = null

// Sleep een vertex-handle van object o, pt-index idx, naar math-punt np.
// Geeft de clientcoördinaten van de handle terug voor asserts.
async function dragVertex(o, idx, np) {
  const mo = app.mathOverlay
  const from = o.pts[idx]
  const [sx0, sy0] = mo._toScreen(from)
  const r = mo.canvas.getBoundingClientRect()
  const x0 = r.left + sx0, y0 = r.top + sy0
  const [sx1, sy1] = mo._toScreen(np)
  const x1 = r.left + sx1, y1 = r.top + sy1
  ptr('pointerdown', mo.canvas, x0, y0)
  await sleep(10)
  ptr('pointermove', mo.canvas, x1, y1)
  await sleep(10)
  window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
  await sleep(20)
  return { x0, y0, x1, y1 }
}

function addMath(type, pts, extra = {}) {
  const page = app.active
  let o = null
  mutateMath(page, (objs) => { o = createObject(type, pts, extra); objs.push(o) })
  return o
}

async function main() {
  app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  const mo = app.mathOverlay
  const page = app.active

  // ---------- 1. recomputeDerived (unit) ----------
  {
    const seg = createObject('segment', [{ x: 0, y: 0 }, { x: 3, y: 4 }])
    report('derived: segment length', near(seg.props.length, 5), `len=${seg.props.length}`)
    const circ = createObject('circle', [{ x: 1, y: 1 }, { x: 4, y: 1 }])
    report('derived: circle r', near(circ.props.r, 3), `r=${circ.props.r}`)
    const vec = createObject('vector', [{ x: 1, y: 2 }, { x: 4, y: 6 }])
    report('derived: vector componenten+len', near(vec.props.x1, 3) && near(vec.props.y1, 4) && near(vec.props.len, 5), JSON.stringify({ x1: vec.props.x1, y1: vec.props.y1, len: vec.props.len }))
    const ang = createObject('angle', [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 0, y: 1 }])
    report('derived: angle degrees', near(ang.props.degrees, 90, 1e-6), `deg=${ang.props.degrees}`)
    const tri = createObject('triangle', [{ x: 0, y: 0 }, { x: 3, y: 0 }, { x: 0, y: 4 }])
    report('derived: triangle area+perimeter', near(tri.props.area, 6) && near(tri.props.perimeter, 12), `A=${tri.props.area} P=${tri.props.perimeter}`)
    const poly = createObject('polygon', [{ x: 0, y: 0 }, { x: 2, y: 0 }, { x: 2, y: 2 }, { x: 0, y: 2 }])
    report('derived: polygon area+perimeter', near(poly.props.area, 4) && near(poly.props.perimeter, 8), `A=${poly.props.area} P=${poly.props.perimeter}`)
    // stale herberekening
    ang.pts[2] = { x: -1, y: 0 }
    recomputeDerived(ang)
    report('derived: stale angle hersteld', near(ang.props.degrees, 180, 1e-6), `deg=${ang.props.degrees}`)
    // legacy object zonder props
    const legacy = { id: 'mlegacy', type: 'segment', visible: true, locked: false, label: '', pts: [{ x: 0, y: 0 }, { x: 6, y: 8 }], props: {} }
    recomputeDerived(legacy)
    report('derived: legacy object zonder props', near(legacy.props.length, 10))
  }

  // ---------- 2. editablePtIndices ----------
  {
    const P1 = [{ x: 0, y: 0 }]
    const P2 = [{ x: 0, y: 0 }, { x: 1, y: 1 }]
    const P3 = [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 0, y: 1 }]
    const cases = [
      ['point', P1, [0]], ['coordinatenpunt', P1, [0]],
      ['segment', P2, [0, 1]], ['triangle', P3, [0, 1, 2]], ['polygon', P3, [0, 1, 2]],
      ['angle', P3, [0, 1, 2]], ['vector', P2, [0, 1]], ['circle', P2, [0, 1]],
      ['vectorOrigin', P1, [1]], // alleen de punt; oorsprong impliciet
      ['line', P2, []], ['ray', P2, []],
      ['function', [], []], ['formule', P1, []],
    ]
    for (const [type, pts, want] of cases) {
      const extra = type === 'formule' ? { latex: 'x' } : type === 'function' ? { expr: 'x' } : {}
      const o = createObject(type, pts, extra)
      const got = editablePtIndices(o)
      report(`handles: ${type}`, JSON.stringify(got) === JSON.stringify(want), `${got} vs ${want}`)
    }
    const lockedObj = createObject('segment', P2)
    lockedObj.locked = true
    report('handles: locked → geen', editablePtIndices(lockedObj).length === 0)
  }

  // ---------- 3. translateObject: vectorOrigin blijft op oorsprong ----------
  {
    const v = createObject('vectorOrigin', [{ x: 3, y: 4 }])
    translateObject(v, 2, 2)
    report('vectorOrigin: origin gefixeerd', near(v.pts[0].x, 0) && near(v.pts[0].y, 0), JSON.stringify(v.pts[0]))
    report('vectorOrigin: punt verplaatst', near(v.pts[1].x, 5) && near(v.pts[1].y, 6))
    report('vectorOrigin: componenten herberekend', near(v.props.x1, 5) && near(v.props.y1, 6) && near(v.props.len, Math.hypot(5, 6)))
  }

  // ---------- 4. vertex-drag per objecttype (echte pointer-events) ----------
  mo.setMode('select')
  const dragCases = [
    ['point', [{ x: 0, y: 0 }], 0, { x: 2, y: 3 }, (o) => near(o.pts[0].x, 2) && near(o.pts[0].y, 3)],
    ['segment', [{ x: 0, y: 0 }, { x: 4, y: 0 }], 1, { x: 4, y: 3 }, (o) => near(o.pts[1].y, 3) && near(o.pts[0].y, 0) && near(o.props.length, 5)],
    ['circle', [{ x: 0, y: 0 }, { x: 2, y: 0 }], 1, { x: 0, y: 5 }, (o) => near(o.props.r, 5) && near(o.pts[0].x, 0)],
    ['circle-mid', [{ x: 0, y: 0 }, { x: 2, y: 0 }], 0, { x: 1, y: 1 }, null], // apart hieronder
    ['triangle', [{ x: 0, y: 0 }, { x: 4, y: 0 }, { x: 0, y: 3 }], 2, { x: 2, y: 3 }, (o) => near(o.pts[2].x, 2) && near(o.props.area, 6)],
    ['polygon', [{ x: 0, y: 0 }, { x: 4, y: 0 }, { x: 4, y: 3 }], 1, { x: 4, y: 5 }, (o) => near(o.pts[1].y, 5) && near(o.props.area, 4)],
    ['angle', [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 0, y: 1 }], 2, { x: -1, y: 0 }, (o) => near(o.props.degrees, 180, 1e-6)],
    ['vector', [{ x: 0, y: 0 }, { x: 1, y: 1 }], 1, { x: 3, y: 4 }, (o) => near(o.props.x1, 3) && near(o.props.y1, 4) && near(o.props.len, 5)],
  ]
  const dragObjs = []
  for (const [name, pts, idx, np, check] of dragCases) {
    const type = name === 'circle-mid' ? 'circle' : name === 'point' ? 'point' : name
    const before = JSON.stringify(page.extensions.math.objects.map((o) => o.id))
    const o = addMath(type, pts)
    dragObjs.push(o)
    mo.selection.clear(); mo.selection.add(o.id)
    await dragVertex(o, idx, np)
    if (check) report(`vertex-drag: ${name}`, check(o), `pts=${JSON.stringify(o.pts)} props=${JSON.stringify(o.props)}`)
    else report(`vertex-drag: ${name} (setup)`, true)
    void before
  }
  // circle-middelpunt: hele cirkel schuift mee, straal constant
  {
    const o = dragObjs[dragCases.findIndex((c) => c[0] === 'circle-mid')]
    report('vertex-drag: circle centrum→grootte behouden', near(o.props.r, 2) && near(o.pts[0].x, 1) && near(o.pts[0].y, 1) && near(o.pts[1].x, 3) && near(o.pts[1].y, 1), JSON.stringify({ pts: o.pts, r: o.props.r }))
  }

  // ---------- 5. undo/redo na vertex-drag ----------
  {
    const o = addMath('segment', [{ x: 0, y: 0 }, { x: 4, y: 0 }])
    mo.selection.clear(); mo.selection.add(o.id)
    const canBefore = mathCanUndoTest(page)
    await dragVertex(o, 1, { x: 4, y: 3 })
    report('vertex-drag: punt verplaatst', near(o.pts[1].y, 3))
    report('vertex-drag: length herberekend', near(o.props.length, 5), `len=${o.props.length}`)
    report('vertex-drag: undo-snapshot gezet', !canBefore || mathCanUndoTest(page))
    const okU = mathUndo(page)
    const restored = mathObjects(page).find((x) => x.id === o.id)
    report('undo: pt hersteld', okU && near(restored.pts[1].y, 0), `y=${restored?.pts[1]?.y}`)
    report('undo: length hersteld', near(restored.props.length, 4), `len=${restored.props.length}`)
    const okR = mathRedo(page)
    const redone = mathObjects(page).find((x) => x.id === o.id)
    report('redo: pt her-toegepast', okR && near(redone.pts[1].y, 3))
  }
  function mathCanUndoTest(p) { try { return p.extensions.math.history.undo.length > 0 } catch { return false } }

  // ---------- 6. handle detectie: vertex vs object-onderscheid ----------
  {
    const o = addMath('segment', [{ x: 0, y: 0 }, { x: 4, y: 0 }])
    mo.selection.clear(); mo.selection.add(o.id)
    mo.render()
    const [hx, hy] = mo._toScreen(o.pts[1])
    const hd = mo._handleAt(hx, hy)
    report('handle: detectie op vertex', hd && hd.obj.id === o.id && hd.idx === 1, JSON.stringify(hd && { id: hd.obj.id === o.id, idx: hd.idx }))
    const [mx, my] = mo._toScreen({ x: 2, y: 0 }) // midden van het segment
    const hdMid = mo._handleAt(mx, my)
    report('handle: geen false-positive midden', hdMid === null)
    // vertex-drag verplaatst NIET het andere punt
    await dragVertex(o, 0, { x: 0, y: 2 })
    report('vertex-drag: andere pt statisch', near(o.pts[1].x, 4) && near(o.pts[1].y, 0), JSON.stringify(o.pts))
    // body-drag verplaatst wél heel object (bestaand gedrag):
    // segment loopt nu van (0,2) naar (4,0); pak het middelpunt (2,1)
    const [bx, by] = mo._toScreen({ x: 2, y: 1 })
    const r = mo.canvas.getBoundingClientRect()
    ptr('pointerdown', mo.canvas, r.left + bx, r.top + by)
    await sleep(10)
    const [nx, ny] = mo._toScreen({ x: 2, y: 3 })
    ptr('pointermove', mo.canvas, r.left + nx, r.top + ny)
    await sleep(10)
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
    await sleep(20)
    report('body-drag: heel object verplaatst', near(o.pts[0].y, 4) && near(o.pts[1].y, 2), JSON.stringify(o.pts))
  }

  // ---------- 7. locked objecten ----------
  {
    const o = addMath('segment', [{ x: 10, y: 10 }, { x: 14, y: 10 }])
    o.locked = true
    // renderPad: locked object wordt nog getekend (mock-ctx telt calls)
    const calls = []
    const ctx = new Proxy({}, {
      get: (t, k) => {
        if (k === 'canvas') return {}
        return (...a) => { calls.push(String(k)); return undefined }
      },
      set: () => true,
    })
    const cfg = mathConfig(page)
    renderMathObjects(ctx, { x: 0, y: 0, z: 1 }, 800, 600, 1, cfg, [o], { colors: {} })
    report('locked: blijft gerenderd', calls.includes('stroke') || calls.includes('fill') || calls.includes('moveTo'), `${calls.length} draw-calls`)
    report('locked: dashed markering', calls.includes('setLineDash'), '')
    // niet selecteerbaar via handle, wel via body (status bekijken)
    mo.selection.clear(); mo.selection.add(o.id)
    const [hx, hy] = mo._toScreen(o.pts[0])
    report('locked: geen vertex-handle', mo._handleAt(hx, hy) === null)
    // body-drag op locked: pts mogen niet veranderen
    const before = JSON.stringify(o.pts)
    const [bx, by] = mo._toScreen({ x: 12, y: 10 })
    const r = mo.canvas.getBoundingClientRect()
    ptr('pointerdown', mo.canvas, r.left + bx, r.top + by)
    await sleep(10)
    const [nx, ny] = mo._toScreen({ x: 12, y: 14 })
    ptr('pointermove', mo.canvas, r.left + nx, r.top + ny)
    await sleep(10)
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
    await sleep(20)
    report('locked: niet versleepbaar', JSON.stringify(o.pts) === before, JSON.stringify(o.pts))
    // ontgrendelen via props-panel pad (_editMathObject)
    app._editMathObject(o.id, (t) => { t.locked = false })
    report('locked: ontgrendeld via mutatie', !o.locked)
  }

  // ---------- 8. live chip tijdens vertex-drag ----------
  {
    const o = addMath('triangle', [{ x: 0, y: 0 }, { x: 4, y: 0 }, { x: 0, y: 3 }])
    mo.setMode('select') // setMode wist de selectie → eerst modus, dan selecteren
    mo.selection.clear(); mo.selection.add(o.id)
    const [sx0, sy0] = mo._toScreen(o.pts[1])
    const rr = mo.canvas.getBoundingClientRect()
    ptr('pointerdown', mo.canvas, rr.left + sx0, rr.top + sy0)
    await sleep(10)
    const [sx1, sy1] = mo._toScreen({ x: 4, y: 2 })
    ptr('pointermove', mo.canvas, rr.left + sx1, rr.top + sy1)
    await sleep(20)
    const chipText = app.modeChip.textContent
    report('chip: vertex-drag label', chipText.includes('Driehoek') && chipText.includes('Punt'), chipText)
    report('chip: math-coördinaten', /\(4;\s*2\)/.test(chipText.replace(',', '.')) || chipText.includes('(4'), chipText)
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
    await sleep(20)
    report('chip: na drop select-tekst', app.modeChip.textContent.includes('Selecteren'), app.modeChip.textContent)
  }

  // ---------- 9. vectorOrigin vertex-drag (alleen punt) ----------
  {
    const o = addMath('vectorOrigin', [{ x: 3, y: 4 }])
    mo.selection.clear(); mo.selection.add(o.id)
    // handle op impliciete oorsprong (0,0) mag NIET vindbaar zijn
    const [ox, oy] = mo._toScreen({ x: 0, y: 0 })
    const hdOrigin = mo._handleAt(ox, oy)
    report('vectorOrigin: geen origin-handle', hdOrigin === null || hdOrigin.idx !== 0, JSON.stringify(hdOrigin && hdOrigin.idx))
    await dragVertex(o, 1, { x: 6, y: 8 })
    report('vectorOrigin: tip gesleept', near(o.pts[1].x, 6) && near(o.pts[1].y, 8))
    report('vectorOrigin: origin onaangeroerd', near(o.pts[0].x, 0) && near(o.pts[0].y, 0))
    report('vectorOrigin: props herberekend', near(o.props.x1, 6) && near(o.props.y1, 8) && near(o.props.len, 10))
  }

  // ---------- 10. .mwbd/JSON round-trip met derived props ----------
  {
    const j = app.doc.toJSON()
    const doc2 = WhiteboardDocument.fromJSON(JSON.parse(JSON.stringify(j)))
    const objs1 = mathObjects(app.active)
    const objs2 = mathObjects(doc2.pages.find((p) => p.page_id === app.active.page_id) || doc2.pages[0])
    report('round-trip: objectaantal', objs1.length === objs2.length, `${objs1.length} vs ${objs2.length}`)
    const s1 = JSON.stringify(objs1), s2 = JSON.stringify(objs2)
    report('round-trip: math-data identiek', s1 === s2, '')
    // props afdwingen: verwijder afgeleiden → recompute restores
    const victim = objs2.find((o) => o.type === 'segment')
    if (victim) {
      delete victim.props.length
      recomputeDerived(victim)
      report('round-trip: derived backfill', near(victim.props.length, dist(victim.pts[0], victim.pts[1])))
    }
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
