// Universal Selection Finalization tests (3C.9U3-E) — Escape tijdens
// QD/math/mixed slapers, één laag per druk, editable-target guard,
// keyboard-routing (Delete/Backspace/Ctrl+D) en SelectionCoordinator-
// stabiliteit. Boot de echte App via src/main.js.

import '../src/main.js'
import { addPage, removePage } from '../src/document.js'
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
function clientOfMath(app, m) {
  const mo = app.mathOverlay
  const r = mo.canvas.getBoundingClientRect()
  const [sx, sy] = mo._toScreen(m)
  return { x: r.left + sx, y: r.top + sy }
}
// toetsenbord-events-realistisch: target = editor-container (heeft focus)
function keyEd(app, k, opts = {}) { keyOn(app.qd.editor.container, k, opts) }
function clientOfPage(app, px, py) {
  const ed = app.qd.editor
  const s = ed.pageToScreen(px, py)
  const r = ed.container.getBoundingClientRect()
  return { x: r.left + s.x, y: r.top + s.y }
}
// pointerreeks op het QD-canvas (single-domain QD-interactie)
async function dragQd(app, c0, c1, opts = {}) {
  const cv = app.qd.editor.canvas
  ptr('pointerdown', cv, c0.x, c0.y, opts); await sleep(10)
  ptr('pointermove', cv, c1.x, c1.y, opts); await sleep(10)
  if (opts.mid) await opts.mid()
  ptr(opts.cancel ? 'pointercancel' : 'pointerup', cv, c1.x, c1.y, opts); await sleep(20)
}
// pointerreeks op het overlay-canvas (math/mixed)
async function dragOv(app, c0, c1, opts = {}) {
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
// QD-shape op een punt in page-coords voor hit-testbare sleeps
function qdDragOnce(app, page, id, from, to, mid) {
  return dragQd(app, clientOfPage(app, from[0], from[1]), clientOfPage(app, to[0], to[1]), { mid })
}

async function run() {
  const app = await waitApp()
  if (!app) { report('boot', false); return }
  const addedPages = []
  const page = addPage(app.doc, { name: 'SelKeys' })
  addedPages.push(page)
  app.activatePage(page)
  await sleep(30)
  setMathConfig(page, { enabled: true })
  let ed = app.qd.editor
  const mo = app.mathOverlay
  mo.setMode('select')
  await sleep(10)

  // ============ A. Escape tijdens QD-translate — select-modus ============
  {
    const qA = 'sa1'; page.store.put(rect(qA, 300, 300))
    ed.setTool ? ed.setTool('select') : null
    ed.setSelection([qA]); mo.selection.clear()
    const q0 = qdPos(app, qA); const n0 = ulen(page)
    const mid = async () => { keyEd(app, 'Escape'); await sleep(15) }
    await qdDragOnce(app, page, qA, [320, 320], [340, 340], mid)
    const q1 = qdPos(app, qA)
    report('esc qd-sleep (select): sessie beëindigd', !ed.session, ed.session?.type)
    report('esc qd-sleep (select): positie hersteld', q1 && near(q1.x, q0.x, 0.6) && near(q1.y, q0.y, 0.6),
      JSON.stringify({ q0, q1 }))
    report('esc qd-sleep (select): geen history-entry', ulen(page) === n0, `hist=${ulen(page)} vs ${n0}`)
    report('esc qd-sleep (select): selectie behouden (1 laag/druk)',
      ed.selection.has(qA) && mo.mode === 'select', `q=${ed.selection.size} mode=${mo.mode}`)
    // volgende Escape wist de selectie
    keyEd(app, 'Escape'); await sleep(10)
    report('esc qd-sleep: 2e druk wist selectie', ed.selection.size === 0)
  }

  // ============ B. Escape tijdens QD-translate — none-modus ============
  {
    const qB = 'sb1'; page.store.put(rect(qB, 500, 300))
    mo.setMode('none'); ed.setSelection([qB])
    ed.setTool ? ed.setTool('select') : null
    const q0 = qdPos(app, qB); const n0 = ulen(page)
    const mid = async () => { keyEd(app, 'Escape'); await sleep(15) }
    await qdDragOnce(app, page, qB, [520, 320], [540, 340], mid)
    const q1 = qdPos(app, qB)
    report('esc qd-sleep (none): positie hersteld', q1 && near(q1.x, q0.x, 0.6) && near(q1.y, q0.y, 0.6),
      JSON.stringify({ q0, q1 }))
    report('esc qd-sleep (none): geen history-entry', ulen(page) === n0, `hist=${ulen(page)} vs ${n0}`)
    report('esc qd-sleep (none): sessie null', !ed.session)
    mo.setMode('select')
  }

  // ============ C. Escape tijdens QD-lijn tekenen ============
  {
    mo.setMode('none')
    ed.setTool ? ed.setTool('line') : null
    const n0 = ulen(page); const ids0 = new Set(ed.store.ids())
    const c0 = clientOfPage(app, 700, 700), c1 = clientOfPage(app, 760, 740)
    const cv = ed.canvas
    ptr('pointerdown', cv, c0.x, c0.y); await sleep(10)
    ptr('pointermove', cv, c1.x, c1.y); await sleep(10)
    keyEd(app, 'Escape'); await sleep(15)
    ptr('pointerup', cv, c1.x, c1.y); await sleep(20)
    const news = ed.store.ids().filter((i) => !ids0.has(i))
    report('esc tijdens lijn-tekenen: shape verwijderd', news.length === 0, `new=${news}`)
    report('esc tijdens lijn-tekenen: geen history-entry', ulen(page) === n0, `hist=${ulen(page)}`)
    ed.setTool ? ed.setTool('select') : null
    mo.setMode('select')
  }

  // ============ D. Escape tijdens math-drag — select-modus ============
  {
    const mD = putMath(page, 'point', [{ x: 20, y: 20 }], { label: 'MD' })
    ed.setSelection([]); mo.selection.clear(); mo.selection.add(mD.id)
    const m0 = { ...mObj(app, mD.id).pts[0] }; const n0 = ulen(page)
    const c0 = clientOfMath(app, { x: 20, y: 20 }), c1 = clientOfMath(app, { x: 30, y: 26 })
    await dragOv(app, c0, c1, { mid: async () => { keyEd(app, 'Escape'); await sleep(15) } })
    const m1 = mObj(app, mD.id).pts[0]
    report('esc math-sleep: positie hersteld', near(m1.x, m0.x, 1e-4) && near(m1.y, m0.y, 1e-4),
      JSON.stringify({ m0, m1 }))
    report('esc math-sleep: geen history-entry', ulen(page) === n0, `hist=${ulen(page)}`)
    report('esc math-sleep: selectie behouden', mo.selection.has(mD.id), `m=${mo.selection.size}`)
    mo.selection.clear()
  }

  // ============ E. Escape tijdens mixed drag — select-modus ============
  {
    const qE = 'se1'; page.store.put(rect(qE, 800, 800))
    const mE = putMath(page, 'point', [{ x: 12, y: 12 }], { label: 'ME' })
    ed.setSelection([qE]); mo.selection.clear(); mo.selection.add(mE.id)
    const q0 = qdPos(app, qE); const m0 = { ...mObj(app, mE.id).pts[0] }
    const n0 = ulen(page)
    const c0 = clientOfPage(app, 810, 810), c1 = clientOfPage(app, 840, 830)
    await dragOv(app, c0, c1, { mid: async () => { keyEd(app, 'Escape'); await sleep(15) } })
    const q1 = qdPos(app, qE); const m1 = mObj(app, mE.id).pts[0]
    report('esc mixed-sleep: qd hersteld', q1 && near(q1.x, q0.x, 0.6) && near(q1.y, q0.y, 0.6))
    report('esc mixed-sleep: math hersteld', near(m1.x, m0.x, 1e-4) && near(m1.y, m0.y, 1e-4))
    report('esc mixed-sleep: geen history-entry', ulen(page) === n0, `hist=${ulen(page)}`)
    report('esc mixed-sleep: mixed selectie behouden', ed.selection.has(qE) && mo.selection.has(mE.id),
      `q=${ed.selection.size} m=${mo.selection.size}`)
    ed.setSelection([]); mo.selection.clear()
  }

  // ============ F. Ctrl+A domein-dekking ============
  {
    ed.setSelection([]); mo.selection.clear()
    // alleen QD-objecten
    key('a', { ctrl: true }); await sleep(10)
    const sz1 = selSizes(app)
    report('ctrl+a: gemengde pagina → beide domeinen', sz1.q > 0 && sz1.m > 0, `q=${sz1.q} m=${sz1.m}`)
    ed.setSelection([]); mo.selection.clear()
    // lege(sel) Controle: nieuwe pagina zonder objecten
    const pEmpty = addPage(app.doc, { name: 'SelKeysEmpty' })
    addedPages.push(pEmpty)
    app.activatePage(pEmpty); await sleep(40)
    ed = app.qd.editor; mo.setMode('select')
    key('a', { ctrl: true }); await sleep(10)
    report('ctrl+a op lege pagina: geen crash, lege selectie',
      ed.selection.size === 0 && mo.selection.size === 0 && totalSel(app) === 0,
      `refs=${totalSel(app)}`)
    app.activatePage(page); await sleep(40)
    ed = app.qd.editor; mo.setMode('select')
    ed.setSelection([]); mo.selection.clear()
  }

  // ============ G. Editable-target guard — volledige toetsenset ============
  {
    const qG = 'sg1'; page.store.put(rect(qG, 950, 950))
    const mG = putMath(page, 'point', [{ x: 13, y: 13 }], { label: 'MG' })
    ed.setSelection([qG]); mo.selection.clear(); mo.selection.add(mG.id)
    const n0 = ulen(page)
    const targets = ['input', 'textarea', 'select']
    for (const tag of targets) {
      const el = document.createElement(tag)
      document.body.appendChild(el)
      try {
        keyOn(el, 'a', { ctrl: true }); keyOn(el, 'd', { ctrl: true })
        keyOn(el, 'Delete'); keyOn(el, 'Backspace')
        keyOn(el, 'z', { ctrl: true }); keyOn(el, 'Escape')
      } finally { el.remove() }
    }
    const div = document.createElement('div'); div.contentEditable = 'true'
    document.body.appendChild(div)
    const mf = document.createElement('math-field')
    document.body.appendChild(mf)
    try {
      for (const el of [div, mf]) {
        keyOn(el, 'a', { ctrl: true }); keyOn(el, 'd', { ctrl: true })
        keyOn(el, 'Delete'); keyOn(el, 'Backspace')
        keyOn(el, 'z', { ctrl: true }); keyOn(el, 'Escape')
      }
    } finally { div.remove(); mf.remove() }
    await sleep(10)
    report('guard: input/textarea/select/contentEditable/math-field — geen enkele canvasactie',
      ed.store.has(qG) && !!mObj(app, mG.id) && ulen(page) === n0 &&
      ed.selection.has(qG) && mo.selection.has(mG.id),
      `hist=${ulen(page)} q=${ed.selection.size} m=${mo.selection.size}`)
  }

  // ============ H. Delete/Backspace routing per domein ============
  {
    // QD-only selectie in select-modus → native QD-pad
    const qH = 'sh1'; page.store.put(rect(qH, 1000, 1000))
    ed.setSelection([qH]); mo.selection.clear()
    keyEd(app, 'Delete'); await sleep(10)
    report('delete: qd-only selectie verwijderd (native pad)', !ed.store.has(qH), `has=${ed.store.has(qH)}`)
    // Backspace variant
    const qH2 = 'sh2'; page.store.put(rect(qH2, 1050, 1000))
    ed.setSelection([qH2])
    keyEd(app, 'Backspace'); await sleep(10)
    report('backspace: qd-only selectie verwijderd', !ed.store.has(qH2))
    // math-only → overlay-pad
    const mH = putMath(page, 'point', [{ x: 14, y: 14 }], { label: 'MH' })
    ed.setSelection([]); mo.selection.clear(); mo.selection.add(mH.id)
    keyEd(app, 'Delete'); await sleep(10)
    report('delete: math-only selectie verwijderd (overlay-pad)', !mObj(app, mH.id))
    mo.selection.clear()
  }

  // ============ I. Ctrl+D routing ============
  {
    // QD-only → native duplicate
    const qI = 'si1'; page.store.put(rect(qI, 1100, 1100))
    ed.setSelection([qI]); mo.selection.clear()
    const n0 = ulen(page); const ids0 = new Set(ed.store.ids())
    keyEd(app, 'd', { ctrl: true }); await sleep(15)
    const added = ed.store.ids().filter((i) => !ids0.has(i))
    report('ctrl+d: qd-only gedupliceerd (native)', added.length === 1, `added=${added.length}`)
    // math-only → veilig no-op (geen corruptie)
    const mI = putMath(page, 'point', [{ x: 15, y: 15 }], { label: 'MI' })
    ed.setSelection([]); mo.selection.clear(); mo.selection.add(mI.id)
    const n1 = ulen(page)
    keyEd(app, 'd', { ctrl: true }); await sleep(15)
    report('ctrl+d: math-only → geen corruptie (objecten ongewijzigd)',
      !!mObj(app, mI.id) && mathObjects(page).length > 0)
    report('ctrl+d: math-only → geen phantom history-entry', ulen(page) === n1, `hist=${ulen(page)} vs ${n1}`)
    mo.selection.clear(); ed.setSelection([])
  }

  // ============ J. SelectionCoordinator-stabiliteit ============
  {
    // stale refs: verwijderde shape valt uit refs()
    const qJ = 'sj1'; page.store.put(rect(qJ, 1200, 1200))
    ed.setSelection([qJ]); await sleep(10)
    report('coordinator: ref present', app.selCoord.has({ d: 'q', id: qJ }))
    page.store.remove([qJ]); ed.setSelection([]); await sleep(10)
    report('coordinator: stale ref geprund', !app.selCoord.has({ d: 'q', id: qJ }) &&
      !app.selCoord.refs().some((r) => r.id === qJ))

    // dedup: identieke notify() is stil
    const qJ2 = 'sj2'; page.store.put(rect(qJ2, 1250, 1200))
    ed.setSelection([qJ2]); await sleep(10)
    let changes = 0
    const off = app.selCoord.on('change', () => changes++)
    app.selCoord.notify(); app.selCoord.notify()
    report('coordinator: identieke notify stil', changes === 0, `changes=${changes}`)
    ed.setSelection([]); ed.setSelection([qJ2]); await sleep(10)
    report('coordinator: echte delta vuurt', changes >= 1, `changes=${changes}`)
    off()
    ed.setSelection([])

    // unsubscribe stopt events
    let after = 0
    const off2 = app.selCoord.on('change', () => after++)
    off2()
    ed.setSelection([qJ2]); await sleep(10)
    ed.setSelection([]); await sleep(10)
    report('coordinator: unsubscribe werkt', after === 0, `after=${after}`)

    // paginawissel: geen lek van vorige selecties
    const p2 = addPage(app.doc, { name: 'SelKeys2' })
    addedPages.push(p2)
    app.activatePage(p2); await sleep(40)
    ed = app.qd.editor; mo.setMode('select')
    report('coordinator: na paginawissel refs leeg', totalSel(app) === 0, `refs=${totalSel(app)}`)
    app.activatePage(page); await sleep(40)
    ed = app.qd.editor; mo.setMode('select')
    report('coordinator: terug op pagina 1 werkt', ed.store.has('sa1') || ed.store.has('sj2'))

    // undo na aanmaken: refs geprund
    const qJ3 = 'sj3'
    page.store.transact(() => page.store.put(rect(qJ3, 1300, 1200)))
    await sleep(10)
    ed.setSelection([qJ3]); await sleep(10)
    report('coordinator: refs na select', app.selCoord.has({ d: 'q', id: qJ3 }))
    uniUndo(page); await sleep(20)
    report('coordinator: undo verwijdert ref', !app.selCoord.has({ d: 'q', id: qJ3 }))
    ed.setSelection([])

    // grote selectie: 150 objecten
    const ids = []
    page.store.transact(() => {
      for (let i = 0; i < 150; i++) { const id = 'big' + i; page.store.put(rect(id, 2000 + i, 2000)); ids.push(id) }
    })
    ed.setSelection(ids); await sleep(15)
    report('coordinator: grote selectie (150) correct', app.selCoord.refs().length === 150,
      `refs=${app.selCoord.refs().length}`)
    ed.setSelection([])
    page.store.transact(() => page.store.remove(ids))
  }

  // ============ K. Lesmodus: coordinator luistert door ============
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
    let fired = 0
    const off = app.selCoord.on('change', () => fired++)
    ed.setSelection(['sa1']); await sleep(10)
    report('coordinator les: change-event na doc-wissel', fired >= 1, `fired=${fired}`)
    report('coordinator les: refs op lesklon', app.selCoord.refs().length === 1,
      `refs=${app.selCoord.refs().length}`)
    off()
    app._swapLiveDocument(origDoc, page.page_id)
    await sleep(40)
    ed = app.qd.editor; mo.setMode('select')
    ed.setSelection([]); mo.selection.clear()
  }

  // opruimen: testpagina's verwijderen (zonder confirm-dialog)
  try {
    const keep = app.doc.pages.find((p) => !addedPages.includes(p)) || app.doc.pages[0]
    if (keep) app.activatePage(keep)
    for (const p of app.doc.pages.filter((x) => ['SelKeys', 'SelKeys2', 'SelKeysEmpty'].includes(x.page_name || x.name)))
      if (app.doc.pages.includes(p)) removePage(app.doc, p)
    app.renderSidebar?.()
    app.docStore?.scheduleSave?.()
  } catch (e) { /* opruiming is best-effort */ }

  summary.textContent = `${passed}/${passed + failed} tests geslaagd`
  document.title = `DONE ${passed}/${passed + failed}`
}

run()
