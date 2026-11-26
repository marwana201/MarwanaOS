// Wiskunde Fase B3 tests (3C.8) — smart geometry & snapping.
// Boot de echte App via src/main.js (window.__wb).
// Kern-eis: snap muteert de WERKELIJKE math-coördinaten, niet een
// visuele suggestie.

import '../src/main.js'
import { createObject, mathObjects, mutateMath, mathUndo, mathRedo } from '../src/math/objects.js'
import { mathConfig, setMathConfig, MATH_DEFAULTS } from '../src/math/config.js'
import { buildSnapData, snapResolve } from '../src/math/snap.js'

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

let app = null
const TOL = 10 // snap-tolerantie in px (zelfde als interact.js)
// isotrope test-transformatie: 48 px per math-eenheid
const ISO = { toPx: (dx, dy) => [dx * 48, dy * 48] }
const ANISO = { toPx: (dx, dy) => [dx * 4, dy * 96] } // x:null, y:zeer gevoelig

function addMath(type, pts, extra = {}) {
  const page = app.active
  let o = null
  mutateMath(page, (objs) => { o = createObject(type, pts, extra); objs.push(o) })
  return o
}

// wis alle math-objecten + history van de pagina (determinisme:
// snap-kandidaten van eerdere sectiesRuns mogen niet interfereren)
function resetMath() {
  const page = app.active
  page.extensions = page.extensions || {}
  const bag = page.extensions.math || (page.extensions.math = {})
  bag.objects = []
  bag.history = { undo: [], redo: [] }
  page._contentV++
  app.mathOverlay.setMode('none')
}

// ---------- pointer-simulatie ----------
function ptr(type, target, x, y, opts = {}) {
  const ev = new PointerEvent(type, {
    bubbles: true, cancelable: true, pointerId: 1, pointerType: 'mouse',
    button: 0, buttons: type === 'pointerup' ? 0 : 1,
    clientX: x, clientY: y,
    altKey: !!opts.altKey, shiftKey: !!opts.shiftKey,
  })
  target.dispatchEvent(ev)
}
function clientOf(m) {
  const mo = app.mathOverlay
  const r = mo.canvas.getBoundingClientRect()
  const [sx, sy] = mo._toScreen(m)
  return { x: r.left + sx, y: r.top + sy, r }
}
// vertex-drag naar math-punt np (optioneel altKey voor inverse-snap)
async function dragVertex(o, idx, np, opts = {}) {
  const mo = app.mathOverlay
  const from = o.pts[idx]
  const a = clientOf(from)
  const b = clientOf(np)
  ptr('pointerdown', mo.canvas, a.x, a.y, opts)
  await sleep(10)
  ptr('pointermove', mo.canvas, b.x, b.y, opts)
  await sleep(10)
  window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1, altKey: !!opts.altKey }))
  await sleep(20)
}

async function main() {
  app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  const mo = app.mathOverlay
  const page = app.active

  // determinisme: docstore persist objecten over runs → wis de
  // math-laag van deze pagina en zet snap/config terug naar defaults
  {
    page.extensions = page.extensions || {}
    const bag = page.extensions.math || (page.extensions.math = {})
    bag.objects = []
    bag.history = { undo: [], redo: [] }
    setMathConfig(page, { snap: false, enabled: true, gridStep: 1 })
    mo.setMode('none')
  }

  // ---------- 1. config: snapping default UIT ----------
  {
    report('config: default snap=false', MATH_DEFAULTS.snap === false)
    // kale page:_defaults; de live page kan snap:true persist hebben
    report('config: page snap default false', mathConfig({ extensions: {} }).snap === false)
    setMathConfig(page, { snap: true, enabled: true })
    report('config: setMathConfig snap→true', mathConfig(page).snap === true)
    setMathConfig(page, { snap: false })
    report('config: snap→false persisted', mathConfig(page).snap === false)
  }

  // ---------- 2. unit: buildSnapData + snapResolve ----------
  {
    const objs = [
      createObject('segment', [{ x: 0, y: 0 }, { x: 4, y: 0 }]),   // mid (2,0)
      createObject('segment', [{ x: 2, y: -2 }, { x: 2, y: 2 }]), // snijdt eerste in (2,0)
      createObject('circle', [{ x: 8, y: 0 }, { x: 11, y: 0 }]),  // center (8,0)
      createObject('point', [{ x: 5, y: 5 }]),
    ]
    const cfg = { gridStep: 1 }
    const data = buildSnapData(objs, cfg)
    report('data: punten verzameld', data.pts.length >= 8, `n=${data.pts.length}`)
    report('data: snijpunt gevonden', data.xs.some((c) => ptEq(c, 2, 0, 1e-6)), JSON.stringify(data.xs))
    report('data: mid-kandidaat', data.pts.some((c) => c.kind === 'mid' && ptEq(c, 2, 0)), '')
    report('data: center-kandidaat', data.pts.some((c) => c.kind === 'center' && ptEq(c, 8, 0)), '')

    // raster (lege datasets: punt/axis-passes worden overgeslagen)
    let r = snapResolve({ x: 2.04, y: 3.06 }, { pts: [], xs: [], gs: 1 }, { ...ISO, tolPx: TOL })
    report('snap: raster exact', r && ptEq(r, 2, 3) && r.kind === 'grid', JSON.stringify(r))
    // objectpunt wint van raster (5,5 staat op raster én is objectpunt)
    r = snapResolve({ x: 5.03, y: 5.04 }, data, { ...ISO, tolPx: TOL })
    report('snap: objectpunt prioriteit', r && ptEq(r, 5, 5) && r.kind === 'point', JSON.stringify(r))
    // midden van segment
    r = snapResolve({ x: 2.05, y: 0.04 }, { pts: data.pts.filter((c) => c.kind === 'mid'), xs: [], gs: 0 }, { ...ISO, tolPx: TOL })
    report('snap: segment-midden', r && ptEq(r, 2, 0) && r.kind === 'mid', JSON.stringify(r))
    // cirkelcentrum
    r = snapResolve({ x: 8.03, y: 0.05 }, { pts: data.pts.filter((c) => c.kind === 'center'), xs: [], gs: 0 }, { ...ISO, tolPx: TOL })
    report('snap: cirkelcentrum', r && ptEq(r, 8, 0) && r.kind === 'center', JSON.stringify(r))
    // snijpunt
    r = snapResolve({ x: 2.06, y: -0.03 }, { pts: [], xs: data.xs, gs: 0 }, { ...ISO, tolPx: TOL })
    report('snap: snijpunt segmenten', r && ptEq(r, 2, 0) && r.kind === 'cross', JSON.stringify(r))
    // horizontale uitlijning (zelfde y als objectpunt (5,5), x ver)
    r = snapResolve({ x: 7.5, y: 5.04 }, { pts: data.pts, xs: [], gs: 0 }, { ...ISO, tolPx: TOL })
    report('snap: horizontale uitlijning', r && near(r.y, 5) && r.x === 7.5 && r.kind === 'axisY', JSON.stringify(r))
    // verticale uitlijning (zelfde x als cirkelcentrum (8,0))
    r = snapResolve({ x: 8.04, y: -3.2 }, { pts: data.pts, xs: [], gs: 0 }, { ...ISO, tolPx: TOL })
    report('snap: verticale uitlijning', r && near(r.x, 8) && r.y === -3.2 && r.kind === 'axisX', JSON.stringify(r))
    // hoekstap 45° rond anker (0,0): m op ~(3.05, 3.0) → 45°
    r = snapResolve({ x: 3.05, y: 3.0 }, { pts: [], xs: [], gs: 0 }, { ...ISO, tolPx: TOL, anchor: { x: 0, y: 0 } })
    report('snap: hoek 45°', r && r.kind === 'angle' && near(Math.atan2(r.y, r.x) * 180 / Math.PI, 45, 1.0), JSON.stringify(r))
    // geen kandidaat → null
    r = snapResolve({ x: 100.4, y: 100.4 }, { pts: [], xs: [], gs: 0 }, ISO)
    report('snap: geen kandidaat → null', r === null)
    // excludeId: eigen punten genegeerd
    const selfData = buildSnapData([createObject('point', [{ x: 5, y: 5 }])], { gridStep: 0 })
    const selfId = selfData.pts[0].oid
    r = snapResolve({ x: 5.02, y: 5.02 }, selfData, { ...ISO, tolPx: TOL, excludeId: selfId })
    report('snap: excludeId eigen object', r === null || !ptEq(r, 5, 5), JSON.stringify(r))
    // anisotrope schaling: y-richting 24× gevoeliger dan x
    // m=(10.2, 5.04): in px = (0.8px, 3.84px) → raster (10,5) wint
    r = snapResolve({ x: 10.2, y: 5.04 }, { pts: [], xs: [], gs: 1 }, { ...ANISO, tolPx: TOL })
    report('snap: anisotrope tolerantie', r !== null, JSON.stringify(r))
  }

  // ---------- 3. integratie: vertex-drag met snap ----------
  {
    resetMath()
    setMathConfig(page, { snap: true, enabled: true, gridStep: 1 })
    mo.setMode('select')
    const target = addMath('point', [{ x: 7, y: 7 }])
    const seg = addMath('segment', [{ x: 0, y: 0 }, { x: 1, y: 1 }])
    mo.selection.clear(); mo.selection.add(seg.id)
    mo.render()
    page._contentV++ // cache-herstel na addMath (scene-change bump normal)
    // sleep punt B naar net naast (7,7) → moet exact landen
    await dragVertex(seg, 1, { x: 7.06, y: 6.95 })
    report('integ: vertex-drag snapt op objectpunt', ptEq(seg.pts[1], 7, 7), JSON.stringify(seg.pts[1]))
    report('integ: snap gewijzigd échte coords', !ptEq(seg.pts[1], 7.06, 6.95))
    // undo herstelt exacte pre-snap positie
    mathUndo(page)
    const u = mathObjects(page).find((x) => x.id === seg.id)
    report('integ: undo herstelt pre-snap', ptEq(u.pts[1], 1, 1), JSON.stringify(u.pts[1]))
    mathRedo(page)
    const rr = mathObjects(page).find((x) => x.id === seg.id)
    report('integ: redo her-snapt', ptEq(rr.pts[1], 7, 7), JSON.stringify(rr.pts[1]))
    void target
  }

  // ---------- 4. Alt = tijdelijke inverse ----------
  {
    resetMath()
    const seg2 = addMath('segment', [{ x: 20, y: 20 }, { x: 21, y: 21 }])
    mo.setMode('select')
    mo.selection.clear(); mo.selection.add(seg2.id)
    mo.render()
    page._contentV++
    // raster (21,21) is gridpunt; Alt moet snap omzeilen
    await dragVertex(seg2, 1, { x: 21.05, y: 20.97 }, { altKey: true })
    report('integ: Alt omzeilt snap', !ptEq(seg2.pts[1], 21, 21) && near(seg2.pts[1].x, 21.05, 0.02), JSON.stringify(seg2.pts[1]))
  }

  // ---------- 5. snapping UIT = geen correctie ----------
  {
    resetMath()
    setMathConfig(page, { snap: false })
    const seg3 = addMath('segment', [{ x: 30, y: 30 }, { x: 31, y: 31 }])
    mo.setMode('select')
    mo.selection.clear(); mo.selection.add(seg3.id)
    mo.render()
    page._contentV++
    await dragVertex(seg3, 1, { x: 7.06, y: 6.95 }) // zelfde doel als snap-test
    report('integ: snap uit → ruwe coords', near(seg3.pts[1].x, 7.06, 0.05) && near(seg3.pts[1].y, 6.95, 0.05), JSON.stringify(seg3.pts[1]))
    setMathConfig(page, { snap: true })
  }

  // ---------- 6. insert-modus: klik snapt ----------
  {
    resetMath()
    const nBefore = mathObjects(page).length
    mo.armInsert('point')
    // klik op ~(12.04, 13.06) → raster (12,13); geen object/as in de buurt
    const c = clientOf({ x: 12.04, y: 13.06 })
    ptr('pointerdown', mo.canvas, c.x, c.y)
    await sleep(15)
    const last = mathObjects(page)[mathObjects(page).length - 1]
    report('integ: insert-punt aangemaakt', mathObjects(page).length === nBefore + 1, `n=${mathObjects(page).length}`)
    report('integ: insert-punt gesnapt', last && ptEq(last.pts[0], 12, 13), JSON.stringify(last?.pts?.[0]))
    // insert-klik consumes geen pointerup → expliciet releasen zodat
    // _pointers/_activePid (B4 multi-touch guard) niet lekt
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
    await sleep(10)
    mo.setMode('none')
  }

  // ---------- 7. snap-indicator ----------
  {
    resetMath()
    // segment (0,0)-(7,7): midden (3.5,3.5) is 'mid'-kandidaat;
    //(Integer)Ne snap-candidates op exact die plek → eenduidige assert
    const segI = addMath('segment', [{ x: 0, y: 0 }, { x: 7, y: 7 }])
    const other = addMath('segment', [{ x: 40, y: 40 }, { x: 41, y: 41 }])
    mo.setMode('select')
    mo.selection.clear(); mo.selection.add(other.id)
    mo.render()
    page._contentV++
    const a = clientOf(other.pts[1])
    const b = clientOf({ x: 3.54, y: 3.47 }) // net naast het midden
    ptr('pointerdown', mo.canvas, a.x, a.y)
    await sleep(10)
    ptr('pointermove', mo.canvas, b.x, b.y)
    await sleep(10)
    report('integ: indicator actief tijdens drag', !!mo._snapInd && ptEq(mo._snapInd, 3.5, 3.5) && mo._snapInd.label === 'midden', JSON.stringify(mo._snapInd))
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
    await sleep(15)
    report('integ: indicator gewist na pointerup', mo._snapInd === null)
    report('integ: gesnapte coords opgeslagen', ptEq(other.pts[1], 3.5, 3.5), JSON.stringify(other.pts[1]))
    void segI
  }

  // ---------- 8. cache: nieuwe objecten ná-herbouw ----------
  {
    resetMath()
    // voegt punt toe op (50,50); nieuwe drag moet eraan snappen
    addMath('point', [{ x: 50, y: 50 }])
    page._contentV++ // scene-change bump zoals in productie
    const seg5 = addMath('segment', [{ x: 51, y: 51 }, { x: 52, y: 52 }])
    mo.setMode('select')
    mo.selection.clear(); mo.selection.add(seg5.id)
    mo.render()
    await dragVertex(seg5, 0, { x: 50.05, y: 50.04 })
    report('integ: cache ververst → nieuw punt', ptEq(seg5.pts[0], 50, 50), JSON.stringify(seg5.pts[0]))
  }

  // ---------- 9. Hub-toggle ----------
  {
    const btn = document.getElementById('tb-math')
    btn.click()
    await sleep(20)
    const pop = document.getElementById('math-pop')
    report('hub: math-pop open', !!pop)
    const snapRow = pop && [...pop.querySelectorAll('.bg-math-toggle')]
      .find((r) => r.textContent.includes('Snapping'))
    report('hub: Snapping-toggle aanwezig', !!snapRow)
    const cb = snapRow && snapRow.querySelector('input')
    report('hub: toggle reflecteert cfg', cb && cb.checked === true, `checked=${cb?.checked}`)
    cb && cb.click() // uit
    await sleep(10)
    report('hub: toggle→snap uit', mathConfig(page).snap === false)
    cb && cb.click() // weer aan
    await sleep(10)
    report('hub: toggle→snap aan', mathConfig(page).snap === true)
    document.body.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
    await sleep(10)
  }

  // ---------- 10. grote documenten: performance-bounded ----------
  {
    // 150 segmenten → buildSnapData + resolve blijven adequaat
    const many = []
    for (let i = 0; i < 150; i++) {
      many.push(createObject('segment', [{ x: i * 3, y: 0 }, { x: i * 3 + 1, y: 1 }]))
    }
    const t0 = performance.now()
    const data = buildSnapData(many, { gridStep: 1 })
    const t1 = performance.now()
    // (101,50): x=101 ≡2 mod3 komt in de objectdata niet voor, y=50 evenmin
    // → geen axis-alignment, wel raster binnen tolerantle
    const r = snapResolve({ x: 101.06, y: 50.06 }, data, { ...ISO, tolPx: TOL })
    const t2 = performance.now()
    report('perf: 150 objecten buildSnapData < 100ms', t1 - t0 < 100, `${(t1 - t0).toFixed(1)}ms`)
    report('perf: resolve < 5ms', t2 - t1 < 5, `${(t2 - t1).toFixed(2)}ms`)
    report('perf: resolve trouveert raster', r && r.kind === 'grid', JSON.stringify(r))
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
