// Dynamic Construction Geometry tests (G0-C) — de vier eerste
// constructietypen (midpoint, middelloodlijn, evenwijdige/
// loodrechte lijn) met dependency-propagatie, interactie,
// geschiedenis, rendering en document-roundtrip.
// Boot de echte App via src/main.js (window.__wb) — zelfde
// patroon als math-geom-test. Tests maken álle objecten zelf;
// aangemaakte objecten worden aan het einde opgeruimd.

import '../src/main.js'
import {
  OBJECT_TYPES, createObject, createConstructObject, solveConstructObject,
  isDerivedObject, anchorGeomOf, resolveDependencies, propagateMath,
  mathObjects, mutateMath, restoreMathObjects, translateObject,
  hitTestObject, objectMathBounds, mathUndo, mathRedo, mathCanUndo,
} from '../src/math/objects.js'
import { resolveAnchors, topoOrder } from '../src/math/deps.js'
import { GEO_STATUS, lineCircleIntersectionPoints, lineThroughOf, circumcircleOf, centroidOf, incenterOf, tangentFromPointLines, perpendicularFootPoint } from '../src/math/solve.js'
import { renderMathObjects } from '../src/math/objectRender.js'
import { mathConfig } from '../src/math/config.js'
import { WhiteboardDocument, Page, duplicatePage, duplicateDocument } from '../src/document.js'
import { geoGestureStats } from '../src/math/interact.js'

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
const nearPt = (p, x, y, eps = 1e-6) => !!p && near(p.x, x, eps) && near(p.y, y, eps)
const dirOf = (a, b) => ({ x: b.x - a.x, y: b.y - a.y })
const dot = (u, v) => u.x * v.x + u.y * v.y
const len = (u) => Math.hypot(u.x, u.y)

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

function ptr(type, target, x, y) {
  target.dispatchEvent(new PointerEvent(type, {
    bubbles: true, cancelable: true, pointerId: 1, pointerType: 'mouse',
    button: 0, buttons: type === 'pointerup' ? 0 : 1, clientX: x, clientY: y,
  }))
}

let app = null
const madeIds = new Set() // opruiming: door deze suite aangemaakte objecten

function addMath(type, pts, extra = {}) {
  const page = app.active
  let o = null
  mutateMath(page, (objs) => { o = createObject(type, pts, extra); objs.push(o); madeIds.add(o.id) })
  return o
}
function addConstruct(type, anchors) {
  const page = app.active
  let o = null
  mutateMath(page, (objs) => { o = createConstructObject(type, anchors); objs.push(o); madeIds.add(o.id) })
  return o
}
const byId = (id) => mathObjects(app.active).find((o) => o.id === id)

// klik in math-coördinaten op de overlay (construct-kiezen)
async function clickMath(m) {
  const mo = app.mathOverlay
  const [sx, sy] = mo._toScreen(m)
  const r = mo.canvas.getBoundingClientRect()
  ptr('pointerdown', mo.canvas, r.left + sx, r.top + sy)
  await sleep(10)
  ptr('pointerup', mo.canvas, r.left + sx, r.top + sy)
  await sleep(15)
}
// sleep van math-punt a naar b (vertex-drag op punta-OBJECT)
async function dragPointObj(o, np) {
  const mo = app.mathOverlay
  const [sx0, sy0] = mo._toScreen(o.pts[0])
  const r = mo.canvas.getBoundingClientRect()
  const [sx1, sy1] = mo._toScreen(np)
  mo.setMode('select')
  mo.selection.clear(); mo.selection.add(o.id)
  ptr('pointerdown', mo.canvas, r.left + sx0, r.top + sy0)
  await sleep(10)
  ptr('pointermove', mo.canvas, r.left + sx1, r.top + sy1)
  await sleep(10)
  window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
  await sleep(20)
}

async function main() {
  app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  const mo = app.mathOverlay
  const page = app.active
  const objs = () => mathObjects(page)

  // Hermetisch punt: de App laadt het gepersistede document —
  // math-objecten van eerdere suite-runs (bv. math-snap's (50,50))
  // mogen de "lege ruimte"-klik in sectie I niet raken.
  page.extensions = page.extensions || {}
  const bag = page.extensions.math || (page.extensions.math = {})
  bag.objects = []
  bag.history = { undo: [], redo: [] }
  page._contentV++
  mo.setMode('none')

  // ===================== S. SOLVER (puur) =====================
  {
    const A = { id: 'sA', type: 'point', pts: [{ x: 0, y: 0 }] }
    const B = { id: 'sB', type: 'point', pts: [{ x: 2, y: 4 }] }
    const seg = { id: 'sS', type: 'segment', pts: [{ x: 0, y: 0 }, { x: 2, y: 0 }] }
    const arr = [A, B, seg]
    const byIdM = new Map(arr.map((o) => [o.id, o]))

    // S1 midpoint
    const m = solveConstructObject({ type: 'midpoint', anchors: ['sA', 'sB'] }, byIdM)
    report('solver: midpoint basis', m.ok && nearPt(m.pts[0], 1, 2), JSON.stringify(m.pts))
    // S2 midpoint via segment-anker
    const m2 = solveConstructObject({ type: 'midpoint', anchors: ['sS'] }, byIdM)
    report('solver: midpoint via segment', m2.ok && nearPt(m2.pts[0], 1, 0))
    // S3 coincidente punten → midpoint nog steeds valid
    const C = { id: 'sC', type: 'point', pts: [{ x: 5, y: 5 }] }
    const byId2 = new Map([...arr, C].map((o) => [o.id, o]))
    const m3 = solveConstructObject({ type: 'midpoint', anchors: ['sC', 'sC'] }, byId2)
    report('solver: midpoint coincident', m3.ok && nearPt(m3.pts[0], 5, 5))
    // S4 middelloodlijn: snijpunt in midden, loodrecht op AB
    const pb = solveConstructObject({ type: 'perpBisector', anchors: ['sA', 'sB'] }, byIdM)
    const midAB = { x: 1, y: 2 }
    const dAB = dirOf({ x: 0, y: 0 }, { x: 2, y: 4 })
    const midRes = pb.ok ? { x: (pb.pts[0].x + pb.pts[1].x) / 2, y: (pb.pts[0].y + pb.pts[1].y) / 2 } : null
    const dRes = pb.ok ? dirOf(pb.pts[0], pb.pts[1]) : null
    report('solver: middelloodlijn door midden', pb.ok && nearPt(midRes, 1, 2, 1e-6))
    report('solver: middelloodlijn loodrecht', pb.ok && near(dot(dAB, dRes), 0, 1e-6))
    // S5 middelloodlijn via segment-anker
    const pb2 = solveConstructObject({ type: 'perpBisector', anchors: ['sS'] }, byIdM)
    report('solver: middelloodlijn via segment', pb2.ok && nearPt({ x: (pb2.pts[0].x + pb2.pts[1].x) / 2, y: (pb2.pts[0].y + pb2.pts[1].y) / 2 }, 1, 0, 1e-6))
    // S6 evenwijdige lijn via lijn-object + punt
    const P = { id: 'sP', type: 'point', pts: [{ x: 1, y: 3 }] }
    const byId3 = new Map([...arr, P].map((o) => [o.id, o]))
    const pl = solveConstructObject({ type: 'parLine', anchors: ['sS', 'sP'] }, byId3)
    const dPl = pl.ok ? dirOf(pl.pts[0], pl.pts[1]) : null
    const dSg = dirOf({ x: 0, y: 0 }, { x: 2, y: 0 })
    report('solver: parLine parallel', pl.ok && near(dot(dSg, dPl) / (len(dSg) * len(dPl)), 1, 1e-6))
    report('solver: parLine door P', pl.ok && near(((pl.pts[0].y + pl.pts[1].y) / 2), 3, 1e-6))
    // S7 evenwijdige lijn via twee punten + door-punt
    const pl2 = solveConstructObject({ type: 'parLine', anchors: ['sA', 'sB', 'sP'] }, byId3)
    report('solver: parLine 3-anker', pl2.ok)
    // S8 loodrechte lijn
    const pl3 = solveConstructObject({ type: 'perpLine', anchors: ['sS', 'sP'] }, byId3)
    const dPl3 = pl3.ok ? dirOf(pl3.pts[0], pl3.pts[1]) : null
    report('solver: perpLine loodrecht', pl3.ok && near(dot(dSg, dPl3), 0, 1e-6))
    report('solver: perpLine door P', pl3.ok && near(((pl3.pts[0].x + pl3.pts[1].x) / 2), 1, 1e-6))
    // S9 degeneratie: samengevallen lijn-definitie
    const Z = { id: 'sZ', type: 'point', pts: [{ x: 0, y: 0 }] }
    const byId4 = new Map([Z, P].map((o) => [o.id, o]))
    const dg = solveConstructObject({ type: 'perpBisector', anchors: ['sZ', 'sA'] }, byId4) // sA ontbreekt? sA is er niet in byId4
    const dg2 = solveConstructObject({ type: 'perpBisector', anchors: ['sZ', 'sZ'] }, byId4)
    report('solver: missing parent', dg.ok === false && dg.status === GEO_STATUS.MISSING_PARENT)
    report('solver: degenerate (samenvallend)', dg2.ok === false && dg2.status === GEO_STATUS.DEGENERATE)
    // S10 ongeldig anker-type (G0-D4: 'circle' is sinds D4.1 een
    // valide anchor-kind — gebruik een type zonder anchorGeomOf)
    const circ = { id: 'sCirc', type: 'function', pts: [{ x: 0, y: 0 }] }
    const byId5 = new Map([circ, P].map((o) => [o.id, o]))
    const iv = solveConstructObject({ type: 'midpoint', anchors: ['sCirc', 'sP'] }, byId5)
    report('solver: invalid anchor type', iv.ok === false && iv.status === GEO_STATUS.INVALID_DEPENDENCY)
    // S11 keten: midpoint als anker voor linedefinitie
    const midObj = { id: 'sM', type: 'midpoint', pts: [{ x: 1, y: 2 }] }
    const byId6 = new Map([A, B, midObj, P].map((o) => [o.id, o]))
    const ch = solveConstructObject({ type: 'parLine', anchors: ['sA', 'sM', 'sP'] }, byId6)
    report('solver: keten midpoint→parLine', ch.ok)
  }

  // ===================== D. DEPENDENCIES (mutateMath) =====================
  {
    const page = app.active
    const A = addMath('point', [{ x: 0, y: 0 }], { label: 'A' })
    const B = addMath('point', [{ x: 4, y: 0 }], { label: 'B' })
    const M = addConstruct('midpoint', [A.id, B.id])
    report('dep: midpoint aangemaakt + solved', M.props.geoStatus === 'valid' && nearPt(M.pts[0], 2, 0), JSON.stringify(M.pts))
    report('dep: derived flag', M.props.derived === true && isDerivedObject(M))

    // D1 parent verplaatsen via mutateMath → dependent volgt
    mutateMath(page, (os) => { const a = os.find((x) => x.id === A.id); a.pts[0].x = 6 })
    report('dep: midpoint volgt A', nearPt(byId(M.id).pts[0], 5, 0), JSON.stringify(byId(M.id).pts[0]))

    // D2 multi-generatie: midpoint → linedefinitie → parLine
    const PB = addConstruct('perpBisector', [A.id, B.id])
    const Q = addMath('point', [{ x: 8, y: 2 }])
    const PL = addConstruct('parLine', [M.id, Q.id, A.id]) // linedef M→Q, door-punt A
    const plOk = byId(PL.id)
    report('dep: parLine 3-anker valid', plOk.props.geoStatus === 'valid' && plOk.pts.length === 2, plOk.props.geoStatus)
    // parLine evenwijdig aan M→Q
    const dMQ = dirOf(byId(M.id).pts[0], Q.pts[0])
    const dPL = dirOf(plOk.pts[0], plOk.pts[1])
    report('dep: parLine richting klopt', near(dot(dMQ, dPL) / (len(dMQ) * len(dPL)), 1, 1e-6))
    // PB is een oneindige lijn — bruikbaar als linedef voor parLine
    const PL2 = addConstruct('parLine', [PB.id, Q.id])
    report('dep: constructielijn als anker', byId(PL2.id).props.geoStatus === 'valid', byId(PL2.id).props.geoStatus)

    // D3 onafhankelijke objecten ongemoeid
    const free = addMath('point', [{ x: 9, y: 9 }])
    const before = JSON.stringify(byId(free.id).pts)
    mutateMath(page, (os) => { const a = os.find((x) => x.id === A.id); a.pts[0].y = 3 })
    report('dep: onafhankelijk ongemoeid', JSON.stringify(byId(free.id).pts) === before)

    // D4 missing parent na delete
    mutateMath(page, (os) => {
      const i = os.findIndex((x) => x.id === B.id)
      if (i >= 0) os.splice(i, 1)
    })
    const mAfter = byId(M.id)
    report('dep: missing-parent status', mAfter.props.geoStatus === 'missing-parent', mAfter.props.geoStatus)
    report('dep: pts behouden bij missing', nearPt(mAfter.pts[0], 5, 1.5), JSON.stringify(mAfter.pts[0])) // last valid: A(6,3),B(4,0)→(5,1.5)
    // herstel met andere B-positie
    const B2 = addMath('point', [{ x: 4, y: 2 }], { label: 'B' })
    mutateMath(page, (os) => {
      const t = os.find((x) => x.id === M.id); t.anchors = [A.id, B2.id]
    })
    report('dep: herstel na re-anchor', byId(M.id).props.geoStatus === 'valid' && nearPt(byId(M.id).pts[0], 5, 2.5), JSON.stringify(byId(M.id).pts[0]))

    // D5 cyclus + blocked
    const C1 = addConstruct('midpoint', [])
    const C2 = addConstruct('midpoint', [])
    const C3 = addConstruct('midpoint', [])
    mutateMath(page, (os) => {
      os.find((x) => x.id === C1.id).anchors = [C2.id, A.id]
      os.find((x) => x.id === C2.id).anchors = [C1.id, A.id]
      os.find((x) => x.id === C3.id).anchors = [C1.id, A.id]
    })
    report('dep: cyclus cyclic', byId(C1.id).props.geoStatus === 'cyclic' && byId(C2.id).props.geoStatus === 'cyclic')
    report('dep: downstream blocked', byId(C3.id).props.geoStatus === 'blocked', byId(C3.id).props.geoStatus)
    // D6 herstel van cyclus
    mutateMath(page, (os) => {
      os.find((x) => x.id === C1.id).anchors = [A.id, B2.id]
      os.find((x) => x.id === C2.id).anchors = [A.id, C1.id] // keten, geen cyclus
      os.find((x) => x.id === C3.id).anchors = [C2.id, B2.id]
    })
    report('dep: cyclus hersteld', byId(C1.id).props.geoStatus === 'valid' && byId(C2.id).props.geoStatus === 'valid' && byId(C3.id).props.geoStatus === 'valid')

    // D7 geen stale pts: solver-output exact
    mutateMath(page, (os) => { const a = os.find((x) => x.id === A.id); a.pts[0].x = 10 })
    const mNow = byId(M.id)
    report('dep: pts exact herberekend', nearPt(mNow.pts[0], 7, 2.5), JSON.stringify(mNow.pts[0])) // A(10,3),B2(4,2)→(7,2.5)
  }

  // ===================== I. INTERACTIE =====================
  {
    const page = app.active
    const pA = addMath('point', [{ x: -4, y: 2 }])
    const pB = addMath('point', [{ x: -2, y: 6 }])

    // I1 midpoint via armConstruct + 2 kliks
    mo.armConstruct('midpoint')
    report('int: armConstruct insert-modus', mo.mode === 'insert' && mo.armed?.construct === true)
    await clickMath(pA.pts[0])
    report('int: anker A gekozen', mo.armed?.anchors?.length === 1 && mo.armed.anchors[0] === pA.id)
    await clickMath(pB.pts[0])
    const mid = objs().find((o) => o.type === 'midpoint' && o.anchors?.[0] === pA.id && o.anchors?.[1] === pB.id)
    report('int: midpoint gecreëerd', !!mid && mid.anchors[0] === pA.id && mid.anchors[1] === pB.id)
    report('int: midpoint pts correct', mid && nearPt(mid.pts[0], -3, 4), JSON.stringify(mid?.pts))
    report('int: midpoint derived+valid', mid?.props?.derived === true && mid?.props?.geoStatus === 'valid')
    madeIds.add(mid?.id)

    // I2 miss-click behoudt armed-state
    mo.armConstruct('midpoint')
    await clickMath({ x: 50, y: 50 }) // lege ruimte
    report('int: misser behoudt armed', mo.mode === 'insert' && mo.armed?.anchors?.length === 0)
    mo.setMode('none')

    // I3 Escape annuleert
    mo.armConstruct('perpBisector')
    await clickMath(pA.pts[0])
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await sleep(10)
    report('int: Escape annuleert construct', mo.mode === 'none' && !objs().some((o) => o.type === 'perpBisector' && o.anchors?.includes(pA.id)))

    // I4 evenwijdige lijn via segment-anker + punt
    const s1 = addMath('segment', [{ x: -6, y: -2 }, { x: -4, y: -2 }])
    const pC = addMath('point', [{ x: -5, y: 1 }])
    mo.armConstruct('parLine')
    await clickMath({ x: -5, y: -2 }) // midden van segment
    report('int: parLine linedef gepakt', mo.armed?.anchors?.length === 1 && mo.armed.anchors[0] === s1.id, JSON.stringify(mo.armed?.anchors))
    await clickMath(pC.pts[0])
    const par = objs().filter((o) => o.type === 'parLine').pop()
    report('int: parLine gecreëerd', !!par && par.anchors?.[0] === s1.id && par.anchors?.[1] === pC.id)
    report('int: parLine horizontaal door y=1', par && near(par.pts[0].y, 1, 1e-6) && near(par.pts[1].y, 1, 1e-6), JSON.stringify(par?.pts))
    madeIds.add(par?.id)

    // I5 loodrechte lijn via twee punten + door-punt
    const pD = addMath('point', [{ x: -8, y: -6 }])
    const pE = addMath('point', [{ x: -8, y: -2 }])
    const pF = addMath('point', [{ x: -6, y: -4 }])
    mo.armConstruct('perpLine')
    await clickMath(pD.pts[0]); await clickMath(pE.pts[0])
    report('int: perpLine viaPoints stap', mo.armed?.anchors?.length === 2 && mo.armed?.viaPoints === true)
    await clickMath(pF.pts[0])
    const perp = objs().filter((o) => o.type === 'perpLine').pop()
    report('int: perpLine gecreëerd', !!perp && perp.anchors?.length === 3)
    // lijn door pF=(-6,-4) loodrecht op verticaal pD→pE → horizontaal y=-4
    report('int: perpLine horizontaal', perp && near(perp.pts[0].y, -4, 1e-6) && near(perp.pts[1].y, -4, 1e-6), JSON.stringify(perp?.pts))
    madeIds.add(perp?.id)
    mo.setMode('none')
  }

  // ===================== I2. DRAG-PROPAGATION =====================
  {
    const page = app.active
    const pG = addMath('point', [{ x: 0, y: 0 }])
    const pH = addMath('point', [{ x: 4, y: 0 }])
    const M2 = addConstruct('midpoint', [pG.id, pH.id])
    const uniLen = () => (page._uniHist ? page._uniHist.undo.length : (page._mathHistory?.undo.length || 0))
    const u0 = uniLen()

    // vertex-drag op pG → midpoint moet live meebewegen
    mo.setMode('select')
    await dragPointObj(pG, { x: 0, y: 4 })
    report('drag: midpoint gevolgd', nearPt(byId(M2.id).pts[0], 2, 2), JSON.stringify(byId(M2.id).pts[0]))
    report('drag: één history-entry', uniLen() === u0 + 1, `${u0}→${uniLen()}`)

    // undo → beide terug
    mathUndo(page)
    report('undo: punt terug', nearPt(byId(pG.id).pts[0], 0, 0))
    report('undo: midpoint terug', nearPt(byId(M2.id).pts[0], 2, 0))
    mathRedo(page)
    report('redo: midpoint opnieuw', nearPt(byId(M2.id).pts[0], 2, 2))

    // sleep van midpoint zelf → NIET verplaatsbaar (pts blijven)
    const midBefore = JSON.stringify(byId(M2.id).pts)
    await dragPointObj(byId(M2.id), { x: 9, y: 9 })
    report('drag: midpoint niet versleepbaar', JSON.stringify(byId(M2.id).pts) === midBefore, byId(M2.id).pts[0] && JSON.stringify(byId(M2.id).pts[0]))
    // maar vertex-handles bestaan niet voor derived:
    report('drag: geen vertex-handles', (await (async () => {
      const [sx, sy] = mo._toScreen(byId(M2.id).pts[0]); return mo._handleAt(sx, sy)
    })()) === null)
  }

  // ===================== I3. VERWIJDEREN / DUPLICEREN =====================
  {
    const page = app.active
    const pI = addMath('point', [{ x: 3, y: 3 }])
    const pJ = addMath('point', [{ x: 5, y: 3 }])
    const M3 = addConstruct('midpoint', [pI.id, pJ.id])
    // verwijder pI → midpoint missing-parent
    mutateMath(page, (os) => { const i = os.findIndex((x) => x.id === pI.id); if (i >= 0) os.splice(i, 1) })
    report('del: missing-parent na verwijdering', byId(M3.id).props.geoStatus === 'missing-parent')
    // herstel + dupliceren
    const pI2 = addMath('point', [{ x: 3, y: 3 }])
    mutateMath(page, (os) => { os.find((x) => x.id === M3.id).anchors = [pI2.id, pJ.id] })
    report('del: herstel', byId(M3.id).props.geoStatus === 'valid')
    const before = JSON.stringify(byId(M3.id).pts)
    const dup = JSON.parse(JSON.stringify(byId(M3.id)))
    dup.id = 'mdup_test'
    mutateMath(page, (os) => os.push(dup))
    const dupLive = byId('mdup_test')
    report('dup: clone valide dependencia', dupLive?.props?.geoStatus === 'valid' && nearPt(dupLive.pts[0], 4, 3))
    report('dup: clone pts hersolved', JSON.stringify(dupLive.pts) !== before || nearPt(dupLive.pts[0], 4, 3))
    mutateMath(page, (os) => { const i = os.findIndex((x) => x.id === 'mdup_test'); if (i >= 0) os.splice(i, 1) })
  }

  // ===================== H. GESCHIEDENIS (abort) =====================
  {
    const page = app.active
    const pK = addMath('point', [{ x: -2, y: -2 }])
    const pL = addMath('point', [{ x: 2, y: -2 }])
    const M4 = addConstruct('midpoint', [pK.id, pL.id])
    // beginMathGesture + DIRECTE mutatie + propagate + abort →
    // volledige herstel (zelfde pad als vertex/whole-object drag)
    const { beginMathGesture, abortMathGesture } = await import('../src/math/objects.js')
    const tok = beginMathGesture(page)
    const aK = objs().find((x) => x.id === pK.id)
    aK.pts[0].x = 8
    resolveDependencies(objs()) // simuleert _geoPropagate
    const midMoved = byId(M4.id).pts[0].x
    abortMathGesture(page, tok)
    report('hist: abort herstelt parent', nearPt(byId(pK.id).pts[0], -2, -2))
    report('hist: abort herstelt dependent', nearPt(byId(M4.id).pts[0], 0, -2), `was ${midMoved}`)
  }

  // ===================== R. RENDERING + DOCUMENT =====================
  {
    // renderMathObjects mag niet crashen met construct-types
    const cv = document.createElement('canvas')
    cv.width = 400; cv.height = 300
    const ctx = cv.getContext('2d')
    const cfg = mathConfig(page)
    const view = { minX: -10, maxX: 10, minY: -10, maxY: 10 }
    let threw = false
    try {
      renderMathObjects(ctx, { x: 0, y: 0, z: 1 }, 400, 300, 1, cfg, objs(), null)
    } catch (e) { threw = true }
    report('render: geen crash', !threw)

    // hitTest + bounds voor construct-types
    const midO = objs().find((o) => o.type === 'midpoint')
    if (midO) {
      report('hit: midpoint selecteerbaar', hitTestObject(midO, midO.pts[0], 0.5) === true)
      report('bounds: midpoint bbox', (() => { const b = objectMathBounds(midO, { cfg }); return !!b && near(b.x0, b.x1) && near(b.y0, b.y1) })())
    }
    const parO = objs().find((o) => o.type === 'parLine' || o.type === 'perpLine' || o.type === 'perpBisector')
    if (parO) {
      report('hit: constructielijn selecteerbaar', hitTestObject(parO, parO.pts[0], 0.5) === true)
    }

    // .mwbd/JSON roundtrip: anchors + geoStatus overleven
    const j = app.doc.toJSON()
    const doc2 = WhiteboardDocument.fromJSON(JSON.parse(JSON.stringify(j)))
    const p2 = doc2.pages.find((p) => p.page_id === page.page_id) || doc2.pages[0]
    const objs2 = mathObjects(p2)
    const mSrc = objs().find((o) => o.type === 'midpoint')
    const mDst = objs2.find((o) => o.id === mSrc?.id)
    report('doc: anchors overleven roundtrip', !!mDst && JSON.stringify(mDst.anchors) === JSON.stringify(mSrc.anchors))
    report('doc: derived flag overleeft', mDst?.props?.derived === true)
    //oud document zonder anchors: objecten zonder anchors blijven geldig
    const legacy = objs2.filter((o) => !o.anchors || !o.anchors.length)
    report('doc: legacy objecten intact', legacy.length > 0)
    resolveDependencies(objs2)
    report('doc: resolveDependencies op geladen doc', !objs2.some((o) => o.props?.geoStatus === 'invalid-dependency' && o.type === 'point'))
  }

  // ===================== X. UX =====================
  {
    // hub bevat Constructiegeometrie-categorie met 4 items
    const anchor = document.createElement('button')
    document.body.appendChild(anchor)
    app._openMathHub(anchor)
    const pop = document.getElementById('math-pop')
    const texts = pop ? [...pop.querySelectorAll('.ins-cat, .bg-opt-label')].map((e) => e.textContent) : []
    report('ux: hub heeft Constructiegeometrie', texts.includes('Constructiegeometrie'), texts.filter((t) => t.includes('Constructie')).join('|'))
    for (const lbl of ['Middelpunt', 'Middelloodlijn', 'Evenwijdige lijn', 'Loodrechte lijn', 'Lijn door twee punten', 'Snijpunt', 'Loodrechte projectie', 'Interne bissectrice', 'Externe bissectrice', 'Snijpunt met cirkel', 'Cirkel door drie punten', 'Zwaartepunt', 'Incentrum', 'Omcentrum', 'Raaklijn in cirkelpunt', 'Raaklijnen vanuit punt']) {
      report(`ux: hub item ${lbl}`, texts.includes(lbl))
    }
    app._closeMathPopover()
    report('ux: popover sluit schoon', !document.getElementById('math-pop'))
    // geen permanente constructie-UI achtergebleven
    report('ux: geen rest-UI', !document.querySelector('.construct-toolbar, #construct-panel'))
    // construct-typen in OBJECT_TYPES correct gemarkeerd
    report('ux: OBJECT_TYPES construct flag', ['midpoint', 'perpBisector', 'parLine', 'perpLine', 'lineIntersection', 'perpFoot', 'angleBisector', 'lineCircleIntersection', 'lineThrough', 'circle3pts', 'tangentAt', 'tangentFromPoint', 'centroid', 'incenter', 'circumcenter'].every((t) => OBJECT_TYPES[t]?.construct === true))
    report('ux: INSERT_LIBRARY categorie', (await import('../src/math/objects.js')).INSERT_LIBRARY.some((c) => c.cat === 'Constructiegeometrie'))
  }

  // ===================== B. BENCHMARKS =====================
  {
    const bench = (label, nPts, nCons) => {
      const arr = []
      for (let i = 0; i < nPts; i++) arr.push({ id: `b${i}`, type: 'point', pts: [{ x: i % 50, y: (i * 7) % 50 }] })
      for (let i = 0; i < nCons; i++) {
        arr.push({
          id: `c${i}`, type: i % 2 ? 'midpoint' : 'perpBisector',
          anchors: [`b${(i * 2) % nPts}`, `b${(i * 2 + 1) % nPts}`],
          pts: [{ x: 0, y: 0 }], props: { derived: true },
        })
      }
      const t0 = performance.now()
      const rep = resolveAnchors(arr)
      const t1 = performance.now()
      const g = rep.graph
      const t2 = performance.now()
      const t3 = performance.now()
      const tOrd = topoOrder(g)
      const t4 = performance.now()
      resolveDependencies(arr)
      const t5 = performance.now()
      const rep2 = resolveAnchors(arr)
      const t6 = performance.now()
      propagateMath(rep2, [`b0`])
      const t7 = performance.now()
      const ms = (a, b) => (b - a).toFixed(1)
      console.log(`BENCH ${label}: n=${arr.length} resolveAnchors=${ms(t0, t1)}ms topo=${ms(t3, t4)}ms resolveDeps=${ms(t4, t5)}ms revalidate=${ms(t5, t6)}ms propagate=${ms(t6, t7)}ms`)
      report(`bench: ${label} (${arr.length} obj)`, t5 - t0 < 2000, `resolveDeps=${ms(t4, t5)}ms propagate=${ms(t6, t7)}ms`)
    }
    bench('100 objecten', 50, 50)
    bench('500 objecten', 250, 250)
    bench('1000 objecten', 500, 500)
    // diepe keten
    {
      const arr = [{ id: 'p0', type: 'point', pts: [{ x: 0, y: 0 }] }, { id: 'p1', type: 'point', pts: [{ x: 2, y: 0 }] }]
      for (let i = 0; i < 400; i++) {
        arr.push({ id: `d${i}`, type: 'midpoint', anchors: i === 0 ? ['p0', 'p1'] : [`d${i - 1}`, 'p1'], pts: [{ x: 0, y: 0 }], props: { derived: true } })
      }
      const t0 = performance.now(); resolveDependencies(arr); const t1 = performance.now()
      console.log(`BENCH deep-chain: n=${arr.length} resolveDeps=${(t1 - t0).toFixed(1)}ms`)
      report('bench: diepe keten (400)', t1 - t0 < 2000, `${(t1 - t0).toFixed(1)}ms`)
    }
  }

  // ===================== L. LOAD-STATE (G0-C.1) =====================
  {
    // L1: geldige constructie met verouderde geoStatus/pts → hersteld
    // bij eerste math-toegang na Page.fromJSON (echte load-codepad)
    const rawObjs = [
      { id: 'lpA', type: 'point', pts: [{ x: 0, y: 0 }] },
      { id: 'lpB', type: 'point', pts: [{ x: 4, y: 0 }] },
      { id: 'lpM', type: 'midpoint', anchors: ['lpA', 'lpB'], pts: [{ x: 99, y: 99 }], props: { derived: true, geoStatus: 'missing-parent' } },
      { id: 'lpFree', type: 'point', pts: [{ x: 7, y: 7 }] },
    ]
    const pg = Page.fromJSON({ page_id: 'pg-geo-load', page_name: 'GeoLoad', extensions: { math: { objects: rawObjs } } })
    const freeBefore = JSON.stringify(pg.extensions.math.objects.find((o) => o.id === 'lpFree'))
    const loaded = mathObjects(pg) // eerste toegang → lazy resolve
    const lm = loaded.find((o) => o.id === 'lpM')
    report('load: stale geoStatus hersteld', lm.props.geoStatus === 'valid', lm.props.geoStatus)
    report('load: stale pts herberekend', nearPt(lm.pts[0], 2, 0), JSON.stringify(lm.pts[0]))
    report('load: legacy object onaangeroerd', JSON.stringify(loaded.find((o) => o.id === 'lpFree')) === freeBefore)
    report('load: geen history-entry', (pg._uniHist?.undo.length || 0) === 0 && !(pg._mathHistory?.undo.length))

    // L2: ongeldige constructies bij load — missing/cyclus/blocked
    const pgBad = Page.fromJSON({
      page_id: 'pg-geo-bad', page_name: 'GeoBad',
      extensions: { math: { objects: [
        { id: 'lbA', type: 'point', pts: [{ x: 0, y: 0 }] },
        { id: 'lbM', type: 'midpoint', anchors: ['lbA', 'weg'], pts: [{ x: 0, y: 0 }], props: { derived: true } },
        { id: 'lbC1', type: 'midpoint', anchors: ['lbC2', 'lbA'], pts: [{ x: 0, y: 0 }], props: { derived: true } },
        { id: 'lbC2', type: 'midpoint', anchors: ['lbC1', 'lbA'], pts: [{ x: 0, y: 0 }], props: { derived: true } },
        { id: 'lbD', type: 'midpoint', anchors: ['lbC1', 'lbA'], pts: [{ x: 0, y: 0 }], props: { derived: true } },
      ] } },
    })
    const bad = mathObjects(pgBad)
    const st = (id) => bad.find((o) => o.id === id)?.props?.geoStatus
    report('load: missing-parent', st('lbM') === 'missing-parent', st('lbM'))
    report('load: cyclus cyclic', st('lbC1') === 'cyclic' && st('lbC2') === 'cyclic', `${st('lbC1')}/${st('lbC2')}`)
    report('load: blocked descendant', st('lbD') === 'blocked', st('lbD'))

    // L3: legacy-document zonder anchors → nietsanic-happens
    const pgLeg = Page.fromJSON({
      page_id: 'pg-geo-leg', page_name: 'GeoLeg',
      extensions: { math: { objects: [
        { id: 'llA', type: 'point', pts: [{ x: 1, y: 2 }] },
        { id: 'llS', type: 'segment', pts: [{ x: 0, y: 0 }, { x: 4, y: 0 }] },
      ] } },
    })
    const legBefore = JSON.stringify(pgLeg.extensions.math.objects)
    const legObjs = mathObjects(pgLeg)
    report('load: legacy doc identiek', JSON.stringify(pgLeg.extensions.math.objects) === legBefore && legObjs.length === 2)
    report('load: legacy geen geoStatus', legObjs.every((o) => !('geoStatus' in (o.props || {}))))

    // L4: clone-paden — duplicatePage én duplicateDocument resolven vers
    const doc = WhiteboardDocument.create('GeoClone')
    doc.pages.push(pg)
    const dupPg = duplicatePage(doc, pg)
    const dupM = mathObjects(dupPg).find((o) => o.id === 'lpM')
    report('load: duplicatePage resolved', dupM?.props?.geoStatus === 'valid' && nearPt(dupM.pts[0], 2, 0), dupM?.props?.geoStatus)
    const docDup = duplicateDocument(doc)
    const dpPg = docDup.pages.find((p) => mathObjects(p).some((o) => o.id === 'lpM'))
    const dpM = dpPg && mathObjects(dpPg).find((o) => o.id === 'lpM')
    report('load: duplicateDocument resolved', dpM?.props?.geoStatus === 'valid', dpM?.props?.geoStatus)

    // L5: undo/redo op geladen doc — restore-pad blijft resolven
    mutateMath(pg, (os) => { const a = os.find((x) => x.id === 'lpA'); a.pts[0].x = 8 })
    report('load: mutatie propagated', nearPt(mathObjects(pg).find((o) => o.id === 'lpM').pts[0], 6, 0))
    mathUndo(pg)
    const uM = mathObjects(pg).find((o) => o.id === 'lpM')
    report('load: undo herstelt + resolved', nearPt(uM.pts[0], 2, 0) && uM.props.geoStatus === 'valid')
    mathRedo(pg)
    report('load: redo herstelt + resolved', nearPt(mathObjects(pg).find((o) => o.id === 'lpM').pts[0], 6, 0))

    // L6: serialize→fromJSON roundtrip van geladen doc blijft valide
    const rt = Page.fromJSON(JSON.parse(JSON.stringify(pg.toJSON())))
    const rtM = mathObjects(rt).find((o) => o.id === 'lpM')
    report('load: page roundtrip resolved', rtM?.props?.geoStatus === 'valid' && nearPt(rtM.pts[0], 6, 0))
  }

  // ===================== G. DRAG GRAPH-HERGEBRUIK (G0-C.1) =====================
  {
    const page = app.active
    // twee onafhankelijke ketens: alleen de gesleepde subtree mag meebewegen
    const pX = addMath('point', [{ x: 20, y: 20 }])
    const pY = addMath('point', [{ x: 24, y: 20 }])
    const MX = addConstruct('midpoint', [pX.id, pY.id])
    const pU = addMath('point', [{ x: -20, y: -20 }])
    const pV = addMath('point', [{ x: -16, y: -20 }])
    const MV = addConstruct('midpoint', [pU.id, pV.id])
    const mvBefore = JSON.stringify(byId(MV.id).pts)

    geoGestureStats.builds = 0; geoGestureStats.propagates = 0
    const mo = app.mathOverlay
    const [sx0, sy0] = mo._toScreen(pX.pts[0])
    const r = mo.canvas.getBoundingClientRect()
    mo.setMode('select'); mo.selection.clear(); mo.selection.add(pX.id)
    ptr('pointerdown', mo.canvas, r.left + sx0, r.top + sy0)
    await sleep(10)
    // meerdere pointermoves = meerdere propagaties, één graph-build
    const path = [{ x: 20, y: 21 }, { x: 20, y: 22 }, { x: 21, y: 22 }]
    for (const t of path) {
      const [sx, sy] = mo._toScreen(t)
      ptr('pointermove', mo.canvas, r.left + sx, r.top + sy)
      await sleep(5)
    }
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
    await sleep(20)
    report('drag-proof: één graph-build per gebaar', geoGestureStats.builds === 1, `builds=${geoGestureStats.builds}`)
    report('drag-proof: propagatie per move', geoGestureStats.propagates === path.length, `propagates=${geoGestureStats.propagates} moves=${path.length}`)
    report('drag-proof: subtree herberekend', nearPt(byId(MX.id).pts[0], 22.5, 21), JSON.stringify(byId(MX.id).pts[0]))
    report('drag-proof: onafhankelijke keten ongemoeid', JSON.stringify(byId(MV.id).pts) === mvBefore)

    // vertex-drag pad óók één build
    geoGestureStats.builds = 0; geoGestureStats.propagates = 0
    await dragPointObj(pU, { x: -20, y: -18 })
    report('drag-proof: vertex-drag één build', geoGestureStats.builds === 1, `builds=${geoGestureStats.builds}`)
    report('drag-proof: vertex propagatie', geoGestureStats.propagates >= 1, `propagates=${geoGestureStats.propagates}`)
  }

  // ===================== V. INVALIDITEITSPROPAGATIE (G0-D1/B1) =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus

    // V1: child van missing-parent → BLOCKED (niet VALID op stale pts)
    const vA = addMath('point', [{ x: 0, y: 0 }])
    const vM = addConstruct('midpoint', [vA.id, 'weg-niet-bestaand'])
    const vK = addConstruct('midpoint', [vM.id, vA.id])
    report('B1: parent missing-parent', st(vM.id) === 'missing-parent', st(vM.id))
    report('B1: kind van missing-parent → blocked', st(vK.id) === 'blocked', st(vK.id))
    report('B1: blocked pts-array intact', Array.isArray(byId(vK.id).pts))

    // V2: child van degenerate-parent → BLOCKED
    const vP = addMath('point', [{ x: 10, y: 10 }])
    const vQ = addMath('point', [{ x: 14, y: 10 }])
    const vD = addConstruct('perpBisector', [vP.id, vP.id]) // samengevallen → degenerate
    const vR = addMath('point', [{ x: 12, y: 12 }])
    const vPL = addConstruct('parLine', [vD.id, vR.id]) // linedef = degenerate constructielijn
    report('B1: parent degenerate', st(vD.id) === 'degenerate', st(vD.id))
    report('B1: kind van degenerate → blocked', st(vPL.id) === 'blocked', st(vPL.id))

    // V3: child van invalid-dependency-parent → BLOCKED
    // (enkel-anker linedef → invalid-dependency; lege anchors zou
    // geen anchored object zijn en dus geen geoStatus krijgen)
    const vBad = addConstruct('perpBisector', [vA.id])
    const vBadK = addConstruct('midpoint', [vBad.id, vA.id])
    report('B1: parent invalid-dependency', st(vBad.id) === 'invalid-dependency', st(vBad.id))
    report('B1: kind van invalid-dependency → blocked', st(vBadK.id) === 'blocked', st(vBadK.id))

    // V4: multi-generatie keten — basis → A → B → C, A breken
    const cA = addMath('point', [{ x: -10, y: 0 }])
    const cB = addMath('point', [{ x: -6, y: 0 }])
    const gA = addConstruct('midpoint', [cA.id, cB.id])
    const gB = addConstruct('midpoint', [gA.id, cB.id])
    const gC = addConstruct('midpoint', [gB.id, cA.id])
    // verbreeding: tweede tak vanuit gB
    const gB2 = addConstruct('perpLine', [gA.id, gB.id, cA.id]) // linedef gA→gB, door cA
    report('B1: keten initieel valid', [gA, gB, gC, gB2].every((o) => st(o.id) === 'valid'))
    const gBPtsBefore = JSON.stringify(byId(gB.id).pts)
    mutateMath(page, (os) => { os.find((x) => x.id === gA.id).anchors = [cA.id, 'weg-2'] })
    report('B1: A missing-parent', st(gA.id) === 'missing-parent', st(gA.id))
    report('B1: B blocked', st(gB.id) === 'blocked', st(gB.id))
    report('B1: C blocked (2e generatie)', st(gC.id) === 'blocked', st(gC.id))
    report('B1: B2 blocked (vertakking)', st(gB2.id) === 'blocked', st(gB2.id))
    report('B1: blocked pts bewaard (stale ref)', JSON.stringify(byId(gB.id).pts) === gBPtsBefore)

    // V5: herstel — parent opnieuw verankeren → hele keten valid + pts vers
    mutateMath(page, (os) => { os.find((x) => x.id === gA.id).anchors = [cA.id, cB.id] })
    const expM = { x: (-10 + -6) / 2, y: 0 }
    report('B1: herstel A valid', st(gA.id) === 'valid')
    report('B1: herstel B valid', st(gB.id) === 'valid', st(gB.id))
    report('B1: herstel C valid', st(gC.id) === 'valid')
    report('B1: herstel B2 valid', st(gB2.id) === 'valid', st(gB2.id))
    report('B1: pts herberekend', nearPt(byId(gA.id).pts[0], expM.x, expM.y))

    // V6: basisobjecten zonder geoStatus blijven valide invoer
    const fSeg = addMath('segment', [{ x: 20, y: 0 }, { x: 24, y: 0 }])
    const fPt = addMath('point', [{ x: 22, y: 3 }])
    const fPar = addConstruct('parLine', [fSeg.id, fPt.id])
    report('B1: basisobjecten geen geoStatus', !('geoStatus' in (fSeg.props || {})) && !('geoStatus' in (fPt.props || {})))
    report('B1: construct op basisobjecten valid', st(fPar.id) === 'valid', st(fPar.id))
  }

  // ===================== W. HERSTEL + INCREMENTAL (G0-D1) =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus
    // segment dat we toCollapse en weer openbreken → degenerate↔valid
    const sP1 = addMath('point', [{ x: 30, y: -10 }])
    const sP2 = addMath('point', [{ x: 34, y: -10 }])
    const wSeg = addMath('segment', [sP1.pts[0], sP2.pts[0]])
    // IMPORTANT: segment-object_endpoints zijn pts[0],pts[1] — sleep
    // via OBJECT-drag verplaatst beide; we muteren pts direct
    // (zelfde als vertex-drag pad zonder pointer-events)
    const wPB = addConstruct('perpBisector', [wSeg.id])
    const wPt = addMath('point', [{ x: 32, y: -4 }])
    const wPL = addConstruct('parLine', [wPB.id, wPt.id]) // linedef=wPB, door wPt
    report('W: initieel valid', st(wPB.id) === 'valid' && st(wPL.id) === 'valid', `${st(wPB.id)}/${st(wPL.id)}`)

    // collapse: punt1 naar punt2 → segment degenerate → PB degenerate → PL blocked
    mutateMath(page, (os) => {
      const s = os.find((x) => x.id === wSeg.id); s.pts[0] = { x: sP2.pts[0].x, y: sP2.pts[0].y }
    })
    report('W: PB degenerate', st(wPB.id) === 'degenerate', st(wPB.id))
    report('W: PL blocked via propagate', st(wPL.id) === 'blocked', st(wPL.id))

    // herstel: punt1 terug → hele keten opnieuw valid
    mutateMath(page, (os) => {
      const s = os.find((x) => x.id === wSeg.id); s.pts[0] = { x: 30, y: -10 }
    })
    report('W: herstel PB valid', st(wPB.id) === 'valid', st(wPB.id))
    report('W: herstel PL valid', st(wPL.id) === 'valid', st(wPL.id))
    report('W: pts opnieuw correct', (() => {
      const p = byId(wPL.id).pts
      if (p.length !== 2) return false
      const mx = (p[0].x + p[1].x) / 2, my = (p[0].y + p[1].y) / 2
      return near(mx, 32, 1e-6) && near(my, -4, 1e-6) // gecentreerd op door-punt
    })(), JSON.stringify(byId(wPL.id).pts))
  }

  // ===================== U. RENDERING STATUS (G0-D1/B2) =====================
  {
    // fake-ctx die draw-calls negeert maar alpha/dash registreert
    const mkCtx = () => {
      const rec = { alpha: [], dash: [] }
      const store = {}
      return {
        rec,
        get: (k) => {
          if (k === 'globalAlpha') return store._ga
          if (k === 'setLineDash') return (d) => rec.dash.push(d.slice())
          return () => {}
        },
        set: (k, v) => { if (k === 'globalAlpha') { store._ga = v; rec.alpha.push(v) } store[k] = v; return true },
      }
    }
    const cfg = mathConfig(page)
    const wrapCtx = (c) => new Proxy(c, {
      get: (t, k) => (k in t ? t[k] : (typeof k === 'string' ? c.get(k) : undefined)),
      set: (t, k, v) => c.set(k, v),
    })
    // geldige midpoint vs missing-parent (met stale pts) vs blocked
    const rA = addMath('point', [{ x: 40, y: 0 }])
    const rB = addMath('point', [{ x: 44, y: 0 }])
    const rB2 = addMath('point', [{ x: 48, y: 0 }])
    const rM1 = addConstruct('midpoint', [rA.id, rB.id])             // valid
    const rM2 = addConstruct('midpoint', [rA.id, rB2.id])            // valideert, dan breken
    const rM3 = addConstruct('midpoint', [rM2.id, rB.id])            // kind → blocked
    mutateMath(page, (os) => { os.find((x) => x.id === rM2.id).anchors = [rA.id, 'weg-render'] })
    const renderOne = (o) => {
      const c = mkCtx()
      renderMathObjects(wrapCtx(c), { x: 0, y: 0, z: 1 }, 400, 300, 1, cfg, [o], null)
      return c.rec
    }
    report('rend: valid geen dash', renderOne(rM1).dash.length === 0)
    report('rend: missing-parent gedimd', (() => { const r = renderOne(rM2); return r.alpha.includes(0.4) && r.dash.length > 0 })(), JSON.stringify(renderOne(rM2).alpha))
    report('rend: blocked gedimd', (() => { const r = renderOne(rM3); return r.alpha.includes(0.4) && r.dash.length > 0 })())
    // legit object mét locked maar zonder geoStatus → locked-pad intact
    const rLock = addMath('point', [{ x: 1, y: 1 }])
    rLock.locked = true // createObject mapped extra.locked niet — direct zetten
    const rl = renderOne(rLock)
    report('rend: locked pad intact', rl.alpha.includes(0.55), JSON.stringify(rl.alpha))
    // geen crash bij render van gemengde set
    let threw = false
    try { renderMathObjects(wrapCtx(mkCtx()), { x: 0, y: 0, z: 1 }, 400, 300, 1, cfg, objs(), null) } catch (e) { threw = true }
    report('rend: gemengde set geen crash', !threw)
  }

  // ===================== Y. G0-D2 — SNIJPUNT + VOETPUNT =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus

    // ---- Y1. solver (puur) — snijpunt ----
    {
      const l1 = { id: 'yL1', type: 'segment', pts: [{ x: 0, y: 0 }, { x: 4, y: 0 }] }
      const l2 = { id: 'yL2', type: 'segment', pts: [{ x: 2, y: -2 }, { x: 2, y: 2 }] }
      const pA = { id: 'yPA', type: 'point', pts: [{ x: 0, y: 0 }] }
      const pB = { id: 'yPB', type: 'point', pts: [{ x: 4, y: 0 }] }
      const pC = { id: 'yPC', type: 'point', pts: [{ x: 2, y: -2 }] }
      const pD = { id: 'yPD', type: 'point', pts: [{ x: 2, y: 2 }] }
      const parA = { id: 'yPA1', type: 'segment', pts: [{ x: 0, y: 5 }, { x: 4, y: 5 }] }
      const parB = { id: 'yPA2', type: 'segment', pts: [{ x: 1, y: 6 }, { x: 5, y: 6 }] }
      const parC = { id: 'yPA3', type: 'segment', pts: [{ x: 1, y: 5 }, { x: 5, y: 5 }] } // collineair met parA
      const deg = { id: 'yDG', type: 'segment', pts: [{ x: 7, y: 7 }, { x: 7, y: 7 }] }
      const byM = new Map([l1, l2, pA, pB, pC, pD, parA, parB, parC, deg].map((o) => [o.id, o]))

      const cross = solveConstructObject({ type: 'lineIntersection', anchors: ['yL1', 'yL2'] }, byM)
      report('Y1: snijpunt twee segmenten', cross.ok && nearPt(cross.pts[0], 2, 0), JSON.stringify(cross.pts))
      const pp = solveConstructObject({ type: 'lineIntersection', anchors: ['yPA', 'yPB', 'yPC', 'yPD'] }, byM)
      report('Y1: snijpunt 4 punten', pp.ok && nearPt(pp.pts[0], 2, 0))
      const mix = solveConstructObject({ type: 'lineIntersection', anchors: ['yL1', 'yPC', 'yPD'] }, byM)
      report('Y1: snijpunt gemengd', mix.ok && nearPt(mix.pts[0], 2, 0))
      const mix2 = solveConstructObject({ type: 'lineIntersection', anchors: ['yPA', 'yPB', 'yL2'] }, byM)
      report('Y1: snijpunt punten+lijn', mix2.ok && nearPt(mix2.pts[0], 2, 0))
      const par = solveConstructObject({ type: 'lineIntersection', anchors: ['yL1', 'yPA2'] }, byM)
      report('Y1: parallel → degenerate', !par.ok && par.status === GEO_STATUS.DEGENERATE, par.status)
      const coinc = solveConstructObject({ type: 'lineIntersection', anchors: ['yPA1', 'yPA3'] }, byM)
      report('Y1: samenvallend → degenerate', !coinc.ok && coinc.status === GEO_STATUS.DEGENERATE, coinc.status)
      const dgn = solveConstructObject({ type: 'lineIntersection', anchors: ['yL1', 'yDG'] }, byM)
      report('Y1: gedegenereerde lijn → degenerate', !dgn.ok && dgn.status === GEO_STATUS.DEGENERATE, dgn.status)
      const miss = solveConstructObject({ type: 'lineIntersection', anchors: ['yL1', 'weg'] }, byM)
      report('Y1: missing parent', !miss.ok && miss.status === GEO_STATUS.MISSING_PARENT, miss.status)
      const inv = solveConstructObject({ type: 'lineIntersection', anchors: ['yL1', 'yPA'] }, byM)
      report('Y1: ongeldige split → invalid-dependency', !inv.ok && inv.status === GEO_STATUS.INVALID_DEPENDENCY, inv.status)
      // afhankelijke linedef: parLine alssnijpunt-parent
      const plObj = { id: 'yPL', type: 'parLine', pts: [{ x: -10, y: 3 }, { x: 10, y: 3 }] }
      const byM2 = new Map([...byM.values(), plObj].map((o) => [o.id, o]))
      const dep = solveConstructObject({ type: 'lineIntersection', anchors: ['yPL', 'yL2'] }, byM2)
      report('Y1: snijpunt met constructielijn', dep.ok && nearPt(dep.pts[0], 2, 3), JSON.stringify(dep.pts))
    }

    // ---- Y2. solver (puur) — voetpunt ----
    {
      const fP = { id: 'yFP', type: 'point', pts: [{ x: 1, y: 2 }] }
      const l1 = { id: 'yFL1', type: 'segment', pts: [{ x: 0, y: 0 }, { x: 4, y: 0 }] }
      const pA = { id: 'yFPA', type: 'point', pts: [{ x: 0, y: 0 }] }
      const pB = { id: 'yFPB', type: 'point', pts: [{ x: 4, y: 0 }] }
      const onL = { id: 'yFON', type: 'point', pts: [{ x: 2, y: 0 }] }
      const deg = { id: 'yFDG', type: 'segment', pts: [{ x: 9, y: 9 }, { x: 9, y: 9 }] }
      const byM = new Map([fP, l1, pA, pB, onL, deg].map((o) => [o.id, o]))

      const foot = solveConstructObject({ type: 'perpFoot', anchors: ['yFP', 'yFL1'] }, byM)
      report('Y2: voetpunt basis', foot.ok && nearPt(foot.pts[0], 1, 0), JSON.stringify(foot.pts))
      const footPP = solveConstructObject({ type: 'perpFoot', anchors: ['yFP', 'yFPA', 'yFPB'] }, byM)
      report('Y2: voetpunt via punten', footPP.ok && nearPt(footPP.pts[0], 1, 0))
      const footOn = solveConstructObject({ type: 'perpFoot', anchors: ['yFON', 'yFL1'] }, byM)
      report('Y2: punt op lijn → foot=punt', footOn.ok && nearPt(footOn.pts[0], 2, 0))
      const footDeg = solveConstructObject({ type: 'perpFoot', anchors: ['yFP', 'yFDG'] }, byM)
      report('Y2: gedegenereerde lijn → degenerate', !footDeg.ok && footDeg.status === GEO_STATUS.DEGENERATE, footDeg.status)
      const footOrd = solveConstructObject({ type: 'perpFoot', anchors: ['yFL1', 'yFP'] }, byM)
      report('Y2: omgekeerde anchor-volgorde → invalid', !footOrd.ok && footOrd.status === GEO_STATUS.INVALID_DEPENDENCY, footOrd.status)
      const footMiss = solveConstructObject({ type: 'perpFoot', anchors: ['yFP', 'weg'] }, byM)
      report('Y2: missing parent', !footMiss.ok && footMiss.status === GEO_STATUS.MISSING_PARENT, footMiss.status)
      // constructielijn als linedef
      const pbObj = { id: 'yFPB2', type: 'perpBisector', pts: [{ x: -10, y: 1 }, { x: 10, y: 1 }] }
      const byM2 = new Map([...byM.values(), pbObj].map((o) => [o.id, o]))
      const footC = solveConstructObject({ type: 'perpFoot', anchors: ['yFP', 'yFPB2'] }, byM2)
      report('Y2: voetpunt op constructielijn', footC.ok && nearPt(footC.pts[0], 1, 1), JSON.stringify(footC.pts))
    }

    // ---- Y3. interactie (echte kliks-paden) ----
    {
      // eigen regio om botsingen met eerdere testobjecten te vermijden
      const jS1 = addMath('segment', [{ x: 60, y: -12 }, { x: 64, y: -12 }])   // horizontaal y=-12
      const jS2 = addMath('segment', [{ x: 62, y: -14 }, { x: 62, y: -8 }])    // verticaal x=62
      const jH1 = addMath('segment', [{ x: 60, y: -6 }, { x: 64, y: -6 }])     // parallel y=-6
      const jH2 = addMath('segment', [{ x: 60, y: -5 }, { x: 64, y: -5 }])     // parallel y=-5
      const jP1 = addMath('point', [{ x: 66, y: -10 }])
      const jP2 = addMath('point', [{ x: 66, y: -8 }])
      const jP3 = addMath('point', [{ x: 68, y: -12 }])
      const jP4 = addMath('point', [{ x: 70, y: -12 }])

      // snijpunt via twee segment-kliks — jS1 op (61,-12) klikken:
      // (62,-12) is óók op jS2 (de lijnen snijden daar) en zou de
      // topmost jS2 raken i.p.v. jS1
      mo.armConstruct('lineIntersection')
      await clickMath({ x: 61, y: -12 }) // jS1 (niet op het snijpunt)
      await clickMath({ x: 62, y: -11 }) // jS2 midden
      const jIx = objs().filter((o) => o.type === 'lineIntersection').pop()
      report('Y3: snijpunt gecreëerd', !!jIx && jIx.anchors?.length === 2, JSON.stringify(jIx?.anchors))
      report('Y3: snijpunt pt correct', jIx && nearPt(jIx.pts[0], 62, -12), JSON.stringify(jIx?.pts))
      report('Y3: snijpunt derived+valid', jIx?.props?.derived === true && jIx?.props?.geoStatus === 'valid')
      madeIds.add(jIx?.id)

      // parallel-afwijzing: object NIET aangemaakt, armed blijft,
      // eerste linedef behouden → retry met snijdende lijn
      mo.armConstruct('lineIntersection')
      await clickMath({ x: 62, y: -6 })  // jH1
      await clickMath({ x: 62, y: -5 })  // jH2 — parallel → reject
      report('Y3: parallel geen object', mo.mode === 'insert' && mo.armed?.construct === true &&
        !objs().some((o) => o.type === 'lineIntersection' && o.anchors?.includes(jH2.id)))
      report('Y3: parallel hint', /snijden/.test(mo.armed?.hint || ''), mo.armed?.hint)
      report('Y3: eerste linedef behouden', mo.armed?.anchors?.length === 1 && mo.armed.anchors[0] === jH1.id, JSON.stringify(mo.armed?.anchors))
      await clickMath({ x: 62, y: -11 }) // jS2 → snijdt jH1 in (62,-6)
      const jIx2 = objs().filter((o) => o.type === 'lineIntersection' && o.anchors?.includes(jH1.id)).pop()
      report('Y3: retry snijpunt gecreëerd', !!jIx2 && nearPt(jIx2.pts[0], 62, -6), JSON.stringify(jIx2?.pts))
      report('Y3: retry anchors correct', jIx2?.anchors?.length === 2 && jIx2.anchors[0] === jH1.id && jIx2.anchors[1] === jS2.id, JSON.stringify(jIx2?.anchors))
      madeIds.add(jIx2?.id)

      // snijpunt via twee puntenparen (UI)
      mo.armConstruct('lineIntersection')
      await clickMath(jP3.pts[0]); await clickMath(jP4.pts[0]) // linedef1: y=-12
      await clickMath({ x: 66, y: -10 })                    // linedef2 pt1?? neen — punt is line-kind-niet
      // punt-kliks above is een POINT → linedef2 pt1; nog één punt nodig
      const jP5 = addMath('point', [{ x: 66, y: -14 }])
      await clickMath(jP5.pts[0])                           // linedef2 pt2 → x=66
      const jIx3 = objs().filter((o) => o.type === 'lineIntersection' && o.anchors?.includes(jP3.id)).pop()
      report('Y3: snijpunt via 4 punten', !!jIx3 && jIx3.anchors?.length === 4 && nearPt(jIx3.pts[0], 66, -12), JSON.stringify(jIx3?.pts))
      madeIds.add(jIx3?.id); madeIds.add(jP5?.id)

      // voetpunt via UI: punt → segment
      mo.armConstruct('perpFoot')
      await clickMath(jP1.pts[0])      // (66,-10)
      await clickMath({ x: 61, y: -12 }) // jS1 (niet op snijpunt-met-jS2) → foot (66,-12)
      const jF = objs().filter((o) => o.type === 'perpFoot').pop()
      report('Y3: voetpunt gecreëerd', !!jF && jF.anchors?.length === 2 && jF.anchors[0] === jP1.id && jF.anchors[1] === jS1.id, JSON.stringify(jF?.anchors))
      report('Y3: voetpunt pt correct', jF && nearPt(jF.pts[0], 66, -12), JSON.stringify(jF?.pts))
      madeIds.add(jF?.id)

      // voetpunt via UI: punt → twee punten (linedef)
      mo.armConstruct('perpFoot')
      await clickMath(jP2.pts[0])      // (66,-8) — het punt
      await clickMath(jP3.pts[0])      // linedef pt1 (68,-12)
      await clickMath(jP4.pts[0])      // linedef pt2 (70,-12) → lijn y=-12
      const jF2 = objs().filter((o) => o.type === 'perpFoot' && o.anchors?.includes(jP2.id)).pop()
      report('Y3: voetpunt via punten', !!jF2 && jF2.anchors?.length === 3 && nearPt(jF2.pts[0], 66, -12), JSON.stringify(jF2?.pts))
      madeIds.add(jF2?.id)

      // Escape annuleert snijpunt-constructie
      mo.armConstruct('lineIntersection')
      await clickMath({ x: 62, y: -12 })
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      report('Y3: Escape annuleert snijpunt', mo.mode === 'none')
    }

    // ---- Y4. dependency-ketens ----
    {
      // Scenario A: basislijnen → snijpunt → midpoint → parLine
      const kS1 = addMath('segment', [{ x: -30, y: 0 }, { x: -26, y: 0 }])
      const kS2 = addMath('segment', [{ x: -28, y: -2 }, { x: -28, y: 2 }])
      const kIx = addConstruct('lineIntersection', [kS1.id, kS2.id]) // (-28,0)
      const kPt = addMath('point', [{ x: -24, y: 0 }])
      const kMid = addConstruct('midpoint', [kIx.id, kPt.id])         // (-26,0)
      const kT = addMath('point', [{ x: -20, y: 4 }])
      const kPar = addConstruct('parLine', [kIx.id, kMid.id, kT.id])  // linedef kIx→kMid, door kT
      report('Y4A: keten initieel valid', [kIx, kMid, kPar].every((o) => st(o.id) === 'valid'), [kIx, kMid, kPar].map(st).join('/'))
      report('Y4A: snijpunt pt', nearPt(byId(kIx.id).pts[0], -28, 0))
      // verplaats kS2: helling verandert → snijpunt + descendants mee
      mutateMath(page, (os) => {
        const s = os.find((x) => x.id === kS2.id); s.pts[1] = { x: -27, y: 2 }
      })
      // kS2: (-28,-2)→(-27,2): y=0 bij t=0.5 → x=-27.5
      report('Y4A: snijpunt herberekend', nearPt(byId(kIx.id).pts[0], -27.5, 0, 1e-6), JSON.stringify(byId(kIx.id).pts[0]))
      report('Y4A: midpoint volgde', nearPt(byId(kMid.id).pts[0], -25.75, 0, 1e-6), JSON.stringify(byId(kMid.id).pts[0]))
      report('Y4A: parLine nog valid', st(kPar.id) === 'valid', st(kPar.id))
      // snijpunt als punt-anker in linedef werkt (kIx→kMid was linedef)

      // Scenario B: punt + lijn → voetpunt → midpoint
      const fSeg = addMath('segment', [{ x: 30, y: 0 }, { x: 34, y: 0 }])
      const fPt = addMath('point', [{ x: 32, y: 3 }])
      const fFoot = addConstruct('perpFoot', [fPt.id, fSeg.id]) // (32,0)
      const fMid = addConstruct('midpoint', [fFoot.id, fPt.id]) // (32,1.5)
      report('Y4B: voetketen initieel', st(fFoot.id) === 'valid' && st(fMid.id) === 'valid' && nearPt(byId(fFoot.id).pts[0], 32, 0))
      mutateMath(page, (os) => { const p = os.find((x) => x.id === fPt.id); p.pts[0] = { x: 34, y: 3 } })
      report('Y4B: voetpunt volgt punt', nearPt(byId(fFoot.id).pts[0], 34, 0), JSON.stringify(byId(fFoot.id).pts[0]))
      report('Y4B: midpoint volgde', nearPt(byId(fMid.id).pts[0], 34, 1.5), JSON.stringify(byId(fMid.id).pts[0]))
      // lijn draaien: segment wordt verticaal x=30
      mutateMath(page, (os) => { const s = os.find((x) => x.id === fSeg.id); s.pts[1] = { x: 30, y: 4 } })
      report('Y4B: voetpunt op gedraaide lijn', nearPt(byId(fFoot.id).pts[0], 30, 3), JSON.stringify(byId(fFoot.id).pts[0]))
      report('Y4B: midpoint opnieuw', nearPt(byId(fMid.id).pts[0], 32, 3, 1e-6), JSON.stringify(byId(fMid.id).pts[0]))

      // Scenario C: invaliditeit — collapse linedef → snijpunt degenerate → kind blocked → herstel
      const iS1 = addMath('segment', [{ x: -40, y: 0 }, { x: -36, y: 0 }])
      const iS2 = addMath('segment', [{ x: -38, y: -2 }, { x: -38, y: 2 }])
      const iX = addConstruct('lineIntersection', [iS1.id, iS2.id])
      const iPt = addMath('point', [{ x: -34, y: 0 }])
      const iKid = addConstruct('midpoint', [iX.id, iPt.id])
      const iKid2 = addConstruct('perpFoot', [iPt.id, iS1.id]) // sibling tak
      report('Y4C: initieel valid', st(iX.id) === 'valid' && st(iKid.id) === 'valid' && st(iKid2.id) === 'valid')
      mutateMath(page, (os) => {
        const s = os.find((x) => x.id === iS2.id); s.pts[1] = { x: -38, y: -2 } // = pts[0]
      })
      report('Y4C: snijpunt degenerate', st(iX.id) === 'degenerate', st(iX.id))
      report('Y4C: kind blocked', st(iKid.id) === 'blocked', st(iKid.id))
      report('Y4C: sibling valid (onafhankelijk)', st(iKid2.id) === 'valid', st(iKid2.id))
      mutateMath(page, (os) => {
        const s = os.find((x) => x.id === iS2.id); s.pts[1] = { x: -38, y: 2 }
      })
      report('Y4C: herstel snijpunt', st(iX.id) === 'valid' && nearPt(byId(iX.id).pts[0], -38, 0), st(iX.id))
      report('Y4C: herstel kind', st(iKid.id) === 'valid' && nearPt(byId(iKid.id).pts[0], -36, 0, 1e-6), JSON.stringify(byId(iKid.id).pts[0]))

      // Scenario D: vertakkingen — twee kids op hetzelfde snijpunt
      const bS1 = addMath('segment', [{ x: 40, y: 10 }, { x: 44, y: 10 }])
      const bS2 = addMath('segment', [{ x: 42, y: 8 }, { x: 42, y: 12 }])
      const bX = addConstruct('lineIntersection', [bS1.id, bS2.id]) // (42,10)
      const bP1 = addMath('point', [{ x: 40, y: 12 }])
      const bP2 = addMath('point', [{ x: 44, y: 12 }])
      const bM1 = addConstruct('midpoint', [bX.id, bP1.id]) // (41,11)
      const bM2 = addConstruct('midpoint', [bX.id, bP2.id]) // (43,11)
      report('Y4D: beide takken valid', st(bM1.id) === 'valid' && st(bM2.id) === 'valid')
      mutateMath(page, (os) => { const s = os.find((x) => x.id === bS1.id); s.pts[0] = { x: 40, y: 12 } })
      // bS1 nu (40,12)-(44,10): snijpt x=42 → y = 12 + (42-40)*(10-12)/(44-40) = 12-1 = 11 → (42,11)
      report('Y4D: tak1 volgde', nearPt(byId(bM1.id).pts[0], 41, 11.5, 1e-6), JSON.stringify(byId(bM1.id).pts[0]))
      report('Y4D: tak2 volgde', nearPt(byId(bM2.id).pts[0], 43, 11.5, 1e-6), JSON.stringify(byId(bM2.id).pts[0]))
    }

    // ---- Y5. history + duplicatie + load ----
    {
      const hS1 = addMath('segment', [{ x: -50, y: 20 }, { x: -46, y: 20 }])
      const hS2 = addMath('segment', [{ x: -48, y: 18 }, { x: -48, y: 22 }])
      const nBefore = objs().length
      const hIx = addConstruct('lineIntersection', [hS1.id, hS2.id])
      report('Y5: create + 1 history-pad', objs().length === nBefore + 1 && st(hIx.id) === 'valid')
      mathUndo(page)
      report('Y5: undo verwijdert snijpunt', !byId(hIx.id) || objs().every((o) => o.id !== hIx.id))
      mathRedo(page)
      const hIx2 = objs().find((o) => o.type === 'lineIntersection' && o.anchors?.includes(hS1.id))
      report('Y5: redo herstelt + resolved', !!hIx2 && hIx2.props.geoStatus === 'valid' && nearPt(hIx2.pts[0], -48, 20), JSON.stringify(hIx2?.pts))
      // dupliceren van keten (JSON-clone + nieuwe id)
      const hF = addMath('point', [{ x: -44, y: 22 }])
      const hFoot = addConstruct('perpFoot', [hF.id, hS1.id]) // (-44,20)
      const clone = JSON.parse(JSON.stringify(byId(hFoot.id)))
      clone.id = 'mclone_y5'
      mutateMath(page, (os) => os.push(clone))
      const cl = byId('mclone_y5')
      report('Y5: dupvoet resolved', cl?.props?.geoStatus === 'valid' && nearPt(cl.pts[0], -44, 20), JSON.stringify(cl?.pts))
      mutateMath(page, (os) => { const i = os.findIndex((x) => x.id === 'mclone_y5'); if (i >= 0) os.splice(i, 1) })

      // load: Page.fromJSON met nieuwe types → lazy resolve
      const pgD2 = Page.fromJSON({
        page_id: 'pg-d2', page_name: 'D2',
        extensions: { math: { objects: [
          { id: 'd2s1', type: 'segment', pts: [{ x: 0, y: 0 }, { x: 4, y: 0 }] },
          { id: 'd2s2', type: 'segment', pts: [{ x: 2, y: -2 }, { x: 2, y: 2 }] },
          { id: 'd2p', type: 'point', pts: [{ x: 1, y: 3 }] },
          { id: 'd2x', type: 'lineIntersection', anchors: ['d2s1', 'd2s2'], pts: [{ x: 9, y: 9 }], props: { derived: true } },
          { id: 'd2f', type: 'perpFoot', anchors: ['d2p', 'd2s1'], pts: [{ x: 9, y: 9 }], props: { derived: true } },
          { id: 'd2m', type: 'midpoint', anchors: ['d2x', 'd2f'], pts: [{ x: 9, y: 9 }], props: { derived: true } },
        ] } },
      })
      const d2o = mathObjects(pgD2)
      const d2st = (id) => d2o.find((o) => o.id === id)?.props?.geoStatus
      report('Y5: load snijpunt resolved', d2st('d2x') === 'valid' && nearPt(d2o.find((o) => o.id === 'd2x').pts[0], 2, 0), d2st('d2x'))
      report('Y5: load voetpunt resolved', d2st('d2f') === 'valid' && nearPt(d2o.find((o) => o.id === 'd2f').pts[0], 1, 0), d2st('d2f'))
      report('Y5: load keten midpoint', d2st('d2m') === 'valid' && nearPt(d2o.find((o) => o.id === 'd2m').pts[0], 1.5, 0), JSON.stringify(d2o.find((o) => o.id === 'd2m')?.pts))
    }

    // ---- Y6. render + hit + bounds ----
    {
      const yIx = objs().find((o) => o.type === 'lineIntersection')
      const yFt = objs().find((o) => o.type === 'perpFoot')
      report('Y6: snijpunt hit-test', !!yIx && hitTestObject(yIx, yIx.pts[0], 0.5) === true)
      report('Y6: voetpunt hit-test', !!yFt && hitTestObject(yFt, yFt.pts[0], 0.5) === true)
      report('Y6: snijpunt bounds', (() => { const b = objectMathBounds(yIx, { cfg: mathConfig(page) }); return !!b && near(b.x0, b.x1) && near(b.y0, b.y1) })())
      // ongeldige snijpunt (degenerate) → gedimde render
      const dS1 = addMath('segment', [{ x: 70, y: 0 }, { x: 74, y: 0 }])
      const dS2 = addMath('segment', [{ x: 71, y: 1 }, { x: 75, y: 1 }]) // parallel
      const dIx = addConstruct('lineIntersection', [dS1.id, dS2.id])
      report('Y6: parallel snijpunt degenerate', st(dIx.id) === 'degenerate', st(dIx.id))
      const cv = document.createElement('canvas'); cv.width = 400; cv.height = 300
      let threw = false
      try { renderMathObjects(cv.getContext('2d'), { x: 0, y: 0, z: 1 }, 400, 300, 1, mathConfig(page), [dIx], null) } catch (e) { threw = true }
      report('Y6: degenerate render geen crash', !threw)
    }
  }

  // ===================== Z. G0-D3 — HOEKBISSECTRICE =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus
    // helper: linie-hoek tussen twee gerichte vectoren (rad)
    const vAng = (u, v) => Math.atan2(u.x * v.y - u.y * v.x, u.x * v.x + u.y * v.y)

    // ---- Z1. solver (puur) ----
    {
      const V = { id: 'zV', type: 'point', pts: [{ x: 0, y: 0 }] }
      // 90°-hoek: A=(4,0), B=(0,4) → interne bissectrice y=x
      const A90 = { id: 'zA90', type: 'point', pts: [{ x: 4, y: 0 }] }
      const B90 = { id: 'zB90', type: 'point', pts: [{ x: 0, y: 4 }] }
      const byM = new Map([V, A90, B90].map((o) => [o.id, o]))
      const i90 = solveConstructObject({ type: 'angleBisector', anchors: ['zA90', 'zV', 'zB90'] }, byM)
      report('Z1: intern 90° valid', i90.ok && i90.pts.length === 2, i90.status || JSON.stringify(i90.pts))
      // direction must equal (1,1)/√2 — check via midpoint=V en direction
      const dI = i90.ok ? dirOf(i90.pts[0], i90.pts[1]) : null
      const midI = i90.ok ? { x: (i90.pts[0].x + i90.pts[1].x) / 2, y: (i90.pts[0].y + i90.pts[1].y) / 2 } : null
      report('Z1: intern 90° door V + richting y=x', i90.ok && nearPt(midI, 0, 0, 1e-9) && near(dI.x, dI.y, 1e-9) && dI.x > 0, JSON.stringify(i90.pts))
      // externe: u−v = (1,0)−(0,1) = (1,−1) → richting (1,−1)
      const e90 = solveConstructObject({ type: 'angleBisector', anchors: ['zA90', 'zV', 'zB90'], props: { branch: 'external' } }, byM)
      const dE = e90.ok ? dirOf(e90.pts[0], e90.pts[1]) : null
      report('Z1: extern 90° (1,−1)', e90.ok && dE && near(dE.x, -dE.y, 1e-9) && dE.x > 0, JSON.stringify(e90.pts))
      report('Z1: intern ⊥ extern', i90.ok && e90.ok && near(dot(dI, dE), 0, 1e-6))
      // swap-invariantie als lijn: [B,V,A] → zelfde oneindige lijn
      const i90s = solveConstructObject({ type: 'angleBisector', anchors: ['zB90', 'zV', 'zA90'] }, byM)
      const e90s = solveConstructObject({ type: 'angleBisector', anchors: ['zB90', 'zV', 'zA90'], props: { branch: 'external' } }, byM)
      const lineSame = (p, q) => {
        const dp = dirOf(p.pts[0], p.pts[1]), dq = dirOf(q.pts[0], q.pts[1])
        return Math.abs(dp.x * dq.y - dp.y * dq.x) < 1e-9 * len(dp) * len(dq)
      }
      report('Z1: swap intern zelfde lijn', i90s.ok && lineSame(i90, i90s))
      report('Z1: swap extern zelfde lijn', e90s.ok && lineSame(e90, e90s))
      // 30° en 120° — willekeurige oriëntatie
      const mkPt = (deg) => ({ x: Math.cos(deg * Math.PI / 180), y: Math.sin(deg * Math.PI / 180) })
      const A30 = { id: 'zA30', type: 'point', pts: [mkPt(0)] }
      const B30 = { id: 'zB30', type: 'point', pts: [mkPt(30)] }
      const byM30 = new Map([V, A30, B30].map((o) => [o.id, o]))
      const i30 = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV', 'zB30'] }, byM30)
      const d30 = i30.ok ? dirOf(i30.pts[0], i30.pts[1]) : null
      // |vAng| = 15° = θ/2 (θ=30°); richting kan negatief georiënteerd zijn
      report('Z1: intern 30° → 15°', i30.ok && near(Math.abs(vAng(d30, { x: 1, y: 0 })), 15 * Math.PI / 180, 1e-9), d30 && vAng(d30, { x: 1, y: 0 }))
      const B120 = { id: 'zB120', type: 'point', pts: [mkPt(120)] }
      const byM120 = new Map([V, A30, B120].map((o) => [o.id, o]))
      const i120 = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV', 'zB120'] }, byM120)
      const d120 = i120.ok ? dirOf(i120.pts[0], i120.pts[1]) : null
      report('Z1: intern 120° → 60°', i120.ok && near(Math.abs(vAng(d120, { x: 1, y: 0 })), 60 * Math.PI / 180, 1e-9), d120 && vAng(d120, { x: 1, y: 0 }))
      const e120 = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV', 'zB120'], props: { branch: 'external' } }, byM120)
      const dE120 = e120.ok ? dirOf(e120.pts[0], e120.pts[1]) : null
      // externe staat loodrecht op interne (zelfde len=20 → dot≈0)
      report('Z1: extern 120° ⊥ intern', e120.ok && i120.ok && near(dot(d120, dE120), 0, 1e-6), JSON.stringify([d120, dE120]))
      // collineair: θ=0 en θ=180 → beide takken DEGENERATE
      const B0 = { id: 'zB0', type: 'point', pts: [{ x: 2, y: 0 }] }   // zelfde straal
      const B180 = { id: 'zB180', type: 'point', pts: [{ x: -1, y: 0 }] } // tegen(over)gestelde
      const byMCol = new Map([V, A30, B0, B180].map((o) => [o.id, o]))
      const c0i = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV', 'zB0'] }, byMCol)
      const c0e = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV', 'zB0'], props: { branch: 'external' } }, byMCol)
      const c180i = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV', 'zB180'] }, byMCol)
      const c180e = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV', 'zB180'], props: { branch: 'external' } }, byMCol)
      report('Z1: θ=0 intern degenerate', !c0i.ok && c0i.status === GEO_STATUS.DEGENERATE, c0i.status)
      report('Z1: θ=0 extern degenerate', !c0e.ok && c0e.status === GEO_STATUS.DEGENERATE, c0e.status)
      report('Z1: θ=180 intern degenerate', !c180i.ok && c180i.status === GEO_STATUS.DEGENERATE, c180i.status)
      report('Z1: θ=180 extern degenerate', !c180e.ok && c180e.status === GEO_STATUS.DEGENERATE, c180e.status)
      // bijna-collineair maar geldig: θ=179.9°
      const B179 = { id: 'zB179', type: 'point', pts: [{ x: Math.cos(179.9 * Math.PI / 180), y: Math.sin(179.9 * Math.PI / 180) }] }
      const byM179 = new Map([V, A30, B179].map((o) => [o.id, o]))
      const n179 = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV', 'zB179'] }, byM179)
      report('Z1: θ=179.9° intern valid', n179.ok, n179.status)
      const B001 = { id: 'zB001', type: 'point', pts: [{ x: Math.cos(0.1 * Math.PI / 180), y: Math.sin(0.1 * Math.PI / 180) }] }
      const byM001 = new Map([V, A30, B001].map((o) => [o.id, o]))
      const n001 = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV', 'zB001'], props: { branch: 'external' } }, byM001)
      report('Z1: θ=0.1° extern valid', n001.ok, n001.status)
      // samenvallende punten / korte armen
      const V2 = { id: 'zV2', type: 'point', pts: [{ x: 5, y: 5 }] }
      const dup = solveConstructObject({ type: 'angleBisector', anchors: ['zA90', 'zV', 'zV'] }, byM)
      // micro-arm: A ~1e-12 van V → directionOf faalt (< GEO_EPS)
      const zTiny = { id: 'zTiny', type: 'point', pts: [{ x: 5 + 1e-12, y: 5 }] }
      const short = solveConstructObject({ type: 'angleBisector', anchors: ['zTiny', 'zV2', 'zA30'] }, new Map([V2, zTiny, A30].map((o) => [o.id, o])))
      report('Z1: V=B samengevallen → degenerate', !dup.ok && dup.status === GEO_STATUS.DEGENERATE, dup.status)
      report('Z1: micro-arm → degenerate', !short.ok && short.status === GEO_STATUS.DEGENERATE, short.status)
      // anchors: fout aantal / ongeldige types / missing
      const two = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV'] }, byM)
      const four = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV', 'zB30', 'zA30'] }, byM30)
      const seg = { id: 'zSeg', type: 'segment', pts: [{ x: 0, y: 0 }, { x: 1, y: 0 }] }
      const byMSeg = new Map([V, A30, seg].map((o) => [o.id, o]))
      const segA = solveConstructObject({ type: 'angleBisector', anchors: ['zSeg', 'zV', 'zB30'] }, byMSeg)
      const miss = solveConstructObject({ type: 'angleBisector', anchors: ['zA30', 'zV', 'weg'] }, byM)
      report('Z1: 2 anchors → invalid-dependency', !two.ok && two.status === GEO_STATUS.INVALID_DEPENDENCY)
      report('Z1: 4 anchors → invalid-dependency', !four.ok && four.status === GEO_STATUS.INVALID_DEPENDENCY)
      report('Z1: segment-anker → invalid-dependency', !segA.ok && segA.status === GEO_STATUS.INVALID_DEPENDENCY, segA.status)
      report('Z1: missing parent', !miss.ok && miss.status === GEO_STATUS.MISSING_PARENT, miss.status)
      // branch-default: geen props → internal; ongeldige branch → internal
      const defB = solveConstructObject({ type: 'angleBisector', anchors: ['zA90', 'zV', 'zB90'] }, byM)
      const bogus = solveConstructObject({ type: 'angleBisector', anchors: ['zA90', 'zV', 'zB90'], props: { branch: 'bogus' } }, byM)
      const dBog = bogus.ok ? dirOf(bogus.pts[0], bogus.pts[1]) : null
      report('Z1: default branch = internal', bogus.ok && dBog && near(dBog.x, dBog.y, 1e-9), JSON.stringify(dBog))
      report('Z1: ongeldige branch-waarde → internal', defB.ok && bogus.ok && near(defB.pts[0].x, bogus.pts[0].x, 1e-9))
    }

    // ---- Z2. dependencies (echte objecten) ----
    {
      // eigen regio: V=(86,26), A=(82,22), B=(90,22) → symmetrische
      // 90°-achtige hoek; interne bissectrice = verticale lijn x=86
      const bA = addMath('point', [{ x: 82, y: 22 }])
      const bV = addMath('point', [{ x: 86, y: 26 }])
      const bB = addMath('point', [{ x: 90, y: 22 }])
      const bI = addConstruct('angleBisector', [bA.id, bV.id, bB.id])
      const bE = addConstruct('angleBisector', [bA.id, bV.id, bB.id], ) // internal default
      // externe via mutateMath props
      mutateMath(page, (os) => { os.find((x) => x.id === bE.id).props.branch = 'external' })
      report('Z2: interne bissectrice valid', st(bI.id) === 'valid', st(bI.id))
      report('Z2: externe bissectrice valid', st(bE.id) === 'valid', st(bE.id))
      // interne: gtk x=86 (A en B symmetrisch om V → bisector verticaal)
      const dI2 = dirOf(byId(bI.id).pts[0], byId(bI.id).pts[1])
      const midI2 = { x: (byId(bI.id).pts[0].x + byId(bI.id).pts[1].x) / 2, y: (byId(bI.id).pts[0].y + byId(bI.id).pts[1].y) / 2 }
      report('Z2: interne door V + verticaal', nearPt(midI2, 86, 26, 1e-6) && near(dI2.x, 0, 1e-6), JSON.stringify(byId(bI.id).pts))
      const dE2 = dirOf(byId(bE.id).pts[0], byId(bE.id).pts[1])
      report('Z2: externe horizontaal', near(dE2.y, 0, 1e-6) && nearPt({ x: (byId(bE.id).pts[0].x + byId(bE.id).pts[1].x) / 2, y: (byId(bE.id).pts[0].y + byId(bE.id).pts[1].y) / 2 }, 86, 26, 1e-6), JSON.stringify(byId(bE.id).pts))
      report('Z2: branch prop opgeslagen', byId(bE.id).props.branch === 'external' && !('branch' in (byId(bI.id).props || {})), JSON.stringify(byId(bE.id).props))

      // bissectrice als linedef voor parLine + lineIntersection + midpoint-keten
      const tPt = addMath('point', [{ x: 80, y: 30 }])
      const bPar = addConstruct('parLine', [bI.id, tPt.id]) // parallel aan x=86 → verticaal door (80,30)
      const xSeg = addMath('segment', [{ x: 84, y: 20 }, { x: 88, y: 20 }])
      const bIx = addConstruct('lineIntersection', [bI.id, xSeg.id]) // snijpt x=86 met y=20 → (86,20)
      const bMid = addConstruct('midpoint', [bIx.id, tPt.id])
      report('Z2: bisector→parLine valid', st(bPar.id) === 'valid', st(bPar.id))
      report('Z2: bisector→snijpunt correct', st(bIx.id) === 'valid' && nearPt(byId(bIx.id).pts[0], 86, 20, 1e-6), JSON.stringify(byId(bIx.id).pts))
      report('Z2: snijpunt→midpoint keten', st(bMid.id) === 'valid', st(bMid.id))

      // invaliditeit: sleep B naar de armed A-lijn (collineair) → degenerate
      mutateMath(page, (os) => { const p = os.find((x) => x.id === bB.id); p.pts[0] = { x: 78, y: 30 } })
      // V(86,26): arm→A(82,22) richt (-4,-4); arm→B(78,30) richt (-8,4) —
      // niet collineair; kies echte collineaire mutatie: B op straal V→A
      mutateMath(page, (os) => { const p = os.find((x) => x.id === bB.id); p.pts[0] = { x: 90, y: 30 } })
      // V→B = (4,4); V→A = (-4,-4) → antiparallel → θ=180 → degenerate
      report('Z2: collineair → degenerate', st(bI.id) === 'degenerate' && st(bE.id) === 'degenerate', `${st(bI.id)}/${st(bE.id)}`)
      report('Z2: descendants blocked', st(bPar.id) === 'blocked' && st(bIx.id) === 'blocked' && st(bMid.id) === 'blocked', `${st(bPar.id)}/${st(bIx.id)}/${st(bMid.id)}`)
      // herstel
      mutateMath(page, (os) => { const p = os.find((x) => x.id === bB.id); p.pts[0] = { x: 90, y: 22 } })
      report('Z2: herstel alle takken', [bI, bE, bPar, bIx, bMid].every((o) => st(o.id) === 'valid'), [bI, bE, bPar, bIx, bMid].map(st).join('/'))
      report('Z2: pts herberekend', nearPt(byId(bIx.id).pts[0], 86, 20, 1e-6))
    }

    // ---- Z3. interactie ----
    {
      const cA = addMath('point', [{ x: 100, y: 20 }])
      const cV = addMath('point', [{ x: 104, y: 24 }])
      const cB = addMath('point', [{ x: 108, y: 20 }])
      // interne via UI
      mo.armConstruct('angleBisector')
      report('Z3: intern armed + typeLabel', mo.mode === 'insert' && mo.armed?.typeLabel === 'Bissectrice (intern)', mo.armed?.typeLabel)
      report('Z3: hint stap A', /punt A/.test(mo.armed?.hint || ''))
      await clickMath(cA.pts[0])
      report('Z3: hint stap V', /hoekpunt V/.test(mo.armed?.hint || ''), mo.armed?.hint)
      await clickMath(cV.pts[0])
      report('Z3: hint stap B', /punt B/.test(mo.armed?.hint || ''), mo.armed?.hint)
      await clickMath(cB.pts[0])
      const cI = objs().filter((o) => o.type === 'angleBisector' && o.anchors?.includes(cA.id)).pop()
      report('Z3: interne gecreëerd', !!cI && cI.anchors?.length === 3 && cI.anchors[1] === cV.id, JSON.stringify(cI?.anchors))
      report('Z3: interne geen branch-prop', cI && !('branch' in (cI.props || {})), JSON.stringify(cI?.props))
      report('Z3: interne pts door V verticaal', cI && nearPt({ x: (cI.pts[0].x + cI.pts[1].x) / 2, y: (cI.pts[0].y + cI.pts[1].y) / 2 }, 104, 24, 1e-6) && near(dirOf(cI.pts[0], cI.pts[1]).x, 0, 1e-6), JSON.stringify(cI?.pts))
      madeIds.add(cI?.id)

      // externe via UI (branch-opt)
      mo.armConstruct('angleBisector', { branch: 'external' })
      report('Z3: extern armed + typeLabel', mo.armed?.typeLabel === 'Bissectrice (extern)', mo.armed?.typeLabel)
      await clickMath(cA.pts[0]); await clickMath(cV.pts[0]); await clickMath(cB.pts[0])
      const cE = objs().filter((o) => o.type === 'angleBisector' && o.props?.branch === 'external').pop()
      report('Z3: externe gecreëerd + branch', !!cE && cE.props.branch === 'external', JSON.stringify(cE?.props))
      report('Z3: externe horizontaal', cE && near(dirOf(cE.pts[0], cE.pts[1]).y, 0, 1e-6), JSON.stringify(cE?.pts))
      madeIds.add(cE?.id)

      // Escape annuleert
      mo.armConstruct('angleBisector')
      await clickMath(cA.pts[0])
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      report('Z3: Escape annuleert bissectrice', mo.mode === 'none')
    }

    // ---- Z4. history + duplicatie + load ----
    {
      const hA = addMath('point', [{ x: -60, y: 20 }])
      const hV = addMath('point', [{ x: -56, y: 24 }])
      const hB = addMath('point', [{ x: -52, y: 20 }])
      const hI = addConstruct('angleBisector', [hA.id, hV.id, hB.id])
      const nB = objs().length
      mathUndo(page)
      report('Z4: undo verwijdert bissectrice', !objs().some((o) => o.id === hI.id))
      mathRedo(page)
      const hI2 = objs().find((o) => o.type === 'angleBisector' && o.anchors?.includes(hA.id))
      report('Z4: redo herstelt + resolved', !!hI2 && hI2.props.geoStatus === 'valid' && nearPt({ x: (hI2.pts[0].x + hI2.pts[1].x) / 2, y: (hI2.pts[0].y + hI2.pts[1].y) / 2 }, -56, 24, 1e-6), JSON.stringify(hI2?.pts))
      // duplicaat met branch
      const hE = addConstruct('angleBisector', [hA.id, hV.id, hB.id])
      mutateMath(page, (os) => { os.find((x) => x.id === hE.id).props.branch = 'external' })
      const clone = JSON.parse(JSON.stringify(byId(hE.id)))
      clone.id = 'mclone_z4'
      mutateMath(page, (os) => os.push(clone))
      const cl = byId('mclone_z4')
      report('Z4: dup externe resolved + branch', cl?.props?.geoStatus === 'valid' && cl.props.branch === 'external', JSON.stringify(cl?.props))
      mutateMath(page, (os) => { const i = os.findIndex((x) => x.id === 'mclone_z4'); if (i >= 0) os.splice(i, 1) })
      // load: doc zonder branch → internal; mét branch → external
      const pgZ = Page.fromJSON({
        page_id: 'pg-z', page_name: 'Z',
        extensions: { math: { objects: [
          { id: 'zs1', type: 'point', pts: [{ x: 0, y: 0 }] },
          { id: 'zs2', type: 'point', pts: [{ x: 4, y: 0 }] },
          { id: 'zs3', type: 'point', pts: [{ x: 0, y: 4 }] },
          { id: 'zbi', type: 'angleBisector', anchors: ['zs1', 'zs2', 'zs3'], pts: [{ x: 0, y: 0 }], props: { derived: true } },
          { id: 'zbe', type: 'angleBisector', anchors: ['zs1', 'zs2', 'zs3'], pts: [{ x: 0, y: 0 }], props: { derived: true, branch: 'external' } },
        ] } },
      })
      const zo = mathObjects(pgZ)
      const zbi = zo.find((o) => o.id === 'zbi'), zbe = zo.find((o) => o.id === 'zbe')
      const dBi = zbi && zbi.pts.length === 2 ? dirOf(zbi.pts[0], zbi.pts[1]) : null
      const dBe = zbe && zbe.pts.length === 2 ? dirOf(zbe.pts[0], zbe.pts[1]) : null
      // V=(4,0): A=(0,0)→u=(-1,0); B=(0,4)→v=(-4,4)/√32=(-0.707,0.707)
      // intern: u+v ≈ (-1.707,0.707); extern: u−v ≈ (-0.293,-0.707)
      report('Z4: load internal default', zbi?.props?.geoStatus === 'valid' && !('branch' in (zbi.props || {})), zbi?.props?.geoStatus)
      report('Z4: load external branch', zbe?.props?.geoStatus === 'valid' && zbe.props.branch === 'external', zbe?.props?.geoStatus)
      report('Z4: takken verschillen', dBi && dBe && Math.abs(dBi.x * dBe.y - dBi.y * dBe.x) > 1e-6, JSON.stringify([dBi, dBe]))
      report('Z4: interne punctie V-midden', zbi && nearPt({ x: (zbi.pts[0].x + zbi.pts[1].x) / 2, y: (zbi.pts[0].y + zbi.pts[1].y) / 2 }, 4, 0, 1e-6))
    }

    // ---- Z5. render + hit + bounds ----
    {
      const bIAny = objs().find((o) => o.type === 'angleBisector')
      report('Z5: bissectrice hit-test', !!bIAny && hitTestObject(bIAny, { x: (bIAny.pts[0].x + bIAny.pts[1].x) / 2, y: (bIAny.pts[0].y + bIAny.pts[1].y) / 2 }, 0.5) === true)
      report('Z5: bissectrice bounds', (() => { const b = objectMathBounds(bIAny, { cfg: mathConfig(page) }); return !!b && (b.x1 > b.x0 || b.y1 > b.y0) })())
      const cv = document.createElement('canvas'); cv.width = 400; cv.height = 300
      let threw = false
      try { renderMathObjects(cv.getContext('2d'), { x: 0, y: 0, z: 1 }, 400, 300, 1, mathConfig(page), objs().filter((o) => o.type === 'angleBisector'), null) } catch (e) { threw = true }
      report('Z5: render geen crash', !threw)
      // linedef-geschiktheid: anchorGeomOf → kind 'line'
      report('Z5: linedef-anker', anchorGeomOf(bIAny)?.kind === 'line')
    }
  }

  // ===================== AA. G0-D4 — LIJN-CIRKEL-SNIJPUNT =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus

    // ---- AA1. solver (puur) ----
    {
      // cirkel: centrum (0,0), randpunt (5,0) → r=5
      const cC = { id: 'acC', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 5, y: 0 }] }
      const lA = { id: 'acLA', type: 'point', pts: [{ x: -10, y: 3 }] }
      const lB = { id: 'acLB', type: 'point', pts: [{ x: 10, y: 3 }] }
      const byM = new Map([cC, lA, lB].map((o) => [o.id, o]))
      // linha y=3 snijdt cirkel in (−4,3) en (4,3)
      const s1 = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acLA', 'acLB', 'acC'] }, byM)
      report('AA1: twee snijpunten first=(−4,3)', s1.ok && nearPt(s1.pts[0], -4, 3, 1e-9), JSON.stringify(s1.pts))
      const s2 = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acLA', 'acLB', 'acC'], props: { branch: 'second' } }, byM)
      report('AA1: tweede=(4,3)', s2.ok && nearPt(s2.pts[0], 4, 3, 1e-9), JSON.stringify(s2.pts))
      // |P−C| = r voor beide
      const onC = (p) => p && near(Math.hypot(p.x, p.y), 5, 1e-9)
      report('AA1: punnen op cirkel', onC(s1.pts[0]) && onC(s2.pts[0]))
      // default branch = first; ongeldige branch → first
      const sDef = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acLA', 'acLB', 'acC'] }, byM)
      const sBog = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acLA', 'acLB', 'acC'], props: { branch: 'bogus' } }, byM)
      report('AA1: default+ongeldige branch → first', sDef.ok && sBog.ok && nearPt(sBog.pts[0], -4, 3, 1e-9))
      // tangent: y=5 → p1=p2=(0,5), beide branches valid
      const tA = { id: 'acTA', type: 'point', pts: [{ x: -10, y: 5 }] }
      const tB = { id: 'acTB', type: 'point', pts: [{ x: 10, y: 5 }] }
      const byT = new Map([cC, tA, tB].map((o) => [o.id, o]))
      const t1 = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acTA', 'acTB', 'acC'] }, byT)
      const t2 = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acTA', 'acTB', 'acC'], props: { branch: 'second' } }, byT)
      report('AA1: tangent first', t1.ok && nearPt(t1.pts[0], 0, 5, 1e-6), JSON.stringify(t1.pts))
      report('AA1: tangent second samenvallend', t2.ok && nearPt(t2.pts[0], 0, 5, 1e-6) && nearPt(t2.pts[0], t1.pts[0].x, t1.pts[0].y, 1e-6))
      // geen snijpunt: y=6 → dist 6 > r 5
      const nA = { id: 'acNA', type: 'point', pts: [{ x: -10, y: 6 }] }
      const nB = { id: 'acNB', type: 'point', pts: [{ x: 10, y: 6 }] }
      const byN = new Map([cC, nA, nB].map((o) => [o.id, o]))
      const n1 = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acNA', 'acNB', 'acC'] }, byN)
      report('AA1: geen snijpunt → degenerate', !n1.ok && n1.status === GEO_STATUS.DEGENERATE, n1.status)
      // lijn door centrum: y=0 → (−5,0),(5,0)
      const zA = { id: 'acZA', type: 'point', pts: [{ x: -10, y: 0 }] }
      const zB = { id: 'acZB', type: 'point', pts: [{ x: 10, y: 0 }] }
      const byZ = new Map([cC, zA, zB].map((o) => [o.id, o]))
      const z1 = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acZA', 'acZB', 'acC'] }, byZ)
      const z2 = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acZA', 'acZB', 'acC'], props: { branch: 'second' } }, byZ)
      report('AA1: diameter-eindpunten', z1.ok && z2.ok && nearPt(z1.pts[0], -5, 0, 1e-9) && nearPt(z2.pts[0], 5, 0, 1e-9), JSON.stringify([z1.pts, z2.pts]))
      // bijna-tangent: y=4.9999 → tweeNearby punten
      const hA = { id: 'acHA', type: 'point', pts: [{ x: -10, y: 4.9999 }] }
      const hB = { id: 'acHB', type: 'point', pts: [{ x: 10, y: 4.9999 }] }
      const byH = new Map([cC, hA, hB].map((o) => [o.id, o]))
      const h1 = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acHA', 'acHB', 'acC'] }, byH)
      const h2 = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acHA', 'acHB', 'acC'], props: { branch: 'second' } }, byH)
      report('AA1: bijna-tangent twee punten', h1.ok && h2.ok && Math.hypot(h1.pts[0].x - h2.pts[0].x, h1.pts[0].y - h2.pts[0].y) > 1e-4, JSON.stringify([h1.pts, h2.pts]))
      // kleine en grote cirkels
      const cS = { id: 'acCS', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 0.5, y: 0 }] }
      const cL = { id: 'acCL', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 1000, y: 0 }] }
      const bySL = new Map([cS, cL, lA, lB].map((o) => [o.id, o]))
      const rs = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acLA', 'acLB', 'acCS'] }, bySL)
      const rl = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acLA', 'acLB', 'acCL'] }, bySL)
      report('AA1: kleine cirkel (r=0.5, y=3>r → degenerate)', !rs.ok && rs.status === GEO_STATUS.DEGENERATE, rs.status)
      report('AA1: grote cirkel r=1000', rl.ok && near(Math.hypot(rl.pts[0].x, rl.pts[0].y), 1000, 1e-3), JSON.stringify(rl.pts))
      // gedegenereerde cirkel: r=0
      const cD = { id: 'acCD', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 0, y: 0 }] }
      const byD = new Map([cD, lA, lB].map((o) => [o.id, o]))
      const rd = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acLA', 'acLB', 'acCD'] }, byD)
      report('AA1: r=0 cirkel → degenerate', !rd.ok && rd.status === GEO_STATUS.DEGENERATE, rd.status)
      // ongeldige/missende anchors
      const one = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acC'] }, byM)
      const rev = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acC', 'acLB', 'acLA'] }, byM)
      const miss = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acLA', 'acLB', 'weg'] }, byM)
      const cInLine = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acC', 'acLA', 'acC'] }, byM)
      report('AA1: 1 anker → invalid', !one.ok && one.status === GEO_STATUS.INVALID_DEPENDENCY)
      report('AA1: omgekeerde volgorde → invalid', !rev.ok && rev.status === GEO_STATUS.INVALID_DEPENDENCY, rev.status)
      report('AA1: missing cirkel → missing-parent', !miss.ok && miss.status === GEO_STATUS.MISSING_PARENT, miss.status)
      report('AA1: cirkel in lijndef-positie → invalid', !cInLine.ok && cInLine.status === GEO_STATUS.INVALID_DEPENDENCY, cInLine.status)
      // swap van lijndef-richting: takken wisselen deterministisch
      const sw1 = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acLB', 'acLA', 'acC'] }, byM)
      const sw2 = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['acLB', 'acLA', 'acC'], props: { branch: 'second' } }, byM)
      report('AA1: swap first↔second', sw1.ok && sw2.ok && nearPt(sw1.pts[0], 4, 3, 1e-9) && nearPt(sw2.pts[0], -4, 3, 1e-9), JSON.stringify([sw1.pts, sw2.pts]))
      // primitive direct: p1<p2 in t
      const prim = lineCircleIntersectionPoints({ x: -10, y: 3 }, { x: 10, y: 3 }, { x: 0, y: 0 }, 5)
      report('AA1: primitive p1<p2', !!prim && nearPt(prim.p1, -4, 3, 1e-9) && nearPt(prim.p2, 4, 3, 1e-9))
      report('AA1: primitive tangent', (() => { const t = lineCircleIntersectionPoints({ x: -10, y: 5 }, { x: 10, y: 5 }, { x: 0, y: 0 }, 5); return !!t && nearPt(t.p1, 0, 5, 1e-6) && nearPt(t.p2, 0, 5, 1e-6) })())
      report('AA1: primitive geen snijpunt → null', lineCircleIntersectionPoints({ x: -10, y: 6 }, { x: 10, y: 6 }, { x: 0, y: 0 }, 5) === null)
      // cirkel-anker mag niet als lijndef dienen
      const badPb = solveConstructObject({ type: 'perpBisector', anchors: ['acC', 'acLB'] }, byM)
      report('AA1: cirkel als linedef → invalid', !badPb.ok && badPb.status === GEO_STATUS.INVALID_DEPENDENCY, badPb.status)
      const g = anchorGeomOf(cC)
      report('AA1: anchorGeomOf kind circle', g?.kind === 'circle' && g.pts.length === 2)
    }

    // ---- AA2. dependencies (echte objecten) ----
    {
      // eigen regio: cirkel C=(140,60) r=5; lijn y=63 → (136,63),(144,63)
      const cC = addMath('circle', [{ x: 140, y: 60 }, { x: 145, y: 60 }])
      const lL = addMath('line', [{ x: 130, y: 63 }, { x: 150, y: 63 }])
      const lF = addConstruct('lineCircleIntersection', [lL.id, cC.id])
      report('AA2: first valid + p1', st(lF.id) === 'valid' && nearPt(byId(lF.id).pts[0], 136, 63, 1e-6), JSON.stringify(byId(lF.id).pts))
      const lS = addConstruct('lineCircleIntersection', [lL.id, cC.id])
      mutateMath(page, (os) => { os.find((x) => x.id === lS.id).props.branch = 'second' })
      report('AA2: second valid + p2', st(lS.id) === 'valid' && byId(lS.id).props.branch === 'second' && nearPt(byId(lS.id).pts[0], 144, 63, 1e-6), JSON.stringify(byId(lS.id).pts))
      // keten: snijpunt als parent (midpoint + linedef-componenten)
      const tP = addMath('point', [{ x: 140, y: 70 }])
      const lM = addConstruct('midpoint', [lF.id, tP.id])
      const lP2 = addConstruct('lineCircleIntersection', [lF.id, lS.id, cC.id]) // linedef via 2 snijpunten
      report('AA2: snijpunt→midpoint', st(lM.id) === 'valid', st(lM.id))
      report('AA2: snijpunt-paar als linedef', st(lP2.id) === 'valid' || st(lP2.id) === 'degenerate', st(lP2.id))
      // de twee snijpunten (136,63),(144,63) definieren y=63 → zelfde snijpoints
      report('AA2: her-snijpunt correct', st(lP2.id) === 'valid' && nearPt(byId(lP2.id).pts[0], 136, 63, 1e-6), JSON.stringify(byId(lP2.id).pts))
      // invaliditeit: sleep lijn naar y=70 (geen snijpunt) → degenerate
      mutateMath(page, (os) => { const p = os.find((x) => x.id === lL.id); p.pts[1] = { x: 150, y: 70 }; p.pts[0] = { x: 130, y: 70 } })
      report('AA2: geen snijpunt → degenerate', st(lF.id) === 'degenerate' && st(lS.id) === 'degenerate', `${st(lF.id)}/${st(lS.id)}`)
      report('AA2: descendants blocked', st(lM.id) === 'blocked' && st(lP2.id) === 'blocked', `${st(lM.id)}/${st(lP2.id)}`)
      // herstel
      mutateMath(page, (os) => { const p = os.find((x) => x.id === lL.id); p.pts[1] = { x: 150, y: 63 }; p.pts[0] = { x: 130, y: 63 } })
      report('AA2: herstel', [lF, lS, lM, lP2].every((o) => st(o.id) === 'valid'), [lF, lS, lM, lP2].map(st).join('/'))
      report('AA2: pts herberekend', nearPt(byId(lS.id).pts[0], 144, 63, 1e-6))
      // r=0 cirkel → degenerate → herstel
      mutateMath(page, (os) => { const p = os.find((x) => x.id === cC.id); p.pts[1] = { x: 140, y: 60 } })
      report('AA2: r=0 → degenerate', st(lF.id) === 'degenerate', st(lF.id))
      mutateMath(page, (os) => { const p = os.find((x) => x.id === cC.id); p.pts[1] = { x: 145, y: 60 } })
      report('AA2: straal-herstel', st(lF.id) === 'valid' && st(lS.id) === 'valid')
      // branch-stabiliteit: verplaats lijn naar y=62 → first blijft linker
      mutateMath(page, (os) => { const p = os.find((x) => x.id === lL.id); p.pts[1] = { x: 150, y: 62 }; p.pts[0] = { x: 130, y: 62 } })
      const exp1 = Math.sqrt(25 - 4) // dist=2 → half-chord=√21≈4.583 → x=140±4.583
      report('AA2: branch stabiel na move', st(lF.id) === 'valid' && byId(lF.id).pts[0].x < 140 && byId(lS.id).pts[0].x > 140, JSON.stringify([byId(lF.id).pts, byId(lS.id).pts]))
      // terug naar y=63 voor latere tests
      mutateMath(page, (os) => { const p = os.find((x) => x.id === lL.id); p.pts[1] = { x: 150, y: 63 }; p.pts[0] = { x: 130, y: 63 } })
      // midpoint-met-cirkel: midpoint van centrum+randpunt (bewuste semantiek)
      const cMid = addConstruct('midpoint', [cC.id])
      report('AA2: midpoint(cirkel)=r/2-punt', st(cMid.id) === 'valid' && nearPt(byId(cMid.id).pts[0], 142.5, 60, 1e-6), JSON.stringify(byId(cMid.id).pts))
    }

    // ---- AA3. interactie ----
    {
      const iL = addMath('line', [{ x: 170, y: 80 }, { x: 190, y: 80 }])
      const iC = addMath('circle', [{ x: 180, y: 77 }, { x: 185, y: 77 }]) // C=(180,77) r=5
      // lijndef via lijn-object
      mo.armConstruct('lineCircleIntersection')
      report('AA3: armed + hint', mo.mode === 'insert' && /lijn of punt/.test(mo.armed?.hint || ''), mo.armed?.hint)
      await clickMath({ x: 180, y: 80 }) // op de lijn
      report('AA3: linedef gepakt', mo.armed?.ldone === 1 && /cirkel/.test(mo.armed?.hint || ''), mo.armed?.hint)
      // cirkel als linedef geweigerd: nieuwe arm, eerst cirkel klik
      mo.armConstruct('lineCircleIntersection')
      await clickMath({ x: 180, y: 77 }) // cirkel-centrum — moet MISSeren
      report('AA3: cirkel als linedef geweigerd', mo.armed && mo.armed.anchors.length === 0, JSON.stringify(mo.armed?.anchors))
      // nu linedef + cirkel + pick
      await clickMath({ x: 180, y: 80 })
      await clickMath({ x: 180, y: 77 })
      report('AA3: pickMode actief', mo.armed?.pickMode === true && /snijpunt 1 of 2/.test(mo.armed?.hint || ''), mo.armed?.hint)
      // snijpunten: y=80, dist=3 → x=180±4 → (176,80)=1, (184,80)=2
      await clickMath({ x: 184, y: 80 }) // nabij p2
      const iX = objs().filter((o) => o.type === 'lineCircleIntersection').pop()
      report('AA3: tak second gekozen', iX && iX.props?.branch === 'second' && nearPt(iX.pts[0], 184, 80, 1e-6), JSON.stringify([iX?.props, iX?.pts]))
      madeIds.add(iX?.id)
      // tweede constructie via punt-paar linedef + first
      const pA = addMath('point', [{ x: 170, y: 83 }])
      const pB = addMath('point', [{ x: 190, y: 83 }])
      mo.armConstruct('lineCircleIntersection')
      await clickMath(pA.pts[0]); await clickMath(pB.pts[0])
      report('AA3: linedef via 2 punten', mo.armed?.ldone === 1, JSON.stringify(mo.armed?.anchors))
      await clickMath({ x: 180, y: 77 })
      // y=83: dist tot centrum 6 > r=5 → geen snijpunt → cirkel-anker
      // wordt teruggedraaid, hint getoond, flow blijft armed
      report('AA3: geen-snede cirkel geweigerd', mo.armed && !mo.armed.pickMode && mo.armed.circlePicked === false && /snijdt cirkel niet/.test(mo.armed.hint || ''), JSON.stringify({ a: mo.armed?.anchors, h: mo.armed?.hint }))
      madeIds.add(pA.id); madeIds.add(pB.id)
      // Escape in pickMode
      mo.armConstruct('lineCircleIntersection')
      await clickMath({ x: 180, y: 80 }); await clickMath({ x: 180, y: 77 })
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      report('AA3: Escape annuleert', mo.mode === 'none')
    }

    // ---- AA4. history + load + render ----
    {
      const hC = addMath('circle', [{ x: -100, y: 60 }, { x: -95, y: 60 }])
      const hL = addMath('line', [{ x: -110, y: 63 }, { x: -90, y: 63 }])
      const hX = addConstruct('lineCircleIntersection', [hL.id, hC.id])
      mutateMath(page, (os) => { os.find((x) => x.id === hX.id).props.branch = 'second' })
      // twee history-entries: creatie + branch-mutatie
      mathUndo(page); mathUndo(page)
      report('AA4: undo verwijdert', !objs().some((o) => o.id === hX.id))
      mathRedo(page); mathRedo(page)
      const hX2 = objs().find((o) => o.id === hX.id || (o.type === 'lineCircleIntersection' && o.anchors?.includes(hL.id)))
      report('AA4: redo herstelt + branch', !!hX2 && hX2.props?.branch === 'second' && hX2.props.geoStatus === 'valid', JSON.stringify(hX2?.props))
      // duplicaat
      const clone = JSON.parse(JSON.stringify(byId(hX.id)))
      clone.id = 'mclone_aa4'
      mutateMath(page, (os) => os.push(clone))
      const cl = byId('mclone_aa4')
      report('AA4: dup branch+resolved', cl?.props?.geoStatus === 'valid' && cl.props.branch === 'second', JSON.stringify(cl?.props))
      mutateMath(page, (os) => { const i = os.findIndex((x) => x.id === 'mclone_aa4'); if (i >= 0) os.splice(i, 1) })
      // load: zonder branch → first; met branch → second
      const pgA = Page.fromJSON({
        page_id: 'pg-aa', page_name: 'AA',
        extensions: { math: { objects: [
          { id: 'acs1', type: 'point', pts: [{ x: 0, y: 3 }] },
          { id: 'acs2', type: 'point', pts: [{ x: 0, y: 0 }] },
          { id: 'acs3', type: 'point', pts: [{ x: 10, y: 3 }] },
          { id: 'acir', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 5, y: 0 }], props: { r: 5 } },
          { id: 'aci1', type: 'lineCircleIntersection', anchors: ['acs1', 'acs3', 'acir'], pts: [{ x: 0, y: 0 }], props: { derived: true } },
          { id: 'aci2', type: 'lineCircleIntersection', anchors: ['acs1', 'acs3', 'acir'], pts: [{ x: 0, y: 0 }], props: { derived: true, branch: 'second' } },
        ] } },
      })
      const ao = mathObjects(pgA)
      const ai1 = ao.find((o) => o.id === 'aci1'), ai2 = ao.find((o) => o.id === 'aci2')
      // lijn y=3 door cirkel r=5 → (−4,3) first, (4,3) second
      report('AA4: load first default', ai1?.props?.geoStatus === 'valid' && !('branch' in (ai1.props || {})) && nearPt(ai1.pts[0], -4, 3, 1e-6), JSON.stringify([ai1?.props, ai1?.pts]))
      report('AA4: load second', ai2?.props?.geoStatus === 'valid' && ai2.props.branch === 'second' && nearPt(ai2.pts[0], 4, 3, 1e-6), JSON.stringify(ai2?.pts))
      // render + hit + bounds
      const anyX = objs().find((o) => o.type === 'lineCircleIntersection')
      report('AA4: hit-test', !!anyX && hitTestObject(anyX, anyX.pts[0], 0.5) === true)
      report('AA4: bounds', (() => { const b = objectMathBounds(anyX, { cfg: mathConfig(page) }); return !!b && b.x1 >= b.x0 })())
      const cv = document.createElement('canvas'); cv.width = 400; cv.height = 300
      let threw = false
      try { renderMathObjects(cv.getContext('2d'), { x: 0, y: 0, z: 1 }, 400, 300, 1, mathConfig(page), objs().filter((o) => o.type === 'lineCircleIntersection'), null) } catch (e) { threw = true }
      report('AA4: render geen crash', !threw)
      report('AA4: point-anker', anchorGeomOf(anyX)?.kind === 'point')
    }
  }

  // ===================== AB. G0-D5.1 — LIJN DOOR TWEE PUNTEN =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus

    // ---- AB1. solver (puur) ----
    {
      const pA = { id: 'abA', type: 'point', pts: [{ x: 0, y: 0 }] }
      const pB = { id: 'abB', type: 'point', pts: [{ x: 4, y: 0 }] }
      const byM = new Map([pA, pB].map((o) => [o.id, o]))
      const lt = solveConstructObject({ type: 'lineThrough', anchors: ['abA', 'abB'] }, byM)
      // controle: beide ankerpunten liggen op de oneindige lijn
      const onLine = (p, a, b) => {
        const d = dirOf(a, b), w = dirOf(a, p)
        return Math.abs(d.x * w.y - d.y * w.x) <= 1e-9 * Math.max(1, len(d) * len(w))
      }
      report('AB1: lijn door A en B', lt.ok && onLine(pA.pts[0], lt.pts[0], lt.pts[1]) && onLine(pB.pts[0], lt.pts[0], lt.pts[1]), JSON.stringify(lt.pts))
      report('AB1: oriëntatie a→b', lt.ok && dirOf(lt.pts[0], lt.pts[1]).x > 0)
      // primitive direct
      const pr = lineThroughOf({ x: 0, y: 0 }, { x: 0, y: 6 })
      report('AB1: primitive midpoint+loodrecht', !!pr && nearPt({ x: (pr.a.x + pr.b.x) / 2, y: (pr.a.y + pr.b.y) / 2 }, 0, 3, 1e-9))
      report('AB1: primitive coincident → null', lineThroughOf({ x: 1, y: 1 }, { x: 1, y: 1 }) === null)
      // samenvallende ankerpunten → degenerate
      const pC = { id: 'abC', type: 'point', pts: [{ x: 0, y: 0 }] }
      const byM2 = new Map([pA, pC].map((o) => [o.id, o]))
      const lt2 = solveConstructObject({ type: 'lineThrough', anchors: ['abA', 'abC'] }, byM2)
      report('AB1: samenvallend → degenerate', !lt2.ok && lt2.status === GEO_STATUS.DEGENERATE, lt2.status)
      // anchor-aantal + ongeldige ankers
      const lt3 = solveConstructObject({ type: 'lineThrough', anchors: ['abA'] }, byM)
      const lt4 = solveConstructObject({ type: 'lineThrough', anchors: ['abA', 'abB', 'abA'] }, byM)
      const seg = { id: 'abS', type: 'segment', pts: [{ x: 0, y: 0 }, { x: 1, y: 1 }] }
      const byM3 = new Map([pA, seg].map((o) => [o.id, o]))
      const lt5 = solveConstructObject({ type: 'lineThrough', anchors: ['abA', 'abS'] }, byM3)
      const lt6 = solveConstructObject({ type: 'lineThrough', anchors: ['abA', 'abG'] }, byM)
      report('AB1: 1/3 ankers → invalid', !lt3.ok && lt3.status === GEO_STATUS.INVALID_DEPENDENCY && !lt4.ok && lt4.status === GEO_STATUS.INVALID_DEPENDENCY)
      report('AB1: segment-anker → invalid', !lt5.ok && lt5.status === GEO_STATUS.INVALID_DEPENDENCY, lt5.status)
      report('AB1: missing parent', !lt6.ok && lt6.status === GEO_STATUS.MISSING_PARENT, lt6.status)
      // anchorGeomOf → kind 'line'
      report('AB1: anchorGeomOf kind line', anchorGeomOf({ type: 'lineThrough', pts: lt.ok ? lt.pts : [] })?.kind === 'line')
      // als linedef bruikbaar in alle consumers
      const through = { id: 'abT', type: 'lineThrough', pts: lt.ok ? lt.pts : [], anchors: ['abA', 'abB'] }
      const P9 = { id: 'abP', type: 'point', pts: [{ x: 2, y: 3 }] }
      const v1 = { id: 'abV1', type: 'point', pts: [{ x: 2, y: -5 }] }
      const v2 = { id: 'abV2', type: 'point', pts: [{ x: 2, y: 5 }] }
      const byM4 = new Map([through, P9, v1, v2, pA, pB].map((o) => [o.id, o]))
      const pf = solveConstructObject({ type: 'perpFoot', anchors: ['abP', 'abT'] }, byM4)
      report('AB1: perpFoot op lineThrough', pf.ok && nearPt(pf.pts[0], 2, 0, 1e-6), JSON.stringify(pf.pts))
      const li = solveConstructObject({ type: 'lineIntersection', anchors: ['abT', 'abV1', 'abV2'] }, byM4)
      report('AB1: lineIntersection met lineThrough', li.ok && nearPt(li.pts[0], 2, 0, 1e-6), JSON.stringify(li.pts))
      const pl = solveConstructObject({ type: 'parLine', anchors: ['abT', 'abP'] }, byM4)
      const dPl = pl.ok ? dirOf(pl.pts[0], pl.pts[1]) : null
      report('AB1: parLine op lineThrough', pl.ok && Math.abs(dPl.y) < 1e-9 && onLine({ x: 2, y: 3 }, pl.pts[0], pl.pts[1]), JSON.stringify(pl?.pts))
      const cc = { id: 'abCc', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 5, y: 0 }] }
      const byM5 = new Map([through, cc].map((o) => [o.id, o]))
      const lci = solveConstructObject({ type: 'lineCircleIntersection', anchors: ['abT', 'abCc'] }, byM5)
      report('AB1: lineCircleIntersection met lineThrough', lci.ok && nearPt(lci.pts[0], -5, 0, 1e-6), JSON.stringify(lci.pts))
      const pb = solveConstructObject({ type: 'perpBisector', anchors: ['abA', 'abT'] }, byM4)
      report('AB1: gemengde anker-soorten → invalid', !pb.ok && pb.status === GEO_STATUS.INVALID_DEPENDENCY, pb.status) // abT is line-kind → geen punt-paar
    }

    // ---- AB2. dependencies + ketens ----
    {
      const dA = addMath('point', [{ x: 10, y: 10 }])
      const dB = addMath('point', [{ x: 14, y: 10 }])
      const lt = addConstruct('lineThrough', [dA.id, dB.id])
      report('AB2: lineThrough valid', st(lt.id) === 'valid', st(lt.id))
      const lts = byId(lt.id).pts
      report('AB2: horizontale lijn y=10', near(lts[0].y, 10, 1e-9) && near(lts[1].y, 10, 1e-9) && lts[0].x < lts[1].x, JSON.stringify(lts))
      // verplaats A én B → lijn volgt (beide naar y=20)
      mutateMath(page, (os) => {
        os.find((o) => o.id === dA.id).pts[0] = { x: 10, y: 20 }
        os.find((o) => o.id === dB.id).pts[0] = { x: 14, y: 20 }
      })
      const lts2 = byId(lt.id).pts
      report('AB2: volgt verplaatste punten', near(lts2[0].y, 20, 1e-6) && near(lts2[1].y, 20, 1e-6), JSON.stringify(lts2))
      // collapse → degenerate → herstel
      mutateMath(page, (os) => { os.find((o) => o.id === dB.id).pts[0] = { x: 10, y: 20 } })
      report('AB2: collapse → degenerate', st(lt.id) === 'degenerate', st(lt.id))
      mutateMath(page, (os) => { os.find((o) => o.id === dB.id).pts[0] = { x: 14, y: 20 } })
      report('AB2: herstel → valid', st(lt.id) === 'valid', st(lt.id))
      // keten: lineThrough → lineIntersection → midpoint
      const eA = addMath('point', [{ x: 0, y: 0 }])
      const eB = addMath('point', [{ x: 4, y: 0 }])
      const lt2 = addConstruct('lineThrough', [eA.id, eB.id])
      const vA = addMath('point', [{ x: 2, y: -3 }])
      const vB = addMath('point', [{ x: 2, y: 3 }])
      const li = addConstruct('lineIntersection', [lt2.id, vA.id, vB.id])
      const mid = addConstruct('midpoint', [li.id, eB.id]) // (2,0)+(4,0) → (3,0)
      report('AB2: keten snijpunt→midpoint', st(li.id) === 'valid' && st(mid.id) === 'valid' && nearPt(mid.pts[0], 3, 0, 1e-6), JSON.stringify(mid.pts))
      // snijpunten als ankerpunten voor een nieuwe lineThrough
      const lt3 = addConstruct('lineThrough', [li.id, vB.id])
      report('AB2: lineThrough uit afhankelijke punten', st(lt3.id) === 'valid', st(lt3.id))
      // parent verwijderen → blocked
      mutateMath(page, (os) => { const i = os.findIndex((x) => x.id === li.id); if (i >= 0) os.splice(i, 1) })
      report('AB2: parent weg → blocked', st(lt3.id) === 'missing-parent' || st(lt3.id) === 'blocked', st(lt3.id))
      ;[dA, dB, lt, eA, eB, lt2, vA, vB, li, mid, lt3].forEach((o) => madeIds.add(o.id))
    }

    // ---- AB3. interactie ----
    {
      const iA = addMath('point', [{ x: -50, y: -50 }])
      const iB = addMath('point', [{ x: -40, y: -50 }])
      mo.armConstruct('lineThrough')
      report('AB3: armed + hint A', mo.mode === 'insert' && /punt A/.test(mo.armed?.hint || ''), mo.armed?.hint)
      await clickMath(iA.pts[0])
      report('AB3: A gekozen → hint B', mo.armed?.anchors?.length === 1 && /punt B/.test(mo.armed?.hint || ''), mo.armed?.hint)
      // cirkel mag niet als punt-anker
      const iC = addMath('circle', [{ x: -45, y: -60 }, { x: -44, y: -60 }])
      await clickMath({ x: -45, y: -60 })
      report('AB3: cirkel als punt geweigerd', mo.armed?.anchors?.length === 1, JSON.stringify(mo.armed?.anchors))
      await clickMath(iB.pts[0])
      const iLT = objs().filter((o) => o.type === 'lineThrough').pop()
      report('AB3: object aangemaakt', !!iLT && iLT.props?.geoStatus === 'valid', JSON.stringify(iLT?.props))
      madeIds.add(iLT?.id); madeIds.add(iA.id); madeIds.add(iB.id); madeIds.add(iC.id)
      // Escape annuleert
      mo.armConstruct('lineThrough')
      await clickMath(iA.pts[0])
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      report('AB3: Escape annuleert', mo.mode === 'none')
      // misser behoudt armed-state
      mo.armConstruct('lineThrough')
      await clickMath({ x: 300, y: 300 })
      report('AB3: misser behoudt armed', mo.mode === 'insert' && mo.armed?.anchors?.length === 0)
      mo.setMode('none')
    }

    // ---- AB4. history + load + render ----
    {
      const hA = addMath('point', [{ x: -200, y: 40 }])
      const hB = addMath('point', [{ x: -190, y: 40 }])
      const hL = addConstruct('lineThrough', [hA.id, hB.id])
      mathUndo(page)
      report('AB4: undo verwijdert', !objs().some((o) => o.id === hL.id))
      mathRedo(page)
      const hL2 = objs().find((o) => o.id === hL.id)
      report('AB4: redo herstelt + resolved', !!hL2 && hL2.props?.geoStatus === 'valid' && near(hL2.pts[0].y, 40, 1e-6), JSON.stringify(hL2?.props))
      // duplicaat
      const clone = JSON.parse(JSON.stringify(byId(hL.id)))
      clone.id = 'mclone_ab4'
      mutateMath(page, (os) => os.push(clone))
      report('AB4: dup resolved', byId('mclone_ab4')?.props?.geoStatus === 'valid')
      mutateMath(page, (os) => { const i = os.findIndex((x) => x.id === 'mclone_ab4'); if (i >= 0) os.splice(i, 1) })
      // load: Page.fromJSON lazy-resolve
      const pgB = Page.fromJSON({
        page_id: 'pg-ab', page_name: 'AB',
        extensions: { math: { objects: [
          { id: 'abl1', type: 'point', pts: [{ x: 0, y: 0 }] },
          { id: 'abl2', type: 'point', pts: [{ x: 6, y: 8 }] },
          { id: 'abl3', type: 'lineThrough', anchors: ['abl1', 'abl2'], pts: [], props: { derived: true } },
        ] } },
      })
      const bo = mathObjects(pgB).find((o) => o.id === 'abl3')
      report('AB4: load lazy-resolve', bo?.props?.geoStatus === 'valid' && bo.pts.length === 2, JSON.stringify(bo?.props))
      // render + hit + bounds
      const anyL = byId(hL.id)
      report('AB4: hit-test', !!anyL && hitTestObject(anyL, { x: -195, y: 40 }, 0.5) === true)
      report('AB4: bounds', (() => { const b = objectMathBounds(anyL, { cfg: mathConfig(page) }); return !!b && b.x1 >= b.x0 })())
      const cv = document.createElement('canvas'); cv.width = 400; cv.height = 300
      let threw = false
      try { renderMathObjects(cv.getContext('2d'), { x: 0, y: 0, z: 1 }, 400, 300, 1, mathConfig(page), objs().filter((o) => o.type === 'lineThrough'), null) } catch (e) { threw = true }
      report('AB4: render geen crash', !threw)
      madeIds.add(hA.id); madeIds.add(hB.id); madeIds.add(hL.id)
    }
  }

  // ===================== AC. G0-D5.2 — CIRKEL DOOR DRIE PUNTEN =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus

    // ---- AC1. solver (puur) ----
    {
      // rechthoekige driehoek (0,0),(4,0),(0,3) → circumcenter (2,1.5), r=2.5
      const cA = { id: 'acA', type: 'point', pts: [{ x: 0, y: 0 }] }
      const cB = { id: 'acB', type: 'point', pts: [{ x: 4, y: 0 }] }
      const cC = { id: 'acC', type: 'point', pts: [{ x: 0, y: 3 }] }
      const byM = new Map([cA, cB, cC].map((o) => [o.id, o]))
      const cc = solveConstructObject({ type: 'circle3pts', anchors: ['acA', 'acB', 'acC'] }, byM)
      report('AC1: circumcenter (2,1.5)', cc.ok && nearPt(cc.pts[0], 2, 1.5, 1e-9), JSON.stringify(cc.pts))
      report('AC1: randpunt = A', cc.ok && nearPt(cc.pts[1], 0, 0, 1e-12))
      const rC = cc.ok ? Math.hypot(cc.pts[0].x - cc.pts[1].x, cc.pts[0].y - cc.pts[1].y) : 0
      report('AC1: straal 2.5', near(rC, 2.5, 1e-9), rC)
      const onAll = cc.ok && ['acA', 'acB', 'acC'].every((id) => {
        const p = byM.get(id).pts[0]
        return near(Math.hypot(cc.pts[0].x - p.x, cc.pts[0].y - p.y), rC, 1e-9)
      })
      report('AC1: equidistant A,B,C', onAll)
      // collineair → degenerate
      const lA = { id: 'aclA', type: 'point', pts: [{ x: 0, y: 0 }] }
      const lB = { id: 'aclB', type: 'point', pts: [{ x: 1, y: 0 }] }
      const lC = { id: 'aclC', type: 'point', pts: [{ x: 2, y: 0 }] }
      const byL = new Map([lA, lB, lC].map((o) => [o.id, o]))
      const cl = solveConstructObject({ type: 'circle3pts', anchors: ['aclA', 'aclB', 'aclC'] }, byL)
      report('AC1: collineair → degenerate', !cl.ok && cl.status === GEO_STATUS.DEGENERATE, cl.status)
      // bijna-collineair: (5,1e-8) → sinθ≈2e-9 < 1e-7 → degenerate;
      // (5,1e-4) → sinθ≈2e-5 → valid met reusachtige straal
      const nA = { id: 'acnA', type: 'point', pts: [{ x: 0, y: 0 }] }
      const nB = { id: 'acnB', type: 'point', pts: [{ x: 10, y: 0 }] }
      const nC1 = { id: 'acnC1', type: 'point', pts: [{ x: 5, y: 1e-8 }] }
      const nC2 = { id: 'acnC2', type: 'point', pts: [{ x: 5, y: 1e-4 }] }
      const byN1 = new Map([nA, nB, nC1].map((o) => [o.id, o]))
      const byN2 = new Map([nA, nB, nC2].map((o) => [o.id, o]))
      const cn1 = solveConstructObject({ type: 'circle3pts', anchors: ['acnA', 'acnB', 'acnC1'] }, byN1)
      const cn2 = solveConstructObject({ type: 'circle3pts', anchors: ['acnA', 'acnB', 'acnC2'] }, byN2)
      report('AC1: bijna-collineair → degenerate', !cn1.ok && cn1.status === GEO_STATUS.DEGENERATE, cn1.status)
      report('AC1: matig plat → valid (R≈2.5e4)', cn2.ok && Math.hypot(cn2.pts[0].x, cn2.pts[0].y) > 1e4, JSON.stringify(cn2.pts))
      // samenvallende punten — alle drie de paarsgewijzen
      const dA = { id: 'acdA', type: 'point', pts: [{ x: 0, y: 0 }] }
      const dB = { id: 'acdB', type: 'point', pts: [{ x: 0, y: 0 }] }
      const byD = new Map([dA, dB, cC].map((o) => [o.id, o]))
      const cd = solveConstructObject({ type: 'circle3pts', anchors: ['acdA', 'acdB', 'acC'] }, byD)
      const cd2 = solveConstructObject({ type: 'circle3pts', anchors: ['acA', 'acB', 'acA'] }, byM)
      const cd3 = solveConstructObject({ type: 'circle3pts', anchors: ['acB', 'acC', 'acB'] }, byM)
      report('AC1: A==B / A==C / B==C → degenerate',
        !cd.ok && cd.status === GEO_STATUS.DEGENERATE &&
        !cd2.ok && cd2.status === GEO_STATUS.DEGENERATE &&
        !cd3.ok && cd3.status === GEO_STATUS.DEGENERATE)
      // anchor-aantal/structuur
      const cx1 = solveConstructObject({ type: 'circle3pts', anchors: ['acA', 'acB'] }, byM)
      const cx2 = solveConstructObject({ type: 'circle3pts', anchors: ['acA', 'acB', 'acC', 'acA'] }, byM)
      const seg = { id: 'acs', type: 'segment', pts: [{ x: 0, y: 0 }, { x: 1, y: 0 }] }
      const byS = new Map([cA, cB, seg].map((o) => [o.id, o]))
      const cx3 = solveConstructObject({ type: 'circle3pts', anchors: ['acA', 'acB', 'acs'] }, byS)
      const cx4 = solveConstructObject({ type: 'circle3pts', anchors: ['acA', 'acB', 'acG'] }, byM)
      report('AC1: 2/4 ankers → invalid', !cx1.ok && cx1.status === GEO_STATUS.INVALID_DEPENDENCY && !cx2.ok && cx2.status === GEO_STATUS.INVALID_DEPENDENCY)
      report('AC1: segment-anker → invalid', !cx3.ok && cx3.status === GEO_STATUS.INVALID_DEPENDENCY, cx3.status)
      report('AC1: missing parent', !cx4.ok && cx4.status === GEO_STATUS.MISSING_PARENT, cx4.status)
      // grote coordinaten: rechthoek 30-40-50 op (1e6,1e6)
      const gA = { id: 'acgA', type: 'point', pts: [{ x: 1e6, y: 1e6 }] }
      const gB = { id: 'acgB', type: 'point', pts: [{ x: 1e6 + 30, y: 1e6 }] }
      const gC = { id: 'acgC', type: 'point', pts: [{ x: 1e6, y: 1e6 + 40 }] }
      const byG = new Map([gA, gB, gC].map((o) => [o.id, o]))
      const cg = solveConstructObject({ type: 'circle3pts', anchors: ['acgA', 'acgB', 'acgC'] }, byG)
      report('AC1: grote coords (1e6)', cg.ok && near(cg.pts[0].x, 1e6 + 15, 1e-4) && near(cg.pts[0].y, 1e6 + 20, 1e-4) && near(Math.hypot(cg.pts[0].x - cg.pts[1].x, cg.pts[0].y - cg.pts[1].y), 25, 1e-6), JSON.stringify(cg.pts))
      // primitive direct: collineair → null
      report('AC1: primitive collineair → null', circumcircleOf({ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 2, y: 0 }) === null)
      report('AC1: anchorGeomOf kind circle', anchorGeomOf({ type: 'circle3pts', pts: cc.ok ? cc.pts : [] })?.kind === 'circle')
    }

    // ---- AC2. dependencies + downstream ----
    {
      const tA = addMath('point', [{ x: 100, y: 100 }])
      const tB = addMath('point', [{ x: 140, y: 100 }])
      const tC = addMath('point', [{ x: 100, y: 140 }])
      const cir = addConstruct('circle3pts', [tA.id, tB.id, tC.id])
      // rechthoek bij A → circumcenter (120,120), r=hypot(20,20)
      const cpts = byId(cir.id).pts
      const rr = cpts.length === 2 ? Math.hypot(cpts[0].x - cpts[1].x, cpts[0].y - cpts[1].y) : 0
      report('AC2: circle3pts valid + r', st(cir.id) === 'valid' && nearPt(cpts[0], 120, 120, 1e-6) && near(rr, Math.hypot(20, 20), 1e-6), JSON.stringify([cpts, rr]))
      report('AC2: props.r uit solver-pts', near(byId(cir.id).props?.r || 0, rr, 1e-9), byId(cir.id).props?.r)
      // downstream: lineCircleIntersection op de circumcircle
      const dA = addMath('point', [{ x: 60, y: 120 }])
      const dB = addMath('point', [{ x: 180, y: 120 }])
      const hit = addConstruct('lineCircleIntersection', [dA.id, dB.id, cir.id])
      report('AC2: snijpunt op circle3pts', st(hit.id) === 'valid' && hit.pts.length === 1 && near(Math.hypot(hit.pts[0].x - 120, hit.pts[0].y - 120), rr, 1e-6), JSON.stringify(hit.pts))
      // verplaats A → cirkel én snijpunt volgen mee
      mutateMath(page, (os) => { os.find((o) => o.id === tA.id).pts[0] = { x: 110, y: 100 } })
      const cpts2 = byId(cir.id).pts
      // A(110,100),B(140,100),C(100,140) → circumcenter (125,125), r=hypot(15,25)
      report('AC2: verplaatsing propagated', st(cir.id) === 'valid' && st(hit.id) === 'valid' && nearPt(cpts2[0], 125, 125, 1e-6), JSON.stringify(cpts2))
      // C op de lijn door A,B → collineair → cirkel degenerate → kind blocked
      mutateMath(page, (os) => { os.find((o) => o.id === tC.id).pts[0] = { x: 125, y: 100 } })
      report('AC2: collineair → cirkel degenerate', st(cir.id) === 'degenerate', st(cir.id))
      report('AC2: child blocked', st(hit.id) === 'blocked', st(hit.id))
      // herstel → hele keten weer valid met verse pts
      mutateMath(page, (os) => { os.find((o) => o.id === tC.id).pts[0] = { x: 110, y: 140 } })
      report('AC2: herstel → beide valid', st(cir.id) === 'valid' && st(hit.id) === 'valid')
      // cirkel als parent van midpoint (radius/2-punt, zelfde semantiek als basis-cirkel)
      const cmid = addConstruct('midpoint', [cir.id])
      report('AC2: midpoint(cirkel)', st(cmid.id) === 'valid', st(cmid.id))
      ;[tA, tB, tC, cir, dA, dB, hit, cmid].forEach((o) => madeIds.add(o.id))
    }

    // ---- AC3. interactie ----
    {
      const iA = addMath('point', [{ x: -80, y: 80 }])
      const iB = addMath('point', [{ x: -60, y: 80 }])
      const iC = addMath('point', [{ x: -80, y: 100 }])
      mo.armConstruct('circle3pts')
      report('AC3: armed + hint A', mo.mode === 'insert' && /punt A/.test(mo.armed?.hint || ''), mo.armed?.hint)
      await clickMath(iA.pts[0])
      report('AC3: A → hint B', /punt B/.test(mo.armed?.hint || ''))
      await clickMath(iB.pts[0])
      report('AC3: B → hint C', /punt C/.test(mo.armed?.hint || ''))
      // cirkel als anker geweigerd (wil 'point')
      const iD = addMath('circle', [{ x: -70, y: 90 }, { x: -69, y: 90 }])
      await clickMath({ x: -70, y: 90 })
      report('AC3: cirkel als punt geweigerd', mo.armed?.anchors?.length === 2, JSON.stringify(mo.armed?.anchors))
      await clickMath(iC.pts[0])
      const iCC = objs().filter((o) => o.type === 'circle3pts').pop()
      report('AC3: object aangemaakt', !!iCC && iCC.props?.geoStatus === 'valid', JSON.stringify(iCC?.props))
      madeIds.add(iCC?.id); madeIds.add(iA.id); madeIds.add(iB.id); madeIds.add(iC.id); madeIds.add(iD.id)
      // Escape annuleert
      mo.armConstruct('circle3pts')
      await clickMath(iA.pts[0])
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      report('AC3: Escape annuleert', mo.mode === 'none')
      // collineaire creatie → DEGENERATE object (statusmodel, geen crash)
      const lA = addMath('point', [{ x: 200, y: 200 }])
      const lB = addMath('point', [{ x: 210, y: 200 }])
      const lC = addMath('point', [{ x: 220, y: 200 }])
      mo.armConstruct('circle3pts')
      await clickMath(lA.pts[0]); await clickMath(lB.pts[0]); await clickMath(lC.pts[0])
      const iBad = objs().filter((o) => o.type === 'circle3pts').pop()
      report('AC3: collineair → degenerate object', !!iBad && iBad.props?.geoStatus === 'degenerate', iBad?.props?.geoStatus)
      madeIds.add(lA.id); madeIds.add(lB.id); madeIds.add(lC.id); madeIds.add(iBad?.id)
      mo.setMode('none')
    }

    // ---- AC4. history + load + render ----
    {
      const hA = addMath('point', [{ x: 300, y: 60 }])
      const hB = addMath('point', [{ x: 340, y: 60 }])
      const hC = addMath('point', [{ x: 300, y: 100 }])
      const hCC = addConstruct('circle3pts', [hA.id, hB.id, hC.id])
      mathUndo(page)
      report('AC4: undo verwijdert', !objs().some((o) => o.id === hCC.id))
      mathRedo(page)
      const hCC2 = objs().find((o) => o.id === hCC.id)
      // rechthoek bij A: center (320,80), r=hypot(20,20)≈28.284
      report('AC4: redo herstelt + resolved', !!hCC2 && hCC2.props?.geoStatus === 'valid' && hCC2.pts.length === 2 && near(hCC2.props.r, Math.hypot(20, 20), 1e-6), JSON.stringify(hCC2?.props))
      // duplicaat
      const clone = JSON.parse(JSON.stringify(byId(hCC.id)))
      clone.id = 'mclone_ac4'
      mutateMath(page, (os) => os.push(clone))
      report('AC4: dup resolved', byId('mclone_ac4')?.props?.geoStatus === 'valid' && near(byId('mclone_ac4').props.r, Math.hypot(20, 20), 1e-6))
      mutateMath(page, (os) => { const i = os.findIndex((x) => x.id === 'mclone_ac4'); if (i >= 0) os.splice(i, 1) })
      // load: Page.fromJSON lazy-resolve
      const pgC = Page.fromJSON({
        page_id: 'pg-ac', page_name: 'AC',
        extensions: { math: { objects: [
          { id: 'acc1', type: 'point', pts: [{ x: 0, y: 0 }] },
          { id: 'acc2', type: 'point', pts: [{ x: 4, y: 0 }] },
          { id: 'acc3', type: 'point', pts: [{ x: 0, y: 3 }] },
          { id: 'acc4', type: 'circle3pts', anchors: ['acc1', 'acc2', 'acc3'], pts: [], props: { derived: true } },
        ] } },
      })
      const co = mathObjects(pgC).find((o) => o.id === 'acc4')
      report('AC4: load lazy-resolve', co?.props?.geoStatus === 'valid' && nearPt(co.pts[0], 2, 1.5, 1e-6) && near(co.props.r, 2.5, 1e-6), JSON.stringify([co?.props, co?.pts]))
      // render + hit + bounds (incl. born-degenerate iBad uit AC3 → pts=[] guard)
      const anyC = objs().find((o) => o.type === 'circle3pts' && o.pts.length === 2)
      report('AC4: hit-test ring', !!anyC && hitTestObject(anyC, { x: anyC.pts[0].x + anyC.props.r, y: anyC.pts[0].y }, 0.5) === true)
      report('AC4: bounds', (() => { const b = objectMathBounds(anyC, { cfg: mathConfig(page) }); return !!b && b.x1 >= b.x0 })())
      const cv = document.createElement('canvas'); cv.width = 400; cv.height = 300
      let threw = false
      try { renderMathObjects(cv.getContext('2d'), { x: 0, y: 0, z: 1 }, 400, 300, 1, mathConfig(page), objs().filter((o) => o.type === 'circle3pts'), null) } catch (e) { threw = true }
      report('AC4: render geen crash', !threw)
      madeIds.add(hA.id); madeIds.add(hB.id); madeIds.add(hC.id); madeIds.add(hCC.id)
    }
  }

  // ===================== AD. G0-D6.1 — RAAKLIJN IN CIRKELPUNT =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus

    // ---- AD1. solver (puur) ----
    {
      // cirkel C=(0,0), randpunt E=(5,0) → raaklijn = verticale lijn x=5
      const cC = { id: 'adC', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 5, y: 0 }] }
      const byM = new Map([cC].map((o) => [o.id, o]))
      const t = solveConstructObject({ type: 'tangentAt', anchors: ['adC'] }, byM)
      const vert = t.ok && Math.abs(t.pts[0].x - 5) < 1e-9 && Math.abs(t.pts[1].x - 5) < 1e-9
      report('AD1: raaklijn ⊥ straal (x=5)', t.ok && vert, JSON.stringify(t.pts))
      // lijn gaat door het randpunt (5,0)
      const onE = t.ok && Math.abs((t.pts[1].y - t.pts[0].y) * (5 - t.pts[0].x) - (t.pts[1].x - t.pts[0].x) * (0 - t.pts[0].y)) < 1e-6
      report('AD1: door randpunt', onE)
      // anchor-soorten/structuur
      const pA = { id: 'adP', type: 'point', pts: [{ x: 1, y: 1 }] }
      const byM2 = new Map([cC, pA].map((o) => [o.id, o]))
      const t2 = solveConstructObject({ type: 'tangentAt', anchors: ['adP'] }, byM2)
      const t3 = solveConstructObject({ type: 'tangentAt', anchors: ['adC', 'adP'] }, byM2)
      const t4 = solveConstructObject({ type: 'tangentAt', anchors: ['adG'] }, byM)
      report('AD1: punt-anker → invalid', !t2.ok && t2.status === GEO_STATUS.INVALID_DEPENDENCY, t2.status)
      report('AD1: 2 ankers → invalid', !t3.ok && t3.status === GEO_STATUS.INVALID_DEPENDENCY, t3.status)
      report('AD1: missing parent', !t4.ok && t4.status === GEO_STATUS.MISSING_PARENT, t4.status)
      // r=0 → degenerate
      const cD = { id: 'adD', type: 'circle', pts: [{ x: 2, y: 2 }, { x: 2, y: 2 }] }
      const byM3 = new Map([cD].map((o) => [o.id, o]))
      const t5 = solveConstructObject({ type: 'tangentAt', anchors: ['adD'] }, byM3)
      report('AD1: r=0 → degenerate', !t5.ok && t5.status === GEO_STATUS.DEGENERATE, t5.status)
      // ale straal: E=(0,5) → horizontale raaklijn y=5
      const cV = { id: 'adV', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 0, y: 5 }] }
      const byM4 = new Map([cV].map((o) => [o.id, o]))
      const t6 = solveConstructObject({ type: 'tangentAt', anchors: ['adV'] }, byM4)
      report('AD1: vert straal → horiz raaklijn', t6.ok && Math.abs(t6.pts[0].y - 5) < 1e-9 && Math.abs(t6.pts[1].y - 5) < 1e-9, JSON.stringify(t6.pts))
      // als linedef bruikbaar
      const vA = { id: 'advA', type: 'point', pts: [{ x: -5, y: 3 }] }
      const vB = { id: 'advB', type: 'point', pts: [{ x: 5, y: 3 }] }
      const tanObj = { id: 'adT', type: 'tangentAt', pts: t.ok ? t.pts : [], anchors: ['adC'] }
      const byM5 = new Map([tanObj, vA, vB].map((o) => [o.id, o]))
      const li = solveConstructObject({ type: 'lineIntersection', anchors: ['adT', 'advA', 'advB'] }, byM5)
      report('AD1: lineIntersection met tangentAt', li.ok && nearPt(li.pts[0], 5, 3, 1e-6), JSON.stringify(li.pts))
      report('AD1: anchorGeomOf kind line', anchorGeomOf(tanObj)?.kind === 'line')
    }

    // ---- AD2. dependencies + herstel ----
    {
      const cA = addMath('circle', [{ x: 400, y: 80 }, { x: 405, y: 80 }]) // C=(400,80) r=5
      const tan = addConstruct('tangentAt', [cA.id])
      report('AD2: tangentAt valid', st(tan.id) === 'valid', st(tan.id))
      const tp = byId(tan.id).pts
      report('AD2: raaklijn x=405', near(tp[0].x, 405, 1e-6) && near(tp[1].x, 405, 1e-6), JSON.stringify(tp))
      // randpunt verplaatsen → raaklijn draait mee
      mutateMath(page, (os) => { os.find((o) => o.id === cA.id).pts[1] = { x: 400, y: 85 } })
      const tp2 = byId(tan.id).pts
      report('AD2: randpunt verplaatst → horizontale raaklijn', st(tan.id) === 'valid' && near(tp2[0].y, 85, 1e-6) && near(tp2[1].y, 85, 1e-6), JSON.stringify(tp2))
      // r→0 → degenerate → herstel
      mutateMath(page, (os) => { os.find((o) => o.id === cA.id).pts[1] = { x: 400, y: 80 } })
      report('AD2: r=0 → degenerate', st(tan.id) === 'degenerate', st(tan.id))
      mutateMath(page, (os) => { os.find((o) => o.id === cA.id).pts[1] = { x: 404, y: 80 } })
      report('AD2: herstel → valid', st(tan.id) === 'valid', st(tan.id))
      // child van tangentAt → blocked bij degenerate
      const hA = addMath('point', [{ x: 402, y: 85 }])
      const hB = addMath('point', [{ x: 408, y: 85 }])
      const li2 = addConstruct('lineIntersection', [tan.id, hA.id, hB.id])
      mutateMath(page, (os) => { os.find((o) => o.id === cA.id).pts[1] = { x: 400, y: 80 } })
      report('AD2: kind blocked bij r=0', st(li2.id) === 'blocked' || st(li2.id) === 'degenerate', st(li2.id))
      mutateMath(page, (os) => { os.find((o) => o.id === cA.id).pts[1] = { x: 404, y: 80 } })
      report('AD2: keten hersteld', st(tan.id) === 'valid' && st(li2.id) === 'valid')
      // circle3pts als parent
      const tA3 = addMath('point', [{ x: 450, y: 60 }])
      const tB3 = addMath('point', [{ x: 470, y: 60 }])
      const tC3 = addMath('point', [{ x: 450, y: 80 }])
      const cc3 = addConstruct('circle3pts', [tA3.id, tB3.id, tC3.id])
      const tan3 = addConstruct('tangentAt', [cc3.id])
      report('AD2: tangentAt op circle3pts', st(tan3.id) === 'valid', st(tan3.id))
      ;[cA, tan, hA, hB, li2, tA3, tB3, tC3, cc3, tan3].forEach((o) => madeIds.add(o.id))
    }

    // ---- AD3. interactie ----
    {
      const iC = addMath('circle', [{ x: -150, y: 120 }, { x: -145, y: 120 }])
      mo.armConstruct('tangentAt')
      report('AD3: armed + hint cirkel', mo.mode === 'insert' && /cirkel/.test(mo.armed?.hint || ''), mo.armed?.hint)
      // punt-klik wordt geweigerd (wil cirkel)
      const iP = addMath('point', [{ x: -147, y: 125 }])
      await clickMath(iP.pts[0])
      report('AD3: punt geweigerd', mo.armed?.anchors?.length === 0, JSON.stringify(mo.armed?.anchors))
      await clickMath({ x: -150, y: 120 }) // cirkel-centrum
      const iT = objs().filter((o) => o.type === 'tangentAt').pop()
      report('AD3: object aangemaakt', !!iT && iT.props?.geoStatus === 'valid' && iT.anchors?.[0] === iC.id, JSON.stringify(iT?.props))
      madeIds.add(iT?.id); madeIds.add(iC.id); madeIds.add(iP.id)
      // Escape
      mo.armConstruct('tangentAt')
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      report('AD3: Escape annuleert', mo.mode === 'none')
    }

    // ---- AD4. history + load + render ----
    {
      const hC = addMath('circle', [{ x: -250, y: -60 }, { x: -245, y: -60 }])
      const hT = addConstruct('tangentAt', [hC.id])
      mathUndo(page)
      report('AD4: undo verwijdert', !objs().some((o) => o.id === hT.id))
      mathRedo(page)
      const hT2 = objs().find((o) => o.id === hT.id)
      report('AD4: redo herstelt', !!hT2 && hT2.props?.geoStatus === 'valid')
      const clone = JSON.parse(JSON.stringify(byId(hT.id)))
      clone.id = 'mclone_ad4'
      mutateMath(page, (os) => os.push(clone))
      report('AD4: dup resolved', byId('mclone_ad4')?.props?.geoStatus === 'valid')
      mutateMath(page, (os) => { const i = os.findIndex((x) => x.id === 'mclone_ad4'); if (i >= 0) os.splice(i, 1) })
      const pgD = Page.fromJSON({
        page_id: 'pg-ad', page_name: 'AD',
        extensions: { math: { objects: [
          { id: 'adc1', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 3, y: 0 }], props: { r: 3 } },
          { id: 'adt1', type: 'tangentAt', anchors: ['adc1'], pts: [], props: { derived: true } },
        ] } },
      })
      const do_ = mathObjects(pgD).find((o) => o.id === 'adt1')
      report('AD4: load lazy-resolve', do_?.props?.geoStatus === 'valid' && Math.abs(do_.pts[0].x - 3) < 1e-6, JSON.stringify(do_?.props))
      const anyT = byId(hT.id)
      report('AD4: hit-test', !!anyT && hitTestObject(anyT, { x: -245, y: -55 }, 0.5) === true)
      report('AD4: bounds', (() => { const b = objectMathBounds(anyT, { cfg: mathConfig(page) }); return !!b && b.x1 >= b.x0 })())
      const cv = document.createElement('canvas'); cv.width = 400; cv.height = 300
      let threw = false
      try { renderMathObjects(cv.getContext('2d'), { x: 0, y: 0, z: 1 }, 400, 300, 1, mathConfig(page), objs().filter((o) => o.type === 'tangentAt'), null) } catch (e) { threw = true }
      report('AD4: render geen crash', !threw)
      madeIds.add(hC.id); madeIds.add(hT.id)
    }
  }

  // ===================== AE. G0-D6.2 — RAAKLIJNEN UIT PUNT =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus
    const distLine = (ln, p) => {
      const d = { x: ln.pts[1].x - ln.pts[0].x, y: ln.pts[1].y - ln.pts[0].y }
      const dd = Math.hypot(d.x, d.y)
      return Math.abs(d.x * (p.y - ln.pts[0].y) - d.y * (p.x - ln.pts[0].x)) / dd
    }
    const onLine = (p, a, b) => {
      const d = { x: b.x - a.x, y: b.y - a.y }
      const w = { x: p.x - a.x, y: p.y - a.y }
      return Math.abs(d.x * w.y - d.y * w.x) <= 1e-6 * Math.max(1, Math.hypot(d.x, d.y) * Math.hypot(w.x, w.y))
    }

    // ---- AE1. solver (puur) ----
    {
      // C=(0,0) r=5, P=(13,0): d=13 → T±=(25/13, ±60/13)
      const cC = { id: 'aeC', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 5, y: 0 }] }
      const pP = { id: 'aeP', type: 'point', pts: [{ x: 13, y: 0 }] }
      const byM = new Map([cC, pP].map((o) => [o.id, o]))
      const t1 = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeP', 'aeC'] }, byM)
      const t2 = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeP', 'aeC'], props: { branch: 'second' } }, byM)
      const p0 = { x: 13, y: 0 }
      report('AE1: beide takken door P', t1.ok && t2.ok && onLine(p0, t1.pts[0], t1.pts[1]) && onLine(p0, t2.pts[0], t2.pts[1]), JSON.stringify([t1.pts, t2.pts]))
      // afstand centrum→lijn = r voor beide
      report('AE1: dist(C,lijn)=r', t1.ok && t2.ok && near(distLine(t1, { x: 0, y: 0 }), 5, 1e-6) && near(distLine(t2, { x: 0, y: 0 }), 5, 1e-6))
      // takken verschillend
      report('AE1: takken verschillend', t1.ok && t2.ok && (Math.abs(t1.pts[0].x - t2.pts[0].x) > 1e-6 || Math.abs(t1.pts[0].y - t2.pts[0].y) > 1e-6))
      // branch-identiteit: first = linkerkant van c→p → voetpunt heeft y>0
      const f1 = t1.ok ? perpendicularFootPoint({ x: 0, y: 0 }, t1.pts[0], t1.pts[1]) : null
      const f2 = t2.ok ? perpendicularFootPoint({ x: 0, y: 0 }, t2.pts[0], t2.pts[1]) : null
      report('AE1: first = links van c→p', !!f1 && f1.y > 0 && !!f2 && f2.y < 0, JSON.stringify([f1, f2]))
      // default + ongeldige branch → first
      const tD = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeP', 'aeC'] }, byM)
      const tB = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeP', 'aeC'], props: { branch: 'bogus' } }, byM)
      report('AE1: default+ongeldig → first', tD.ok && tB.ok && nearPt(tB.pts[0], t1.pts[0].x, t1.pts[0].y, 1e-9) && nearPt(tB.pts[1], t1.pts[1].x, t1.pts[1].y, 1e-9))
      // tangentie: P op cirkel (5,0) → beide branches VALID + coincident, lijn x=5
      const pT = { id: 'aeT', type: 'point', pts: [{ x: 5, y: 0 }] }
      const byT = new Map([cC, pT].map((o) => [o.id, o]))
      const tg1 = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeT', 'aeC'] }, byT)
      const tg2 = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeT', 'aeC'], props: { branch: 'second' } }, byT)
      report('AE1: tangentie beide valid', tg1.ok && tg2.ok, JSON.stringify([tg1.status, tg2.status]))
      report('AE1: tangentie coincident + x=5', tg1.ok && tg2.ok && Math.abs(tg1.pts[0].x - 5) < 1e-6 && Math.abs(tg2.pts[0].x - 5) < 1e-6 && nearPt(tg1.pts[0], tg2.pts[0].x, tg2.pts[0].y, 1e-6), JSON.stringify([tg1.pts, tg2.pts]))
      // binnen cirkel → degenerate; net buiten → valid
      const pI = { id: 'aeI', type: 'point', pts: [{ x: 3, y: 0 }] }
      const pO = { id: 'aeO', type: 'point', pts: [{ x: 5.0001, y: 0 }] }
      const byIO = new Map([cC, pI, pO].map((o) => [o.id, o]))
      const ti = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeI', 'aeC'] }, byIO)
      const to = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeO', 'aeC'] }, byIO)
      report('AE1: binnen → degenerate', !ti.ok && ti.status === GEO_STATUS.DEGENERATE, ti.status)
      report('AE1: net buiten → valid', to.ok, to.status)
      // r=0 en p=c → degenerate
      const cZ = { id: 'aeZ', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 0, y: 0 }] }
      const pC0 = { id: 'aeC0', type: 'point', pts: [{ x: 0, y: 0 }] }
      const byZ = new Map([cZ, pC0].map((o) => [o.id, o]))
      const tz = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeC0', 'aeZ'] }, byZ)
      // p ≡ c bij geldige straal → degenerate
      const pCc = { id: 'aePc', type: 'point', pts: [{ x: 0, y: 0 }] }
      const byPc = new Map([cC, pCc].map((o) => [o.id, o]))
      const tc = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aePc', 'aeC'] }, byPc)
      report('AE1: r=0 → degenerate', !tz.ok && tz.status === GEO_STATUS.DEGENERATE, tz.status)
      report('AE1: p=c → degenerate', !tc.ok && tc.status === GEO_STATUS.DEGENERATE, tc.status)
      // anchor-structuur: punt eerst, cirkelStrict laatste
      const tRev = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeC', 'aeP'] }, byM)
      const t1a = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeP'] }, byM)
      const t3a = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeP', 'aeC', 'aeP'] }, byM)
      report('AE1: omgekeerde volgorde → invalid', !tRev.ok && tRev.status === GEO_STATUS.INVALID_DEPENDENCY, tRev.status)
      report('AE1: 1/3 ankers → invalid', !t1a.ok && t1a.status === GEO_STATUS.INVALID_DEPENDENCY && !t3a.ok)
      const tM = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeP', 'aeG'] }, byM)
      report('AE1: missing parent', !tM.ok && tM.status === GEO_STATUS.MISSING_PARENT, tM.status)
      const cS = { id: 'aeS', type: 'segment', pts: [{ x: 0, y: 0 }, { x: 1, y: 0 }] }
      const bySG = new Map([pP, cS].map((o) => [o.id, o]))
      const tSG = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aeP', 'aeS'] }, bySG)
      report('AE1: segment als cirkel → invalid', !tSG.ok && tSG.status === GEO_STATUS.INVALID_DEPENDENCY, tSG.status)
      // kleine/grote cirkels + grote coords
      const cSm = { id: 'aeSm', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 0.5, y: 0 }] }
      const pSm = { id: 'aePSm', type: 'point', pts: [{ x: 2, y: 0 }] }
      const bySm = new Map([cSm, pSm].map((o) => [o.id, o]))
      const tSm = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aePSm', 'aeSm'] }, bySm)
      report('AE1: kleine cirkel r=0.5', tSm.ok && near(distLine(tSm, { x: 0, y: 0 }), 0.5, 1e-9))
      const cBg = { id: 'aeBg', type: 'circle', pts: [{ x: 1e6, y: 1e6 }, { x: 1e6 + 10, y: 1e6 }] }
      const pBg = { id: 'aePBg', type: 'point', pts: [{ x: 1e6 + 26, y: 1e6 }] }
      const byBg = new Map([cBg, pBg].map((o) => [o.id, o]))
      const tBg = solveConstructObject({ type: 'tangentFromPoint', anchors: ['aePBg', 'aeBg'] }, byBg)
      report('AE1: grote coords', tBg.ok && near(distLine(tBg, { x: 1e6, y: 1e6 }), 10, 1e-6), JSON.stringify(tBg.pts))
      report('AE1: anchorGeomOf kind line', anchorGeomOf({ type: 'tangentFromPoint', pts: t1.ok ? t1.pts : [] })?.kind === 'line')
    }

    // ---- AE2. dependencies + herstel ----
    {
      const pP = addMath('point', [{ x: 500, y: 100 }])
      const cC = addMath('circle', [{ x: 480, y: 100 }, { x: 485, y: 100 }]) // C=(480,100) r=5, d=20
      const t1 = addConstruct('tangentFromPoint', [pP.id, cC.id])
      report('AE2: tangentFromPoint valid', st(t1.id) === 'valid', st(t1.id))
      report('AE2: door P', t1.pts.length === 2 && onLine(pP.pts[0], t1.pts[0], t1.pts[1]))
      report('AE2: dist(C,lijn)=r', near(distLine(t1, { x: 480, y: 100 }), 5, 1e-6))
      // punt binnen cirkel → degenerate → kind blocked → herstel
      mutateMath(page, (os) => { os.find((o) => o.id === pP.id).pts[0] = { x: 482, y: 100 } }) // d=2<5
      report('AE2: binnen → degenerate', st(t1.id) === 'degenerate', st(t1.id))
      const kid = addConstruct('perpFoot', [pP.id, t1.id])
      report('AE2: kind blocked', st(kid.id) === 'blocked' || st(kid.id) === 'degenerate', st(kid.id))
      mutateMath(page, (os) => { os.find((o) => o.id === pP.id).pts[0] = { x: 500, y: 100 } })
      report('AE2: herstel → valid', st(t1.id) === 'valid' && st(kid.id) === 'valid')
      // cirkel verplaatsen → takken stabil blijven (branch first consistent)
      const t1b = addConstruct('tangentFromPoint', [pP.id, cC.id])
      mutateMath(page, (os) => { os.find((o) => o.id === cC.id).pts[0] = { x: 490, y: 100 } }) // C=(490,100), d=10
      const tb = byId(t1b.id)
      report('AE2: cirkel verplaatst → herberekend', st(t1b.id) === 'valid' && near(distLine(tb, { x: 490, y: 100 }), 5, 1e-6), JSON.stringify(tb.pts))
      // punt om cirkel bewegen → branch stabiel (first blijft links van c→p)
      mutateMath(page, (os) => { os.find((o) => o.id === pP.id).pts[0] = { x: 500, y: 120 } }) // nu c→p=(10,20)
      const tb2 = byId(t1b.id)
      const f = tb2.pts ? perpendicularFootPoint({ x: 490, y: 100 }, tb2.pts[0], tb2.pts[1]) : null
      // first = links van c→p: cross(û, T−C) > 0 met û=(10,20)/√500
      const cr = f ? (10 / Math.sqrt(500)) * (f.y - 100) - (20 / Math.sqrt(500)) * (f.x - 490) : 0
      report('AE2: branch stabiel na verplaatsing', st(t1b.id) === 'valid' && !!f && cr > 0, JSON.stringify([tb2.pts, f, cr]))
      ;[pP, cC, t1, kid, t1b].forEach((o) => madeIds.add(o.id))
    }

    // ---- AE3. interactie ----
    {
      const iP = addMath('point', [{ x: 550, y: 150 }])
      const iC = addMath('circle', [{ x: 530, y: 150 }, { x: 535, y: 150 }]) // d=20, r=5
      mo.armConstruct('tangentFromPoint')
      report('AE3: armed + hint punt', mo.mode === 'insert' && /punt P/.test(mo.armed?.hint || ''), mo.armed?.hint)
      // cirkel-eerst geweigerd (wil punt)
      await clickMath({ x: 530, y: 150 })
      report('AE3: cirkel als punt geweigerd', mo.armed?.anchors?.length === 0)
      await clickMath(iP.pts[0])
      report('AE3: punt → hint cirkel', /cirkel/.test(mo.armed?.hint || ''), mo.armed?.hint)
      // punt als tweede anker geweigerd (wil cirkel)
      const iP2 = addMath('point', [{ x: 560, y: 150 }])
      await clickMath(iP2.pts[0])
      report('AE3: punt als cirkel geweigerd', mo.armed?.anchors?.length === 1)
      await clickMath({ x: 530, y: 150 })
      report('AE3: pickMode actief', mo.armed?.pickMode === true && /raaklijn/.test(mo.armed?.hint || ''), mo.armed?.hint)
      // klik nabij eerste kandidaat — vindtak via probe
      const byIdM = new Map(objs().map((x) => [x.id, x]))
      const pr1 = solveConstructObject({ type: 'tangentFromPoint', anchors: mo.armed.anchors, props: { branch: 'first' } }, byIdM)
      const pr2 = solveConstructObject({ type: 'tangentFromPoint', anchors: mo.armed.anchors, props: { branch: 'second' } }, byIdM)
      // klik midden op de first-lijn (verlengd)
      const mp = { x: (pr1.pts[0].x + pr1.pts[1].x) / 2, y: (pr1.pts[0].y + pr1.pts[1].y) / 2 }
      await clickMath(mp)
      const iT = objs().filter((o) => o.type === 'tangentFromPoint').pop()
      report('AE3: tak first gekozen', !!iT && iT.props?.branch === 'first' && iT.props?.geoStatus === 'valid', JSON.stringify(iT?.props))
      madeIds.add(iT?.id); madeIds.add(iP.id); madeIds.add(iP2.id); madeIds.add(iC.id)
      // punt binnen cirkel → cirkel-klik geweigerd, flow blijft bij punt-stap
      const iIn = addMath('point', [{ x: 532, y: 150 }])
      mo.armConstruct('tangentFromPoint')
      await clickMath(iIn.pts[0])
      await clickMath({ x: 530, y: 150 })
      report('AE3: binnen-cirkel cirkel geweigerd', mo.armed && !mo.armed.pickMode && mo.armed.anchors.length === 1 && /binnen/.test(mo.armed?.hint || ''), JSON.stringify({ a: mo.armed?.anchors, h: mo.armed?.hint }))
      madeIds.add(iIn.id)
      // Escape in pickMode
      mo.armConstruct('tangentFromPoint')
      await clickMath(iP.pts[0]); await clickMath({ x: 530, y: 150 })
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      report('AE3: Escape annuleert', mo.mode === 'none')
      mo.setMode('none')
    }

    // ---- AE4. history + load + render ----
    {
      const hP = addMath('point', [{ x: 600, y: 200 }])
      const hC = addMath('circle', [{ x: 580, y: 200 }, { x: 585, y: 200 }])
      const hT = addConstruct('tangentFromPoint', [hP.id, hC.id])
      mathUndo(page)
      report('AE4: undo verwijdert', !objs().some((o) => o.id === hT.id))
      mathRedo(page)
      const hT2 = objs().find((o) => o.id === hT.id)
      report('AE4: redo herstelt', !!hT2 && hT2.props?.geoStatus === 'valid')
      const clone = JSON.parse(JSON.stringify(byId(hT.id)))
      clone.id = 'mclone_ae4'
      mutateMath(page, (os) => os.push(clone))
      report('AE4: dup resolved', byId('mclone_ae4')?.props?.geoStatus === 'valid')
      mutateMath(page, (os) => { const i = os.findIndex((x) => x.id === 'mclone_ae4'); if (i >= 0) os.splice(i, 1) })
      const pgE = Page.fromJSON({
        page_id: 'pg-ae', page_name: 'AE',
        extensions: { math: { objects: [
          { id: 'aep1', type: 'point', pts: [{ x: 13, y: 0 }] },
          { id: 'aec1', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 5, y: 0 }], props: { r: 5 } },
          { id: 'aet1', type: 'tangentFromPoint', anchors: ['aep1', 'aec1'], pts: [], props: { derived: true } },
          { id: 'aet2', type: 'tangentFromPoint', anchors: ['aep1', 'aec1'], pts: [], props: { derived: true, branch: 'second' } },
        ] } },
      })
      const eo = mathObjects(pgE)
      const e1 = eo.find((o) => o.id === 'aet1'), e2 = eo.find((o) => o.id === 'aet2')
      const eF1 = e1?.pts ? perpendicularFootPoint({ x: 0, y: 0 }, e1.pts[0], e1.pts[1]) : null
      const eF2 = e2?.pts ? perpendicularFootPoint({ x: 0, y: 0 }, e2.pts[0], e2.pts[1]) : null
      report('AE4: load first+second', e1?.props?.geoStatus === 'valid' && e2?.props?.geoStatus === 'valid' && !!eF1 && eF1.y > 0 && !!eF2 && eF2.y < 0, JSON.stringify([eF1, eF2]))
      const anyE = objs().find((o) => o.type === 'tangentFromPoint')
      report('AE4: hit-test', !!anyE && hitTestObject(anyE, anyE.pts[0], 0.5) === true)
      report('AE4: bounds', (() => { const b = objectMathBounds(anyE, { cfg: mathConfig(page) }); return !!b && b.x1 >= b.x0 })())
      const cv = document.createElement('canvas'); cv.width = 400; cv.height = 300
      let threw = false
      try { renderMathObjects(cv.getContext('2d'), { x: 0, y: 0, z: 1 }, 400, 300, 1, mathConfig(page), objs().filter((o) => o.type === 'tangentFromPoint' || o.type === 'tangentAt'), null) } catch (e) { threw = true }
      report('AE4: render geen crash', !threw)
      madeIds.add(hP.id); madeIds.add(hC.id); madeIds.add(hT.id)
    }
  }

  // ===================== AF. G0-D6.4 — TANGENTCLASSIFICATIE =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus
    const distLine = (ln, p) => {
      const d = { x: ln.pts[1].x - ln.pts[0].x, y: ln.pts[1].y - ln.pts[0].y }
      const dd = Math.hypot(d.x, d.y)
      return Math.abs(d.x * (p.y - ln.pts[0].y) - d.y * (p.x - ln.pts[0].x)) / dd
    }
    const coincident = (r1, r2) => !!(r1?.pts?.length >= 2 && r2?.pts?.length >= 2 &&
      r1.pts.every((p, i) => near(p.x, r2.pts[i].x, 1e-9) && near(p.y, r2.pts[i].y, 1e-9)))
    const tangentOk = (ln, C, P, r) => {
      // raaklijn uit P: P ligt op de lijn én dist(C, lijn) = r
      // (de ｜CP-lijnrichtingscheck geldt alleen bij exacte tangentie)
      const v = { x: ln.pts[1].x - ln.pts[0].x, y: ln.pts[1].y - ln.pts[0].y }
      const w = { x: P.x - ln.pts[0].x, y: P.y - ln.pts[0].y }
      const onLineCr = Math.abs(v.x * w.y - v.y * w.x)
      const scale = Math.hypot(v.x, v.y) * Math.hypot(w.x, w.y)
      return onLineCr <= 1e-6 * Math.max(1, scale) && near(distLine(ln, C), r, 1e-6)
    }

    // ---- AF1. solver-klassificatie ----
    {
      // exact tangentie: C=(0,0) r=5, P=(5,0) → d=r → twee samenvallende takken
      const cC = { id: 'afC', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 5, y: 0 }] }
      const pOn = { id: 'afP', type: 'point', pts: [{ x: 5, y: 0 }] }
      const byM = new Map([cC, pOn].map((o) => [o.id, o]))
      const t = tangentFromPointLines(pOn.pts[0], { x: 0, y: 0 }, 5)
      report('AF1: tangentie → beide takken', !!t && !!t.l1 && !!t.l2, JSON.stringify(t))
      report('AF1: takken samenvallend', !!t && coincident({ pts: [t.l1.a, t.l1.b] }, { pts: [t.l2.a, t.l2.b] }))
      const s1 = solveConstructObject({ type: 'tangentFromPoint', anchors: ['afP', 'afC'] }, byM)
      const s2 = solveConstructObject({ type: 'tangentFromPoint', anchors: ['afP', 'afC'], props: { branch: 'second' } }, byM)
      report('AF1: beide branches VALID + identiek', s1.ok && s2.ok && coincident(s1, s2) && tangentOk(s1, { x: 0, y: 0 }, pOn.pts[0], 5))
      // tangentlijn is verticaal x=5 (⊥ straal (5,0))
      report('AF1: raaklijn x=5', near(s1.pts[0].x, 5, 1e-9) && near(s1.pts[1].x, 5, 1e-9), JSON.stringify(s1.pts))
      // tangentie in andere richtingen: C=(0,0) r=3, P=(0,3) → horizontale lijn y=3
      const pN = { id: 'afPN', type: 'point', pts: [{ x: 0, y: 3 }] }
      const cN = { id: 'afCN', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 3, y: 0 }] }
      const byN = new Map([cN, pN].map((o) => [o.id, o]))
      const sN = solveConstructObject({ type: 'tangentFromPoint', anchors: ['afPN', 'afCN'] }, byN)
      report('AF1: verticale straal → y=3', sN.ok && near(sN.pts[0].y, 3, 1e-9) && near(sN.pts[1].y, 3, 1e-9), JSON.stringify(sN.pts))
      // bijna-tangentie binnen tolerantie: d²−r²=1e-8 < tol=2.5e-8 → tangentclassificatie
      const pEps = { id: 'afPE', type: 'point', pts: [{ x: 5 + 1e-9, y: 0 }] } // d²−r² ≈ 1e-8
      const sE = solveConstructObject({ type: 'tangentFromPoint', anchors: ['afPE', 'afC'] }, new Map([cC, pEps].map((o) => [o.id, o])))
      const sE2 = solveConstructObject({ type: 'tangentFromPoint', anchors: ['afPE', 'afC'], props: { branch: 'second' } }, new Map([cC, pEps].map((o) => [o.id, o])))
      report('AF1: net-buiten binnen tol → coincident', sE.ok && sE2.ok && coincident(sE, sE2), JSON.stringify([sE.pts, sE2.pts]))
      // net binnen, buiten tolerantie: d=4.999999 → d²−r²≈−1e-5 < −2.5e-8 → geensolutions
      const pIn = { id: 'afPI', type: 'point', pts: [{ x: 4.999999, y: 0 }] }
      const sI = solveConstructObject({ type: 'tangentFromPoint', anchors: ['afPI', 'afC'] }, new Map([cC, pIn].map((o) => [o.id, o])))
      report('AF1: net-binnen → geen raaklijnen', !sI.ok && sI.status === GEO_STATUS.DEGENERATE, sI.status)
      // net buiten, buiten tolerantie: d=5.000001 → twee DISTINCTE takken
      const pOut = { id: 'afPO', type: 'point', pts: [{ x: 5.000001, y: 0 }] }
      const sO = solveConstructObject({ type: 'tangentFromPoint', anchors: ['afPO', 'afC'] }, new Map([cC, pOut].map((o) => [o.id, o])))
      const sO2 = solveConstructObject({ type: 'tangentFromPoint', anchors: ['afPO', 'afC'], props: { branch: 'second' } }, new Map([cC, pOut].map((o) => [o.id, o])))
      report('AF1: net-buiten → twee takken', sO.ok && sO2.ok && !coincident(sO, sO2) && tangentOk(sO, { x: 0, y: 0 }, pOut.pts[0], 5) && tangentOk(sO2, { x: 0, y: 0 }, pOut.pts[0], 5))
      // grote coordinaten tangentie: C=(1e6,1e6) r=10, P=(1e6+10,1e6)
      const cB = { id: 'afCB', type: 'circle', pts: [{ x: 1e6, y: 1e6 }, { x: 1e6 + 10, y: 1e6 }] }
      const pB = { id: 'afPB', type: 'point', pts: [{ x: 1e6 + 10, y: 1e6 }] }
      const sB = solveConstructObject({ type: 'tangentFromPoint', anchors: ['afPB', 'afCB'] }, new Map([cB, pB].map((o) => [o.id, o])))
      const sB2 = solveConstructObject({ type: 'tangentFromPoint', anchors: ['afPB', 'afCB'], props: { branch: 'second' } }, new Map([cB, pB].map((o) => [o.id, o])))
      report('AF1: grote coords tangentie', sB.ok && sB2.ok && coincident(sB, sB2) && near(distLine(sB, { x: 1e6, y: 1e6 }), 10, 1e-6), JSON.stringify(sB.pts))
      // kleine cirkel tangentie: r=0.5, P=(0.5,0)
      const cSm = { id: 'afCS', type: 'circle', pts: [{ x: 0, y: 0 }, { x: 0.5, y: 0 }] }
      const pSm = { id: 'afPS', type: 'point', pts: [{ x: 0.5, y: 0 }] }
      const sSm = solveConstructObject({ type: 'tangentFromPoint', anchors: ['afPS', 'afCS'] }, new Map([cSm, pSm].map((o) => [o.id, o])))
      report('AF1: kleine cirkel tangentie', sSm.ok && near(distLine(sSm, { x: 0, y: 0 }), 0.5, 1e-9))
    }

    // ---- AF2. dependency + herstel rond de tangentgrens ----
    {
      const pP = addMath('point', [{ x: 700, y: 300 }]) // buiten cirkel C=(690,300) r=5 → d=10
      const cC = addMath('circle', [{ x: 690, y: 300 }, { x: 695, y: 300 }])
      const t1 = addConstruct('tangentFromPoint', [pP.id, cC.id])
      report('AF2: setup', st(t1.id) === 'valid', st(t1.id))
      // P verplaatsen naar exact op de cirkel (695,300): d=5=r → beide takken coincident VALID
      await dragPointObj(pP, { x: 695, y: 300 })
      await sleep(10)
      const sSec = solveConstructObject({ type: 'tangentFromPoint', anchors: [pP.id, cC.id], props: { branch: 'second' } }, new Map(objs().map((o) => [o.id, o])))
      const tNow = byId(t1.id)
      report('AF2: op cirkel → VALID coincident', st(t1.id) === 'valid' && !!sSec.ok && coincident({ pts: tNow.pts }, sSec), st(t1.id))
      // P naar binnen (692,300): d=2 < r=5 → degenerate
      await dragPointObj(pP, { x: 692, y: 300 })
      await sleep(10)
      report('AF2: binnen → degenerate', st(t1.id) === 'degenerate', st(t1.id))
      // herstel: terug op cirkel
      await dragPointObj(pP, { x: 695, y: 300 })
      await sleep(10)
      report('AF2: herstel → valid', st(t1.id) === 'valid', st(t1.id))
      madeIds.add(pP.id); madeIds.add(cC.id); madeIds.add(t1.id)
    }

    // ---- AF3. interactie: tangentclassificatie in de UI-flow ----
    {
      const mo = app.mathOverlay
      const iC = addMath('circle', [{ x: 530, y: 350 }, { x: 535, y: 350 }]) // C=(530,350) r=5
      const iOn = addMath('point', [{ x: 535, y: 350 }])   // exact op cirkel
      const iIn = addMath('point', [{ x: 532, y: 350 }])   // binnen cirkel
      const iOut = addMath('point', [{ x: 500, y: 400 }])  // buiten cirkel
      // tangentie: cirkel-klik mag NIET worden afgewezen
      mo.armConstruct('tangentFromPoint')
      await clickMath(iOn.pts[0])
      await clickMath({ x: 530, y: 350 })
      report('AF3: tangentie → pickMode (niet afgewezen)', mo.armed?.pickMode === true, JSON.stringify({ a: mo.armed?.anchors, h: mo.armed?.hint }))
      report('AF3: tangentie-hint uniquely', /op de cirkel/.test(mo.armed?.hint || '') && /unieke/.test(mo.armed?.hint || ''), mo.armed?.hint)
      // één klik → constructie VALID met branch first
      await clickMath({ x: 535, y: 340 })
      const iT = objs().filter((o) => o.type === 'tangentFromPoint').pop()
      report('AF3: tangent-constructie VALID', !!iT && iT.props?.geoStatus === 'valid' && iT.props?.branch === 'first', JSON.stringify(iT?.props))
      report('AF3: raaklijn x=535', !!iT && near(iT.pts[0].x, 535, 1e-6) && near(iT.pts[1].x, 535, 1e-6), JSON.stringify(iT?.pts))
      madeIds.add(iT?.id)
      // binnen cirkel: geen fictieve kandidaat, correcte melding
      mo.armConstruct('tangentFromPoint')
      await clickMath(iIn.pts[0])
      await clickMath({ x: 530, y: 350 })
      report('AF3: binnen → geweigerd + correcte hint', mo.armed && !mo.armed.pickMode && /binnen de cirkel/.test(mo.armed?.hint || '') && !/op de cirkel/.test(mo.armed?.hint || ''), mo.armed?.hint)
      report('AF3: binnen → anchors teruggedraaid', mo.armed?.anchors?.length === 1, JSON.stringify(mo.armed?.anchors))
      // buiten cirkel: twee kandidaten + generieke hint
      // (na de binnen-reject staat de flow nog in cirkel-stap → herstarten)
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      mo.setMode('none')
      mo.armConstruct('tangentFromPoint')
      await clickMath(iOut.pts[0])
      await clickMath({ x: 530, y: 350 })
      report('AF3: buiten → twee-kandidaten flow', mo.armed?.pickMode === true && /klik bij de gewenste/.test(mo.armed?.hint || ''), mo.armed?.hint)
      const byIdF = new Map(objs().map((o) => [o.id, o]))
      const pr1 = solveConstructObject({ type: 'tangentFromPoint', anchors: mo.armed.anchors, props: { branch: 'first' } }, byIdF)
      const pr2 = solveConstructObject({ type: 'tangentFromPoint', anchors: mo.armed.anchors, props: { branch: 'second' } }, byIdF)
      report('AF3: buiten → takken verschillend', pr1.ok && pr2.ok && !coincident(pr1, pr2))
      // Escape annuleert
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      report('AF3: Escape annuleert', mo.mode === 'none')
      mo.setMode('none')
      madeIds.add(iC.id); madeIds.add(iOn.id); madeIds.add(iIn.id); madeIds.add(iOut.id)
    }

    // ---- AF4. undo/redo tangent-op-cirkel ----
    {
      const uP = addMath('point', [{ x: 600, y: 400 }])
      const uC = addMath('circle', [{ x: 580, y: 400 }, { x: 585, y: 400 }])
      const uT = addConstruct('tangentFromPoint', [uP.id, uC.id])
      // verplaats P op cirkel → tangentie
      await dragPointObj(uP, { x: 585, y: 400 })
      await sleep(10)
      report('AF4: verplaatst naar tangentie → valid', st(uT.id) === 'valid', st(uT.id))
      mathUndo(page)
      report('AF4: undo herstelt vorige pos', st(uT.id) === 'valid' && near(byId(uP.id).pts[0].x, 600, 1e-9))
      mathRedo(page)
      report('AF4: redo herstelt tangentie', st(uT.id) === 'valid' && near(byId(uP.id).pts[0].x, 585, 1e-9), JSON.stringify(byId(uP.id).pts))
      madeIds.add(uP.id); madeIds.add(uC.id); madeIds.add(uT.id)
    }
  }

  // ===================== AG. G0-D7 — ZWAARTEPUNT =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus

    // ---- AG1. solver (puur) ----
    {
      // symmetrisch: A=(0,0) B=(6,0) C=(3,6) → G=(3,2)
      const g = centroidOf({ x: 0, y: 0 }, { x: 6, y: 0 }, { x: 3, y: 6 })
      report('AG1: symmetrisch → (3,2)', !!g && nearPt(g, 3, 2), JSON.stringify(g))
      // ongelijkzijdig: (0,0),(10,0),(4,8) → (14/3, 8/3)
      const g2 = centroidOf({ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 4, y: 8 })
      report('AG1: ongelijkzijdig', !!g2 && near(g2.x, 14 / 3, 1e-9) && near(g2.y, 8 / 3, 1e-9), JSON.stringify(g2))
      // alle kwadranten: (-5,-5),(5,-5),(-5,5) → (-5/3,-5/3)
      const g3 = centroidOf({ x: -5, y: -5 }, { x: 5, y: -5 }, { x: -5, y: 5 })
      report('AG1: kwadranten', !!g3 && nearPt(g3, -5 / 3, -5 / 3, 1e-9), JSON.stringify(g3))
      // grote coords: 1e6-offset driehoek
      const g4 = centroidOf({ x: 1e6, y: 1e6 }, { x: 1e6 + 30, y: 1e6 }, { x: 1e6 + 10, y: 1e6 + 20 })
      report('AG1: grote coords', !!g4 && near(g4.x, 1e6 + 40 / 3, 1e-4) && near(g4.y, 1e6 + 20 / 3, 1e-4), JSON.stringify(g4))
      // kleine driehoek: sides ~1e-3
      const g5 = centroidOf({ x: 0, y: 0 }, { x: 0.001, y: 0 }, { x: 0, y: 0.001 })
      report('AG1: kleine driehoek', !!g5 && near(g5.x, 1 / 3000, 1e-12) && near(g5.y, 1 / 3000, 1e-12), JSON.stringify(g5))
      // collineair → null (productkeuze: geen driehoekcentrum)
      report('AG1: collineair → null', centroidOf({ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 2, y: 0 }) === null)
      // bijna-collineair (|sin θ| ≈ 1e-8 < 1e-7) → null
      report('AG1: bijna-collineair → null', centroidOf({ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 2, y: 1e-8 }) === null)
      // matig platte driehoek (sin θ ≈ 2e-3) → valid
      const g6 = centroidOf({ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 50, y: 0.2 })
      report('AG1: platte maar echte driehoek', !!g6 && near(g6.x, 50, 1e-9) && near(g6.y, 0.2 / 3, 1e-9), JSON.stringify(g6))
      // samenvallende punten → null
      report('AG1: A=B → null', centroidOf({ x: 1, y: 1 }, { x: 1, y: 1 }, { x: 3, y: 4 }) === null)
      report('AG1: B=C → null', centroidOf({ x: 0, y: 0 }, { x: 2, y: 2 }, { x: 2, y: 2 }) === null)
      // solver-dispatch: exact 3 ankers, punt-kinds
      const cA = { id: 'agA', type: 'point', pts: [{ x: 0, y: 0 }] }
      const cB = { id: 'agB', type: 'point', pts: [{ x: 6, y: 0 }] }
      const cC = { id: 'agC', type: 'point', pts: [{ x: 3, y: 6 }] }
      const byG = new Map([cA, cB, cC].map((o) => [o.id, o]))
      const sG = solveConstructObject({ type: 'centroid', anchors: ['agA', 'agB', 'agC'] }, byG)
      report('AG1: dispatch → (3,2)', sG.ok && nearPt(sG.pts[0], 3, 2), JSON.stringify(sG.pts))
      const sCol = solveConstructObject({ type: 'centroid', anchors: ['agA', 'agB', 'agB'] }, byG) // B==C → collineair
      report('AG1: dispatch collineair → degenerate', !sCol.ok && sCol.status === GEO_STATUS.DEGENERATE, sCol.status)
      const s2 = solveConstructObject({ type: 'centroid', anchors: ['agA', 'agB'] }, byG)
      const s4 = solveConstructObject({ type: 'centroid', anchors: ['agA', 'agB', 'agC', 'agA'] }, byG)
      const sRev = solveConstructObject({ type: 'centroid', anchors: ['agC', 'agA', 'agB'] }, byG) // volgorde → ander punt
      report('AG1: 2/4 ankers → invalid', !s2.ok && s2.status === GEO_STATUS.INVALID_DEPENDENCY && !s4.ok && s4.status === GEO_STATUS.INVALID_DEPENDENCY)
      report('AG1: anchor-volgorde deterministisch', sRev.ok && nearPt(sRev.pts[0], 3, 2), JSON.stringify(sRev.pts)) // G invariant onder permutatie
      const sLine = solveConstructObject({ type: 'centroid', anchors: ['agA', 'agB', 'agA'] }, byG)
      report('AG1: niet-3 unieke pts → degenerate', !sLine.ok)
      const sMiss = solveConstructObject({ type: 'centroid', anchors: ['agA', 'agB', 'agX'] }, byG)
      report('AG1: missing parent', !sMiss.ok && sMiss.status === GEO_STATUS.MISSING_PARENT, sMiss.status)
      const cSeg = { id: 'agS', type: 'segment', pts: [{ x: 0, y: 0 }, { x: 1, y: 0 }] }
      const sSeg = solveConstructObject({ type: 'centroid', anchors: ['agA', 'agB', 'agS'] }, new Map([...byG.values(), cSeg].map((o) => [o.id, o])))
      report('AG1: segment-anker → invalid', !sSeg.ok && sSeg.status === GEO_STATUS.INVALID_DEPENDENCY, sSeg.status)
      report('AG1: anchorGeomOf kind point', anchorGeomOf({ type: 'centroid', pts: sG.ok ? sG.pts : [] })?.kind === 'point')
    }

    // ---- AG2. dependencies + herstel ----
    {
      const pA = addMath('point', [{ x: 800, y: 300 }])
      const pB = addMath('point', [{ x: 860, y: 300 }])
      const pC = addMath('point', [{ x: 830, y: 360 }])
      const g = addConstruct('centroid', [pA.id, pB.id, pC.id])
      report('AG2: centroid valid', st(g.id) === 'valid', st(g.id))
      report('AG2: posities', nearPt(g.pts[0], 830, 320), JSON.stringify(g.pts[0]))
      // sleep A → G meebewegen (gemiddelde): A=(800,340),B=(860,300),C=(830,360) → G=(830,1000/3)
      await dragPointObj(pA, { x: 800, y: 340 })
      await sleep(10)
      const gNow = byId(g.id).pts[0]
      report('AG2: sleep A → G meebewogen', near(gNow.x, 830, 1e-6) && near(gNow.y, 1000 / 3, 1e-6), JSON.stringify(gNow))
      // driehoek ineenstorten: C naar midden van AB=(830,320) → collineair → degenerate
      await dragPointObj(pC, { x: 830, y: 320 })
      await sleep(10)
      report('AG2: collineair → degenerate', st(g.id) === 'degenerate', st(g.id))
      // herstel
      await dragPointObj(pC, { x: 830, y: 360 })
      await sleep(10)
      report('AG2: herstel → valid', st(g.id) === 'valid', st(g.id))
      // als parent: lineThrough(G, A) + midpoint(G,B)
      const lt = addConstruct('lineThrough', [g.id, pB.id])
      const mid = addConstruct('midpoint', [g.id, pC.id])
      report('AG2: centroid als parent (lineThrough)', st(lt.id) === 'valid', st(lt.id))
      report('AG2: centroid als parent (midpoint)', st(mid.id) === 'valid', st(mid.id))
      // parent verwijderen → missing-parent
      mutateMath(page, (os) => { const i = os.findIndex((o) => o.id === pC.id); if (i >= 0) os.splice(i, 1) })
      report('AG2: parent weg → missing/blocked', ['missing-parent', 'blocked', 'degenerate'].includes(st(g.id)), st(g.id))
      madeIds.add(pA.id); madeIds.add(pB.id); madeIds.add(g.id); madeIds.add(lt.id); madeIds.add(mid.id)
    }

    // ---- AG3. interactie ----
    {
      const mo = app.mathOverlay
      const iA = addMath('point', [{ x: 900, y: 400 }])
      const iB = addMath('point', [{ x: 960, y: 400 }])
      const iC = addMath('point', [{ x: 930, y: 460 }])
      mo.armConstruct('centroid')
      report('AG3: armConstruct insert', mo.mode === 'insert' && mo.armed?.construct === true)
      await clickMath(iA.pts[0])
      report('AG3: hint na A', /punt B/.test(mo.armed?.hint || ''), mo.armed?.hint)
      await clickMath(iB.pts[0])
      report('AG3: hint na B', /punt C/.test(mo.armed?.hint || ''), mo.armed?.hint)
      await clickMath(iC.pts[0])
      const iG = objs().filter((o) => o.type === 'centroid').pop()
      report('AG3: centroid aangemaakt', !!iG && iG.props?.geoStatus === 'valid', JSON.stringify(iG?.props))
      report('AG3: posities via UI', !!iG && nearPt(iG.pts[0], 930, 420), JSON.stringify(iG?.pts))
      madeIds.add(iG?.id)
      // Escape halverwege
      mo.armConstruct('centroid')
      await clickMath(iA.pts[0])
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      report('AG3: Escape annuleert', mo.mode === 'none')
      mo.setMode('none')
      madeIds.add(iA.id); madeIds.add(iB.id); madeIds.add(iC.id)
    }

    // ---- AG4. history + load + render ----
    {
      const hA = addMath('point', [{ x: 1000, y: 500 }])
      const hB = addMath('point', [{ x: 1060, y: 500 }])
      const hC = addMath('point', [{ x: 1030, y: 560 }])
      const hG = addConstruct('centroid', [hA.id, hB.id, hC.id])
      mathUndo(page)
      report('AG4: undo verwijdert', !objs().some((o) => o.id === hG.id))
      mathRedo(page)
      report('AG4: redo herstelt', byId(hG.id)?.props?.geoStatus === 'valid')
      const clone = JSON.parse(JSON.stringify(byId(hG.id)))
      clone.id = 'mclone_ag'
      mutateMath(page, (os) => os.push(clone))
      report('AG4: dup resolved', byId('mclone_ag')?.props?.geoStatus === 'valid' && nearPt(byId('mclone_ag').pts[0], 1030, 520))
      mutateMath(page, (os) => { const i = os.findIndex((x) => x.id === 'mclone_ag'); if (i >= 0) os.splice(i, 1) })
      const pgG = Page.fromJSON({
        page_id: 'pg-ag', page_name: 'AG',
        extensions: { math: { objects: [
          { id: 'aga', type: 'point', pts: [{ x: 0, y: 0 }] },
          { id: 'agb', type: 'point', pts: [{ x: 6, y: 0 }] },
          { id: 'agc', type: 'point', pts: [{ x: 3, y: 6 }] },
          { id: 'agg', type: 'centroid', anchors: ['aga', 'agb', 'agc'], pts: [], props: { derived: true } },
        ] } },
      })
      const go = mathObjects(pgG).find((o) => o.id === 'agg')
      report('AG4: load lazy-resolve', go?.props?.geoStatus === 'valid' && nearPt(go.pts[0], 3, 2), JSON.stringify(go?.pts))
      const anyG = objs().find((o) => o.type === 'centroid')
      report('AG4: hit-test', !!anyG && hitTestObject(anyG, anyG.pts[0], 0.5) === true)
      report('AG4: bounds', (() => { const b = objectMathBounds(anyG, { cfg: mathConfig(page) }); return !!b && b.x1 >= b.x0 })())
      const cv = document.createElement('canvas'); cv.width = 400; cv.height = 300
      let threw = false
      try { renderMathObjects(cv.getContext('2d'), { x: 0, y: 0, z: 1 }, 400, 300, 1, mathConfig(page), objs().filter((o) => o.type === 'centroid'), null) } catch (e) { threw = true }
      report('AG4: render geen crash', !threw)
      madeIds.add(hA.id); madeIds.add(hB.id); madeIds.add(hC.id); madeIds.add(hG.id)
    }
  }

  // ===================== AH. G0-D7 — INCENTRUM =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus
    const distPtLine = (p, a, b) => {
      const d = { x: b.x - a.x, y: b.y - a.y }
      const w = { x: p.x - a.x, y: p.y - a.y }
      const dd = Math.hypot(d.x, d.y)
      return Math.abs(d.x * w.y - d.y * w.x) / dd
    }
    // punt-in-driehoek (same-side test)
    const inTri = (p, a, b, c) => {
      const s = (p1, p2, p3) => (p2.x - p1.x) * (p3.y - p1.y) - (p3.x - p1.x) * (p2.y - p1.y)
      const d1 = s(p, a, b), d2 = s(p, b, c), d3 = s(p, c, a)
      return !((d1 < 0 || d2 < 0 || d3 < 0) && (d1 > 0 || d2 > 0 || d3 > 0))
    }

    // ---- AH1. solver (puur) ----
    {
      // gelijkzijdig: (0,0),(6,0),(3,3√3) → I=(3,√3)≈(3,1.7320508)
      const h = 3 * Math.sqrt(3)
      const iEq = incenterOf({ x: 0, y: 0 }, { x: 6, y: 0 }, { x: 3, y: h })
      report('AH1: gelijkzijdig → (3,√3)', !!iEq && near(iEq.x, 3, 1e-9) && near(iEq.y, Math.sqrt(3), 1e-9), JSON.stringify(iEq))
      // rechthoekig 3-4-5: (0,0),(4,0),(0,3) → I=(1,1) (r=1)
      const iR = incenterOf({ x: 0, y: 0 }, { x: 4, y: 0 }, { x: 0, y: 3 })
      report('AH1: rechthoekig 3-4-5 → (1,1)', !!iR && nearPt(iR, 1, 1, 1e-9), JSON.stringify(iR))
      // stomphoekig: (0,0),(10,0),(1,1) — I binnen driehoek, gelijke afstanden
      const iO = incenterOf({ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 1, y: 1 })
      const dA = iO ? distPtLine(iO, { x: 10, y: 0 }, { x: 1, y: 1 }) : null
      const dB = iO ? distPtLine(iO, { x: 1, y: 1 }, { x: 0, y: 0 }) : null
      const dC = iO ? distPtLine(iO, { x: 0, y: 0 }, { x: 10, y: 0 }) : null
      report('AH1: stomphoekig → gelijke zijden-afstand', !!iO && near(dA, dB, 1e-9) && near(dB, dC, 1e-9), JSON.stringify([iO, dA, dB, dC]))
      report('AH1: stomphoekig → binnen driehoek', !!iO && inTri(iO, { x: 0, y: 0 }, { x: 10, y: 0 }, { x: 1, y: 1 }))
      // scherphoekig: (0,0),(6,0),(2,5) — binnen + gelijke afstand
      const iA = incenterOf({ x: 0, y: 0 }, { x: 6, y: 0 }, { x: 2, y: 5 })
      report('AH1: scherphoekig → binnen + equidistant', !!iA && inTri(iA, { x: 0, y: 0 }, { x: 6, y: 0 }, { x: 2, y: 5 }) &&
        near(distPtLine(iA, { x: 6, y: 0 }, { x: 2, y: 5 }), distPtLine(iA, { x: 0, y: 0 }, { x: 6, y: 0 }), 1e-9))
      // kollineariteit
      report('AH1: collineair → null', incenterOf({ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 2, y: 0 }) === null)
      report('AH1: bijna-collineair → null', incenterOf({ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 2, y: 1e-8 }) === null)
      // symmetrie: permutatie van ankers → zelfde punt (formule is symmetrisch)
      const iP = incenterOf({ x: 2, y: 5 }, { x: 0, y: 0 }, { x: 6, y: 0 })
      report('AH1: permutatie-invariant', !!iP && !!iA && near(iP.x, iA.x, 1e-9) && near(iP.y, iA.y, 1e-9), JSON.stringify([iP, iA]))
      // grootschalig: coords ~1e4
      const iBig = incenterOf({ x: 1e4, y: 1e4 }, { x: 1e4 + 300, y: 1e4 }, { x: 1e4 + 100, y: 1e4 + 400 })
      report('AH1: grote coords', !!iBig && inTri(iBig, { x: 1e4, y: 1e4 }, { x: 1e4 + 300, y: 1e4 }, { x: 1e4 + 100, y: 1e4 + 400 }))
      // dispatch
      const cA = { id: 'ahA', type: 'point', pts: [{ x: 0, y: 0 }] }
      const cB = { id: 'ahB', type: 'point', pts: [{ x: 4, y: 0 }] }
      const cC = { id: 'ahC', type: 'point', pts: [{ x: 0, y: 3 }] }
      const byI = new Map([cA, cB, cC].map((o) => [o.id, o]))
      const sI = solveConstructObject({ type: 'incenter', anchors: ['ahA', 'ahB', 'ahC'] }, byI)
      report('AH1: dispatch 3-4-5 → (1,1)', sI.ok && nearPt(sI.pts[0], 1, 1, 1e-9), JSON.stringify(sI.pts))
      const sCol = solveConstructObject({ type: 'incenter', anchors: ['ahA', 'ahB', 'ahB'] }, byI)
      report('AH1: dispatch collineair → degenerate', !sCol.ok && sCol.status === GEO_STATUS.DEGENERATE)
      report('AH1: anchorGeomOf kind point', anchorGeomOf({ type: 'incenter', pts: sI.ok ? sI.pts : [] })?.kind === 'point')
      // incenter als parent voor downstream constructs
      const dm = solveConstructObject({ type: 'midpoint', anchors: ['ahA', 'ahI'] }, new Map([...byI.values(), { id: 'ahI', type: 'incenter', pts: sI.ok ? sI.pts : [], anchors: ['ahA', 'ahB', 'ahC'] }].map((o) => [o.id, o])))
      report('AH1: incenter bruikbaar als punt-anker', dm.ok === true, JSON.stringify(dm).slice(0, 80))
    }

    // ---- AH2. dependencies + herstel ----
    {
      const pA = addMath('point', [{ x: 1100, y: 500 }])
      const pB = addMath('point', [{ x: 1160, y: 500 }])
      const pC = addMath('point', [{ x: 1130, y: 560 }])
      const i = addConstruct('incenter', [pA.id, pB.id, pC.id])
      report('AH2: incenter valid', st(i.id) === 'valid', st(i.id))
      // gok Centre: (1100+1160+1130)/3=1130, y=(500+500+560)/3≈520 — echte incenter wijkt af
      report('AH2: punt-centric (niet centroid)', !nearPt(i.pts[0], 1130, 520, 1e-6), JSON.stringify(i.pts[0]))
      await dragPointObj(pC, { x: 1100, y: 500 }) // C→A → collineair/samenvallend
      await sleep(10)
      report('AH2: ineenstorting → degenerate', st(i.id) === 'degenerate', st(i.id))
      await dragPointObj(pC, { x: 1130, y: 560 })
      await sleep(10)
      report('AH2: herstel → valid', st(i.id) === 'valid', st(i.id))
      // als parent: distance naar  via meetkundige child
      const lt = addConstruct('lineThrough', [i.id, pA.id])
      report('AH2: incenter als parent', st(lt.id) === 'valid', st(lt.id))
      madeIds.add(pA.id); madeIds.add(pB.id); madeIds.add(pC.id); madeIds.add(i.id); madeIds.add(lt.id)
    }

    // ---- AH3. interactie ----
    {
      const mo = app.mathOverlay
      const iA = addMath('point', [{ x: 1200, y: 600 }])
      const iB = addMath('point', [{ x: 1260, y: 600 }])
      const iC = addMath('point', [{ x: 1230, y: 660 }])
      mo.armConstruct('incenter')
      await clickMath(iA.pts[0]); await clickMath(iB.pts[0]); await clickMath(iC.pts[0])
      const iI = objs().filter((o) => o.type === 'incenter').pop()
      report('AH3: incenter via 3 kliks', !!iI && iI.props?.geoStatus === 'valid', JSON.stringify(iI?.props))
      report('AH3: binnen driehoek', !!iI && inTri(iI.pts[0], iA.pts[0], iB.pts[0], iC.pts[0]))
      madeIds.add(iI?.id)
      mo.armConstruct('incenter')
      await clickMath(iA.pts[0])
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      report('AH3: Escape annuleert', mo.mode === 'none')
      mo.setMode('none')
      madeIds.add(iA.id); madeIds.add(iB.id); madeIds.add(iC.id)
    }

    // ---- AH4. history + load + render ----
    {
      const hA = addMath('point', [{ x: 1300, y: 700 }])
      const hB = addMath('point', [{ x: 1360, y: 700 }])
      const hC = addMath('point', [{ x: 1330, y: 760 }])
      const hI = addConstruct('incenter', [hA.id, hB.id, hC.id])
      mathUndo(page); report('AH4: undo', !objs().some((o) => o.id === hI.id))
      mathRedo(page); report('AH4: redo', byId(hI.id)?.props?.geoStatus === 'valid')
      const pgI = Page.fromJSON({
        page_id: 'pg-ah', page_name: 'AH',
        extensions: { math: { objects: [
          { id: 'iha', type: 'point', pts: [{ x: 0, y: 0 }] },
          { id: 'ihb', type: 'point', pts: [{ x: 4, y: 0 }] },
          { id: 'ihc', type: 'point', pts: [{ x: 0, y: 3 }] },
          { id: 'ihi', type: 'incenter', anchors: ['iha', 'ihb', 'ihc'], pts: [], props: { derived: true } },
        ] } },
      })
      const io = mathObjects(pgI).find((o) => o.id === 'ihi')
      report('AH4: load → (1,1)', io?.props?.geoStatus === 'valid' && nearPt(io.pts[0], 1, 1, 1e-9), JSON.stringify(io?.pts))
      const anyI = objs().find((o) => o.type === 'incenter')
      report('AH4: hit-test', !!anyI && hitTestObject(anyI, anyI.pts[0], 0.5) === true)
      const cv = document.createElement('canvas'); cv.width = 400; cv.height = 300
      let threw = false
      try { renderMathObjects(cv.getContext('2d'), { x: 0, y: 0, z: 1 }, 400, 300, 1, mathConfig(page), objs().filter((o) => o.type === 'incenter'), null) } catch (e) { threw = true }
      report('AH4: render geen crash', !threw)
      madeIds.add(hA.id); madeIds.add(hB.id); madeIds.add(hC.id); madeIds.add(hI.id)
    }
  }

  // ===================== AI. G0-D7 — OM CENTERUM =====================
  {
    const page = app.active
    const st = (id) => byId(id)?.props?.geoStatus

    // ---- AI1. solver (puur) ----
    {
      // scherphoekig: (0,0),(6,0),(2,4) → O=(3,1) (zie analyse)
      const mkMap = (...os) => new Map(os.map((o) => [o.id, o]))
      const tri = [
        { id: 'aiA', type: 'point', pts: [{ x: 0, y: 0 }] },
        { id: 'aiB', type: 'point', pts: [{ x: 6, y: 0 }] },
        { id: 'aiC', type: 'point', pts: [{ x: 2, y: 4 }] },
      ]
      const sO = solveConstructObject({ type: 'circumcenter', anchors: ['aiA', 'aiB', 'aiC'] }, mkMap(...tri))
      report('AI1: scherphoekig → (3,1)', sO.ok && nearPt(sO.pts[0], 3, 1, 1e-9), JSON.stringify(sO.pts))
      // equidistant: |OA|=|OB|=|OC|=√10
      const dOA = Math.hypot(sO.pts[0].x, sO.pts[0].y)
      const dOB = Math.hypot(sO.pts[0].x - 6, sO.pts[0].y)
      const dOC = Math.hypot(sO.pts[0].x - 2, sO.pts[0].y - 4)
      report('AI1: equidistant tot vertices', near(dOA, dOB, 1e-9) && near(dOB, dOC, 1e-9) && near(dOA, Math.sqrt(10), 1e-9), JSON.stringify([dOA, dOB, dOC]))
      // rechthoekig 3-4-5: (0,0),(4,0),(0,3) → O = midden hypotenusa BC = (2,1.5)
      const triR = [
        { id: 'airA', type: 'point', pts: [{ x: 0, y: 0 }] },
        { id: 'airB', type: 'point', pts: [{ x: 4, y: 0 }] },
        { id: 'airC', type: 'point', pts: [{ x: 0, y: 3 }] },
      ]
      const sR = solveConstructObject({ type: 'circumcenter', anchors: ['airA', 'airB', 'airC'] }, mkMap(...triR))
      report('AI1: rechthoekig → midden hypotenusa (2,1.5)', sR.ok && nearPt(sR.pts[0], 2, 1.5, 1e-9), JSON.stringify(sR.pts))
      // stomphoekig: (0,0),(10,0),(1,1) → O buiten driehoek, equidistant
      const triO = [
        { id: 'aioA', type: 'point', pts: [{ x: 0, y: 0 }] },
        { id: 'aioB', type: 'point', pts: [{ x: 10, y: 0 }] },
        { id: 'aioC', type: 'point', pts: [{ x: 1, y: 1 }] },
      ]
      const sOo = solveConstructObject({ type: 'circumcenter', anchors: ['aioA', 'aioB', 'aioC'] }, mkMap(...triO))
      const dO1 = sOo.ok ? Math.hypot(sOo.pts[0].x, sOo.pts[0].y) : 0
      const dO2 = sOo.ok ? Math.hypot(sOo.pts[0].x - 10, sOo.pts[0].y) : 0
      const dO3 = sOo.ok ? Math.hypot(sOo.pts[0].x - 1, sOo.pts[0].y - 1) : 0
      report('AI1: stomphoekig → equidistant', sOo.ok && near(dO1, dO2, 1e-9) && near(dO2, dO3, 1e-9), JSON.stringify([sOo.pts, dO1, dO2, dO3]))
      // gelijkzijdig: (0,0),(6,0),(3,3√3) → O=(3,√3)
      const triE = [
        { id: 'aieA', type: 'point', pts: [{ x: 0, y: 0 }] },
        { id: 'aieB', type: 'point', pts: [{ x: 6, y: 0 }] },
        { id: 'aieC', type: 'point', pts: [{ x: 3, y: 3 * Math.sqrt(3) }] },
      ]
      const sE = solveConstructObject({ type: 'circumcenter', anchors: ['aieA', 'aieB', 'aieC'] }, mkMap(...triE))
      report('AI1: gelijkzijdig → (3,√3)', sE.ok && near(sE.pts[0].x, 3, 1e-9) && near(sE.pts[0].y, Math.sqrt(3), 1e-9), JSON.stringify(sE.pts))
      // collineair/nabij → degenerate (erft CIRCLE_COLLINEAR_SIN uit circumcircleOf)
      const triCol = [
        { id: 'aicA', type: 'point', pts: [{ x: 0, y: 0 }] },
        { id: 'aicB', type: 'point', pts: [{ x: 1, y: 0 }] },
        { id: 'aicC', type: 'point', pts: [{ x: 2, y: 0 }] },
      ]
      const sCol = solveConstructObject({ type: 'circumcenter', anchors: ['aicA', 'aicB', 'aicC'] }, mkMap(...triCol))
      report('AI1: collineair → degenerate', !sCol.ok && sCol.status === GEO_STATUS.DEGENERATE, sCol.status)
      const triNC = [
        { id: 'ainA', type: 'point', pts: [{ x: 0, y: 0 }] },
        { id: 'ainB', type: 'point', pts: [{ x: 1, y: 0 }] },
        { id: 'ainC', type: 'point', pts: [{ x: 2, y: 1e-8 }] },
      ]
      const sNC = solveConstructObject({ type: 'circumcenter', anchors: ['ainA', 'ainB', 'ainC'] }, mkMap(...triNC))
      report('AI1: bijna-collineair → degenerate', !sNC.ok && sNC.status === GEO_STATUS.DEGENERATE, sNC.status)
      // structuurfouten
      const s2 = solveConstructObject({ type: 'circumcenter', anchors: ['aiA', 'aiB'] }, mkMap(...tri))
      const sMiss = solveConstructObject({ type: 'circumcenter', anchors: ['aiA', 'aiB', 'aiX'] }, mkMap(...tri))
      report('AI1: 2 ankers/missing → invalid+missing', !s2.ok && s2.status === GEO_STATUS.INVALID_DEPENDENCY && !sMiss.ok && sMiss.status === GEO_STATUS.MISSING_PARENT)
      report('AI1: anchorGeomOf kind point', anchorGeomOf({ type: 'circumcenter', pts: sO.ok ? sO.pts : [] })?.kind === 'point')
      // circumcenter als parent voor downstream
      const byWithO = mkMap(...tri, { id: 'aio', type: 'circumcenter', pts: sO.ok ? sO.pts : [], anchors: ['aiA', 'aiB', 'aiC'] })
      const dm = solveConstructObject({ type: 'midpoint', anchors: ['aiA', 'aio'] }, byWithO)
      report('AI1: circumcenter als punt-anker', dm.ok === true, JSON.stringify(dm).slice(0, 60))
    }

    // ---- AI2. dependencies + herstel ----
    {
      const pA = addMath('point', [{ x: 1400, y: 800 }])
      const pB = addMath('point', [{ x: 1460, y: 800 }])
      const pC = addMath('point', [{ x: 1430, y: 860 }])
      const o = addConstruct('circumcenter', [pA.id, pB.id, pC.id])
      report('AI2: circumcenter valid', st(o.id) === 'valid', st(o.id))
      await dragPointObj(pA, { x: 1400, y: 840 })
      await sleep(10)
      const oNow = byId(o.id)
      const d1 = Math.hypot(oNow.pts[0].x - pA.pts[0].x, oNow.pts[0].y - pA.pts[0].y)
      const d2 = Math.hypot(oNow.pts[0].x - pB.pts[0].x, oNow.pts[0].y - pB.pts[0].y)
      const d3 = Math.hypot(oNow.pts[0].x - pC.pts[0].x, oNow.pts[0].y - pC.pts[0].y)
      report('AI2: equidistant na sleep', near(d1, d2, 1e-6) && near(d2, d3, 1e-6), JSON.stringify([d1, d2, d3]))
      await dragPointObj(pC, { x: 1430, y: 820 }) // C naar midden van AB → collineair
      await sleep(10)
      report('AI2: collineair → degenerate', st(o.id) === 'degenerate', st(o.id))
      await dragPointObj(pC, { x: 1430, y: 860 })
      await sleep(10)
      report('AI2: herstel → valid', st(o.id) === 'valid', st(o.id))
      madeIds.add(pA.id); madeIds.add(pB.id); madeIds.add(pC.id); madeIds.add(o.id)
    }

    // ---- AI3. interactie ----
    {
      const mo = app.mathOverlay
      const iA = addMath('point', [{ x: 1500, y: 900 }])
      const iB = addMath('point', [{ x: 1560, y: 900 }])
      const iC = addMath('point', [{ x: 1530, y: 960 }])
      mo.armConstruct('circumcenter')
      await clickMath(iA.pts[0]); await clickMath(iB.pts[0]); await clickMath(iC.pts[0])
      const iO = objs().filter((o) => o.type === 'circumcenter').pop()
      report('AI3: circumcenter via 3 kliks', !!iO && iO.props?.geoStatus === 'valid', JSON.stringify(iO?.props))
      // equidistant via UI-objecten
      const dd = [iA, iB, iC].map((p) => Math.hypot(iO.pts[0].x - p.pts[0].x, iO.pts[0].y - p.pts[0].y))
      report('AI3: equidistant', near(dd[0], dd[1], 1e-6) && near(dd[1], dd[2], 1e-6), JSON.stringify(dd))
      madeIds.add(iO?.id)
      mo.armConstruct('circumcenter')
      await clickMath(iA.pts[0])
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(10)
      report('AI3: Escape annuleert', mo.mode === 'none')
      mo.setMode('none')
      madeIds.add(iA.id); madeIds.add(iB.id); madeIds.add(iC.id)
    }

    // ---- AI4. history + load + render ----
    {
      const hA = addMath('point', [{ x: 1600, y: 1000 }])
      const hB = addMath('point', [{ x: 1660, y: 1000 }])
      const hC = addMath('point', [{ x: 1630, y: 1060 }])
      const hO = addConstruct('circumcenter', [hA.id, hB.id, hC.id])
      mathUndo(page); report('AI4: undo', !objs().some((o) => o.id === hO.id))
      mathRedo(page); report('AI4: redo', byId(hO.id)?.props?.geoStatus === 'valid')
      const pgO = Page.fromJSON({
        page_id: 'pg-ai', page_name: 'AI',
        extensions: { math: { objects: [
          { id: 'coa', type: 'point', pts: [{ x: 0, y: 0 }] },
          { id: 'cob', type: 'point', pts: [{ x: 6, y: 0 }] },
          { id: 'coc', type: 'point', pts: [{ x: 2, y: 4 }] },
          { id: 'coo', type: 'circumcenter', anchors: ['coa', 'cob', 'coc'], pts: [], props: { derived: true } },
        ] } },
      })
      const oo = mathObjects(pgO).find((o) => o.id === 'coo')
      report('AI4: load → (3,1)', oo?.props?.geoStatus === 'valid' && nearPt(oo.pts[0], 3, 1, 1e-9), JSON.stringify(oo?.pts))
      const anyO = objs().find((o) => o.type === 'circumcenter')
      report('AI4: hit-test', !!anyO && hitTestObject(anyO, anyO.pts[0], 0.5) === true)
      report('AI4: bounds', (() => { const b = objectMathBounds(anyO, { cfg: mathConfig(page) }); return !!b && b.x1 >= b.x0 })())
      const cv = document.createElement('canvas'); cv.width = 400; cv.height = 300
      let threw = false
      try { renderMathObjects(cv.getContext('2d'), { x: 0, y: 0, z: 1 }, 400, 300, 1, mathConfig(page), objs().filter((o) => o.type === 'circumcenter'), null) } catch (e) { threw = true }
      report('AI4: render geen crash', !threw)
      madeIds.add(hA.id); madeIds.add(hB.id); madeIds.add(hC.id); madeIds.add(hO.id)
    }
  }

  // ===================== OPRUIMING =====================
  {
    mutateMath(page, (os) => {
      for (let i = os.length - 1; i >= 0; i--) if (madeIds.has(os[i].id)) os.splice(i, 1)
    })
    report('cleanup: testobjecten verwijderd', !objs().some((o) => madeIds.has(o.id)))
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
