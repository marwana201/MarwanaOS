// Mixed Duplicate & Delete tests (3C.9U3-D) —UNA combined
// duplicate/delete over Quickdraw- én math-objecten met één atomair
// {t:'x'}-history-item. Boot de echte App via src/main.js.

import '../src/main.js'
import { addPage } from '../src/document.js'
import { cloneDocumentForLesson } from '../src/lesson.js'
import { mathConfig, setMathConfig } from '../src/math/config.js'
import {
  createObject, mathObjects, mutateMath,
} from '../src/math/index.js'
import { mathToPage } from '../src/math/transform.js'
import { uniUndo, uniRedo } from '../src/history.js'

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
function rect(id, x, y, w = 40, h = 40) {
  return { id, typeName: 'shape', type: 'geo', x, y, rot: 0, z: 900,
    props: { geo: 'rectangle', w, h, color: 'black', size: 'm', dash: 'solid', fill: 'solid' } }
}
function putMath(page, type, pts, extra = {}) {
  let o = null
  mutateMath(page, (objs) => { o = createObject(type, pts, extra); objs.push(o) })
  return o
}
function selectMixed(app, qIds, mIds) {
  const ed = app.qd.editor
  const mo = app.mathOverlay
  ed.setSelection(qIds)
  mo.selection.clear()
  for (const id of mIds) mo.selection.add(id)
}
const qdPos = (app, id) => { const s = app.qd.editor.store.get(id); return s ? { x: s.x, y: s.y } : null }
const mObjP = (page, id) => mathObjects(page).find((o) => o.id === id)
const topEntry = (p) => p._uniHist?.undo[p._uniHist.undo.length - 1]
const histLen = (p) => p._uniHist?.undo.length ?? -1
const OFF = 16

async function run() {
  const app = await waitApp()
  if (!app) { report('boot', false); return }
  const page = addPage(app.doc, { name: 'MixedOps' })
  app.activatePage(page)
  await sleep(30)
  setMathConfig(page, { enabled: true })
  let ed = app.qd.editor
  const mo = app.mathOverlay
  mo.setMode('select')
  await sleep(10)

  // ============ A. mixed duplicate ============
  {
    const q1 = 'dq1'; page.store.put(rect(q1, 100, 100))
    const q2 = 'dq2'; page.store.put(rect(q2, 300, 100))
    const m1 = putMath(page, 'point', [{ x: 4, y: 2 }], { label: 'DM1' })
    const m2 = putMath(page, 'segment', [{ x: 6, y: 1 }, { x: 8, y: 3 }], { label: 'DM2' })
    const n0 = histLen(page)
    selectMixed(app, [q1, q2], [m1.id, m2.id])
    key('d', { ctrl: true })
    await sleep(10)

    const qCopies = [...ed.store.shapes()].filter((s) => ![q1, q2].includes(s.id))
    report('dup: qd-kopieën op +16/+16', qCopies.length === 2 &&
      qCopies.some((s) => near(s.x, 116) && near(s.y, 116)) &&
      qCopies.some((s) => near(s.x, 316) && near(s.y, 116)),
      qCopies.map((s) => `(${s.x},${s.y})`).join(' '))
    report('dup: qd-originelen intact', near(qdPos(app, q1).x, 100) && near(qdPos(app, q2).x, 300))
    const mCopies = mathObjects(page).filter((o) => ![m1.id, m2.id].includes(o.id))
    report('dup: math-kopieën gemaakt', mCopies.length === 2, `n=${mCopies.length}`)
    const cfg = mathConfig(page)
    let offOk = mCopies.length === 2
    for (const c of mCopies) {
      const orig = [m1, m2].find((o) => o.type === c.type && c.id !== o.id)
      if (!orig) { offOk = false; continue }
      const dPage = {
        x: mathToPage(c.pts[0].x, c.pts[0].y, cfg).x - mathToPage(orig.pts[0].x, orig.pts[0].y, cfg).x,
        y: mathToPage(c.pts[0].x, c.pts[0].y, cfg).y - mathToPage(orig.pts[0].x, orig.pts[0].y, cfg).y,
      }
      if (!(near(dPage.x, OFF, 0.5) && near(dPage.y, OFF, 0.5))) offOk = false
    }
    report('dup: math-offset +16/+16 page (y-flip)', offOk)
    report('dup: unieke id\'s', mCopies.every((c) => c.id !== m1.id && c.id !== m2.id) &&
      new Set(mCopies.map((o) => o.id)).size === mCopies.length)
    report('dup: precies één x-entry', histLen(page) === n0 + 1 && topEntry(page)?.t === 'x',
      `len=${histLen(page)} was=${n0} t=${topEntry(page)?.t}`)
    const selQ = [...ed.selection], selM = [...mo.selection]
    const newQIds = new Set(qCopies.map((s) => s.id))
    report('dup: selectie = alleen qd-kopieën', selQ.length === 2 && selQ.every((id) => newQIds.has(id)),
      selQ.join(','))
    report('dup: selectie = alleen math-kopieën', selM.length === 2 && selM.every((id) => mCopies.some((c) => c.id === id)),
      selM.join(','))
  }

  // ============ B. locked / hidden / formule / gefaseerd ============
  {
    const qL = 'dql'; page.store.put(rect(qL, 500, 100))
    const mLocked = putMath(page, 'point', [{ x: 10, y: 0 }], { label: 'LK' })
    mLocked.locked = true
    const mHidden = putMath(page, 'point', [{ x: 11, y: 0 }], { label: 'HD' })
    mHidden.visible = false
    const mF = { id: 'mform1', type: 'formule', pts: [], visible: true, locked: false,
      props: { imgRef: 'shared-img-1', latex: 'x^2' } }
    mutateMath(page, (objs) => objs.push(mF))
    const idsVoor = new Set(mathObjects(page).map((o) => o.id))
    const n0 = histLen(page)
    selectMixed(app, [qL], [mLocked.id, mHidden.id, mF.id])
    key('d', { ctrl: true })
    await sleep(10)
    const newOnes = mathObjects(page).filter((o) => !idsVoor.has(o.id))
    const lCopy = newOnes.find((o) => o.type === 'point' &&
      (o.props?.label === 'LK' || o.label === 'LK'))
    report('dup: locked → unlocked kopie', !!lCopy && !lCopy.locked, lCopy ? `locked=${lCopy.locked}` : 'geen')
    report('dup: hidden niet gedupliceerd', !newOnes.some((o) =>
      (o.props?.label === 'HD' || o.label === 'HD')))
    const fCopy = newOnes.find((o) => o.type === 'formule')
    report('dup: formule-kopie deelt imgRef', !!fCopy && fCopy.props?.imgRef === 'shared-img-1',
      fCopy?.props?.imgRef)
    report('dup: gefaseerd → één x-entry', histLen(page) === n0 + 1 && topEntry(page)?.t === 'x')
  }

  // ============ C. mixed delete ============
  {
    const qD = 'dd1'; page.store.put(rect(qD, 700, 400))
    const mD = putMath(page, 'point', [{ x: 12, y: 5 }], { label: 'DEL' })
    const mKeep = putMath(page, 'point', [{ x: 13, y: 5 }], { label: 'KEEP' })
    mKeep.locked = true
    const n0 = histLen(page)
    selectMixed(app, [qD], [mD.id, mKeep.id])
    key('Delete')
    await sleep(10)
    report('del: qd verwijderd', !ed.store.has(qD))
    report('del: math verwijderd', !mObjP(page, mD.id))
    report('del: locked math behouden', !!mObjP(page, mKeep.id))
    report('del: één x-entry', histLen(page) === n0 + 1 && topEntry(page)?.t === 'x',
      `t=${topEntry(page)?.t}`)
    report('del: selectie opgeruimd', ed.selection.size === 0 && mo.selection.has(mKeep.id) && !mo.selection.has(mD.id),
      `q=${ed.selection.size} m=${[...mo.selection]}`)
    uniUndo(page); await sleep(10)
    report('del: undo herstelt alle drie', ed.store.has(qD) && !!mObjP(page, mD.id) && !!mObjP(page, mKeep.id))
    uniRedo(page); await sleep(10)
    report('del: redo verwijdert opnieuw', !ed.store.has(qD) && !mObjP(page, mD.id) && !!mObjP(page, mKeep.id))
  }

  // ============ D. niets-verwijderbaars / fantoom ============
  {
    const mOnly = putMath(page, 'point', [{ x: 14, y: 5 }], { label: 'ONLY' })
    mOnly.locked = true
    const n0 = histLen(page)
    ed.setSelection([])
    mo.selection.clear(); mo.selection.add(mOnly.id)
    const r = mo._mixedDelete()
    report('del: alleen-locked → false, geen entry', r === false && histLen(page) === n0 && !!mObjP(page, mOnly.id),
      `r=${r} len=${histLen(page)}`)
    ed.setSelection([]); mo.selection.clear()
    const r2 = mo._mixedDuplicate()
    report('dup: lege selectie → false, geen entry', r2 === false && histLen(page) === n0)
    mo.selection.clear()
  }

  // ============ E. exception-injectie ============
  {
    const qE = 'de1'; page.store.put(rect(qE, 900, 500))
    const qE2 = 'de2'; page.store.put(rect(qE2, 960, 500))
    const mE = putMath(page, 'point', [{ x: 15, y: 6 }], { label: 'EXC' })
    const n0 = histLen(page)
    selectMixed(app, [qE, qE2], [mE.id])
    const origPut = ed.store.put
    let putN = 0
    ed.store.put = function (...a) { if (++putN === 2) throw new Error('inj-put'); return origPut.apply(this, a) }
    key('d', { ctrl: true })
    await sleep(10)
    ed.store.put = origPut
    const leftovers = [...ed.store.shapes()].filter((s) => s.x === 916 || s.x === 976)
    report('dup-fail: geen kopie overgebleven', leftovers.length === 0, `n=${leftovers.length}`)
    report('dup-fail: origineel intact', !!qdPos(app, qE) && !!qdPos(app, qE2) && !!mObjP(page, mE.id))
    report('dup-fail: geen history', histLen(page) === n0, `len=${histLen(page)} was=${n0}`)
    selectMixed(app, [qE, qE2], [mE.id])
    const origRem = ed.store.remove
    let remN = 0
    ed.store.remove = function (...a) { if (++remN === 1) throw new Error('inj-rem'); return origRem.apply(this, a) }
    key('Delete')
    await sleep(10)
    ed.store.remove = origRem
    report('del-fail: qd hersteld', ed.store.has(qE) && ed.store.has(qE2))
    report('del-fail: math hersteld', !!mObjP(page, mE.id))
    report('del-fail: geen history', histLen(page) === n0, `len=${histLen(page)}`)
  }

  // ============ F. keyboard: invoerveld + single-domain ============
  {
    const qK = 'dk1'; page.store.put(rect(qK, 100, 500))
    const mK = putMath(page, 'point', [{ x: 16, y: 7 }], { label: 'KEY' })
    selectMixed(app, [qK], [mK.id])
    const inp = document.createElement('input')
    document.body.appendChild(inp)
    inp.focus()
    keyOn(inp, 'Delete')
    keyOn(inp, 'd', { ctrl: true })
    await sleep(10)
    report('key: Delete uit input wist niets', ed.store.has(qK) && !!mObjP(page, mK.id))
    report('key: Ctrl+D uit input dupliceert niets',
      ![...ed.store.shapes()].some((s) => s.x === 116 && s.y === 516) &&
      mathObjects(page).filter((o) => o.label === 'KEY').length === 1)
    inp.remove()
    // qd-only Ctrl+D → QD-native pad (single-domain 'q'-entry)
    ed.setSelection([qK]); mo.selection.clear()
    const n0 = histLen(page)
    keyOn(ed.container, 'd', { ctrl: true })
    await sleep(10)
    report('key: qd-only Ctrl+D single-domain', ed.store.shapes().some((s) => s.x === 116 && s.y === 516) &&
      topEntry(page)?.t === 'q', `t=${topEntry(page)?.t}`)
    // math-only Delete via overlay (regressie)
    ed.setSelection([]); mo.selection.clear(); mo.selection.add(mK.id)
    key('Delete')
    await sleep(10)
    report('key: math-only Delete werkt', !mObjP(page, mK.id) && topEntry(page)?.t === 'm',
      `t=${topEntry(page)?.t}`)
    void n0
  }

  // ============ G. chronologie + pagina-isolatie ============
  {
    const p2 = addPage(app.doc, { name: 'MixedOps2' })
    app.activatePage(p2)
    await sleep(30)
    setMathConfig(p2, { enabled: true })
    mo.setMode('select')
    const qA = 'ca'; p2.store.put(rect(qA, 50, 50))
    const mA = putMath(p2, 'point', [{ x: 1, y: 1 }], { label: 'CA' })
    const nP1 = histLen(page)
    selectMixed(app, [qA], [mA.id])
    key('d', { ctrl: true }); await sleep(10)
    report('chron: dup op p2 = x-entry', topEntry(p2)?.t === 'x')
    report('iso: p1-history onaangeroerd', histLen(page) === nP1)
    uniUndo(p2); await sleep(10)
    const p2copies = mathObjects(p2).filter((o) => o.label === 'CA' && o.id !== mA.id)
    report('iso: p2-undo p2 only', p2copies.length === 0 && !!mObjP(p2, mA.id))
    app.activatePage(page)
    await sleep(20)
    mo.setMode('select')
  }

  // ============ H. lesmodus (echte _swapLiveDocument) ============
  {
    const origDoc = app.doc
    const idx = app.doc.pages.indexOf(page)
    const work = cloneDocumentForLesson(origDoc)
    const lp = work.pages[idx] || work.pages[0]
    app._swapLiveDocument(work, lp.page_id)
    await sleep(40)
    ed = app.qd.editor // verse editor na swap
    const lpActive = app.active
    setMathConfig(lpActive, { enabled: true })
    mo.setMode('select')
    const qL = 'dl1'; lpActive.store.put(rect(qL, 200, 600))
    const mL = putMath(lpActive, 'point', [{ x: 17, y: 8 }], { label: 'LES' })
    selectMixed(app, [qL], [mL.id])
    key('Delete')
    await sleep(10)
    report('les: mixed delete op lesklon', !lpActive.store.has(qL) && !mObjP(lpActive, mL.id) &&
      topEntry(lpActive)?.t === 'x', `t=${topEntry(lpActive)?.t}`)
    // dup op lesklon
    const qL2 = 'dl2'; lpActive.store.put(rect(qL2, 300, 600))
    const mL2 = putMath(lpActive, 'point', [{ x: 18, y: 8 }], { label: 'LES2' })
    selectMixed(app, [qL2], [mL2.id])
    key('d', { ctrl: true })
    await sleep(10)
    report('les: mixed dup op lesklon', [...app.qd.editor.store.shapes()].some((s) => s.x === 316 && s.y === 616) &&
      topEntry(lpActive)?.t === 'x')
    // terug naar origineel — origem pagina's onaangeroerd
    app._swapLiveDocument(origDoc, page.page_id)
    await sleep(40)
    ed = app.qd.editor
    mo.setMode('select')
    report('les: origineel onaangeroerd', ed.store.has('dq1') && mathObjects(page).length > 0)
  }

  summary.textContent = `${passed}/${passed + failed} tests geslaagd`
  document.title = `DONE ${passed}/${passed + failed}`
}

run()
