// Magnetic alignment — integratie-fix tests.
// Verifieert: (a) lijnuitlijning ALTIJD actief (snap=false, blank bg),
// (b) object-snapping volgt magnetische setting óf actief raster,
// (c) doc-grid fallback via effectivePattern/gridSpacing,
// (d) Ctrl-bypass, Shift-15°, self-exclusie, zoom, pointercancel,
//     lesmodus, visuals.
// Boot de echte App via src/main.js (window.__wb).

import '../src/main.js'
import { setMathConfig, mathConfig } from '../src/math/config.js'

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

// ---------- helpers (zelfde patroon als snap-qd-test) ----------
function ptr(type, target, x, y, opts = {}) {
  const ev = new PointerEvent(type, {
    bubbles: true, cancelable: true, pointerId: 1,
    pointerType: opts.pointerType || 'mouse',
    button: 0, buttons: type === 'pointerup' || type === 'pointercancel' ? 0 : 1,
    clientX: x, clientY: y,
    altKey: !!opts.altKey, ctrlKey: !!opts.ctrlKey, shiftKey: !!opts.shiftKey,
  })
  target.dispatchEvent(ev)
}
function clientOfPage(app, px, py) {
  const ed = app.qd.editor
  const s = ed.pageToScreen(px, py)
  const r = ed.container.getBoundingClientRect()
  return { x: r.left + s.x, y: r.top + s.y }
}
function putQd(app, rec) { app.active.store.put(rec) }
function geoRect(id, x, y, w, h, extraProps = {}) {
  return { id, typeName: 'shape', type: 'geo', x, y, rot: 0, z: 900,
    props: { geo: 'rectangle', w, h, color: 'black', size: 'm', dash: 'solid', fill: 'solid', ...extraProps } }
}
async function drawLineish(app, tool, x0, y0, x1, y1, opts = {}) {
  const ed = app.qd.editor
  ed.setTool(tool)
  const a = clientOfPage(app, x0, y0), b = clientOfPage(app, x1, y1)
  ptr('pointerdown', ed.canvas, a.x, a.y, opts)
  await sleep(10)
  ptr('pointermove', ed.canvas, b.x, b.y, opts)
  await sleep(10)
  ptr('pointerup', ed.canvas, b.x, b.y, opts)
  await sleep(30)
  ed.setTool('select')
  return ed.session?.id || null
}
async function dragSelected(app, id, x0, y0, x1, y1, opts = {}) {
  const ed = app.qd.editor
  ed.setTool('select')
  ed.setSelection([id])
  const a = clientOfPage(app, x0, y0), b = clientOfPage(app, x1, y1)
  ptr('pointerdown', ed.canvas, a.x, a.y, opts)
  await sleep(10)
  ptr('pointermove', ed.canvas, b.x, b.y, opts)
  await sleep(10)
  ptr('pointerup', ed.canvas, b.x, b.y, opts)
  await sleep(30)
  ed.setSelection([])
}
function putLine(app, id, x, y, dx, dy, extra = {}) {
  app.active.store.put({ id, typeName: 'shape', type: 'line', x, y, rot: 0, z: 700,
    props: { dx, dy, color: 'black', size: 'm', dash: 'solid', ...extra } })
}
const lineEnd = (l) => ({ x: l.x + l.props.dx, y: l.y + l.props.dy })
async function dragHandleTo(app, id, which, tx, ty, opts = {}) {
  const ed = app.qd.editor
  const l = app.active.store.get(id)
  const hp = which === 'start' ? { x: l.x, y: l.y } : lineEnd(l)
  ed.setTool('select')
  ed.setSelection([id])
  const a = clientOfPage(app, hp.x, hp.y), b = clientOfPage(app, tx, ty)
  ptr('pointerdown', ed.canvas, a.x, a.y, opts)
  await sleep(10)
  ptr('pointermove', ed.canvas, b.x, b.y, opts)
  await sleep(10)
  ptr('pointerup', ed.canvas, b.x, b.y, opts)
  await sleep(30)
  ed.setSelection([])
}
function clearShapes(page) {
  page.store.transact(() => {
    for (const s of [...page.store.shapes()]) page.store.remove([s.id])
  })
}
const removeIds = (page, ids) => {
  const ok = ids.filter((id) => id && page.store.get(id))
  if (ok.length) page.store.transact(() => { for (const id of ok) page.store.remove([id]) })
}

let app = null

async function main() {
  app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  const mo = app.mathOverlay
  const br = app.snapBridge

  // determinisme: frische pagina, camera identiteit, SNAP UIT (default),
  // raster BLANK — de striktste "geen magnetisme"-conditie.
  app.addPage()
  await sleep(30)
  const page = app.active
  const ed = app.qd.editor
  const bag = page.extensions.math || (page.extensions.math = {})
  bag.objects = []
  setMathConfig(page, { snap: false, enabled: false, gridStep: 0, snapTolerance: 10 })
  ed.setCamera({ x: 0, y: 0, z: 1 })
  mo.setMode('none')
  page.background.pattern = 'blank'
  page.background.spacing = null
  app.doc.settings.grid = 'blank'
  app.doc.settings.gridSpacing = null
  br.end()

  // ---------- A. lijnuitlijning ALTIJD (snap=false, blank) ----------
  {
    putQd(app, geoRect('la1', 100, 100, 40, 40)) // randen 100/140, mid 120

    // A1: nieuwe lijn snapt op corner met snap uit + blank
    await drawLineish(app, 'line', 300, 300, 103, 98)
    const l1 = page.store.shapes().find((s) => s.type === 'line' && near(s.x, 300, 1))
    report('A1: lijn-create corner-snap (snap uit)', l1 && near(l1.x + l1.props.dx, 100, 0.5) && near(l1.y + l1.props.dy, 100, 0.5),
      l1 && `end=(${(l1.x + l1.props.dx).toFixed(1)},${(l1.y + l1.props.dy).toFixed(1)})`)
    removeIds(page, [l1?.id])

    // A2: visuals gezet tijdens always-snap
    ed.setTool('line')
    const a2 = clientOfPage(app, 400, 400), b2 = clientOfPage(app, 103, 98)
    ptr('pointerdown', ed.canvas, a2.x, a2.y)
    await sleep(10); ptr('pointermove', ed.canvas, b2.x, b2.y); await sleep(10)
    report('A2: _qdSnap visuals actief bij always-snap', mo._qdSnap != null && (mo._qdSnap.guide || mo._qdSnap.point),
      JSON.stringify(mo._qdSnap))
    const sid2 = ed.session?.id
    ptr('pointerup', ed.canvas, b2.x, b2.y); await sleep(20); ed.setTool('select')
    removeIds(page, [sid2])

    // A3: horizontale as-snap — endpoint y=102 → rand y=100 van la1
    await drawLineish(app, 'line', 300, 300, 290, 102)
    const l2 = page.store.shapes().find((s) => s.type === 'line' && near(s.x, 300, 1) && near(s.y, 300, 1))
    report('A3: lijn horizontale as-snap', l2 && near(l2.y + l2.props.dy, 100, 0.5),
      l2 && `endY=${(l2.y + l2.props.dy).toFixed(1)}`)
    removeIds(page, [l2?.id])

    // A4: verticale as-snap — endpoint x=102 → rand x=100 van la1
    await drawLineish(app, 'line', 300, 400, 102, 390)
    const l3 = page.store.shapes().find((s) => s.type === 'line' && near(s.x, 300, 1) && near(s.y, 400, 1))
    report('A4: lijn verticale as-snap', l3 && near(l3.x + l3.props.dx, 100, 0.5),
      l3 && `endX=${(l3.x + l3.props.dx).toFixed(1)}`)
    removeIds(page, [l3?.id])

    // A5: arrow-tool zelfde always-gedrag
    await drawLineish(app, 'arrow', 300, 300, 103, 98)
    const ar = page.store.shapes().find((s) => s.type === 'arrow')
    report('A5: arrow endpoint-snap', ar && near(ar.x + ar.props.dx, 100, 0.5) && near(ar.y + ar.props.dy, 100, 0.5),
      ar && `end=(${(ar.x + ar.props.dx).toFixed(1)},${(ar.y + ar.props.dy).toFixed(1)})`)
    removeIds(page, [ar?.id])

    // A6: Shift-15° blijft werken in always-modus
    ed.setTool('line')
    const sa = clientOfPage(app, 500, 500), sb = clientOfPage(app, 560, 530)
    ptr('pointerdown', ed.canvas, sa.x, sa.y)
    await sleep(10); ptr('pointermove', ed.canvas, sb.x, sb.y, { shiftKey: true }); await sleep(10)
    const sh = ed.session?.id && page.store.get(ed.session.id)
    const ang = sh ? Math.atan2(sh.props.dy, sh.props.dx) : 0
    const step = Math.PI / 12
    const dev = Math.abs(((ang / step + 0.5) % 1) - 0.5) * step
    report('A6: Shift-15° in always-modus', !!sh && dev < 1e-6, `dev=${dev.toExponential(2)}`)
    ptr('pointerup', ed.canvas, sb.x, sb.y, { shiftKey: true }); await sleep(20); ed.setTool('select')
    removeIds(page, [sh?.id])

    // A7: Ctrl-bypass in always-modus (raw, geen snap)
    await drawLineish(app, 'line', 300, 300, 103, 98, { ctrlKey: true })
    const lc = page.store.shapes().find((s) => s.type === 'line' && near(s.x, 300, 1) && near(s.y, 300, 1))
    report('A7: Ctrl bypass in always-modus', lc && !(near(lc.x + lc.props.dx, 100, 0.5) && near(lc.y + lc.props.dy, 100, 0.5)),
      lc && `end=(${(lc.x + lc.props.dx).toFixed(1)},${(lc.y + lc.props.dy).toFixed(1)})`)
    removeIds(page, [lc?.id])

    // A8: endpoint-handle van bestaande lijn snapt (snap uit)
    putLine(app, 'hl1', 500, 500, 50, 10) // end = (550,510)
    await dragHandleTo(app, 'hl1', 'end', 103, 98)
    const hl = page.store.get('hl1')
    report('A8: endpoint-handle always-snap', hl && near(lineEnd(hl).x, 100, 0.5) && near(lineEnd(hl).y, 100, 0.5),
      hl && `end=(${lineEnd(hl).x.toFixed(1)},${lineEnd(hl).y.toFixed(1)})`)
    page.store.remove(['hl1'])

    // A9: start-handle snap
    putLine(app, 'hl2', 500, 500, 50, 10)
    await dragHandleTo(app, 'hl2', 'start', 103, 98)
    const hl2 = page.store.get('hl2')
    report('A9: start-handle always-snap', hl2 && near(hl2.x, 100, 0.5) && near(hl2.y, 100, 0.5),
      hl2 && `start=(${hl2.x.toFixed(1)},${hl2.y.toFixed(1)})`)
    page.store.remove(['hl2'])

    // A10: translate van ENKELIJKE lijn → always (snap uit)
    // lt1: (600,600)→(720,660), bbox-mid (660,630). Doel-as: ltA rand x=645.
    // Grep-punt (620,610) ligt op de lijn maar ver van start/end/bend-handles.
    putLine(app, 'lt1', 600, 600, 120, 60)
    putQd(app, geoRect('ltA', 605, 700, 40, 40)) // x-edges 605/625/645, y 700/720/740
    await dragSelected(app, 'lt1', 620, 610, 612, 622)
    const lt = page.store.get('lt1')
    // center raw (652,642): x→645 (7px) → corr -7 → x=585 → midX=645
    report('A10: lijn-translate always-snap', lt && near(lt.x + lt.props.dx / 2, 645, 0.6),
      lt && `x=${lt.x?.toFixed(1)} midX=${(lt.x + lt.props.dx / 2).toFixed(1)}`)
    removeIds(page, ['lt1', 'ltA'])

    // A11: gemengde selectie (lijn+rect) → GEEN always → gate actief
    putLine(app, 'mx1', 700, 600, 120, 60) // →(820,660)
    putQd(app, geoRect('mxR', 705, 650, 40, 40))
    await dragSelectedIds(app, ['mx1', 'mxR'], 720, 610, 727, 610)
    const mxl = page.store.get('mx1'), mxr = page.store.get('mxR')
    // union-center raw +7; geen doel binnen tol → raw landing
    report('A11: gemengde selectie geen always-snap',
      mxl && near(mxl.x, 707, 0.6) && mxr && near(mxr.x, 712, 0.6),
      `line.x=${mxl?.x?.toFixed(1)} rect.x=${mxr?.x?.toFixed(1)}`)
    removeIds(page, ['mx1', 'mxR'])

    // A12: self-exclusie — eigen mid-as x=860 zou vangen (5px),
    // maar eigen objecten zijn uitgesloten → raw landing (center 865)
    putLine(app, 'sl1', 800, 600, 120, 60) // bbox x 800-920, mid 860; y 600-660
    await dragSelected(app, 'sl1', 820, 611, 825, 611)
    const sl = page.store.get('sl1')
    // delta +5 → center raw (865,630); eigen mid-x 860 op 5px —
    // zonder exclusie corr -5 → 860; met exclusie → 865
    report('A12: self-exclusie bij lijn-translate',
      sl && near(sl.x + sl.props.dx / 2, 865, 0.6),
      `centerX=${sl && (sl.x + sl.props.dx / 2).toFixed(1)}`)
    removeIds(page, ['sl1'])
  }

  // ---------- B. object-gate: snap-setting én raster ----------
  {
    // B1: snap uit + blank → rect translate SNAPT NIET (object-align uit)
    putQd(app, geoRect('g1', 300, 300, 40, 40))
    putQd(app, geoRect('gA', 305, 400, 40, 40)) // mid-x 325 — zou snappen als gate aan was
    await dragSelected(app, 'g1', 320, 320, 328, 320)
    const g1 = page.store.get('g1')
    report('B1: rect géén snap bij snap=uit+blank', g1 && near(g1.x, 308, 0.6), `x=${g1?.x?.toFixed(1)}`)
    removeIds(page, ['g1', 'gA'])

    // B2: snap-setting AAN → object-object uitlijning (linkerrand = 305)
    setMathConfig(app.active, { snap: true, enabled: true, gridStep: 0, snapTolerance: 10 })
    br.end()
    putQd(app, geoRect('g2', 500, 300, 40, 40))
    putQd(app, geoRect('gB', 505, 400, 40, 40)) // linker rand x=505, mid 525
    await dragSelected(app, 'g2', 520, 320, 528, 320)
    const g2 = page.store.get('g2')
    // center raw (528,320): x→525 (gB mid, 3px) → corr -3 → x=505
    report('B2: rect object-snap bij snap=aan', g2 && near(g2.x, 505, 0.6), `x=${g2?.x?.toFixed(1)}`)
    setMathConfig(app.active, { snap: false, enabled: false, gridStep: 0, snapTolerance: 10 })
    br.end()
    removeIds(page, ['g2', 'gB'])

    // B3: grid-fine raster (spacing 20) → rect snapt DESONDER snap=uit
    page.background.pattern = 'grid-fine'
    br.end()
    putQd(app, geoRect('g3', 400, 300, 40, 40))
    putQd(app, geoRect('gC', 700, 500, 40, 40)) // ver weg
    await dragSelected(app, 'g3', 420, 320, 423, 317)
    const g3 = page.store.get('g3')
    // center raw (423,317) → grid (420,320): corr (-3,+3) → x=400,y=300
    report('B3: rect raster-snap bij grid-fine', g3 && near(g3.x, 400, 0.6) && near(g3.y, 300, 0.6),
      g3 && `x=${g3?.x?.toFixed(1)} y=${g3?.y?.toFixed(1)}`)
    // g3/gC weghalen: hun mid-assen (o.a. y=320) zouden de grid-punt-
    // snap in B4 voor pass-2 (object-assen gaat vóór raster) verstoren
    removeIds(page, ['g3', 'gC'])

    // B4: dots-patroon (spacing 40) → zelfde raster-snapping
    page.background.pattern = 'dots'
    br.end()
    putQd(app, geoRect('g4', 600, 300, 40, 40))
    await dragSelected(app, 'g4', 620, 320, 637, 317)
    const g4 = page.store.get('g4')
    // center raw (637,317) → grid-40: x→640 (3px), y→320 (3px)
    // corr (+3,+3) → delta (+20,0) → x=620,y=300
    report('B4: rect raster-snap bij dots', g4 && near(g4.x, 620, 0.6) && near(g4.y, 300, 0.6),
      g4 && `x=${g4?.x?.toFixed(1)} y=${g4?.y?.toFixed(1)}`)
    removeIds(page, ['g4'])
    page.background.pattern = 'blank'

    // B5: doc-level grid fallback — page.pattern=null erft doc.settings.grid
    page.background.pattern = null
    app.doc.settings.grid = 'grid-fine'
    br.end()
    putQd(app, geoRect('g5', 700, 300, 40, 40))
    await dragSelected(app, 'g5', 720, 320, 723, 317)
    const g5 = page.store.get('g5')
    report('B5: doc-grid fallback (effectivePattern)', g5 && near(g5.x, 700, 0.6) && near(g5.y, 300, 0.6),
      g5 && `x=${g5?.x?.toFixed(1)} y=${g5?.y?.toFixed(1)}`)
    page.background.pattern = 'blank'
    app.doc.settings.grid = 'blank'
    removeIds(page, ['g5'])
    br.end()

    // B6: doc gridSpacing override (80 i.p.v. patroon-20)
    page.background.pattern = 'grid-fine'
    app.doc.settings.gridSpacing = 80
    br.end()
    putQd(app, geoRect('g6', 800, 300, 40, 40))
    await dragSelected(app, 'g6', 820, 320, 876, 320)
    const g6 = page.store.get('g6')
    // center raw (876,320): grid-80 → x→880 (4px), y=320 op grid →
    // corr (+4,0) → delta +60 → x=860, y=300
    report('B6: doc gridSpacing=80 rasterstap', g6 && near(g6.x, 860, 0.6) && near(g6.y, 300, 0.6),
      g6 && `x=${g6?.x?.toFixed(1)} y=${g6?.y?.toFixed(1)}`)
    page.background.pattern = 'blank'
    app.doc.settings.gridSpacing = null
    removeIds(page, ['g6'])
    br.end()
  }

  // ---------- C. zoom-onafhankelijkheid (always-lijn) ----------
  {
    clearShapes(page)
    putQd(app, geoRect('z1', 100, 100, 40, 40))
    for (const z of [0.25, 1, 4]) {
      ed.setCamera({ x: 0, y: 0, z })
      br.end()
      // endpoint op 6 screen-px diagonaal van corner (100,100):
      // page-offset = 6/z → constant ~8.5 screen-px < tol 10
      const off = 6 / z
      await drawLineish(app, 'line', 300, 300, 100 - off, 100 - off)
      const zl = page.store.shapes().find((s) => s.type === 'line' && near(s.x, 300, 1))
      report(`C: zoom z=${z} always-snap`, !!zl && near(zl.x + zl.props.dx, 100, 0.5) && near(zl.y + zl.props.dy, 100, 0.5),
        zl && `end=(${(zl.x + zl.props.dx).toFixed(1)},${(zl.y + zl.props.dy).toFixed(1)})`)
      removeIds(page, [zl?.id])
    }
    ed.setCamera({ x: 0, y: 0, z: 1 })
    br.end()
  }

  // ---------- D. visuals + cleanup ----------
  {
    putQd(app, geoRect('v1', 100, 100, 40, 40))
    ed.setTool('line')
    const a = clientOfPage(app, 300, 300), b = clientOfPage(app, 103, 98)
    ptr('pointerdown', ed.canvas, a.x, a.y)
    await sleep(10); ptr('pointermove', ed.canvas, b.x, b.y); await sleep(10)
    const snapViz = mo._qdSnap
    report('D1: guide/point visuals bij always-snap',
      !!snapViz && ((snapViz.guide && (snapViz.guide.v != null || snapViz.guide.h != null)) || snapViz.point != null),
      JSON.stringify(snapViz))
    ptr('pointerup', ed.canvas, b.x, b.y); await sleep(20)
    report('D2: pointerup wist visuals', mo._qdSnap === null)
    ed.setTool('select')

    // pointercancel tijdens always-sleep
    ed.setTool('line')
    const c = clientOfPage(app, 400, 400)
    ptr('pointerdown', ed.canvas, a.x, a.y)
    await sleep(10); ptr('pointermove', ed.canvas, c.x, c.y); await sleep(10)
    ptr('pointercancel', ed.canvas, c.x, c.y)
    await sleep(20)
    report('D3: pointercancel wist visuals+session', mo._qdSnap === null && ed.session === null,
      `viz=${mo._qdSnap} sess=${ed.session?.type}`)
    ed.setTool('select')
    page.store.transact(() => { for (const s of page.store.shapes()) if (s.type === 'line' || s.type === 'arrow') page.store.remove([s.id]) })
  }

  // ---------- E. lesmodus: always-snap blijft werken ----------
  {
    clearShapes(app.active)
    await app._enterLessonMode()
    await sleep(80)
    report('E1: lesmodus actief', !!app.lesson)
    if (app.lesson) {
      const lp = app.active
      const lbag = lp.extensions.math || (lp.extensions.math = {})
      lbag.objects = []
      setMathConfig(lp, { snap: false, enabled: false, gridStep: 0, snapTolerance: 10 })
      app.qd.editor.setCamera({ x: 0, y: 0, z: 1 })
      app.mathOverlay.setMode('none')
      lp.background.pattern = 'blank'; lp.background.spacing = null
      app.snapBridge.end()
      putQd(app, geoRect('les1', 100, 100, 40, 40))
      await drawLineish(app, 'line', 300, 300, 103, 98)
      const ll = app.active.store.shapes().find((s) => s.type === 'line' && s.x > 200)
      report('E2: lijn-snap in lesmodus', ll && near(ll.x + ll.props.dx, 100, 0.5) && near(ll.y + ll.props.dy, 100, 0.5),
        ll && `end=(${(ll.x + ll.props.dx).toFixed(1)},${(ll.y + ll.props.dy).toFixed(1)})`)
      // rect in lesmodus met snap=uit+blank mag NIET snappen
      putQd(app, geoRect('ler', 300, 300, 40, 40))
      putQd(app, geoRect('lerA', 305, 400, 40, 40))
      await dragSelected(app, 'ler', 320, 320, 328, 320)
      const ler = app.active.store.get('ler')
      report('E3: rect géén snap in lesmodus (snap uit)', ler && near(ler.x, 308, 0.6), `x=${ler?.x?.toFixed(1)}`)
      // lesmodus open laten — testpagina is wegwerpbaar
    }
  }

  // ---------- F. documentroundtrip ----------
  {
    const j = app.doc.toJSON ? app.doc.toJSON() : null
    report('F1: doc roundtrip bruikbaar', !!j && Array.isArray(j.pages), `pages=${j?.pages?.length}`)
  }

  finish()
}

// multi-select translate helper (sleep binnen eerste shape)
async function dragSelectedIds(app, ids, x0, y0, x1, y1, opts = {}) {
  const ed = app.qd.editor
  ed.setTool('select')
  ed.setSelection(ids)
  const a = clientOfPage(app, x0, y0), b = clientOfPage(app, x1, y1)
  ptr('pointerdown', ed.canvas, a.x, a.y, opts)
  await sleep(10)
  ptr('pointermove', ed.canvas, b.x, b.y, opts)
  await sleep(10)
  ptr('pointerup', ed.canvas, b.x, b.y, opts)
  await sleep(30)
  ed.setSelection([])
}

function finish() {
  const s = document.getElementById('summary')
  s.textContent = `${passed} passed, ${failed} failed`
  document.title = `snap-always: ${passed}/${passed + failed}`
  console.log(`SUMMARY ${passed} passed, ${failed} failed`)
}

main().catch((e) => { report('fatal', false, String(e && e.stack || e)); finish() })
