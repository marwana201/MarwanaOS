// Wiskunde Fase B4 tests (3C.8) — interactive functions & touch.
// Boot de echte App via src/main.js (window.__wb).

import '../src/main.js'
import { createObject, mathObjects, mutateMath, translateObject, hitTestObject } from '../src/math/objects.js'
import { mathConfig, setMathConfig } from '../src/math/config.js'
import { compileFunc, funcY, funcRoots, funcYAxisHit } from '../src/math/func.js'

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
function resetMath() {
  const page = app.active
  page.extensions = page.extensions || {}
  const bag = page.extensions.math || (page.extensions.math = {})
  bag.objects = []
  bag.history = { undo: [], redo: [] }
  page._contentV++
  app.mathOverlay.setMode('none')
}
function ptr(type, target, x, y, opts = {}) {
  const ev = new PointerEvent(type, {
    bubbles: true, cancelable: true,
    pointerId: opts.pointerId ?? 1, pointerType: opts.pointerType || 'mouse',
    button: 0, buttons: type === 'pointerup' ? 0 : 1,
    clientX: x, clientY: y, altKey: !!opts.altKey,
  })
  target.dispatchEvent(ev)
}
function clientOf(m) {
  const mo = app.mathOverlay
  const r = mo.canvas.getBoundingClientRect()
  const [sx, sy] = mo._toScreen(m)
  return { x: r.left + sx, y: r.top + sy, r }
}
async function clickAt(m, opts = {}) {
  const c = clientOf(m)
  ptr('pointerdown', app.mathOverlay.canvas, c.x, c.y, opts)
  await sleep(10)
  window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: opts.pointerId ?? 1 }))
  await sleep(20)
  return c
}

async function main() {
  app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  const mo = app.mathOverlay
  const page = app.active
  const ed = app.qd.editor

  // ---------- 1. function-model: anker-offset ----------
  {
    const f = createObject('function', [], { expr: 'x^2' })
    report('model: anchor pts[0]=(0,0)', f.pts.length === 1 && f.pts[0].x === 0 && f.pts[0].y === 0, JSON.stringify(f.pts))
    const c = compileFunc(f)
    report('model: compileFunc y=x²', c && near(c.y(3), 9) && near(c.y(-2), 4))
    const f2 = createObject('function', [{ x: 1, y: 2 }], { expr: 'x' })
    const c2 = compileFunc(f2)
    report('model: offset y=fn(x-1)+2', c2 && near(c2.y(3), 4) && near(c2.y(0), 1), `y(3)=${c2?.y(3)} y(0)=${c2?.y(0)}`)
    // legacy: pts=[] → offset 0
    const legacy = { id: 'lx', type: 'function', visible: true, locked: false, label: '', pts: [], props: { expr: 'x+1' } }
    const cl = compileFunc(legacy)
    report('model: legacy pts=[] offset 0', cl && near(cl.y(0), 1))
    // translateObject: anker sleept grafiek mee, expr blijft
    const f3 = createObject('function', [], { expr: 'sin(x)' })
    const before = f3.props.expr
    translateObject(f3, 2, -1)
    report('model: translate→anchor+expr intact', near(f3.pts[0].x, 2) && near(f3.pts[0].y, -1) && f3.props.expr === before, JSON.stringify(f3.pts[0]))
    const c3 = compileFunc(f3)
    report('model: offset werkt in eval', near(c3.y(0), Math.sin(-2) - 1, 1e-6), `y(0)=${c3?.y(0)}`)
    // legacy translate: pts=[] krijgt anker
    const leg2 = { id: 'ly', type: 'function', visible: true, locked: false, label: '', pts: [], props: { expr: 'x' } }
    translateObject(leg2, 1, 1)
    report('model: legacy translate maakt anker', leg2.pts.length === 1 && near(leg2.pts[0].x, 1), JSON.stringify(leg2.pts))
  }

  // ---------- 2. funcRoots / funcYAxisHit ----------
  {
    const c = compileFunc(createObject('function', [], { expr: 'x^2 - 1' }))
    const roots = funcRoots(c, -5, 5)
    report('analyse: nulpunten x²-1', roots.length === 2 && roots.some((r) => near(r.x, -1, 1e-4)) && roots.some((r) => near(r.x, 1, 1e-4)), JSON.stringify(roots.map((r) => +r.x.toFixed(4))))
    report('analyse: nulpunten ≈ benadering', roots.every((r) => Math.abs(r.y) < 1e-4), `y-values ${roots.map((r) => r.y.toExponential(1))}`)
    const c2 = compileFunc(createObject('function', [], { expr: 'x + 3' }))
    const r2 = funcRoots(c2, -10, 10)
    report('analyse: lineair nulpunt', r2.length === 1 && near(r2[0].x, -3, 1e-6), JSON.stringify(r2))
    const yh = funcYAxisHit(compileFunc(createObject('function', [], { expr: '2*x + 4' })))
    report('analyse: y-as-snĳpunt', yh && near(yh.x, 0) && near(yh.y, 4), JSON.stringify(yh))
    const yh2 = funcYAxisHit(compileFunc(createObject('function', [{ x: 1, y: 1 }], { expr: 'x' })))
    report('analyse: y-as met offset', yh2 && near(yh2.y, 0, 1e-6), JSON.stringify(yh2)) // y=fn(0-1)+1=0
    // funcY helper
    report('analyse: funcY eindig/niet', funcY(c2, 2) === 5 && funcY(compileFunc(createObject('function', [], { expr: '1/x' })), 0) === null)
  }

  // ---------- 3. hit-test: curve-selectie ----------
  {
    resetMath()
    setMathConfig(page, { enabled: true })
    const f = addMath('function', [], { expr: 'x' }) // y=x door origin
    mo.setMode('select')
    // klik op curve-punt (3,3) — exact op de lijn
    await clickAt({ x: 3, y: 3 })
    report('hit: klik op curve selecteert', mo.selection.has(f.id), `sel=${[...mo.selection]}`)
    // klik ver van curve → deselect
    await clickAt({ x: 3, y: -4 })
    report('hit: ver van curve deselecteert', !mo.selection.has(f.id), `sel=${[...mo.selection]}`)
    // anisotropie/zoom: camera.z verdubbelen → hit blijft px-gebaseerd
    const z0 = ed.camera.z
    ed.camera.z = z0 * 2
    mo.render()
    await clickAt({ x: 3, y: 3 })
    report('hit: zoom 2× selecteert nog', mo.selection.has(f.id), `z=${ed.camera.z}`)
    ed.camera.z = z0
    mo.render()
    // anchor-hit via hitTestObject (pad/bbox-consistent)
    report('hit: anchor hitTestObject', hitTestObject(f, { x: 0, y: 0 }, mo._tol()))
  }

  // ---------- 4. overlappende grafieken: topmost wint ----------
  {
    resetMath()
    mo.setMode('select')
    const f1 = addMath('function', [], { expr: 'x' })        // y=x
    const f2 = addMath('function', [], { expr: 'x + 0.04' }) // ~2px erboven
    // klik exact op f2-curve (3, 3.04): f1 is ~2px lager → binnen tol
    // voor beide; topmost (laatste in array) moet winnen
    await clickAt({ x: 3, y: 3.04 })
    report('hit: overlappende grafiek → topmost', mo.selection.has(f2.id) && !mo.selection.has(f1.id), `sel=${[...mo.selection]} f1=${f1.id=== [...mo.selection][0]} f2=${f2.id===[...mo.selection][0]}`)
  }

  // ---------- 5. grafiek verplaatsen zonder formule te wijzigen ----------
  {
    resetMath()
    mo.setMode('select')
    const f = addMath('function', [], { expr: 'x^2' })
    const exprBefore = f.props.expr
    // selecteer via curve-hit, sleepcurve-punt van (3,9) naar (5,5)
    await clickAt({ x: 3, y: 9 })
    report('move: curve-selectie', mo.selection.has(f.id))
    const a = clientOf({ x: 3, y: 9 })
    const b = clientOf({ x: 5, y: 5 })
    ptr('pointerdown', mo.canvas, a.x, a.y)
    await sleep(10)
    ptr('pointermove', mo.canvas, b.x, b.y)
    await sleep(10)
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
    await sleep(20)
    //(dx,dy) in math: van (3,9) naar (5,5) → anker moet meeverhuizen
    report('move: anker verplaatst', near(f.pts[0].x, 2, 0.05) && near(f.pts[0].y, -4, 0.05), JSON.stringify(f.pts[0]))
    report('move: expr ongewijzigd', f.props.expr === exprBefore)
    // gewogen curve: y = (x-2)² - 4 → y(2) = -4; voorheen y(0)=0
    const c = compileFunc(f)
    report('move: nieuwe curve-positie', near(c.y(2), -4, 0.1) && near(c.y(0), 0, 0.1), `y(2)=${c?.y(2)} y(0)=${c?.y(0)}`)
  }

  // ---------- 6. punt op grafiek (pick-modus) ----------
  {
    resetMath()
    mo.setMode('select')
    const f = addMath('function', [], { expr: 'x^2' })
    app._funcPickStart(f)
    report('pick: modus actief', mo._pickId === f.id)
    // hover → _pickInfo met f(x)
    const c = clientOf({ x: 2, y: 0 })
    ptr('pointermove', mo.canvas, c.x, c.y)
    await sleep(15)
    report('pick: live f(x) info', !!mo._pickInfo && near(mo._pickInfo.x, 2, 0.05) && near(mo._pickInfo.fy, 4, 0.2), JSON.stringify(mo._pickInfo))
    // klik → punt object op curve
    const nBefore = mathObjects(page).length
    ptr('pointerdown', mo.canvas, c.x, c.y)
    await sleep(10)
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
    await sleep(20)
    const created = mathObjects(page).slice(nBefore)
    report('pick: punt aangemaakt', created.length === 1 && created[0].type === 'point', `n=${created.length}`)
    report('pick: punt ligt op curve', created[0] && near(created[0].pts[0].y, 4, 0.3) && near(created[0].pts[0].x, 2, 0.1), JSON.stringify(created[0]?.pts?.[0]))
    report('pick: modus beëindigd', mo._pickId === null && mo._pickInfo === null)
    // chip toonde f(x) tijdens pick (indirect via state)
    app._funcPickStart(f)
    ptr('pointermove', mo.canvas, c.x, c.y)
    await sleep(15)
    const chip = document.getElementById('math-mode-chip')
    report('pick: chip toont f(x)', /f\(x\)/.test(chip?.textContent || ''), chip?.textContent)
    mo.cancelFuncPick()
    report('pick: cancelFuncPick', mo._pickId === null)
  }

  // ---------- 7. nulpunten + markers ----------
  {
    resetMath()
    const f = addMath('function', [], { expr: 'x^2 - 4' }) // nulpunten ±2
    // _funcRootsToast → toast met ≈-waarden
    app._funcRootsToast(f)
    await sleep(10)
    const toast = document.getElementById('wb-toast')
    report('nulpunten: toast met ≈', /benadering/.test(toast?.textContent || '') && /x≈-?2/.test(toast?.textContent || ''), toast?.textContent?.slice(0, 120))
    // markeer → punt-objecten
    const nBefore = mathObjects(page).length
    app._funcMarkHits(f)
    await sleep(10)
    const objs = mathObjects(page)
    const marks = objs.slice(nBefore)
    const xs = marks.map((o) => o.pts[0].x).sort((a, b) => a - b)
    report('nulpunten: gemarkeerd', marks.length >= 3 && marks.every((o) => o.type === 'point'), `n=${marks.length}`)
    report('nulpunten: x≈±2 + y-as', xs.some((x) => near(x, -2, 0.01)) && xs.some((x) => near(x, 2, 0.01)) && xs.some((x) => near(x, 0, 0.01)), JSON.stringify(xs.map((x) => +x.toFixed(2))))
    // benadering is géén exacte waarde: gelabeld ≈
    report('nulpunten: ≈-label ehrlich', marks.filter((o) => o.label === '≈').length >= 2, `labels=${marks.map((o) => o.label)}`)
  }

  // ---------- 8. contextmenu ----------
  {
    resetMath()
    mo.setMode('select')
    const f = addMath('function', [], { expr: 'x^2' })
    const c = clientOf({ x: 2, y: 4 }) // op curve
    mo.canvas.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: c.x, clientY: c.y, button: 2 }))
    await sleep(15)
    const menu = document.getElementById('fn-ctx')
    report('menu: contextmenu opent', !!menu)
    report('menu: items', menu && ['Punt op grafiek', 'Nulpunten benaderen', 'Snĳpunten markeren', 'Functie bewerken'].every((t) => menu.textContent.includes(t)), menu?.textContent?.slice(0, 100))
    // 'Punt op grafiek' uit menu → punt op cursor-x
    const btn = menu && [...menu.querySelectorAll('.bg-opt')].find((b) => b.textContent.includes('Punt op grafiek') && !b.textContent.includes('plaatsen'))
    const nBefore = mathObjects(page).length
    btn && btn.click()
    await sleep(15)
    const created = mathObjects(page).slice(nBefore)
    report('menu: punt op cursor-x', created.length === 1 && near(created[0].pts[0].x, 2, 0.15) && near(created[0].pts[0].y, 4, 0.4), JSON.stringify(created[0]?.pts?.[0]))
    report('menu: gesloten na klik', !document.getElementById('fn-ctx'))
  }

  // ---------- 9. paneel: actieknoppen ----------
  {
    resetMath()
    mo.setMode('select')
    const f = addMath('function', [], { expr: 'x' })
    mo.selection.clear(); mo.selection.add(f.id)
    app._renderMathProps()
    await sleep(10)
    const panel = document.getElementById('math-props')
    const btns = panel ? [...panel.querySelectorAll('.mp-act')].map((b) => b.textContent) : []
    report('paneel: functie-acties', btns.some((t) => t.includes('Punt op grafiek')) && btns.some((t) => t.includes('Nulpunten')) && btns.some((t) => t.includes('Snĳpunten')), JSON.stringify(btns))
    report('paneel: expr-veld', !!panel?.querySelector('.mp-field input'))
  }

  // ---------- 10. touch/coarse + multi-pointer ----------
  {
    resetMath()
    mo.setMode('select')
    const seg = addMath('segment', [{ x: 0, y: 0 }, { x: 2, y: 0 }])
    // helper-methoden bestaan en geven fine-pointer defaults
    report('touch: tolPx helper', typeof mo._tolPx === 'function' && mo._tolPx() === 10, `tolPx=${mo._tolPx?.()}`)
    report('touch: handleHit helper', mo._handleHitPx() === 12, `hit=${mo._handleHitPx?.()}`)
    // multi-pointer: tweede contact mag geen nieuwe drag starten
    const c0 = clientOf({ x: 5, y: 5 })
    ptr('pointerdown', mo.canvas, c0.x, c0.y, { pointerId: 1 })
    await sleep(5)
    ptr('pointerdown', mo.canvas, c0.x, c0.y, { pointerId: 2, pointerType: 'touch' })
    await sleep(5)
    report('touch: multi-pointer guard', mo._pointers.size === 1 && mo._activePid === 1, `pointers=${mo._pointers.size} pid=${mo._activePid}`)
    // beide contacts netjes released — pointer id1 mag niet "vastzitten"
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 2 }))
    await sleep(5)
    // pointerup van niet-actieve pointer mag sleep niet killen
    const a = clientOf(seg.pts[1])
    const b = clientOf({ x: 4, y: 0 })
    // active pointer sleept vertex
    mo.selection.clear(); mo.selection.add(seg.id)
    ptr('pointerdown', mo.canvas, clientOf(seg.pts[1]).x, clientOf(seg.pts[1]).y, { pointerId: 1 })
    await sleep(5)
    ptr('pointermove', mo.canvas, b.x, b.y, { pointerId: 1 })
    await sleep(5)
    // tweede pointerup terwijl eerste sleep loopt
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 2 }))
    await sleep(5)
    report('touch: stray pointerup negeerd', !!mo.vdrag || !!mo.drag, `vdrag=${!!mo.vdrag} drag=${!!mo.drag}`)
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
    await sleep(15)
    report('touch: drag ging door na stray up', near(seg.pts[1].x, 4, 0.1), JSON.stringify(seg.pts[1]))
    void a
  }

  // ---------- 11. lesmodus-transient cleanup ----------
  {
    resetMath()
    mo.setMode('select')
    const f = addMath('function', [], { expr: 'x' })
    app._funcPickStart(f)
    const c = clientOf({ x: 2, y: 2 })
    mo.canvas.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: c.x, clientY: c.y, button: 2 }))
    await sleep(10)
    report('cleanup: menu+pick actief', !!document.getElementById('fn-ctx') && mo._pickId === f.id)
    app._closeTransientMathUI()
    await sleep(10)
    report('cleanup: transient UI gesloten', !document.getElementById('fn-ctx') && mo._pickId === null && mo.mode === 'none', `mode=${mo.mode} pick=${mo._pickId} menu=${!!document.getElementById('fn-ctx')}`)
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
