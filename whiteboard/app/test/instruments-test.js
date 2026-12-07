// Meetinstrumenten-tests (G0-E2) — geodriehoek en passer als
// temporary canvas-overlay. Dekt pure geometrie/helpers, pointer-
// interactie (move/rotate/resize/edge-draw/sweep), commits als
// gewone QD-shapes, unified undo/redo, Escape en document-roundtrip.
// Boot de echte App via src/main.js (window.__wb).

import '../src/main.js'
import {
  angleDelta, arcPoints, projectToSegment, distToSegment,
  sqMmPerPx, sqPoints, sqCenter, sqRadius, sqEdges, sqArcPoint,
  sqAngleAt, snapAngle15, rulerTicks, FULL_CIRCLE_SWEEP,
  SQ_REF_PX, COMPASS_MIN_R, COMPASS_MAX_R, InstrumentLayer,
} from '../src/instruments.js'
import { uniUndo, uniRedo, uniCanUndo } from '../src/history.js'
import { Page } from '../src/document.js'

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
const nearPt = (p, x, y, eps = 1e-4) => !!p && near(p.x, x, eps) && near(p.y, y, eps)

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

let app = null
let inst = null
const cv = () => inst.canvas
const boardRect = () => app.boardEl.getBoundingClientRect()

function iptr(type, x, y, opts = {}) {
  const r = boardRect()
  cv().dispatchEvent(new PointerEvent(type, {
    bubbles: true, cancelable: true, pointerId: 7, pointerType: 'mouse',
    button: 0, buttons: type === 'pointerup' || type === 'pointercancel' ? 0 : 1,
    clientX: r.left + x, clientY: r.top + y,
    shiftKey: !!opts.shift, altKey: !!opts.alt,
  }))
}
const idown = (x, y, o) => iptr('pointerdown', x, y, o)
const imove = (x, y, o) => iptr('pointermove', x, y, o)
const iup = (x, y, o) => iptr('pointerup', x, y, o)

function grip(id) {
  return inst._grips().find((g) => g.id === id)
}
const shapes = () => app.active.store.all().filter((s) => s.typeName === 'shape')
const qdShapes = (type) => shapes().filter((s) => s.type === type)

async function drag(idOrPt, to, opts = {}) {
  const g = typeof idOrPt === 'string' ? grip(idOrPt) : idOrPt
  idown(g.x, g.y, opts)
  await sleep(5)
  imove(to.x, to.y, opts)
  await sleep(5)
  iup(to.x, to.y, opts)
  await sleep(10)
}

// ---------- A: pure helpers ----------
function testPure() {
  report('A1 angleDelta kortste rotatie', near(angleDelta(0, Math.PI / 2), Math.PI / 2) &&
    near(angleDelta(Math.PI - 0.1, -Math.PI + 0.1), 0.2, 1e-6) &&
    near(angleDelta(0, -Math.PI / 2), -Math.PI / 2))
  const ap = arcPoints({ x: 10, y: 20 }, 50, 0, Math.PI / 2)
  report('A2 arcPoints boog', ap.length >= 10 && nearPt(ap[0], 60, 20) &&
    nearPt(ap[ap.length - 1], 10, 70, 1e-6) && arcPoints({ x: 0, y: 0 }, 0, 0, 1).length === 0)
  const pr = projectToSegment({ x: 5, y: 5 }, { x: 0, y: 0 }, { x: 10, y: 0 })
  report('A3 projectToSegment', nearPt(pr, 5, 0) && near(pr.t, 0.5) && near(pr.dist, 5) &&
    nearPt(projectToSegment({ x: -3, y: 4 }, { x: 0, y: 0 }, { x: 10, y: 0 }), 0, 0))
  report('A4 distToSegment', near(distToSegment({ x: 5, y: 12 }, { x: 0, y: 0 }, { x: 10, y: 0 }), 12))
  const sq = sqPoints(300)
  report('A5 set-square geometrie', nearPt(sq.a, 0, 0) && nearPt(sq.b, 300, 0) && nearPt(sq.c, 0, -300) &&
    nearPt(sqCenter(300), 150, -150) && near(sqRadius(300), 300 / Math.SQRT2, 1e-9) && sqEdges(300).length === 3)
  report('A6 sqArcPoint 0/90/180', nearPt(sqArcPoint(300, 0), 300, 0) &&
    nearPt(sqArcPoint(300, 90), 0, 0, 1e-6) && nearPt(sqArcPoint(300, 180), 0, -300, 1e-6))
  // sqAngleAt: M=(150,-150); richting naar B is 0°, via A 90°, naar C 180°
  const m = sqCenter(300)
  const probe = (dx, dy) => sqAngleAt(300, { x: m.x + dx, y: m.y + dy })
  // vector naar B=(300,0): (150,150); naar A=(0,0): (-150,150); naar C=(0,-300): (-150,-150)
  const aB = probe(150, 150), aA = probe(-150, 150), aC = probe(-150, -150)
  report('A7 sqAngleAt 0/90/180', near(aB, 0, 1e-6) && near(aA, 90, 1e-6) && near(aC, 180, 1e-6))
  // buiten de boog-helft (andere kant van hypotenusa): (150,-150) is buiten driehoek
  const out = sqAngleAt(300, { x: m.x + 150, y: m.y - 150 })
  report('A8 sqAngleAt buiten helft → null', out === null)
  report('A9 snapAngle15', snapAngle15(44) === 45 && snapAngle15(40) === 40 &&
    snapAngle15(350) === 350 && snapAngle15(44, { force: true }) === 45 && snapAngle15(8, { force: true }) === 15)
  const tk = rulerTicks()
  report('A10 rulerTicks', tk.length === 31 && tk[0].kind === 'cm' && tk[5].kind === 'cm' &&
    tk[10].kind === 'cm' && tk[1].kind === 'minor' && tk.every((t, i) => t.xMm === i * 10))
  report('A11 schalen', near(sqMmPerPx(300), 1) && near(sqMmPerPx(600), 0.5) && SQ_REF_PX === 300)
  report('A12 constanten', FULL_CIRCLE_SWEEP > 5.9 && COMPASS_MIN_R === 24 && COMPASS_MAX_R === 600)
}

// ---------- B: lifecycle ----------
async function testLifecycle() {
  inst.activate('setsquare')
  await sleep(10)
  report('B1 activeren set square', inst.kind === 'setsquare' && cv().style.pointerEvents === 'auto')
  const p0 = { ...inst.sq.pos }
  inst.toggle('setsquare')
  report('B2 toggle verbergt', inst.kind === null && cv().style.pointerEvents === 'none')
  inst.activate('compass')
  await sleep(10)
  report('B3 activeren passer', inst.kind === 'compass' &&
    near(inst.cp.center.x, app.boardEl.clientWidth / 2, 2) && inst.cp.radius > 0)
  inst.deactivate()
  report('B4 deactiveren', !inst.active)
  // posture blijft bewaard binnen sessie
  inst.activate('setsquare')
  report('B5 positie behouden', near(inst.sq.pos.x, p0.x) && near(inst.sq.pos.y, p0.y))
}

// ---------- C: set square interactie ----------
async function testSetSquare() {
  inst.activate('setsquare')
  await sleep(10)
  const pos0 = { ...inst.sq.pos }, ang0 = inst.sq.angle, size0 = inst.sq.size

  // verplaatsen via move-greep
  const g = grip('move')
  await drag('move', { x: g.x + 40, y: g.y + 30 })
  report('C1 verplaatsen', near(inst.sq.pos.x, pos0.x + 40, 1.5) && near(inst.sq.pos.y, pos0.y + 30, 1.5))

  // draaien via rotate-greep (snap naar 15°)
  const rg = grip('rotate')
  idown(rg.x, rg.y); await sleep(5)
  // beweeg naar een punt dat ~45° rotatie geeft: wijzend naar NE van A
  const aBoard = inst._sqLocal(0, 0)
  const target = { x: aBoard.x + 100 * Math.cos(Math.PI / 4 + ang0 * Math.PI / 180),
                   y: aBoard.y + 100 * Math.sin(Math.PI / 4 + ang0 * Math.PI / 180) }
  imove(target.x, target.y); await sleep(5); iup(target.x, target.y); await sleep(10)
  report('C2 draaien (snap 15°)', inst.sq.angle !== ang0 && near(inst.sq.angle % 15, 0, 1e-6),
    `angle=${inst.sq.angle}`)

  // grootte via resize-greep — sleep langs de locale x-as (onafhankelijk
  // van de huidige rotatie)
  const sz0 = inst.sq.size
  const res = grip('resize')
  const rl = inst._sqWorld(res.x, res.y)
  const rt = inst._sqLocal(rl.x + 80, rl.y)
  await drag('resize', rt)
  report('C3 resize', inst.sq.size > sz0 + 40 && inst.sq.size <= Math.min(app.boardEl.clientWidth, app.boardEl.clientHeight) * 0.9 + 1,
    `size ${sz0}→${Math.round(inst.sq.size)}`)

  // tekenen langs de onderkant (rand 0): van 30% naar 80% van de been
  const n0 = shapes().length
  const pa = inst._sqLocal(inst.sq.size * 0.3, 0)
  const pb = inst._sqLocal(inst.sq.size * 0.8, 0)
  idown(pa.x, pa.y); await sleep(5)
  imove((pa.x + pb.x) / 2, (pa.y + pb.y) / 2); await sleep(5)
  imove(pb.x, pb.y); await sleep(5)
  iup(pb.x, pb.y); await sleep(10)
  const lines = qdShapes('line')
  report('C4 tekenen langs zijrand', shapes().length === n0 + 1 && lines.length >= 1)
  const ln = lines[lines.length - 1]
  const len = Math.hypot(ln.props.dx, ln.props.dy)
  report('C5 getekende lijnlengte ≈ 50% been', len > inst.sq.size * 0.3 && len < inst.sq.size * 0.7,
    `len=${len.toFixed(1)} size=${inst.sq.size}`)

  // Escape tijdens een edge-sleep annuleert zonder shape
  const n1 = shapes().length
  const ea = inst._sqLocal(inst.sq.size * 0.2, 0)
  const eb = inst._sqLocal(inst.sq.size * 0.9, 0)
  idown(ea.x, ea.y); await sleep(5)
  imove(eb.x, eb.y); await sleep(5)
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
  await sleep(10)
  iup(eb.x, eb.y); await sleep(10)
  report('C6 Escape annuleert sleep', shapes().length === n1 && !inst._drag)

  // Escape zonder sleep verbergt instrument
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
  await sleep(10)
  report('C7 Escape verbergt', inst.kind === null)

  // close-greep verbergt ook
  inst.activate('setsquare'); await sleep(10)
  const cg = grip('close')
  idown(cg.x, cg.y); await sleep(5); iup(cg.x, cg.y); await sleep(10)
  report('C8 sluitgreep', inst.kind === null)
}

// ---------- D: passer interactie ----------
async function testCompass() {
  inst.activate('compass')
  await sleep(10)
  const c0 = { ...inst.cp.center }, r0 = inst.cp.radius

  // verplaatsen via scharnier-greep
  const mg = grip('move')
  await drag('move', { x: mg.x + 30, y: mg.y - 20 })
  report('D1 verplaatsen', near(inst.cp.center.x, c0.x + 30, 1.5) && near(inst.cp.center.y, c0.y - 20, 1.5))

  // straal via potlood-greep (radius-grip = tip)
  const tip = grip('radius')
  const t0 = { x: tip.x, y: tip.y }
  const inward = { x: inst.cp.center.x + (t0.x - inst.cp.center.x) * 0.6, y: inst.cp.center.y + (t0.y - inst.cp.center.y) * 0.6 }
  await drag('radius', inward)
  report('D2 straal aanpassen', inst.cp.radius < r0 * 0.75 && inst.cp.radius >= COMPASS_MIN_R,
    `r ${r0}→${Math.round(inst.cp.radius)}`)

  // boog tekenen: sleep over de routecirkel (~60°)
  const n0 = qdShapes('draw').length
  const c = inst.cp.center, r = inst.cp.radius
  const a0 = Math.atan2(0, 1) // pointed +x
  const p0 = { x: c.x + r * Math.cos(a0), y: c.y + r * Math.sin(a0) }
  const a1 = a0 + 1.0
  const p1 = { x: c.x + r * Math.cos(a1), y: c.y + r * Math.sin(a1) }
  idown(p0.x, p0.y); await sleep(5)
  imove(p0.x + (p1.x - p0.x) * 0.5, p0.y + (p1.y - p0.y) * 0.5); await sleep(5)
  imove(p1.x, p1.y); await sleep(5)
  iup(p1.x, p1.y); await sleep(10)
  const strokes = qdShapes('draw')
  report('D3 boog commit (draw-shape)', strokes.length === n0 + 1 && strokes[strokes.length - 1].props.done === true)
  const sp = strokes[strokes.length - 1].props.pts
  report('D4 boog heeft punten', sp.length >= 6 && sp.length % 3 === 0)

  // volle cirkel: sweep > ~340°
  const n1 = shapes().length
  const steps = 14
  const startA = 0
  idown(c.x + r * Math.cos(startA), c.y + r * Math.sin(startA)); await sleep(5)
  for (let i = 1; i <= steps; i++) {
    const a = startA + (i / steps) * Math.PI * 2 * 0.98
    imove(c.x + r * Math.cos(a), c.y + r * Math.sin(a)); await sleep(2)
  }
  iup(c.x + r * Math.cos(startA + Math.PI * 2 * 0.98), c.y + r * Math.sin(startA + Math.PI * 2 * 0.98)); await sleep(10)
  const geos = qdShapes('geo')
  report('D5 volle cirkel → geo-ellipse', shapes().length === n1 + 1 && geos.length >= 1 &&
    geos[geos.length - 1].props.geo === 'ellipse' && geos[geos.length - 1].props.fill === 'none')
  const g = geos[geos.length - 1]
  report('D6 cirkel-afmetingen', near(g.props.w, g.props.h, 1e-6) && g.props.w > 10)

  // straal-clamp
  const rg = grip('radius')
  await drag('radius', { x: inst.cp.center.x + COMPASS_MAX_R + 300, y: inst.cp.center.y })
  report('D7 straal-clamp max', inst.cp.radius <= COMPASS_MAX_R)
  inst.deactivate()
}

// ---------- E: history, escape, forwarding, roundtrip ----------
async function testHistoryEtc() {
  const page = app.active
  inst.activate('setsquare')
  await sleep(10)
  const n0 = shapes().length
  // één edge-tekening
  const pa = inst._sqLocal(inst.sq.size * 0.4, 0)
  const pb = inst._sqLocal(inst.sq.size * 0.6, 0)
  idown(pa.x, pa.y); await sleep(5); imove(pb.x, pb.y); await sleep(5); iup(pb.x, pb.y); await sleep(10)
  report('E1 shape toegevoegd', shapes().length === n0 + 1)
  const id = shapes()[shapes().length - 1].id
  report('E2 uniCanUndo', uniCanUndo(page))
  uniUndo(page); await sleep(10)
  report('E3 undo verwijdert shape', !app.active.store.get(id) || shapes().length === n0)
  uniRedo(page); await sleep(10)
  report('E4 redo herstelt shape', !!app.active.store.get(id))

  // document-roundtrip: Page.toJSON → fromJSON behoudt QD-records
  const json = JSON.parse(JSON.stringify(page.toJSON()))
  const p2 = Page.fromJSON(json, 0)
  report('E5 roundtrip shape', p2.store.get(id)?.type === 'line')

  // forwarding: pointerdown ver van instrument → QD-pad
  inst.activate('setsquare'); await sleep(10)
  let fwd = 0
  const orig = app.mathOverlay._forward.bind(app.mathOverlay)
  app.mathOverlay._forward = (e, t) => { fwd++; return orig(e, t) }
  idown(30, 30) // ver van grepen/zijden (linksboven)
  await sleep(5)
  const wasFwd = inst._fwdId !== null
  imove(60, 60); iup(60, 60); await sleep(10)
  app.mathOverlay._forward = orig
  report('E6 niet-hit → forwarding', wasFwd && fwd >= 2 && inst._fwdId === null)

  // instrument zelf wordt nooit als shape opgeslagen
  report('E7 geen instrument-records', !shapes().some((s) => /instrument|geodriehoek|passer/i.test(s.type || '')))
  inst.deactivate()
}

// ---------- F: interieur-selectie, reset-hoek, Delete ----------
async function testInteriorEtc() {
  // F1: opnieuw activeren zet de rotatie terug op 0 (platte kant onder)
  inst.activate('setsquare'); await sleep(10)
  inst.sq.angle = 33
  inst.activate('compass'); await sleep(5)
  inst.activate('setsquare'); await sleep(10)
  report('F1 activate → hoek 0', inst.sq.angle === 0, `angle=${inst.sq.angle}`)

  // F2: klik in het midden "selecteert" = verplaatst, zonder shape
  const pos0 = { ...inst.sq.pos }
  const mid = inst._sqLocal(inst.sq.size / 3, -inst.sq.size / 3)
  const n0 = shapes().length
  idown(mid.x, mid.y); await sleep(5)
  imove(mid.x + 50, mid.y + 40); await sleep(5)
  iup(mid.x + 50, mid.y + 40); await sleep(10)
  report('F2 midden-klik verplaatst',
    near(inst.sq.pos.x, pos0.x + 50, 1.5) && near(inst.sq.pos.y, pos0.y + 40, 1.5),
    `pos ${Math.round(inst.sq.pos.x)},${Math.round(inst.sq.pos.y)}`)
  report('F3 geen shape gecommit', shapes().length === n0)

  // F4: Delete verbergt het instrument
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Delete', bubbles: true }))
  await sleep(10)
  report('F4 Delete verbergt', inst.kind === null)

  // F5: Backspace idem
  inst.activate('setsquare'); await sleep(10)
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Backspace', bubbles: true }))
  await sleep(10)
  report('F5 Backspace verbergt', inst.kind === null)
}

// ---------- run ----------
async function main() {
  app = await waitApp()
  if (!app) { report('BOOT', false, 'geen __wb'); return }
  inst = app.instruments
  report('BOOT', !!inst && typeof InstrumentLayer === 'function')
  if (!inst) return
  testPure()
  await testLifecycle()
  await testSetSquare()
  await testCompass()
  await testHistoryEtc()
  await testInteriorEtc()
  inst.deactivate()
  summary.textContent = `RESULT ${passed} passed, ${failed} failed`
  console.log(`SUMMARY ${passed}/${passed + failed}`)
}
main()
