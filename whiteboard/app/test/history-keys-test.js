// Keyboard Router & Finalization tests (3C.9U3-E) — Ctrl+A-router,
// gecentraliseerde isEditable, Escape-hiërarchie, één keyboard-router
// voor Ctrl+A/D/Z/Y/Delete/Escape. Boot de echte App via src/main.js.

import '../src/main.js'
import { addPage } from '../src/document.js'
import { cloneDocumentForLesson } from '../src/lesson.js'
import { setMathConfig } from '../src/math/config.js'
import { createObject, mathObjects, mutateMath } from '../src/math/index.js'
import { uniUndo } from '../src/history.js'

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

// ---------- helpers ----------
function keyOn(target, k, opts = {}) {
  target.dispatchEvent(new KeyboardEvent('keydown', {
    key: k, bubbles: true, cancelable: true,
    ctrlKey: !!opts.ctrl, metaKey: !!opts.ctrl, shiftKey: !!opts.shift,
  }))
}
const key = (k, opts = {}) => keyOn(window, k, opts)
function ptr(type, target, x, y, opts = {}) {
  target.dispatchEvent(new PointerEvent(type, {
    bubbles: true, cancelable: true, pointerId: opts.pid || 1,
    pointerType: 'mouse', button: 0,
    buttons: type === 'pointerup' || type === 'pointercancel' ? 0 : 1,
    clientX: x, clientY: y,
    altKey: !!opts.alt, ctrlKey: !!opts.ctrl, shiftKey: !!opts.shift,
  }))
}
function rect(id, x, y, w = 40, h = 40) {
  return { id, typeName: 'shape', type: 'geo', x, y, rot: 0, z: 900,
    props: { geo: 'rectangle', w, h, color: 'black', size: 'm', dash: 'solid', fill: 'solid' } }
}
function putMath(page, type, pts, extra = {}) {
  let o = null
  mutateMath(page, (objs) => { o = createObject(type, pts, extra); objs.push(o) })
  return o
}
function clientOfPage(app, px, py) {
  const ed = app.qd.editor
  const s = ed.pageToScreen(px, py)
  const r = ed.container.getBoundingClientRect()
  return { x: r.left + s.x, y: r.top + s.y }
}
async function dragOn(app, c0, c1, opts = {}) {
  const cv = app.mathOverlay.canvas
  ptr('pointerdown', cv, c0.x, c0.y, opts); await sleep(10)
  ptr('pointermove', cv, c1.x, c1.y, opts); await sleep(10)
  if (opts.mid) await opts.mid()
  ptr(opts.cancel ? 'pointercancel' : 'pointerup', cv, c1.x, c1.y, opts); await sleep(20)
}
const qdPos = (app, id) => { const s = app.qd.editor.store.get(id); return s ? { x: s.x, y: s.y } : null }
const mObj = (app, id) => mathObjects(app.active).find((o) => o.id === id)
const ulen = (p) => p._uniHist?.undo.length ?? -1
const selSizes = (app) => ({ q: app.qd.editor.selection.size, m: app.mathOverlay.selection.size })
const totalSel = (app) => app.selCoord.refs().length
// tijdelijke editable-target buiten de canvas; give terug
function withEl(tag, fn) {
  const el = document.createElement(tag)
  if (tag === 'div') el.contentEditable = 'true'
  document.body.appendChild(el)
  try { return fn(el) } finally { el.remove() }
}

async function run() {
  const app = await waitApp()
  if (!app) { report('boot', false); return }
  const page = addPage(app.doc, { name: 'Keys' })
  app.activatePage(page)
  await sleep(30)
  setMathConfig(page, { enabled: true })
  let ed = app.qd.editor
  const mo = app.mathOverlay
  mo.setMode('select')
  await sleep(10)

  // ============ A. Ctrl+A basis (select-modus) ============
  {
    const qIds = []
    for (let i = 0; i < 25; i++) { const id = 'kq' + i; page.store.put(rect(id, 500 + i * 50, 500)); qIds.push(id) }
    const m1 = putMath(page, 'point', [{ x: 3, y: 3 }], { label: 'KA' })
    const mL = putMath(page, 'point', [{ x: 4, y: 4 }], { label: 'KAL' })
    const mH = putMath(page, 'point', [{ x: 5, y: 5 }], { label: 'KAH' })
    mutateMath(page, (objs) => {
      objs.find((o) => o.id === mL.id).locked = true
      objs.find((o) => o.id === mH.id).visible = false
    })
    let changes = 0
    const off = app.selCoord.on('change', () => changes++)
    key('a', { ctrl: true })
    await sleep(10)
    const sz = selSizes(app)
    report('ctrl+a: qd-selectie volledig (25)', sz.q === 25, `q=${sz.q}`)
    report('ctrl+a: math-selectie excl. hidden, incl. locked',
      mo.selection.has(m1.id) && mo.selection.has(mL.id) && !mo.selection.has(mH.id),
      `m=${sz.m}`)
    report('ctrl+a: refs-unie correct', totalSel(app) === 27, `refs=${totalSel(app)}`)
    report('ctrl+a: change-event gevuurd', changes === 1, `changes=${changes}`)
    key('a', { ctrl: true })
    await sleep(10)
    report('ctrl+a herhaald: geen duplicaten, geen extra events',
      selSizes(app).q === 25 && selSizes(app).m === 2 && changes === 1,
      `q=${selSizes(app).q} m=${selSizes(app).m} changes=${changes}`)
    off()
    //.large selectie: coordinator blijft correct
    report('ctrl+a: curator-grote selectie ok', app.selCoord.refs().length === 27)
  }

  // ============ B. Ctrl+A in andere modi ============
  {
    mo.setMode('none')
    key('a', { ctrl: true })
    await sleep(10)
    report('ctrl+a vanuit none: select-modus actief + selectie',
      mo.mode === 'select' && totalSel(app) === 27, `mode=${mo.mode} refs=${totalSel(app)}`)
    mo.setMode('insert')
    key('a', { ctrl: true })
    await sleep(10)
    report('ctrl+a vanuit insert: werkt', mo.mode === 'select' && totalSel(app) === 27,
      `mode=${mo.mode}`)
    // geen extra setMode('select'): die wist de math-selectie opnieuw
  }

  // ============ C. Ctrl+A vanuit bewerkbare targets ============
  {
    const before = selSizes(app)
    const okAll = await Promise.resolve()
      .then(() => withEl('input', (el) => { keyOn(el, 'a', { ctrl: true }); return true }))
      .then(() => withEl('textarea', (el) => { keyOn(el, 'a', { ctrl: true }); return true }))
      .then(() => withEl('select', (el) => { keyOn(el, 'a', { ctrl: true }); return true }))
      .then(() => withEl('div', (el) => { keyOn(el, 'a', { ctrl: true }); return true }))
      .then(() => withEl('math-field', (el) => { keyOn(el, 'a', { ctrl: true }); return true }))
    await sleep(10)
    const after = selSizes(app)
    report('ctrl+a: input/textarea/select/contentEditable/math-field onaangeroerd',
      okAll && after.q === before.q && after.m === before.m && totalSel(app) === 27,
      `q=${after.q} m=${after.m}`)
    // QD-tekstbewerking: editing-flag dekt window-events af
    const fakeEditing = ed.editing
    ed.editing = { id: 'fake-edit' }
    ed.setSelection([])
    mo.selection.clear()
    key('a', { ctrl: true })
    await sleep(10)
    report('ctrl+a tijdens QD-tekstbewerking: geen canvas-selectie',
      ed.selection.size === 0 && mo.selection.size === 0 && totalSel(app) === 0)
    ed.editing = fakeEditing
    mo.setMode('none')
  }

  // ============ D. Ctrl+D / Delete vanuit bewerkbare targets ============
  {
    mo.setMode('select')
    const qD = 'kd1'; page.store.put(rect(qD, 700, 700))
    const mD = putMath(page, 'point', [{ x: 8, y: 8 }], { label: 'KD' })
    ed.setSelection([qD])
    mo.selection.clear(); mo.selection.add(mD.id)
    const n0 = ulen(page)
    await withEl('input', (el) => { keyOn(el, 'Backspace'); keyOn(el, 'd', { ctrl: true }) })
    await withEl('textarea', (el) => { keyOn(el, 'Delete') })
    await sleep(10)
    report('delete/backspace/ctrl+d uit input: niets verwijderd of gedupliceerd',
      ed.store.has(qD) && !!mObj(app, mD.id) && ulen(page) === n0,
      `hist=${ulen(page)}`)
    // canvas-router werkt nog steeds (window-target)
    key('Delete')
    await sleep(10)
    report('delete op window: mixed delete werkt', !ed.store.has(qD) && !mObj(app, mD.id))
    uniUndo(page)
    await sleep(10)
    report('undo herstelt mixed delete', ed.store.has(qD) && !!mObj(app, mD.id))
  }

  // ============ E. Ctrl+Z/Y: geen dubbele uitvoering ============
  {
    const qZ = 'kz1'
    page.store.transact(() => page.store.put(rect(qZ, 800, 800)))
    await sleep(10)
    const n0 = ulen(page)
    ed.setSelection([qZ]) // QD-selectie aanwezig — QD zou zelf undo doen
    key('z', { ctrl: true })
    await sleep(10)
    report('ctrl+z: exact één undo-stap', ulen(page) === n0 - 1 && !ed.store.has(qZ),
      `hist=${ulen(page)} expected=${n0 - 1}`)
    key('y', { ctrl: true })
    await sleep(10)
    report('ctrl+y: exact één redo-stap', ulen(page) === n0 && ed.store.has(qZ),
      `hist=${ulen(page)}`)
    key('z', { ctrl: true, shift: true })
    await sleep(10)
    report('ctrl+shift+z = redo', ulen(page) === n0 && ed.store.has(qZ), `hist=${ulen(page)}`)
    ed.setSelection([])
  }

  // ============ F. Escape-hiërarchie ============
  {
    // F1: popover closen, selectie behouden
    ed.setSelection(['kq0'])
    app._openBgPopover(document.getElementById('tb-bg'))
    await sleep(10)
    report('escape: bg-popover open', !!document.getElementById('bg-pop'))
    key('Escape')
    await sleep(10)
    report('escape: popover gesloten, selectie behouden',
      !document.getElementById('bg-pop') && ed.selection.has('kq0'),
      `sel=${ed.selection.size}`)
    // F2: volgende Escape wist selectie
    key('Escape')
    await sleep(10)
    report('escape: selección gewist (qd+math)', ed.selection.size === 0 && mo.selection.size === 0)

    // F3: Escape vanuit insert-modus
    mo.setMode('insert')
    key('Escape')
    await sleep(10)
    report('escape: insert-modus verlaten', mo.mode === 'none', `mode=${mo.mode}`)
    mo.setMode('select')

    // F4: Escape vanuit bewerkbaar target
    ed.setSelection(['kq1'])
    await withEl('input', (el) => keyOn(el, 'Escape'))
    await sleep(10)
    report('escape vanuit input: selectie behouden', ed.selection.has('kq1'))
    key('Escape')
    await sleep(10)
    report('escape (canvas): selectie gewist', ed.selection.size === 0)

    // F5: Escape tijdens mixed drag herstelt beide domeinen
    const qE = 'ke1'; page.store.put(rect(qE, 900, 900))
    const mE = putMath(page, 'point', [{ x: 9, y: 9 }], { label: 'KE' })
    ed.setSelection([qE]); mo.selection.clear(); mo.selection.add(mE.id)
    const q0 = qdPos(app, qE); const m0 = { ...mObj(app, mE.id).pts[0] }
    const nB4 = ulen(page)
    const c0 = clientOfPage(app, 910, 910)
    const c1 = clientOfPage(app, 950, 930)
    await dragOn(app, c0, c1, { mid: async () => { key('Escape'); await sleep(10) } })
    const q1 = qdPos(app, qE); const m1 = mObj(app, mE.id).pts[0]
    report('escape mid-mixed-drag: qd hersteld', q1 && q0 && q1.x === q0.x && q1.y === q0.y,
      JSON.stringify({ q0, q1 }))
    report('escape mid-mixed-drag: math hersteld', near(m1.x, m0.x) && near(m1.y, m0.y),
      JSON.stringify({ m0, m1 }))
    report('escape mid-mixed-drag: geen history-item', ulen(page) === nB4, `hist=${ulen(page)}`)
    ed.setSelection([]); mo.selection.clear()
  }

  // ============ G. Pagina-isolatie ============
  {
    const p2 = addPage(app.doc, { name: 'Keys2' })
    p2.store.put(rect('k2q', 100, 100))
    mutateMath(p2, (objs) => objs.push(createObject('point', [{ x: 1, y: 1 }])))
    // ctrl+a op p1 selecteert niets van p2
    ed.setSelection([]); mo.selection.clear()
    key('a', { ctrl: true })
    await sleep(10)
    report('ctrl+a: p2-objecten niet in selectie',
      !ed.selection.has('k2q') && [...mo.selection].every((id) => mObj(app, id)),
      `q=${ed.selection.size} m=${mo.selection.size}`)
    app.activatePage(p2)
    await sleep(40)
    ed = app.qd.editor
    mo.setMode('select')
    ed.setSelection([]); mo.selection.clear()
    key('a', { ctrl: true })
    await sleep(10)
    const p2m = mathObjects(p2)
    report('ctrl+a op p2: alleen p2-objecten',
      ed.selection.has('k2q') && mo.selection.size === p2m.length && p2m.length === 1,
      `q=${ed.selection.size} m=${mo.selection.size}`)
    app.activatePage(page)
    await sleep(40)
    ed = app.qd.editor
    mo.setMode('select')
  }

  // ============ H. Lesmodus ============
  {
    const origDoc = app.doc
    const idx = app.doc.pages.indexOf(page)
    const work = cloneDocumentForLesson(origDoc)
    const lp = work.pages[idx] || work.pages[0]
    app._swapLiveDocument(work, lp.page_id)
    await sleep(40)
    ed = app.qd.editor
    setMathConfig(app.active, { enabled: true })
    mo.setMode('select')
    ed.setSelection([]); mo.selection.clear()
    key('a', { ctrl: true })
    await sleep(10)
    const refs = app.selCoord.refs()
    report('ctrl+a in lesmodus: selecteert lesklon', refs.length > 0 && mo.mode === 'select',
      `refs=${refs.length}`)
    // origineel onaangeroert
    app._swapLiveDocument(origDoc, page.page_id)
    await sleep(40)
    ed = app.qd.editor
    mo.setMode('select')
    report('les: terug naar origineel werkt', ed.store.has('kq0'))
  }

  // ============ I. Escape met meerdere lagen ============
  {
    // twee lagen: math-set bovenop math-pop? alleen éne laag per Escape
    ed.setSelection(['kq2'])
    app._openBgPopover(document.getElementById('tb-bg'))
    await sleep(10)
    key('Escape') // sluit pop
    await sleep(10)
    const stillPop = !!document.getElementById('bg-pop')
    const stillSel = ed.selection.has('kq2')
    report('escape: precies één laag per druk', !stillPop && stillSel,
      `pop=${stillPop} sel=${stillSel}`)
    key('Escape')
    await sleep(10)
    report('escape: tweede druk wist selectie', ed.selection.size === 0)
  }

  summary.textContent = `${passed}/${passed + failed} tests geslaagd`
  document.title = `DONE ${passed}/${passed + failed}`
}

run()
