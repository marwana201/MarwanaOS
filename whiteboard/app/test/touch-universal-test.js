// WP-WHITEBOARD-TOUCH-AND-UNIVERSAL-SELECTION-01 tests —
//   A: tweevinger pan/pinch-classificatie (QD-native én overlay-eigen)
//   B: universele select-tool voor conceptmap-nodes
// Boot de echte App via src/main.js (window.__wb).

import '../src/main.js'
import { addPage } from '../src/document.js'
import { setMathConfig } from '../src/math/config.js'
import { cRef } from '../src/selection.js'
import { mutateConceptMaps, insertConceptMap, nodeRect } from '../src/conceptmap/model.js'
import { cmapState } from '../src/conceptmap/interact.js'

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

let pid = 100
function ptr(type, target, x, y, opts = {}) {
  const ev = new PointerEvent(type, {
    bubbles: true, cancelable: true,
    pointerId: opts.pointerId ?? ++pid,
    pointerType: opts.pointerType || 'mouse',
    button: 0, buttons: type === 'pointerup' || type === 'pointercancel' ? 0 : 1,
    clientX: x, clientY: y,
    altKey: !!opts.altKey, ctrlKey: !!opts.ctrlKey, shiftKey: !!opts.shiftKey,
  })
  target.dispatchEvent(ev)
  return ev.pointerId
}

// tweevinger-sequentie op een target; moves = [[ [x,y],[x,y] ], ...]
async function twoFinger(target, downA, downB, moves, opts = {}) {
  const idA = opts.idA ?? 501, idB = opts.idB ?? 502
  const o = { pointerType: 'touch', pointerId: idA }
  const o2 = { pointerType: 'touch', pointerId: idB }
  ptr('pointerdown', target, downA[0], downA[1], o)
  await sleep(5)
  ptr('pointerdown', target, downB[0], downB[1], o2)
  await sleep(5)
  for (const [a, b] of moves) {
    ptr('pointermove', target, a[0], a[1], { pointerType: 'touch', pointerId: idA })
    ptr('pointermove', target, b[0], b[1], { pointerType: 'touch', pointerId: idB })
    await sleep(5)
  }
  ptr('pointerup', target, moves.at(-1)?.[0]?.[0] ?? downA[0], moves.at(-1)?.[0]?.[1] ?? downA[1], { pointerType: 'touch', pointerId: idA })
  await sleep(5)
  ptr('pointerup', target, moves.at(-1)?.[1]?.[0] ?? downB[0], moves.at(-1)?.[1]?.[1] ?? downB[1], { pointerType: 'touch', pointerId: idB })
  await sleep(10)
}

// éénvinger-pad met STABIELE pointerId over down/move/up — anders
// ziet de overlay/engine elke call als een nieuwe contact
async function stroke(target, pts, opts = {}) {
  const o = {
    pointerType: opts.pointerType || 'mouse',
    pointerId: opts.pointerId ?? 700,
    shiftKey: !!opts.shiftKey, altKey: !!opts.altKey, ctrlKey: !!opts.ctrlKey,
  }
  ptr('pointerdown', target, pts[0][0], pts[0][1], o)
  await sleep(5)
  for (const [x, y] of pts.slice(1)) {
    ptr('pointermove', target, x, y, o)
    await sleep(5)
  }
  const last = pts.at(-1)
  ptr('pointerup', target, last[0], last[1], o)
  await sleep(10)
}

function clientOfPage(app, px, py) {
  const ed = app.qd.editor
  const s = ed.pageToScreen(px, py)
  const r = ed.container.getBoundingClientRect()
  return { x: r.left + s.x, y: r.top + s.y }
}
const cam = (app) => ({ ...app.qd.editor.camera })

async function main() {
  const app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  report('boot: app + editor + overlay', !!app.qd?.editor && !!app.mathOverlay)

  const page = addPage(app.doc, { name: 'TouchUniverseel' })
  app.activatePage(page)
  await sleep(30)
  setMathConfig(page, { enabled: true })
  page.background.pattern = 'blank'
  const ed = app.qd.editor
  const mo = app.mathOverlay
  const board = mo.canvas.getBoundingClientRect()

  // ---------- A1: QD-native tweevinger (overlay 'none') ----------
  {
    mo.setMode('none')
    ed.setCamera({ x: 0, y: 0, z: 1 })
    const c = { x: board.left + 400, y: board.top + 300 }
    // pan: beide vingers evenveel opschuiven → zoom MAG niet veranderen
    const z0 = cam(app).z
    await twoFinger(ed.canvas, [c.x - 60, c.y], [c.x + 60, c.y], [
      [[c.x - 20, c.y], [c.x + 100, c.y]],
      [[c.x + 20, c.y], [c.x + 140, c.y]],
      [[c.x + 60, c.y], [c.x + 180, c.y]],
    ])
    const c1 = cam(app)
    report('A1 qd-pan: zoom unchanged', near(c1.z, z0, 1e-9), `z ${z0} → ${c1.z}`)
    report('A1 qd-pan: camera verplaatst', Math.abs(c1.x - 0) > 0.01 || Math.abs(c1.y - 0) > 0.01,
      `cam=${JSON.stringify(c1)}`)
    // pinch-out: afstand groeit → zoom in
    ed.setCamera({ x: 0, y: 0, z: 1 })
    await twoFinger(ed.canvas, [c.x - 60, c.y], [c.x + 60, c.y], [
      [[c.x - 90, c.y], [c.x + 90, c.y]],
      [[c.x - 120, c.y], [c.x + 120, c.y]],
    ])
    const c2 = cam(app)
    report('A2 qd-pinch: zoom in', c2.z > 1.2, `z → ${c2.z.toFixed(3)}`)
    // pinch-in (twee move-stappen: classificatie ankert vroeg in de
    // gesture — realistisch touch-verloop, niet een single jump)
    ed.setCamera({ x: 0, y: 0, z: 2 })
    await twoFinger(ed.canvas, [c.x - 100, c.y], [c.x + 100, c.y], [
      [[c.x - 70, c.y], [c.x + 70, c.y]],
      [[c.x - 40, c.y], [c.x + 40, c.y]],
    ])
    report('A3 qd-pinch-in: zoom uit', cam(app).z < 1.9, `z → ${cam(app).z.toFixed(3)}`)
  }

  // ---------- A2: overlay-eigen tweevinger (select-modus) ----------
  {
    mo.setMode('select')
    ed.setCamera({ x: 0, y: 0, z: 1 })
    const c = { x: board.left + 400, y: board.top + 300 }
    // pan met twee vingers → camera pan, zoom bevroren
    const z0 = cam(app).z
    await twoFinger(mo.canvas, [c.x - 60, c.y], [c.x + 60, c.y], [
      [[c.x - 20, c.y], [c.x + 100, c.y]],
      [[c.x + 40, c.y], [c.x + 160, c.y]],
    ])
    const c1 = cam(app)
    report('A4 ovl-pan: zoom unchanged', near(c1.z, z0, 1e-9), `z ${z0} → ${c1.z}`)
    report('A4 ovl-pan: camera verplaatst', c1.x !== 0 || c1.y !== 0, `cam=${JSON.stringify(c1)}`)
    // pinch-out in overlay → zoom in rond middelpunt
    ed.setCamera({ x: 0, y: 0, z: 1 })
    await twoFinger(mo.canvas, [c.x - 60, c.y], [c.x + 60, c.y], [
      [[c.x - 100, c.y], [c.x + 100, c.y]],
      [[c.x - 140, c.y], [c.x + 140, c.y]],
    ])
    report('A5 ovl-pinch: zoom in', cam(app).z > 1.2, `z → ${cam(app).z.toFixed(3)}`)
    report('A5 ovl: pinch-state opgeruimd', mo._pinch === null)
    // sub-drempel gewriemel: classificatie nog niet beslist →
    // zoom blijft hoe dan ook bevroren (geen pan+zoom tegelijk)
    ed.setCamera({ x: 0, y: 0, z: 1 })
    await twoFinger(mo.canvas, [c.x - 60, c.y], [c.x + 60, c.y], [
      [[c.x - 58, c.y + 2], [c.x + 62, c.y - 2]],
      [[c.x - 56, c.y + 1], [c.x + 64, c.y - 1]],
    ])
    report('A6 ovl-ruis: zoom unchanged', near(cam(app).z, 1, 1e-9), `z → ${cam(app).z.toFixed(4)}`)
    // vinger-optillend: na 1 lift is de gesture voorbij, geen dode sleep
    ed.setCamera({ x: 0, y: 0, z: 1 })
    const idA = 601, idB = 602
    ptr('pointerdown', mo.canvas, c.x - 60, c.y, { pointerType: 'touch', pointerId: idA })
    await sleep(5)
    ptr('pointerdown', mo.canvas, c.x + 60, c.y, { pointerType: 'touch', pointerId: idB })
    await sleep(5)
    ptr('pointermove', mo.canvas, c.x - 100, c.y, { pointerType: 'touch', pointerId: idA })
    ptr('pointermove', mo.canvas, c.x + 100, c.y, { pointerType: 'touch', pointerId: idB })
    await sleep(5)
    ptr('pointerup', mo.canvas, c.x - 100, c.y, { pointerType: 'touch', pointerId: idA })
    await sleep(5)
    report('A7 ovl: pinch na lift beëindigd', mo._pinch === null)
    ptr('pointermove', mo.canvas, c.x - 80, c.y, { pointerType: 'touch', pointerId: idB })
    await sleep(5)
    ptr('pointerup', mo.canvas, c.x - 80, c.y, { pointerType: 'touch', pointerId: idB })
    await sleep(10)
  }

  // ---------- B1: cmap-node universeel selecteerbaar ----------
  {
    mo.setMode('select')
    let map = null
    mutateConceptMaps(page, (maps) => { map = insertConceptMap(maps, { x: 300, y: 300 }) })
    const node = map.nodes[0]
    node.text = 'TestNode'
    const nr = nodeRect(node)
    const cx = node.x + node.w / 2, cy = node.y + node.h / 2
    ed.setCamera({ x: 0, y: 0, z: 1 })
    const pc = clientOfPage(app, cx, cy)
    // klik node → cmap-selectie + c-ref in coordinator
    await stroke(mo.canvas, [[pc.x, pc.y]], { pointerId: 701 })
    await sleep(20)
    const sel = cmapState(mo).sel.get(map.id)
    report('B1 cmap: node geselecteerd', !!sel?.has(node.id), `sel=${[...(sel||[])].join(',')}`)
    const refs = app.selCoord.refs().filter((r) => r.d === 'c')
    report('B1 cmap: c-ref in coordinator', refs.length === 1 && refs[0].id === map.id + '::' + node.id,
      refs.map((r) => r.id).join(','))
    // verslepen → positie verandert, history 'c'-entry
    const x0 = node.x, y0 = node.y
    await stroke(mo.canvas, [[pc.x, pc.y], [pc.x + 60, pc.y + 40]], { pointerId: 702 })
    await sleep(20)
    report('B2 cmap: node gesleept', node.x > x0 + 20 && node.y > y0 + 10,
      `(${x0},${y0}) → (${node.x},${node.y})`)
    // Delete → node +-map selectie weg
    const keyEv = new KeyboardEvent('keydown', { key: 'Delete', bubbles: true, cancelable: true })
    window.dispatchEvent(keyEv)
    await sleep(20)
    const mapsAfter = page.extensions?.conceptmap?.maps || []
    const stillThere = mapsAfter.some((m) => m.id === map.id && (m.nodes || []).some((n) => n.id === node.id))
    report('B3 cmap: Delete verwijdert node', !stillThere)
    report('B3 cmap: selectiestate leeg na delete', cmapState(mo).sel.size === 0 || cmapState(mo).sel.get(map.id)?.size === 0)
  }

  // ---------- B2: cmap marquee in select-modus ----------
  {
    let map2 = null
    mutateConceptMaps(page, (maps) => { map2 = insertConceptMap(maps, { x: 600, y: 600 }) })
    const n2 = map2.nodes[0]
    const nr = nodeRect(n2)
    // rubberrect over de node (linksboven → rechtsonder)
    const a = clientOfPage(app, nr.x - 30, nr.y - 30)
    const b = clientOfPage(app, nr.x2 + 30, nr.y2 + 30)
    await stroke(mo.canvas, [[a.x, a.y], [b.x, b.y]], { shiftKey: true, pointerId: 704 })
    await sleep(20)
    report('B4 cmap: marquee selecteert node', cmapState(mo).sel.get(map2.id)?.has(n2.id) === true)
    // Esc wist de cmap-selectie
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
    await sleep(20)
    report('B5 cmap: Escape wist selectie', cmapState(mo).sel.size === 0 || !cmapState(mo).sel.get(map2.id)?.size)
  }

  // ---------- B3: mixed select cmap+QD ----------
  {
    // verse map + QD-shape; beide selecteren → _mixedSelection true
    let map3 = null
    mutateConceptMaps(page, (maps) => { map3 = insertConceptMap(maps, { x: 100, y: 600 }) })
    const n3 = map3.nodes[0]
    page.store.put({ id: 'mixq1', typeName: 'shape', type: 'geo', x: 500, y: 600, rot: 0, z: 900,
      props: { geo: 'rectangle', w: 40, h: 40, color: 'black', size: 'm', dash: 'solid', fill: 'solid' } })
    const nr = nodeRect(n3)
    const pc = clientOfPage(app, n3.x + n3.w / 2, n3.y + n3.h / 2)
    // cmap-node klik
    await stroke(mo.canvas, [[pc.x, pc.y]], { pointerId: 705 }); await sleep(15)
    // QD-shape via marquee eroverheen (additief)
    const qs = clientOfPage(app, 505, 605)
    const qe = clientOfPage(app, 545, 645)
    await stroke(mo.canvas, [[qs.x, qs.y], [qe.x, qe.y]], { shiftKey: true, pointerId: 706 }); await sleep(15)
    const refs = app.selCoord.refs()
    const hasC = refs.some((r) => r.d === 'c'), hasQ = refs.some((r) => r.d === 'q')
    report('B6 mixed: cmap+QD refs', hasC && hasQ, refs.map((r) => r.d).join(','))
    report('B6 mixed: _mixedSelection()', mo._mixedSelection() === true)
    const ids = mo._mixedIds()
    report('B6 mixed: cNodes levend', ids.cNodes.length === 1 && ids.cNodes[0].node.id === n3.id)
    // gemengde sleep: sleep vertaal BOTH — node en shape schuiven
    const nx0 = n3.x, qx0 = page.store.get('mixq1').x
    const grab = clientOfPage(app, n3.x + n3.w / 2, n3.y + n3.h / 2)
    await stroke(mo.canvas, [[grab.x, grab.y], [grab.x + 40, grab.y + 30], [grab.x + 80, grab.y + 60]], { pointerId: 707 }); await sleep(20)
    report('B7 mixed drag: cmap-node mee', n3.x > nx0 + 40, `${nx0} → ${n3.x}`)
    report('B7 mixed drag: QD-shape mee', page.store.get('mixq1').x > qx0 + 40,
      `${qx0} → ${page.store.get('mixq1').x}`)
  }

  // ---------- B4: regressie — enkele vinger select werkt nog ----------
  {
    page.store.put({ id: 'reg1', typeName: 'shape', type: 'geo', x: 800, y: 100, rot: 0, z: 900,
      props: { geo: 'rectangle', w: 40, h: 40, color: 'black', size: 'm', dash: 'solid', fill: 'solid' } })
    const c = clientOfPage(app, 820, 120)
    await stroke(mo.canvas, [[c.x, c.y]], { pointerId: 708 }); await sleep(15)
    report('B8 regressie: QD-shape selecteerbaar', ed.selection.has('reg1'), [...ed.selection].join(','))
  }

  unMain2()
  finish()
}

let unMain2 = () => {}
function finish() {
  summary.textContent = `${passed} passed, ${failed} failed`
  console.log(`SUMMARY ${passed}/${passed + failed}`)
  window.__testResults = { passed, failed }
}

main().catch((e) => {
  report('fatal', false, `${e?.message || e}\n${e?.stack || ''}`.slice(0, 400))
  finish()
})
