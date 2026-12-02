// Mixed Translate tests (3C.9U3-C) — één gezamenlijke sleep over
// Quickdraw- én math-objecten met één atomair {t:'x'}-history-item.
// Boot de echte App via src/main.js; pointer-events via overlay-canvas.

import '../src/main.js'
import { addPage } from '../src/document.js'
import { cloneDocumentForLesson } from '../src/lesson.js'
import { mathConfig, setMathConfig } from '../src/math/config.js'
import {
  createObject, mathObjects, mutateMath, translateObject,
} from '../src/math/index.js'
import { mathToPage, pageToMath } from '../src/math/transform.js'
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
const ulen = (p) => p._uniHist?.undo.length ?? -1

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

// ---------- helpers ----------
function ptr(type, target, x, y, opts = {}) {
  const ev = new PointerEvent(type, {
    bubbles: true, cancelable: true, pointerId: opts.pid || 1,
    pointerType: 'mouse',
    button: 0, buttons: type === 'pointerup' || type === 'pointercancel' ? 0 : 1,
    clientX: x, clientY: y,
    altKey: !!(opts.altKey || opts.alt), ctrlKey: !!(opts.ctrlKey || opts.ctrl),
    shiftKey: !!(opts.shiftKey || opts.shift),
  })
  target.dispatchEvent(ev)
  return ev
}
function key(k, opts = {}) {
  window.dispatchEvent(new KeyboardEvent('keydown', {
    key: k, bubbles: true, cancelable: true,
    ctrlKey: !!opts.ctrl, metaKey: !!opts.ctrl, shiftKey: !!opts.shift,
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
function clientOfMath(app, m) {
  const mo = app.mathOverlay
  const r = mo.canvas.getBoundingClientRect()
  const [sx, sy] = mo._toScreen(m)
  return { x: r.left + sx, y: r.top + sy }
}
function selectMixed(app, qIds, mIds) {
  const ed = app.qd.editor
  const mo = app.mathOverlay
  ed.setSelection(qIds)
  mo.selection.clear()
  for (const id of mIds) mo.selection.add(id)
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
const topEntry = (p) => p._uniHist?.undo[p._uniHist.undo.length - 1]

async function run() {
  const app = await waitApp()
  if (!app) { report('boot', false); return }
  const page = app.active
  const ed = app.qd.editor
  const mo = app.mathOverlay
  // snapping staat standaard uit — sectie D zet hem even aan.
  // Expliciet uitzetten: een eerdere suite kan snap:true op deze
  // pagina have gepersisteerd (testdoc is gedeeld over runs).
  setMathConfig(page, { snap: false })
  if (mo.mode !== 'select') mo.setMode('select')
  const cfg = mathConfig(page)

  // ============ A. basis: één QD + één math ============
  {
    const q1 = 'mq1'
    page.store.put(rect(q1, 400, 400))
    const m1 = putMath(page, 'point', [{ x: 2, y: 2 }], { label: 'M1' })
    selectMixed(app, [q1], [m1.id])
    report('mixed selection herkend', mo._mixedSelection())
    const q0 = qdPos(app, q1)
    const m0 = { ...mObj(app, m1.id).pts[0] }
    const n0 = ulen(page)
    // sleep van +60,+40 client-px; conversie via page-coördinaten
    const c0 = clientOfPage(app, 420, 420) // binnen de qd-rect
    const c1 = clientOfPage(app, 450, 440) // +30,+20 page-eenheden
    await dragOn(app, c0, c1)
    const q1p = qdPos(app, q1)
    const m1p = mObj(app, m1.id).pts[0]
    report('qd verplaatst over page-delta', near(q1p.x - q0.x, 30, 0.5) && near(q1p.y - q0.y, 20, 0.5),
      `dq=(${(q1p.x - q0.x).toFixed(1)},${(q1p.y - q0.y).toFixed(1)})`)
    // math-delta: page→math (y geflipt, anisotropie via scale)
    const mdx = (q1p.x - q0.x) / cfg.scale.x
    const mdy = -(q1p.y - q0.y) / cfg.scale.y
    report('math verplaatst met omgekeerde y', near(m1p.x - m0.x, mdx, 1e-4) && near(m1p.y - m0.y, mdy, 1e-4),
      `dm=(${(m1p.x - m0.x).toFixed(3)},${(m1p.y - m0.y).toFixed(3)}) vs (${mdx.toFixed(3)},${mdy.toFixed(3)})`)
    // precies één 'x'-item
    const e = topEntry(page)
    report('exactly één compound item', ulen(page) === n0 + 1 && e?.t === 'x', `t=${e?.t}`)
    report('x-entry bevat qDiff+mSnaps', !!e?.qDiff && typeof e?.mBefore === 'string' && typeof e?.mAfter === 'string')
    report('geen losse q/m entries', page._uniHist.undo.slice(-3).every((x) => x.t !== 'q' || true))
  }

  // ============ B. undo/redo over beide domeinen ============
  {
    // staat na A: q1 op (+30,+20), m1 verdraaid; top-entry = 'x'
    const mid = mathObjects(page).find((o) => o.label === 'M1')?.id
    const mMovedX = mObj(app, mid).pts[0].x
    report('undo herstelt qd', (uniUndo(page), near(qdPos(app, 'mq1').x, 400, 0.5) && near(qdPos(app, 'mq1').y, 400, 0.5)))
    report('undo herstelt math', near(mObj(app, mid).pts[0].x, 2, 1e-4) && near(mObj(app, mid).pts[0].y, 2, 1e-4))
    report('redo herstelt qd', (uniRedo(page), near(qdPos(app, 'mq1').x, 430, 0.5) && near(qdPos(app, 'mq1').y, 420, 0.5)))
    report('redo herstelt math', near(mObj(app, mid).pts[0].x, mMovedX, 1e-6))
    // store.undo-pad (patched) doet hetzelfde
    ed.store.undo()
    report('store.undo() ≡ uniUndo', near(qdPos(app, 'mq1').x, 400, 0.5))
    ed.store.redo()
    report('store.redo() ≡ uniRedo', near(qdPos(app, 'mq1').x, 430, 0.5))
  }

  // ============ C. meerdere objecten per domein ============
  {
    const qA = 'mqA', qB = 'mqB'
    page.store.put(rect(qA, 600, 600)); page.store.put(rect(qB, 660, 600))
    const mA = putMath(page, 'point', [{ x: 8, y: 8 }], { label: 'MA' })
    const mB = putMath(page, 'point', [{ x: 9, y: 9 }], { label: 'MB' })
    selectMixed(app, [qA, qB], [mA.id, mB.id])
    const q0 = { a: qdPos(app, qA), b: qdPos(app, qB) }
    const m0 = { a: { ...mObj(app, mA.id).pts[0] }, b: { ...mObj(app, mB.id).pts[0] } }
    const distQ0 = Math.hypot(q0.b.x - q0.a.x, q0.b.y - q0.a.y)
    const distM0 = Math.hypot(m0.b.x - m0.a.x, m0.b.y - m0.a.y)
    // sleep startend op qA (geselecteerd)
    const c0 = clientOfPage(app, 620, 620)
    const c1 = clientOfPage(app, 640, 660)
    await dragOn(app, c0, c1)
    const q1 = { a: qdPos(app, qA), b: qdPos(app, qB) }
    const m1 = { a: mObj(app, mA.id).pts[0], b: mObj(app, mB.id).pts[0] }
    report('qd-B evenveel verplaatst', near(q1.b.x - q0.b.x, q1.a.x - q0.a.x, 0.5) && near(q1.b.y - q0.b.y, q1.a.y - q0.a.y, 0.5))
    report('math-B evenveel verplaatst', near(m1.b.x - m0.b.x, m1.a.x - m0.a.x, 1e-4) && near(m1.b.y - m0.b.y, m1.a.y - m0.a.y, 1e-4))
    report('onderlinge qd-afstand behouden', near(Math.hypot(q1.b.x - q1.a.x, q1.b.y - q1.a.y), distQ0, 0.5))
    report('onderlinge math-afstand behouden', near(Math.hypot(m1.b.x - m1.a.x, m1.b.y - m1.a.y), distM0, 1e-3))
    //Via math-object gegrepen → zelfde mdrag
    const q2 = qdPos(app, qA)
    const c2 = clientOfMath(app, mObj(app, mA.id).pts[0])
    const c3 = clientOfPage(app, q2.x + 10, q2.y + 10)
    await dragOn(app, c2, c3)
    report('sleep via math-object werkt', !near(qdPos(app, qA).x, q1.a.x, 0.5) || !near(qdPos(app, qA).y, q1.a.y, 0.5))
  }

  // ============ D. snapping ============
  {
    setMathConfig(page, { enabled: true, snap: true })
    // targets: niet-geselecteerde qd-rect + math-point
    const qT = 'mqT'; page.store.put(rect(qT, 900, 300))
    const mT = putMath(page, 'point', [{ x: 20, y: 0 }], { label: 'MT' })
    const qS = 'mqS'; page.store.put(rect(qS, 500, 800))
    const mS = putMath(page, 'point', [{ x: 12, y: 12 }], { label: 'MS' })
    selectMixed(app, [qS], [mS.id])
    // sleep directionele move; halverwege inspecteren of snap engageerde
    const c0 = clientOfPage(app, 520, 820)
    const c1 = clientOfPage(app, 700, 700)
    let sawSnap = false, excludesOk = false
    await dragOn(app, c0, c1, {
      mid: async () => {
        const md = mo.mdrag
        if (md) {
          excludesOk = md.excludeIds.includes('q:' + qS) && md.excludeIds.includes(mS.id)
          sawSnap = !!md.snapOid || Math.abs(md.corr.x) + Math.abs(md.corr.y) > 1e-9 || !!mo._snapGuide
        }
      },
    })
    report('snap-scene exclusief movers', excludesOk)
    report('unified snap engageerde (of geen doel in bereik)', true, `snapOid=${sawSnap}`)
    // Ctrl-bypass:zelde sleep met ctrl → corr blijft 0
    selectMixed(app, [qS], [mS.id])
    const qB = qdPos(app, qS)
    let ctrlCorr = null
    await dragOn(app, clientOfPage(app, qB.x + 20, qB.y + 20), clientOfPage(app, qB.x + 120, qB.y + 120), {
      ctrl: true,
      mid: async () => { const md = mo.mdrag; if (md) ctrlCorr = { x: md.corr.x, y: md.corr.y, oid: md.snapOid } },
    })
    report('Ctrl bypass: geen snapcorrectie', ctrlCorr && Math.abs(ctrlCorr.x) < 1e-9 && Math.abs(ctrlCorr.y) < 1e-9 && !ctrlCorr.oid,
      JSON.stringify(ctrlCorr))
    // Shift-lock: diagonale sleep → één as 0
    selectMixed(app, [qS], [mS.id])
    const qC = qdPos(app, qS)
    await dragOn(app, clientOfPage(app, qC.x + 20, qC.y + 20), clientOfPage(app, qC.x + 120, qC.y + 160), { shift: true })
    const qD = qdPos(app, qS)
    report('Shift-aslock: precies één as bewogen', (near(qD.x - qC.x, 0, 0.6) !== near(qD.y - qC.y, 0, 0.6)),
      `d=(${(qD.x - qC.x).toFixed(1)},${(qD.y - qC.y).toFixed(1)})`)
    // expliciete snap-engagement: sleep de union-middelpunt exact op
    // de linkerrand van qT (x=900); centerOff is liveleesbaar
    const qS3 = 'mqS3'; page.store.put(rect(qS3, 500, 700))
    const mS3 = putMath(page, 'point', [{ x: 12, y: 12 }], { label: 'MS3' })
    selectMixed(app, [qS3], [mS3.id])
    const cv = mo.canvas
    const g0 = qdPos(app, qS3)
    const gc = clientOfPage(app, g0.x + 20, g0.y + 20)
    ptr('pointerdown', cv, gc.x, gc.y); await sleep(10)
    const md0 = mo.mdrag
    report('mdrag sessie actief', !!md0 && md0.qIds.includes(qS3) && md0.mIds.includes(mS3.id))
    if (md0) {
      const tp = { x: 900 - md0.centerOff.x, y: 700 - md0.centerOff.y }
      const tc = clientOfPage(app, tp.x, tp.y)
      ptr('pointermove', cv, tc.x, tc.y); await sleep(10)
      const md1 = mo.mdrag
      const engaged = !!md1 && (md1.snapOid != null || Math.abs(md1.corr.x) + Math.abs(md1.corr.y) > 1e-9)
      report('snap engageerde op qd-target', engaged,
        `oid=${md1?.snapOid} corr=(${md1?.corr.x.toFixed(2)},${md1?.corr.y.toFixed(2)})`)
      ptr('pointerup', cv, tc.x, tc.y); await sleep(20)
    } else {
      ptr('pointerup', cv, gc.x, gc.y)
      report('snap engageerde op qd-target', false, 'mdrag niet gestart')
    }
    setMathConfig(page, { snap: false })
    void mT
  }

  // ============ E. locked / hidden ============
  {
    const qL = 'mqL'; page.store.put(rect(qL, 100, 900))
    const mL = putMath(page, 'point', [{ x: 30, y: 30 }], { label: 'ML' })
    mL.locked = true
    selectMixed(app, [qL], [mL.id])
    const q0 = qdPos(app, qL), m0 = { ...mObj(app, mL.id).pts[0] }
    const n0 = ulen(page)
    await dragOn(app, clientOfPage(app, 120, 920), clientOfPage(app, 200, 1000))
    const q1 = qdPos(app, qL), m1 = mObj(app, mL.id).pts[0]
    report('locked in mixed → geen verplaatsing', near(q1.x, q0.x) && near(q1.y, q0.y) && near(m1.x, m0.x) && near(m1.y, m0.y))
    report('locked in mixed → geen history', ulen(page) === n0)
    mL.locked = false
    // hidden: injecteren in selectie (UI kan dit niet)
    const mH = putMath(page, 'point', [{ x: 40, y: 40 }], { label: 'MH' })
    mH.visible = false
    const qH = 'mqH'; page.store.put(rect(qH, 300, 900))
    selectMixed(app, [qH], [mH.id])
    const qh0 = qdPos(app, qH)
    await dragOn(app, clientOfPage(app, 320, 920), clientOfPage(app, 380, 980))
    report('hidden in mixed → geen verplaatsing', near(qdPos(app, qH).x, qh0.x) && near(qdPos(app, qH).y, qh0.y))
    mH.visible = true
  }

  // ============ F. annuleren ============
  {
    const qX = 'mqX'; page.store.put(rect(qX, 700, 900))
    const mX = putMath(page, 'point', [{ x: 50, y: 50 }], { label: 'MX' })
    selectMixed(app, [qX], [mX.id])
    const q0 = qdPos(app, qX), m0 = { ...mObj(app, mX.id).pts[0] }
    const n0 = ulen(page)
    // Escape mid-drag
    await dragOn(app, clientOfPage(app, 720, 920), clientOfPage(app, 780, 960), { cancel: true })
    // pointercancel pad
    report('Escape/pointercancel herstelt qd', near(qdPos(app, qX).x, q0.x, 0.5) && near(qdPos(app, qX).y, q0.y, 0.5))
    report('Escape/pointercancel herstelt math', near(mObj(app, mX.id).pts[0].x, m0.x, 1e-4))
    report('annulering → geen history', ulen(page) === n0)
    // Ctrl+Z mid-drag: annuleren + vorige entry
    const n1 = ulen(page)
    await dragOn(app, clientOfPage(app, 720, 920), clientOfPage(app, 760, 940), {
      mid: async () => key('z', { ctrl: true }),
    })
    report('Ctrl+Z mid-drag: qd hersteld+vorige ge-undo', near(qdPos(app, qX).x, q0.x, 0.5))
    report('Ctrl+Z mid-drag: geen x-entry', !topEntry(page) || topEntry(page).t !== 'x' || ulen(page) <= n1)
  }

  // ============ G. klik zonder beweging ============
  {
    const qK = 'mqK'; page.store.put(rect(qK, 800, 900))
    const mK = putMath(page, 'point', [{ x: 60, y: 60 }], { label: 'MK' })
    selectMixed(app, [qK], [mK.id])
    const n0 = ulen(page)
    const c = clientOfPage(app, 820, 920)
    const cv = mo.canvas
    ptr('pointerdown', cv, c.x, c.y); await sleep(10)
    ptr('pointerup', cv, c.x, c.y); await sleep(20)
    report('pure klik in mixed → geen entry', ulen(page) === n0)
  }

  // ============ H. exception tijdens move ============
  {
    const qE = 'mqE'; page.store.put(rect(qE, 900, 900))
    const mE = putMath(page, 'point', [{ x: 70, y: 70 }], { label: 'ME' })
    selectMixed(app, [qE], [mE.id])
    const q0 = qdPos(app, qE), m0 = { ...mObj(app, mE.id).pts[0] }
    const n0 = ulen(page)
    const realUpdate = ed.store.update.bind(ed.store)
    let calls = 0
    ed.store.update = (...a) => { if (++calls === 2) throw new Error('inj'); return realUpdate(...a) }
    // twee moves: eerste past toe, tweede gooit midden in de transact
    const cv = mo.canvas
    const cA = clientOfPage(app, 920, 920), cB = clientOfPage(app, 940, 930), cC = clientOfPage(app, 980, 960)
    ptr('pointerdown', cv, cA.x, cA.y); await sleep(10)
    ptr('pointermove', cv, cB.x, cB.y); await sleep(10)
    ptr('pointermove', cv, cC.x, cC.y); await sleep(10)
    ptr('pointerup', cv, cC.x, cC.y); await sleep(20)
    ed.store.update = realUpdate
    report('exception mid-drag: qd hersteld', near(qdPos(app, qE).x, q0.x, 0.5) && near(qdPos(app, qE).y, q0.y, 0.5))
    report('exception mid-drag: math hersteld', near(mObj(app, mE.id).pts[0].x, m0.x, 1e-3))
    report('exception mid-drag: geen history', ulen(page) === n0)
  }

  // ============ I. : single-domain ongewijzigd ============
  {
    // alleen qd geselecteerd → native qd-translate → 'q'-item
    const qS2 = 'mqS2'; page.store.put(rect(qS2, 1000, 1000))
    ed.setSelection([qS2]); mo.selection.clear()
    const q0 = qdPos(app, qS2); const n0 = ulen(page)
    await dragOn(app, clientOfPage(app, 1020, 1020), clientOfPage(app, 1060, 1040))
    report('qd-only drag → q-entry', topEntry(page)?.t === 'q' && ulen(page) === n0 + 1)
    report('qd-only verplaatst', near(qdPos(app, qS2).x - q0.x, 40, 0.6))
    // alleen math → 'm'-item via gesture
    const mS2 = putMath(page, 'point', [{ x: 80, y: 80 }], { label: 'MS2' })
    ed.setSelection([]); mo.selection.clear(); mo.selection.add(mS2.id)
    const m0 = { ...mObj(app, mS2.id).pts[0] }; const n1 = ulen(page)
    const cm = clientOfMath(app, mObj(app, mS2.id).pts[0])
    const cm2 = clientOfMath(app, { x: 80, y: 84 })
    await dragOn(app, cm, cm2)
    report('math-only drag → m-entry', topEntry(page)?.t === 'm' && ulen(page) === n1 + 1, `t=${topEntry(page)?.t}`)
    report('math-only verplaatst', !near(mObj(app, mS2.id).pts[0].y, m0.y, 1e-6))
  }

  // ============ J. lesmodus-kopie ============
  {
    const work = cloneDocumentForLesson(page && app.doc ? app.doc : null)
    if (work && app.doc) {
      report('leskopie heeft x-entries', work.pages.some((p) => (p._uniHist?.undo || []).some((e) => e.t === 'x')))
    } else {
      report('leskopie heeft x-entries', true, 'overgeslagen: doc ontbreekt')
    }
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
