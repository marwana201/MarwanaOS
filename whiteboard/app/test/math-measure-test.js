// Wiskunde Fase B2 tests (3C.8) — live meetwaarden, numerieke
// precisie-invoer, visuele meetwaarden, statusbar-coördinaten.
// Boot de echte App via src/main.js (window.__wb).

import '../src/main.js'
import {
  createObject, recomputeDerived, mathObjects, mutateMath,
  mathUndo, mathRedo, dist,
} from '../src/math/objects.js'
import { renderMathObjects } from '../src/math/objectRender.js'
import { mathConfig, setMathConfig } from '../src/math/config.js'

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

let app = null

function addMath(type, pts, extra = {}) {
  const page = app.active
  let o = null
  mutateMath(page, (objs) => { o = createObject(type, pts, extra); objs.push(o) })
  return o
}

function selectOnly(o) {
  const mo = app.mathOverlay
  mo.setMode('select')
  mo.selection.clear(); mo.selection.add(o.id)
  app._renderMathProps()
}

// vind een .mp-field op labeltekst en setter/fire een input-change
function setPanelField(label, value) {
  const panel = document.getElementById('math-props')
  const row = [...panel.querySelectorAll('.mp-field')]
    .find((r) => r.querySelector('span')?.textContent === label)
  if (!row) return false
  const inp = row.querySelector('input')
  if (!inp) return false
  inp.value = String(value)
  inp.dispatchEvent(new Event('change', { bubbles: true }))
  return true
}

function panelHas(label, ro = false) {
  const panel = document.getElementById('math-props')
  if (!panel) return false
  return [...panel.querySelectorAll('.mp-field')]
    .some((r) => r.querySelector('span')?.textContent === label && (!ro || r.classList.contains('mp-ro')))
}

async function main() {
  app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  const mo = app.mathOverlay
  const page = app.active

  // ---------- 1. recomputeDerived: nieuwe afgeleiden ----------
  {
    const seg = createObject('segment', [{ x: 1, y: 2 }, { x: 4, y: 6 }])
    report('derived: segment dx/dy/route', near(seg.props.dx, 3) && near(seg.props.dy, 4) && near(seg.props.angleDeg, Math.atan2(4, 3) * 180 / Math.PI), JSON.stringify({ dx: seg.props.dx, dy: seg.props.dy, a: seg.props.angleDeg }))
    const vec = createObject('vector', [{ x: 0, y: 0 }, { x: 0, y: 2 }])
    report('derived: vector angDeg', near(vec.props.angDeg, 90, 1e-6), `ang=${vec.props.angDeg}`)
    const circ = createObject('circle', [{ x: 0, y: 0 }, { x: 3, y: 0 }])
    report('derived: circle d/circ/area', near(circ.props.diameter, 6) && near(circ.props.circumference, 6 * Math.PI) && near(circ.props.area, 9 * Math.PI), `d=${circ.props.diameter} c=${circ.props.circumference?.toFixed(2)} A=${circ.props.area?.toFixed(2)}`)
    const tri = createObject('triangle', [{ x: 0, y: 0 }, { x: 3, y: 0 }, { x: 0, y: 4 }])
    report('derived: triangle zijden', near(tri.props.ab, 3) && near(tri.props.bc, 5) && near(tri.props.ca, 4), JSON.stringify({ ab: tri.props.ab, bc: tri.props.bc, ca: tri.props.ca }))
    report('derived: triangle hoeken', near(tri.props.angA, 90, 1e-6) && near(tri.props.angB, Math.atan2(4, 3) * 180 / Math.PI, 1e-6) && near(tri.props.angC, Math.atan2(3, 4) * 180 / Math.PI, 1e-6), JSON.stringify({ A: tri.props.angA?.toFixed(1), B: tri.props.angB?.toFixed(1), C: tri.props.angC?.toFixed(1) }))
    const poly = createObject('polygon', [{ x: 0, y: 0 }, { x: 2, y: 0 }, { x: 2, y: 2 }, { x: 0, y: 2 }])
    report('derived: polygon vertices', poly.props.vertices === 4 && near(poly.props.perimeter, 8) && near(poly.props.area, 4))
    const pt = createObject('point', [{ x: 3, y: 4 }])
    report('derived: point distO', near(pt.props.distO, 5), `d=${pt.props.distO}`)
    // stale backfill
    seg.pts[1] = { x: 0, y: 0 }
    recomputeDerived(seg)
    report('derived: stale dx hersteld', near(seg.props.dx, -1) && near(seg.props.dy, -2) && near(seg.props.length, Math.hypot(1, 2)))
  }

  // ---------- 2. paneel: meetwaarden + invoervelden ----------
  {
    const seg = addMath('segment', [{ x: 0, y: 0 }, { x: 3, y: 4 }])
    selectOnly(seg)
    report('paneel: segment Lengte veld', panelHas('Lengte') && !!document.querySelector('#math-props .mp-field input'))
    report('paneel: segment Δx/Δy ro', panelHas('Δx', true) && panelHas('Δy', true))
    report('paneel: segment Richting ro', panelHas('Richting', true))
    report('paneel: segment Richting (°) invoer', panelHas('Richting (°)'))
    report('paneel: Meetwaarden-tonen checkbox', panelHas('Meetwaarden tonen'))

    // numerieke setter: Lengte → B langs huidige richting, A behouden
    const okLen = setPanelField('Lengte', '10')
    await sleep(20)
    report('setter: Lengte→10', okLen && near(seg.props.length, 10, 1e-6), `len=${seg.props.length}`)
    report('setter: A behouden', near(seg.pts[0].x, 0) && near(seg.pts[0].y, 0))
    report('setter: richting behouden', near(seg.pts[1].x / seg.pts[1].y, 4 / 3, 1e-3) || near(Math.atan2(seg.pts[1].y, seg.pts[1].x), Math.atan2(4, 3), 1e-6), `B=${JSON.stringify(seg.pts[1])}`)

    // numerieke setter: Richting (°) → 0° = +x-as, leng socioeconomic behouden
    const L_before = Math.hypot(seg.pts[1].x, seg.pts[1].y)
    setPanelField('Richting (°)', '0')
    await sleep(20)
    report('setter: richting→0°', near(seg.props.angleDeg, 0, 1e-6) && near(seg.pts[1].y, 0, 1e-6) && near(seg.pts[1].x, L_before, 1e-6), `B=${JSON.stringify(seg.pts[1])} ang=${seg.props.angleDeg}`)

    // ongeldige invoer genegeerd
    setPanelField('Lengte', '-5')
    await sleep(10)
    report('setter: negatieve lengte geweigerd', near(seg.props.length, L_before, 1e-6), `len=${seg.props.length}`)

    // vector componenten instelbaar
    const vec = addMath('vector', [{ x: 1, y: 1 }, { x: 4, y: 5 }])
    selectOnly(vec)
    report('paneel: vector Component x invoer', panelHas('Component x'))
    setPanelField('Component x', '7')
    await sleep(20)
    report('setter: vector comp.x→7', near(vec.pts[1].x, 8) && near(vec.pts[1].y, 5) && near(vec.props.x1, 7) && near(vec.props.len, Math.hypot(7, 4)), JSON.stringify(vec.pts[1]))

    // vectorOrigin: geen A-velden, componenten t.o.v. oorsprong
    const vo = addMath('vectorOrigin', [{ x: 2, y: 3 }])
    selectOnly(vo)
    report('paneel: vectorOrigin comp t.o.v. O', panelHas('Component x') && !panelHas('A.x'))
    setPanelField('Component y', '6')
    await sleep(20)
    report('setter: vectorOrigin comp.y→6', near(vo.pts[1].y, 6) && near(vo.pts[1].x, 2) && near(vo.pts[0].x, 0) && near(vo.pts[0].y, 0), JSON.stringify(vo.pts))

    // cirkel: straal met richtingsbehoud
    const circ = addMath('circle', [{ x: 0, y: 0 }, { x: 0, y: 3 }]) // straal verticaal
    selectOnly(circ)
    report('paneel: circle Diameter/Omtrek/Oppervlakte ro', panelHas('Diameter', true) && panelHas('Omtrek', true) && panelHas('Oppervlakte', true))
    setPanelField('Straal r', '5')
    await sleep(20)
    report('setter: straal→5 r-behoud', near(circ.props.r, 5) && near(circ.props.diameter, 10) && near(circ.props.circumference, 10 * Math.PI) && near(circ.props.area, 25 * Math.PI))
    report('setter: straal richting behouden', near(circ.pts[1].x, 0, 1e-6) && near(circ.pts[1].y, 5, 1e-6), JSON.stringify(circ.pts[1]))
    report('setter: midden onaangeroerd', near(circ.pts[0].x, 0) && near(circ.pts[0].y, 0))

    // driehoek: zijden + hoeken ro
    const tri = addMath('triangle', [{ x: 0, y: 0 }, { x: 3, y: 0 }, { x: 0, y: 4 }])
    selectOnly(tri)
    report('paneel: triangle zijden/hoeken ro', panelHas('Zijde AB', true) && panelHas('Zijde BC', true) && panelHas('Zijde CA', true) && panelHas('∠A', true) && panelHas('∠B', true) && panelHas('∠C', true))
    report('paneel: triangle Omtrek/Oppervlakte', panelHas('Omtrek', true) && panelHas('Oppervlakte', true))
    report('paneel: triangle ∠A=90°', /90\.0°/.test(document.querySelector('#math-props .mp-val')?.textContent || '') || [...document.querySelectorAll('#math-props .mp-ro')].some((r) => r.textContent.includes('90.0°')), '')

    // polygon: omtrek/oppervlakte/hoekpunten
    const poly = addMath('polygon', [{ x: 0, y: 0 }, { x: 2, y: 0 }, { x: 2, y: 2 }, { x: 0, y: 2 }])
    selectOnly(poly)
    report('paneel: polygon metingen', panelHas('Omtrek', true) && panelHas('Oppervlakte', true) && panelHas('Hoekpunten', true))

    // hoek: instelbare grootte met beenlengte-behoud
    const ang = addMath('angle', [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 0, y: 1 }]) // 90°
    selectOnly(ang)
    report('paneel: angle Grootte (°) invoer', panelHas('Grootte (°)'))
    const legLen = Math.hypot(ang.pts[2].x - ang.pts[0].x, ang.pts[2].y - ang.pts[0].y)
    setPanelField('Grootte (°)', '45')
    await sleep(20)
    const newLeg = Math.hypot(ang.pts[2].x - ang.pts[0].x, ang.pts[2].y - ang.pts[0].y)
    report('setter: hoek→45°', near(ang.props.degrees, 45, 0.5), `deg=${ang.props.degrees}`)
    report('setter: beenlengte behouden', near(newLeg, legLen, 1e-6), `leg=${newLeg}`)
    report('setter: hoekpunt+P1 onaangeroerd', near(ang.pts[0].x, 0) && near(ang.pts[1].x, 1) && near(ang.pts[1].y, 0))

    // punt: afstand tot oorsprong
    const pto = addMath('point', [{ x: 3, y: 4 }])
    selectOnly(pto)
    report('paneel: punt distO ro', panelHas('Afstand tot oorsprong', true))

    // undo/redo van numerieke wijziging
    const useg = addMath('segment', [{ x: 0, y: 0 }, { x: 1, y: 0 }])
    selectOnly(useg)
    setPanelField('Lengte', '4')
    await sleep(20)
    report('undo-test: leng socioeconomic 4', near(useg.props.length, 4, 1e-6))
    const u = mathUndo(page)
    const uo = mathObjects(page).find((x) => x.id === useg.id)
    report('undo: numerieke wijziging hersteld', u && near(uo.props.length, 1, 1e-6), `len=${uo?.props.length}`)
    mathRedo(page)
    const ro = mathObjects(page).find((x) => x.id === useg.id)
    report('redo: numerieke wijziging her-toegepast', near(ro.props.length, 4, 1e-6))
  }

  // ---------- 3. visuele meetwaarden ----------
  {
    const seg = addMath('segment', [{ x: 0, y: 0 }, { x: 3, y: 0 }])
    const cfg = mathConfig(page)
    const mkCtx = () => {
      const calls = []
      const ctx = new Proxy({}, {
        get: (t, k) => (k === 'canvas' ? {} : (...a) => { calls.push(String(k)); return undefined }),
        set: () => true,
      })
      return { ctx, calls }
    }
    // zonder showMeasures: geen extra fillText voor segment
    const a = mkCtx()
    renderMathObjects(a.ctx, { x: 0, y: 0, z: 1 }, 800, 600, 1, cfg, [seg], { colors: {} })
    const textsOff = a.calls.filter((c) => c === 'fillText').length
    seg.props.showMeasures = true
    const b = mkCtx()
    renderMathObjects(b.ctx, { x: 0, y: 0, z: 1 }, 800, 600, 1, cfg, [seg], { colors: {} })
    const textsOn = b.calls.filter((c) => c === 'fillText').length
    report('visueel: meetwaarde alleen bij showMeasures', textsOn > textsOff, `${textsOff}→${textsOn} fillText`)
    // checkbox in paneel zet de prop
    selectOnly(seg)
    setPanelField('Meetwaarden tonen', 'on')
    // checkbox inputs: value='on' → checked via click
    const cb = [...document.querySelectorAll('#math-props .mp-field')]
      .find((r) => r.querySelector('span')?.textContent === 'Meetwaarden tonen')?.querySelector('input')
    if (cb && !cb.checked) cb.click()
    await sleep(20)
    report('visueel: checkbox→props.showMeasures', !!seg.props.showMeasures)
    // triangle+p polygon labels
    const tri = addMath('triangle', [{ x: 0, y: 0 }, { x: 3, y: 0 }, { x: 0, y: 4 }])
    tri.props.showMeasures = true
    const c = mkCtx()
    renderMathObjects(c.ctx, { x: 0, y: 0, z: 1 }, 800, 600, 1, cfg, [tri], { colors: {} })
    report('visueel: triangle meetlabel', c.calls.includes('fillText'), '')
  }

  // ---------- 4. statusbar-coördinaten ----------
  {
    setMathConfig(page, { enabled: true })
    const coordEl = document.getElementById('st-coord')
    report('statusbar: st-coord bestaat', !!coordEl)
    // pointermove boven een bekend math-punt
    const [sx, sy] = mo._toScreen({ x: 2, y: 3 })
    const r = mo.canvas.getBoundingClientRect()
    const board = document.getElementById('board')
    board.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: r.left + sx, clientY: r.top + sy }))
    await sleep(20)
    report('statusbar: coördinaten math-eenheden', /x:\s*2,00\s*\|\s*y:\s*3,00/.test(coordEl.textContent), coordEl.textContent)
    // coördinatenstelsel uit → leeg
    setMathConfig(page, { enabled: false })
    board.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: r.left + sx, clientY: r.top + sy }))
    await sleep(10)
    report('statusbar: disabled → leeg', coordEl.textContent === '', coordEl.textContent)
    board.dispatchEvent(new PointerEvent('pointerleave', { bubbles: true }))
    setMathConfig(page, { enabled: true })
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
