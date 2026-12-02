// Unified Action History tests (3C.9U3-B) — één runtime-only
// geschiedenisstack per pagina voor Quickdraw én math.
// Boot de echte App via src/main.js voor pointer/keyboard-tests;
// de mechanica-tests draaien op kale Page-instanties.

import '../src/main.js'
import {
  WhiteboardDocument, Page, addPage, duplicatePage, duplicateDocument,
} from '../src/document.js'
import { cloneDocumentForLesson } from '../src/lesson.js'
import { DocumentStore, MemoryBackend } from '../src/persistence.js'
import {
  createObject, mathObjects, mutateMath, mathUndo, mathRedo,
  mathCanUndo, mathCanRedo, beginMathGesture, commitMathGesture, abortMathGesture,
} from '../src/math/index.js'
import { uniPush, uniUndo, uniRedo, uniCanUndo, uniCanRedo, UNI_HIST_CAP } from '../src/history.js'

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
const ulen = (p) => p._uniHist?.undo.length ?? -1
const rlen = (p) => p._uniHist?.redo.length ?? -1

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

// ---------- helpers ----------
function ptr(type, target, x, y, opts = {}) {
  const ev = new PointerEvent(type, {
    bubbles: true, cancelable: true, pointerId: 1,
    pointerType: opts.pointerType || 'mouse',
    button: 0, buttons: type === 'pointerup' || type === 'pointercancel' ? 0 : 1,
    clientX: x, clientY: y,
    altKey: !!opts.altKey, ctrlKey: !!opts.ctrlKey, shiftKey: !!opts.shiftKey,
  })
  target.dispatchEvent(ev)
  return ev
}
function key(type, k, opts = {}) {
  window.dispatchEvent(new KeyboardEvent(type, {
    key: k, bubbles: true, cancelable: true,
    ctrlKey: !!opts.ctrl, metaKey: !!opts.meta, shiftKey: !!opts.shift, altKey: !!opts.alt,
  }))
}
function rect(id, x = 0, y = 0) {
  return { id, typeName: 'shape', type: 'geo', x, y, rot: 0, z: 900,
    props: { geo: 'rectangle', w: 40, h: 40, color: 'black', size: 'm', dash: 'solid', fill: 'solid' } }
}
function putMath(page, type, pts, label) {
  let o = null
  mutateMath(page, (objs) => { o = createObject(type, pts, label); objs.push(o) })
  return o
}
function clientOfMath(app, m) {
  const mo = app.mathOverlay
  const r = mo.canvas.getBoundingClientRect()
  const [sx, sy] = mo._toScreen(m)
  return { x: r.left + sx, y: r.top + sy }
}

async function run() {
  const app = await waitApp()

  // ================= A. registratie =================
  {
    const pg = new Page({ page_name: 'H1' })
    // QD direct transact → 'q'-entry; native stacks blijven leeg
    pg.store.put(rect('r1'))
    report('QD transact → uniHist q-entry', ulen(pg) === 1 && pg._uniHist.undo[0].t === 'q')
    report('native QD-undos niet gevuld', pg.store.undos.length === 0 && pg.store.redos.length === 0)
    report('canUndo/canRedo getters', uniCanUndo(pg) && !uniCanRedo(pg) && pg.store.canUndo === true)
    // QD batch (gesture) → precies één entry
    pg.store.beginBatch()
    pg.store.put(rect('r2'))
    pg.store.put(rect('r3'))
    pg.store.endBatch()
    report('QD batch → één entry', ulen(pg) === 2)
    // Math mutateMath → 'm'-entry met before+after
    mutateMath(pg, (objs) => objs.push(createObject('point', [{ x: 1, y: 1 }], 'P')))
    const me = pg._uniHist.undo[pg._uniHist.undo.length - 1]
    report('mutateMath → m-entry', me.t === 'm' && typeof me.before === 'string' && typeof me.after === 'string')
    // geen dubbele registratie
    report('geen dubbele entries', ulen(pg) === 3)
    // empty-diff transact → geen entry
    pg.store.beginBatch(); pg.store.endBatch()
    report('lege batch → geen entry', ulen(pg) === 3)
    // no-op mutateMath → geen entry
    const n = ulen(pg)
    mutateMath(pg, () => {})
    report('mutateMath no-op → geen entry', ulen(pg) === n)
  }

  // ================= B. chronologie =================
  {
    const pg = new Page({ page_name: 'H2' })
    pg.store.put(rect('q1'))
    mutateMath(pg, (objs) => objs.push(createObject('point', [{ x: 0, y: 0 }], { label: 'A' })))
    pg.store.put(rect('q2'))
    mutateMath(pg, (objs) => objs.push(createObject('point', [{ x: 5, y: 5 }], { label: 'B' })))
    report('vier acties → vier entries', ulen(pg) === 4 && rlen(pg) === 0)
    // exacte omgekeerde volgorde
    report('undo1 = laatste math', (uniUndo(pg), mathObjects(pg).length === 1 && pg.store.get('q2') != null))
    report('undo2 = qd q2 weg', (uniUndo(pg), pg.store.get('q2') == null && pg.store.get('q1') != null))
    report('undo3 = eerste math weg', (uniUndo(pg), mathObjects(pg).length === 0))
    report('undo4 = qd q1 weg', (uniUndo(pg), pg.store.get('q1') == null && !uniCanUndo(pg)))
    // exacte oorspronkelijke volgorde bij redo
    report('redo1 = q1 terug', (uniRedo(pg), pg.store.get('q1') != null && mathObjects(pg).length === 0))
    report('redo2 = math A terug', (uniRedo(pg), mathObjects(pg).length === 1 && mathObjects(pg)[0].label === 'A'))
    report('redo3 = q2 terug', (uniRedo(pg), pg.store.get('q2') != null))
    report('redo4 = math B terug', (uniRedo(pg), mathObjects(pg).length === 2 && mathObjects(pg)[1].label === 'B' && !uniCanRedo(pg)))
    // alias-check: mathUndo/mathRedo delegeren
    report('mathUndo alias → uniUndo', (mathUndo(pg), mathObjects(pg).length === 1) && uniCanRedo(pg))
    report('mathRedo alias → uniRedo', (mathRedo(pg), mathObjects(pg).length === 2))
    // uniPush wist redo na nieuwe actie
    pg.store.put(rect('q9'))
    report('nieuwe actie wist redo', rlen(pg) === 0 && ulen(pg) === 5)
  }

  // ================= C. foutafhandeling =================
  {
    const pg = new Page({ page_name: 'H3' })
    pg.store.put(rect('fq1'))
    // falende QD-apply: applyDiff gooien → entry blijft, false retour
    const realApply = pg.store.applyDiff.bind(pg.store)
    pg.store.applyDiff = () => { throw new Error('qd-fail') }
    report('falende qd-undo → false', uniUndo(pg) === false)
    report('entry blijft op undo-stack', ulen(pg) === 1 && uniCanUndo(pg))
    report('redo-stack onaangeroerd', rlen(pg) === 0)
    pg.store.applyDiff = realApply
    report('retry slaagt na herstel', uniUndo(pg) === true && pg.store.get('fq1') == null)
    // falende redo: corruptie in het document dwingen via throw
    pg.store.put(rect('fq2'))
    uniUndo(pg) // fq2 naar redo
    pg.store.applyDiff = () => { throw new Error('qd-redo-fail') }
    report('falende qd-redo → false', uniRedo(pg) === false && rlen(pg) === 1)
    pg.store.applyDiff = realApply
    // falende math-undo: corrupte snapshot in de entry injecteren
    pg._uniHist.undo.push({ t: 'm', before: '{corrupt', after: '[]' })
    const mlen = ulen(pg)
    report('falende math-undo → false + entry blijft', uniUndo(pg) === false && ulen(pg) === mlen)
    pg._uniHist.undo.pop() // opruimen
    // 'x'-entry: beide domeinen in één stap (handmatig composed —
    // mixed-acties zelf komen pas in U3-C). Één entry = "x1 toegevoegd
    // + math-object X gezet"; de stacks weer leeg maken voor een
    // geïsoleerde test.
    const pg2 = new Page({ page_name: 'HX' })
    const tmp = new Page({})
    tmp.store.put(rect('x1'))
    const xqDiff = tmp._uniHist.undo[0].diff // {added:{x1}}
    pg2.store.put(rect('x1'))
    mutateMath(pg2, (objs) => objs.push(createObject('point', [{ x: 2, y: 2 }], 'X')))
    const mWithX = JSON.stringify(mathObjects(pg2))
    pg2._uniHist.undo.length = 0 // historiesAlready-bevat; x-entry_isoleert
    uniPush(pg2, { t: 'x', qDiff: xqDiff, mBefore: '[]', mAfter: mWithX })
    report('x-entry registered', ulen(pg2) === 1 && pg2._uniHist.undo[0].t === 'x')
    // huidige staat = "na" de actie; undo → "voor" (x1 weg, math leeg)
    report('x-undo herstelt beide', (uniUndo(pg2), pg2.store.get('x1') == null && mathObjects(pg2).length === 0))
    report('x-redo herstelt beide', (uniRedo(pg2), pg2.store.get('x1') != null && mathObjects(pg2).length === 1))
    // x-undo met falende math → qd compensatie
    pg2._uniHist.undo.push({ t: 'x', qDiff: xqDiff, mBefore: '{bad', mAfter: '[]' })
    // staat: x1 aanwezig + [X]; undo.Remove.x1 → dan math parse crasht
    report('x-undo math-fail → false', uniUndo(pg2) === false)
    report('x-compensatie: qd herstelt x1', pg2.store.get('x1') != null)
    report('x-fail: math onaangeroerd', mathObjects(pg2).length === 1)
    report('x-fail: entry blijft staan', ulen(pg2) === 2 && pg2._uniHist.undo[1].t === 'x')
    pg2._uniHist.undo.pop()
    // uniPush guards
    report('uniPush lege q-diff geweigerd', uniPush(pg2, { t: 'q', diff: { added: {}, updated: {}, removed: {} } }) === false)
    report('uniPush m met identieke snaps geweigerd', uniPush(pg2, { t: 'm', before: '[]', after: '[]' }) === false)
    // cap: 256 entries max
    const pg3 = new Page({})
    for (let i = 0; i < UNI_HIST_CAP + 10; i++) pg3.store.put(rect('c' + i))
    report('history-cap 256', ulen(pg3) === UNI_HIST_CAP)
  }

  // ================= D. documenten =================
  {
    const doc = WhiteboardDocument.create('HistDoc')
    const p1 = doc.pages[0]
    p1.store.put(rect('d1'))
    mutateMath(p1, (objs) => objs.push(createObject('point', [{ x: 1, y: 1 }], 'D')))
    const p2 = addPage(doc, { name: 'P2' })
    p2.store.put(rect('d2'))
    report('page-isolatie: p1 heeft 2 entries', ulen(p1) === 2)
    report('page-isolatie: p2 heeft 1 entry', ulen(p2) === 1)
    uniUndo(p2)
    report('page-isolatie: undo p2 raakt p1 niet', p2.store.get('d2') == null && p1.store.get('d1') != null)
    // paginaduplicatie
    const dp = duplicatePage(doc, p1)
    report('duplicatePage kopieert _uniHist', ulen(dp) === ulen(p1) && dp !== p1)
    // p1: [q:d1, m:pointD] → undo op de kopie pakt de math-entry
    report('duplicatePage: undo op kopie werkt', (uniUndo(dp), mathObjects(dp).length === 0 && mathObjects(p1).length === 1))
    // documentduplicatie
    const dd = duplicateDocument(doc)
    report('duplicateDocument kopieert _uniHist', ulen(dd.pages[0]) === 2)
    // lesmodus
    const work = cloneDocumentForLesson(doc)
    report('leskopie kopieert _uniHist', ulen(work.pages[0]) === ulen(p1) && work.pages[0]._uniHist !== p1._uniHist)
    uniUndo(work.pages[0])
    report('les-discard: origineel onaangeroerd', p1.store.get('d1') != null && mathObjects(p1).length === 1)
    report('les-kopie undo werkt', work.pages[0].store.get('d1') == null || mathObjects(work.pages[0]).length === 0)
    // document reload → schone geschiedenis
    const doc2 = WhiteboardDocument.fromJSON(JSON.parse(JSON.stringify(doc.toJSON())))
    report('reload: uniHist niet geserialiseerd', doc2.pages[0]._uniHist.undo.length === 0 && doc2.pages[0]._uniHist.redo.length === 0)
    report('reload: serialized JSON bevat geen _uniHist', !JSON.stringify(doc.toJSON()).includes('_uniHist'))
    // .mwbd-achtige roundtrip via DocumentStore/MemoryBackend
    const mem = new MemoryBackend()
    const ds = new DocumentStore(mem, { autosaveMs: 5 })
    await ds.open('HistRT')
    ds.doc.pages[0].store.put(rect('rt1'))
    mutateMath(ds.doc.pages[0], (objs) => objs.push(createObject('point', [{ x: 3, y: 3 }], 'RT')))
    await ds.flush()
    const re = WhiteboardDocument.fromJSON(mem.load(ds.doc.document_id))
    report('.mwbd roundtrip: history leeg na laden', re.pages[0]._uniHist.undo.length === 0)
    report('.mwbd roundtrip: inhoud intact', re.pages[0].store.get('rt1') != null && mathObjects(re.pages[0]).length === 1)
  }

  // ================= E. app-niveau: pointer + keyboard =================
  if (app) {
    const page = app.active
    const mo = app.mathOverlay
    if (mo.mode !== 'select') mo.setMode('select')
    const cv = mo.canvas
    const pt = putMath(page, 'point', [{ x: 0, y: 0 }], 'CLK')
    const ptPos = () => mathObjects(page).find((o) => o.id === pt.id).pts[0]
    // pure math-klik (geen beweging) → géén entry (phantom-fix)
    let n = ulen(page)
    let c = clientOfMath(app, { x: 0, y: 0 })
    ptr('pointerdown', cv, c.x, c.y); await sleep(10)
    ptr('pointerup', cv, c.x, c.y); await sleep(10)
    report('pure math-klik → geen phantom-entry', ulen(page) === n)
    // echte math-sleep → precies één entry
    c = clientOfMath(app, { x: 0, y: 0 })
    ptr('pointerdown', cv, c.x, c.y); await sleep(10)
    const c2 = clientOfMath(app, { x: 20, y: 20 })
    ptr('pointermove', cv, c2.x, c2.y); await sleep(10)
    ptr('pointerup', cv, c2.x, c2.y); await sleep(20)
    report('echte math-sleep → één entry', ulen(page) === n + 1, `undo=${ulen(page)} was=${n}`)
    const draggedTo = { ...ptPos() }
    report('sleep verplaatste object', !(near(draggedTo.x, 0) && near(draggedTo.y, 0)))
    // Ctrl+Z tijdens sleep: géén gesture-entry committen; deunicode
    // pakt devorige gecommitte entry → object terug naar pre-sleep
    n = ulen(page)
    c = clientOfMath(app, draggedTo)
    ptr('pointerdown', cv, c.x, c.y); await sleep(10)
    const c3 = clientOfMath(app, { x: draggedTo.x + 8, y: draggedTo.y + 8 })
    ptr('pointermove', cv, c3.x, c3.y); await sleep(10)
    key('keydown', 'z', { ctrl: true })
    await sleep(30)
    const pNow = ptPos()
    report('Ctrl+Z mid-drag: voríge entry ge-undo', near(pNow.x, 0, 1e-6) && near(pNow.y, 0, 1e-6),
      `pt=(${pNow.x},${pNow.y})`)
    report('Ctrl+Z mid-drag: geen gesture-entry', ulen(page) === n - 1, `undo=${ulen(page)} was=${n}`)
    // Escape tijdens sleep → restore, geen entry
    n = ulen(page)
    c = clientOfMath(app, pNow)
    ptr('pointerdown', cv, c.x, c.y); await sleep(10)
    const c4 = clientOfMath(app, { x: pNow.x + 6, y: pNow.y + 6 })
    ptr('pointermove', cv, c4.x, c4.y); await sleep(10)
    key('keydown', 'Escape')
    await sleep(30)
    const pE = ptPos()
    report('Escape mid-drag: object hersteld', near(pE.x, pNow.x, 1e-6) && near(pE.y, pNow.y, 1e-6))
    report('Escape mid-drag: geen entry', ulen(page) === n)
  }

  summary.textContent = `${passed} geslaagd, ${failed} mislukt`
  window.__testResults = { passed, failed }
}

run().catch((e) => {
  console.error(e)
  report('suite crashed', false, String(e && e.stack || e))
  summary.textContent = `${passed} geslaagd, ${failed + 1} mislukt`
  window.__testResults = { passed, failed: failed + 1 }
})
