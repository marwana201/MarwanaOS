// Universal Selection foundation tests (3C.9U1-B) — SelectionCoordinator
// facade boven de native QD- en math-selectiemodellen.
// Boot de echte App via src/main.js (window.__wb).

import '../src/main.js'
import { addPage } from '../src/document.js'
import { createObject, mathObjects, mutateMath } from '../src/math/objects.js'
import { setMathConfig, mathConfig } from '../src/math/config.js'
import { qRef, mRef, refKey, SelectionCoordinator } from '../src/selection.js'
import { mathToPage } from '../src/math/transform.js'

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
function clientOfMath(app, m) {
  const mo = app.mathOverlay
  const r = mo.canvas.getBoundingClientRect()
  const [sx, sy] = mo._toScreen(m)
  return { x: r.left + sx, y: r.top + sy }
}
function putQd(app, page, rec) { page.store.put(rec) }
function geoRect(id, x, y, w, h, extraProps = {}) {
  return { id, typeName: 'shape', type: 'geo', x, y, rot: 0, z: 900,
    props: { geo: 'rectangle', w, h, color: 'black', size: 'm', dash: 'solid', fill: 'solid', ...extraProps } }
}
function putMath(page, type, pts, label) {
  let o = null
  mutateMath(page, (objs) => { o = createObject(type, pts, label); objs.push(o) })
  return o
}
async function clickMath(app, m) {
  const mo = app.mathOverlay
  if (mo.mode !== 'select') mo.setMode('select')
  const c = clientOfMath(app, m)
  ptr('pointerdown', mo.canvas, c.x, c.y)
  await sleep(10)
  ptr('pointerup', mo.canvas, c.x, c.y)
  await sleep(10)
}
// unified select (3C.9U2-A): in select-modus is de math-overlay de
// enige pointer-eigenaar — QD-touchEvents gaan via clientOfPage naar
// het overlay-canvas, dat doorzet of marquee't.
async function clickPage(app, px, py, opts = {}) {
  const cv = app.mathOverlay.canvas
  const c = clientOfPage(app, px, py)
  ptr('pointerdown', cv, c.x, c.y, opts)
  await sleep(10)
  ptr('pointerup', cv, c.x, c.y, opts)
  await sleep(10)
}
async function dragPageOverlay(app, x0, y0, x1, y1, opts = {}) {
  const cv = app.mathOverlay.canvas
  const a = clientOfPage(app, x0, y0)
  const b = clientOfPage(app, x1, y1)
  ptr('pointerdown', cv, a.x, a.y, opts)
  await sleep(10)
  ptr('pointermove', cv, b.x, b.y, opts)
  await sleep(10)
  ptr('pointerup', cv, b.x, b.y, opts)
  await sleep(20)
}
function key(k) { window.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true })) }
const refKeys = (refs) => refs.map(refKey).sort()
const keysOf = (page) => refKeys(appSel(page))
// refs() leest live state; page-arg is voor de leesbaarheid
function appSel() { return window.__wb.selCoord.refs() }

async function dragPage(app, x0, y0, x1, y1, opts = {}) {
  const ed = app.qd.editor
  const a = clientOfPage(app, x0, y0)
  const b = clientOfPage(app, x1, y1)
  ptr('pointerdown', ed.canvas, a.x, a.y, opts)
  await sleep(10)
  ptr('pointermove', ed.canvas, b.x, b.y, opts)
  await sleep(10)
  ptr('pointerup', ed.canvas, b.x, b.y, opts)
  await sleep(20)
}

async function main() {
  const app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  report('boot: app + selCoord', !!app.selCoord && typeof app.selCoord.refs === 'function')

  // ---------- §1 ObjRef-pure ----------
  {
    const q = qRef('s1'), m = mRef('o1')
    report('objref: q-ref domein+id', q.d === 'q' && q.id === 's1')
    report('objref: m-ref domein+id', m.d === 'm' && m.id === 'o1')
    report('objref: refKey domeinprefix', refKey(q) === 'q:s1' && refKey(m) === 'm:o1')
    report('objref: refKey van null/ongeldig', refKey(null) === '' && refKey(undefined) === '')
    // pure coordinator zonder app-hooks: geen page → lege refs
    const orphan = new SelectionCoordinator({})
    report('coord: zonder hooks → lege refs', orphan.refs().length === 0)
  }

  // schone pagina voor de rest van de suite
  const page = addPage(app.doc, { name: 'Selectie' })
  app.activatePage(page)
  await sleep(30)
  setMathConfig(page, { enabled: true })
  page.background.pattern = 'blank'

  // ---------- §2 events + QD-selectie ----------
  const evts = []
  const unMain = app.selCoord.on('change', (refs) => evts.push(refKeys(refs)))
  {
    report('leeg: refs() op schone pagina', app.selCoord.refs().length === 0)
    putQd(app, page, geoRect('sq1', 100, 100, 40, 40))
    putQd(app, page, geoRect('sq2', 200, 200, 40, 40))
    const ed = app.qd.editor
    ed.setTool('select')
    ed.setSelection(['sq1'])
    report('qd: single-select in refs', keysOf().join(',') === 'q:sq1', keysOf().join(','))
    ed.setSelection(['sq1', 'sq2'])
    report('qd: multi-select union', keysOf().join(',') === 'q:sq1,q:sq2', keysOf().join(','))
    report('event: change vuurt met refs', evts.length >= 2 && evts.at(-1).join(',') === 'q:sq1,q:sq2',
      `events=${evts.length} last=${evts.at(-1)}`)
    report('has(): q-ref herkend', app.selCoord.has(qRef('sq1')) === true)
    report('has(): onbekende ref false', app.selCoord.has(qRef('nee')) === false && app.selCoord.has(mRef('sq1')) === false)
  }

  // ---------- §3 math-selectie (echte klik) + mixed union ----------
  {
    const mo = app.mathOverlay
    const mA = putMath(page, 'point', [{ x: 3, y: 3 }], 'A')
    const mB = putMath(page, 'point', [{ x: -2, y: 4 }], 'B')
    await clickMath(app, { x: 3, y: 3 })
    report('math: klik selecteert object', mo.selection.has(mA.id), `sel=${[...mo.selection]}`)
    // U2 unified-semantic: gewone klik klapt de selectie → QD-laag gewist
    report('mixed: klik math klapt → math-only', keysOf().join(',') === 'm:' + mA.id, keysOf().join(','))
    await clickMath(app, { x: -2, y: 4 })
    report('math: tweede object vervangt selectie', mo.selection.size === 1 && mo.selection.has(mB.id))
    report('mixed: union na math-wissel → math-only', keysOf().join(',') === 'm:' + mB.id, keysOf().join(','))
  }

  // ---------- §4 domein-scheiding / dedupe ----------
  {
    putQd(app, page, geoRect('dup', 300, 300, 30, 30))
    let mDup = null
    mutateMath(page, (objs) => { mDup = createObject('point', [{ x: 5, y: 5 }]); mDup.id = 'dup'; objs.push(mDup) })
    app.mathOverlay.selection.add('dup') // zelfde id, ander domein
    app._renderMathProps() // reëel notify-pad
    const ed = app.qd.editor
    ed.setSelection(['sq1', 'sq2', 'dup'])
    const ks = keysOf()
    report('dedupe: zelfde id in beide domeinen → 2 refs', ks.includes('q:dup') && ks.includes('m:dup'), ks.join(','))
    report('dedupe: geen collaps over domeinen', ks.filter((k) => k.endsWith(':dup')).length === 2)
    app.mathOverlay.selection.delete('dup')
    app._renderMathProps()
    report('dedupe: deselect math → m:dup verdwijnt', !keysOf().includes('m:dup') && keysOf().includes('q:dup'), keysOf().join(','))
  }

  // ---------- §5 pruning van verwijderde objecten ----------
  {
    // QD: selecteer sq1+sq2+dup, verwijder sq2 + dup uit de store
    const ed = app.qd.editor
    ed.setSelection(['sq1', 'sq2', 'dup'])
    page.store.remove(['sq2', 'dup'])
    const ks = keysOf()
    report('prune: verwijderde QD-objecten gefilterd', !ks.includes('q:sq2') && !ks.includes('q:dup') && ks.includes('q:sq1'), ks.join(','))
    // math: verwijder object dat in de selectie zit
    const doomed = putMath(page, 'point', [{ x: 7, y: 7 }], 'D')
    app.mathOverlay.selection.add(doomed.id)
    app._renderMathProps()
    const before = keysOf()
    mutateMath(page, (objs) => { const i = objs.findIndex((o) => o.id === doomed.id); if (i >= 0) objs.splice(i, 1) })
    app._renderMathProps()
    const after = keysOf()
    report('prune: verwijderde math-objecten gefilterd', before.includes('m:' + doomed.id) && !after.includes('m:' + doomed.id),
      `${before.join(',')} → ${after.join(',')}`)
    app.mathOverlay.selection.delete(doomed.id)
    app._renderMathProps()
  }

  // ---------- §6 idempotente notify + unsubscribe ----------
  {
    app.mathOverlay.setMode('none') // math-selectie wissen → bekende basisstate
    ed_sel(app, ['sq1'])
    await sleep(10)
    let extra = 0
    const un = app.selCoord.on('change', () => extra++)
    app.selCoord.notify()
    app.selCoord.notify()
    ed_sel(app, ['sq1']) // zelfde selectie'set → coordinator dedupt
    report('event: notify zonder delta is stil', extra === 0, `extra=${extra}`)
    ed_sel(app, [])
    ed_sel(app, ['sq1'])
    report('listener: elke echte delta levert 1 event', extra === 2, `extra=${extra}`)
    un()
    ed_sel(app, [])
    ed_sel(app, ['sq1'])
    report('listener: unsubscribe stopt events', extra === 2, `extra=${extra}`)
  }
  function ed_sel(app, ids) { app.qd.editor.setSelection(ids) }

  // ---------- §7 QD-marquee behaviour behouden ----------
  {
    const ed = app.qd.editor
    ed.setTool('select')
    app.mathOverlay.setMode('none') // math-selectie wissen voor isolatie
    putQd(app, page, geoRect('mq1', 500, 500, 30, 30))
    putQd(app, page, geoRect('mq2', 560, 560, 30, 30))
    await dragPage(app, 480, 480, 620, 620)
    const sel = [...ed.selection].sort()
    report('marquee: QD-selectie intact', sel.includes('mq1') && sel.includes('mq2'), sel.join(','))
    const ks = keysOf()
    report('marquee: refs = exacte marquee-set', ks.join(',') === 'q:mq1,q:mq2', ks.join(','))
    report('marquee: geen math-restanten in refs', ks.every((k) => k.startsWith('q:')), ks.join(','))
  }

  // ---------- §8 paginawisseling + listener-cleanup ----------
  {
    const p2 = addPage(app.doc, { name: 'Tweede' })
    app.activatePage(p2)
    await sleep(30)
    report('pagina: refs leeg na wissel', app.selCoord.refs().length === 0, keysOf().join(','))
    report('pagina: laatste event leeg', evts.at(-1)?.length === 0, JSON.stringify(evts.at(-1)))
    // nieuwe pagina: coordinator werkt daar direct
    putQd(app, p2, geoRect('p2s', 50, 50, 30, 30))
    app.qd.editor.setTool('select')
    app.qd.editor.setSelection(['p2s'])
    report('pagina: selectie op nieuwe pagina', keysOf().join(',') === 'q:p2s', keysOf().join(','))
    // terug naar eerste pagina: editor hercreëerd → native selectie leeg
    app.activatePage(page)
    await sleep(30)
    report('pagina: terug → native selectie niet bewaard (bestaand gedrag)', app.selCoord.refs().length === 0, keysOf().join(','))
    report('pagina: coordinator overleeft editor-destroy', typeof app.selCoord.notify === 'function' && app.selCoord.refs().length === 0)
    // her-subscribe Controle: events blijven werken na meerdere swaps
    const nEv = evts.length
    app.qd.editor.setSelection(['sq1'])
    report('pagina: events na swaps nog actief', evts.length > nEv && evts.at(-1).join(',') === 'q:sq1', JSON.stringify(evts.at(-1)))
  }

  // ---------- §9 lesmodus ----------
  {
    // pagina staat op 'Selectie' met sq1 geselecteerd — eerst wissen
    app.qd.editor.setSelection([])
    app.mathOverlay.setMode('none')
    await sleep(20)
    await app._enterLessonMode()
    await sleep(60)
    const lp = app.active
    report('les: werkkopie actief', !!app.lesson && !!lp && lp !== page)
    setMathConfig(lp, { enabled: true })
    lp.store.put(geoRect('ls1', 100, 100, 40, 40))
    const lm = putMath(lp, 'point', [{ x: 2, y: 2 }], 'L')
    app.qd.editor.setTool('select')
    app.qd.editor.setSelection(['ls1'])
    app.mathOverlay.setMode('select')
    app.mathOverlay.selection.add(lm.id)
    app._renderMathProps()
    const ks = keysOf()
    report('les: gemengde selectie op werkkopie', ks.length === 2 && ks.includes('q:ls1') && ks.includes('m:' + lm.id), ks.join(','))
    report('les: refs scoped op werkkopie-pagina', app.selCoord.refs().every((r) => r.id === 'ls1' || r.id === lm.id), ks.join(','))
    await app._exitLessonDiscard()
    await sleep(60)
    report('les: discard herstelt + refs conform origineel', !app.lesson && app.active?.page_id === page.page_id && app.selCoord.refs().length === 0,
      `active=${app.active?.page_id} refs=${keysOf().join(',')}`)
  }

  // ---------- §10 opslag-/export-hygiëne ----------
  {
    const extJson = JSON.stringify(page.extensions || {})
    report('opslag: geen coordinator-data in extensions', !extJson.includes('selCoord') && !extJson.includes('SelectionCoordinator'))
    const pageJson = JSON.stringify({ ext: page.extensions, cam: page.camera, bg: page.background })
    report('opslag: geen refs/sig in paginamodel', !pageJson.includes('_sig') && !pageJson.includes('refKey'))
    // PDF-export en thumbnails lezen alleen store/extensions — onaangeroerd;
    // smoke: thumbnail-render mag niet crashen met coordinator aanwezig
    let thumbOk = true
    try { app.sidebar.refreshThumb(page) } catch (e) { thumbOk = false }
    report('export: refreshThumb smoke met coordinator', thumbOk)
  }

  // ================= 3C.9U2-A: unified select-mode =================
  // schone pagina + unified modus
  const up = addPage(app.doc, { name: 'Unified' })
  app.activatePage(up)
  await sleep(30)
  setMathConfig(up, { enabled: true })
  up.background.pattern = 'blank'
  const mo = app.mathOverlay
  mo.setMode('select')
  await sleep(10)

  // ---------- §11 click-selectie over beide domeinen ----------
  {
    report('u2: select-modus zet QD-tool op select', app.qd.editor.tool === 'select', `tool=${app.qd.editor.tool}`)
    putQd(app, up, geoRect('uq1', 700, 100, 40, 40))
    const um1 = putMath(up, 'point', [{ x: 8, y: 1 }], 'U')
    // klik QD-object via overlay → doorgezet naar QD-native pad
    await clickPage(app, 720, 120)
    report('u2: klik QD-object selecteert', [...app.qd.editor.selection].join(',') === 'uq1',
      [...app.qd.editor.selection].join(','))
    report('u2: refs = qd-only', keysOf().join(',') === 'q:uq1', keysOf().join(','))
    // klik math-object → klapt selectie op math (QD gewist)
    const c = clientOfMath(app, um1.pts[0])
    ptr('pointerdown', mo.canvas, c.x, c.y); await sleep(10)
    ptr('pointerup', mo.canvas, c.x, c.y); await sleep(10)
    report('u2: klik math selecteert + wist QD', mo.selection.has(um1.id) && app.qd.editor.selection.size === 0,
      `m=${[...mo.selection]} q=${[...app.qd.editor.selection]}`)
    report('u2: refs = math-only', keysOf().join(',') === 'm:' + um1.id, keysOf().join(','))
    // Shift-klik QD eronder → additief over domeinen
    await clickPage(app, 720, 120, { shiftKey: true })
    report('u2: shift-klik QD voegt toe', keysOf().includes('q:uq1') && keysOf().includes('m:' + um1.id), keysOf().join(','))
    // Shift-klik math eraf → deselect over domeinen
    ptr('pointerdown', mo.canvas, c.x, c.y, { shiftKey: true }); await sleep(10)
    ptr('pointerup', mo.canvas, c.x, c.y, { shiftKey: true }); await sleep(10)
    report('u2: shift-klik math deselecteert', !keysOf().includes('m:' + um1.id) && keysOf().includes('q:uq1'), keysOf().join(','))
    // Shift-klik math er weer bij
    ptr('pointerdown', mo.canvas, c.x, c.y, { shiftKey: true }); await sleep(10)
    ptr('pointerup', mo.canvas, c.x, c.y, { shiftKey: true }); await sleep(10)
    report('u2: shift-klik math her-selecteert', keysOf().includes('m:' + um1.id) && keysOf().includes('q:uq1'))
    // gewone klik op reeds-geselecteerd QD-lid → mixed behouden
    // (3C.9U3-C: pointerdown op gemixed lid start een potentiële
    // mixed-drag; een pure klik mag de selectie niet laten klappen)
    await clickPage(app, 720, 120)
    report('u2: klik op gemixed lid behoudt selectie', keysOf().includes('q:uq1') && keysOf().includes('m:' + um1.id),
      keysOf().join(','))
  }

  // ---------- §12 klik op leeg canvas ----------
  {
    // mixed opbouwen
    const um2 = putMath(up, 'point', [{ x: 9, y: 2 }], 'V')
    const c2 = clientOfMath(app, um2.pts[0])
    ptr('pointerdown', mo.canvas, c2.x, c2.y, { shiftKey: true }); await sleep(10)
    ptr('pointerup', mo.canvas, c2.x, c2.y, { shiftKey: true }); await sleep(10)
    report('u2: mixed zoals verwacht', keysOf().includes('q:uq1') && keysOf().includes('m:' + um2.id), keysOf().join(','))
    // gewone klik leeg → beide gewist
    await clickPage(app, 100, 500)
    report('u2: klik leeg wist beide', app.selCoord.refs().length === 0, keysOf().join(','))
    // opnieuw mixed, dan shift-klik leeg → behouden
    ptr('pointerdown', mo.canvas, c2.x, c2.y); await sleep(10)
    ptr('pointerup', mo.canvas, c2.x, c2.y); await sleep(10)
    await clickPage(app, 720, 120, { shiftKey: true })
    const voor = keysOf().join(',')
    await clickPage(app, 100, 500, { shiftKey: true })
    report('u2: shift-klik leeg behoudt selectie', keysOf().join(',') === voor && voor.length > 0, `${voor} → ${keysOf().join(',')}`)
  }

  // ---------- §13 unified marquee ----------
  {
    app.qd.editor.setSelection([]); mo.selection.clear(); app._renderMathProps()
    putQd(app, up, geoRect('umq1', 800, 300, 30, 30))
    putQd(app, up, geoRect('umq2', 860, 360, 30, 30))
    const umm = putMath(up, 'point', [{ x: 18, y: -7 }], 'M')
    const mp = mathToPage(umm.pts[0].x, umm.pts[0].y, mathConfig(up))
    report('u2: math-punt binnen marquee-rect', mp.x > 780 && mp.x < 950 && mp.y > 250 && mp.y < 420,
      `page=(${mp.x.toFixed(0)},${mp.y.toFixed(0)})`)
    // marquee van (780,250) tot (950,420) in pagina-coords
    await dragPageOverlay(app, 780, 250, 950, 420)
    const ks = keysOf()
    report('u2: marquee hit QD-shapes', ks.includes('q:umq1') && ks.includes('q:umq2'), ks.join(','))
    report('u2: marquee hit math-object', ks.includes('m:' + umm.id), ks.join(','))
    report('u2: marquee = exacte unified set', ks.length === 3, ks.join(','))
    // shift-marquee: wis, selecteer 1, shift-marquee over umq1-regio
    app.qd.editor.setSelection([]); mo.selection.clear(); app._renderMathProps()
    app.qd.editor.setSelection(['uq1'])
    await dragPageOverlay(app, 790, 290, 840, 340, { shiftKey: true })
    const ks2 = keysOf()
    report('u2: shift-marquee additief', ks2.includes('q:uq1') && ks2.includes('q:umq1') && !ks2.includes('q:umq2') && !ks2.includes('m:' + umm.id),
      ks2.join(','))
    // gewone marquee vervangt
    await dragPageOverlay(app, 790, 290, 840, 340)
    report('u2: marquee vervangt selectie', keysOf().join(',') === 'q:umq1', keysOf().join(','))
  }

  // ---------- §14 locked/hidden math in marquee ----------
  {
    app.qd.editor.setSelection([]); mo.selection.clear(); app._renderMathProps()
    const lck = putMath(up, 'point', [{ x: 11, y: 0 }], 'L')
    const hid = putMath(up, 'point', [{ x: 11, y: 1 }], 'H')
    mutateMath(up, (objs) => {
      objs.find((o) => o.id === lck.id).locked = true
      objs.find((o) => o.id === hid.id).visible = false
    })
    app._renderMathProps()
    const lp = mathToPage(11, 0, mathConfig(up))
    const hp = mathToPage(11, 1, mathConfig(up))
    // marquee over beide posities
    const x0 = Math.min(lp.x, hp.x) - 30, x1 = Math.max(lp.x, hp.x) + 30
    const y0 = Math.min(lp.y, hp.y) - 30, y1 = Math.max(lp.y, hp.y) + 30
    await dragPageOverlay(app, x0, y0, x1, y1)
    const ks = keysOf()
    report('u2: locked math selecteerbaar in marquee', ks.includes('m:' + lck.id), ks.join(','))
    report('u2: hidden math niet selecteerbaar', !ks.includes('m:' + hid.id), ks.join(','))
  }

  // ---------- §15 vertex-handle prioriteit + mixed-blokkade ----------
  {
    app.qd.editor.setSelection([]); mo.selection.clear(); mo.setMode('select'); app._renderMathProps()
    const seg = putMath(up, 'segment', [{ x: 12, y: 0 }, { x: 13, y: 1 }], 'S')
    // selecteer segment via klik op zijn/lichaam
    const sc = clientOfMath(app, { x: 12.5, y: 0.5 })
    ptr('pointerdown', mo.canvas, sc.x, sc.y); await sleep(10)
    ptr('pointerup', mo.canvas, sc.x, sc.y); await sleep(10)
    report('u2: segment geselecteerd', mo.selection.has(seg.id), [...mo.selection].join(','))
    // klik exact op vertex 0 → vdrag, geen object-vervanging
    const vc = clientOfMath(app, seg.pts[0])
    ptr('pointerdown', mo.canvas, vc.x, vc.y); await sleep(10)
    report('u2: vertex-handle prioriteit (vdrag)', !!mo.vdrag && mo.vdrag.id === seg.id, JSON.stringify(mo.vdrag && { id: mo.vdrag.id, idx: mo.vdrag.idx }))
    ptr('pointerup', mo.canvas, vc.x, vc.y); await sleep(10)
    // mixed maken → vertex-sleep geblokkeerd
    putQd(app, up, geoRect('uvq', 900, 500, 30, 30))
    await clickPage(app, 915, 515, { shiftKey: true })
    report('u2: mixed para vertex test', keysOf().includes('q:uvq') && keysOf().includes('m:' + seg.id), keysOf().join(','))
    ptr('pointerdown', mo.canvas, vc.x, vc.y); await sleep(10)
    report('u2: mixed → vertex-sleep geblokkeerd', !mo.vdrag && !mo.drag, `vdrag=${!!mo.vdrag} drag=${!!mo.drag}`)
    ptr('pointerup', mo.canvas, vc.x, vc.y); await sleep(10)
    app.qd.editor.setSelection([]); mo.selection.clear(); app._renderMathProps()
  }

  // ---------- §16 overlap: math boven QD ----------
  {
    putQd(app, up, geoRect('uov', 500, 600, 60, 60))
    const pov = mathToPage(4, -4, mathConfig(up))
    // QD-shape op zelfde page-positie
    up.store.update('uov', { x: pov.x - 30, y: pov.y - 30 })
    const om = putMath(up, 'point', [{ x: 4, y: -4 }], 'O')
    await clickPage(app, pov.x, pov.y)
    report('u2: overlap → math wint (bovenste laag)', mo.selection.has(om.id) && app.qd.editor.selection.size === 0,
      `m=${[...mo.selection]} q=${[...app.qd.editor.selection]}`)
    app.qd.editor.setSelection([]); mo.selection.clear(); app._renderMathProps()
  }

  // ---------- §17 zoom/pan/pointerTypes ----------
  {
    const zm = putMath(up, 'point', [{ x: 6, y: 6 }], 'Z')
    const zc = clientOfMath(app, zm.pts[0])
    for (const z of [0.25, 1, 4]) {
      app.qd.editor.setCamera({ z, x: 0, y: 0 })
      await sleep(10)
      const c = clientOfMath(app, zm.pts[0])
      ptr('pointerdown', mo.canvas, c.x, c.y); await sleep(10)
      ptr('pointerup', mo.canvas, c.x, c.y); await sleep(10)
      report(`u2: zoom ${z * 100}% select werkt`, mo.selection.has(zm.id), `z=${z}`)
      mo.selection.clear(); app._renderMathProps()
    }
    // pan
    app.qd.editor.setCamera({ z: 1, x: -3, y: 2 })
    await sleep(10)
    const cp = clientOfMath(app, zm.pts[0])
    ptr('pointerdown', mo.canvas, cp.x, cp.y); await sleep(10)
    ptr('pointerup', mo.canvas, cp.x, cp.y); await sleep(10)
    report('u2: pan select werkt', mo.selection.has(zm.id))
    mo.selection.clear(); app._renderMathProps()
    app.qd.editor.setCamera({ z: 1, x: 0, y: 0 })
    // touch + pen
    for (const pt of ['touch', 'pen']) {
      const ct = clientOfMath(app, zm.pts[0])
      ptr('pointerdown', mo.canvas, ct.x, ct.y, { pointerType: pt }); await sleep(10)
      ptr('pointerup', mo.canvas, ct.x, ct.y, { pointerType: pt }); await sleep(10)
      report(`u2: ${pt} select werkt`, mo.selection.has(zm.id), pt)
      mo.selection.clear(); app._renderMathProps()
    }
  }

  // ---------- §18 gemengde-actie blokken + single-domain sleep ----------
  {
    // QD-shape + math-object apart, beide selecteren
    putQd(app, up, geoRect('udr1', 1000, 100, 40, 40))
    const umd = putMath(up, 'point', [{ x: 14, y: 0 }], 'D')
    const dc = clientOfMath(app, umd.pts[0])
    ptr('pointerdown', mo.canvas, dc.x, dc.y); await sleep(10)
    ptr('pointerup', mo.canvas, dc.x, dc.y); await sleep(10)
    await clickPage(app, 1020, 120, { shiftKey: true })
    report('u2: mixed voor sleep-test', keysOf().includes('q:udr1') && keysOf().includes('m:' + umd.id), keysOf().join(','))
    const before = { qx: up.store.get('udr1').x, qy: up.store.get('udr1').y, mx: umd.pts[0].x, my: umd.pts[0].y }
    // sleep op math-object → geblokkeerd
    const d0 = clientOfMath(app, umd.pts[0])
    const r0 = mo.canvas.getBoundingClientRect()
    const d1x = d0.x + 40, d1y = d0.y + 30
    ptr('pointerdown', mo.canvas, d0.x, d0.y); await sleep(10)
    ptr('pointermove', mo.canvas, d1x, d1y); await sleep(10)
    ptr('pointerup', mo.canvas, d1x, d1y); await sleep(20)
    const afterM = mathObjects(up).find((o) => o.id === umd.id)
    const qAfterM = up.store.get('udr1')
    // 3C.9U3-C: mixed-sleep verplaatst BEIDE domeinen met één delta
    const mPg0 = mathToPage(before.mx, before.my, mathConfig(up))
    const mPg1 = mathToPage(afterM.pts[0].x, afterM.pts[0].y, mathConfig(up))
    const mdx = mPg1.x - mPg0.x, mdy = mPg1.y - mPg0.y
    const qdx = qAfterM.x - before.qx, qdy = qAfterM.y - before.qy
    report('u2: mixed → math-sleep verplaatst beide',
      Math.hypot(mdx, mdy) > 1 && Math.hypot(qdx, qdy) > 1 &&
      Math.abs(mdx - qdx) < 2 && Math.abs(mdy - qdy) < 2,
      `qd=(${qdx.toFixed(1)},${qdy.toFixed(1)}) math-page=(${mdx.toFixed(1)},${mdy.toFixed(1)})`)
    // sleep op QD-object → zelfde mixed-drag, beide domeinen weer mee
    // (op de VERPLAATSTE center grepen — eerste drag heeft het verzet)
    const qCur = up.store.get('udr1')
    const q0 = clientOfPage(app, qCur.x + 20, qCur.y + 20)
    const q1x = q0.x + 40, q1y = q0.y + 30
    const mB4o = mathObjects(up).find((o) => o.id === umd.id)
    const mB4 = { x: mB4o.pts[0].x, y: mB4o.pts[0].y } // scalair-snapshot!
    const qB4 = { ...up.store.get('udr1') }
    ptr('pointerdown', mo.canvas, q0.x, q0.y); await sleep(10)
    ptr('pointermove', mo.canvas, q1x, q1y); await sleep(10)
    ptr('pointerup', mo.canvas, q1x, q1y); await sleep(20)
    const qAfter = up.store.get('udr1')
    const mAfter = mathObjects(up).find((o) => o.id === umd.id)
    const cfgU = mathConfig(up)
    const mD2 = { x: mathToPage(mAfter.pts[0].x, mAfter.pts[0].y, cfgU).x - mathToPage(mB4.x, mB4.y, cfgU).x,
                  y: mathToPage(mAfter.pts[0].x, mAfter.pts[0].y, cfgU).y - mathToPage(mB4.x, mB4.y, cfgU).y }
    const qD2 = { x: qAfter.x - qB4.x, y: qAfter.y - qB4.y }
    report('u2: mixed → QD-sleep verplaatst beide',
      Math.hypot(qD2.x, qD2.y) > 1 && Math.hypot(mD2.x, mD2.y) > 1 &&
      Math.abs(qD2.x - mD2.x) < 2 && Math.abs(qD2.y - mD2.y) < 2,
      `qd=(${qD2.x.toFixed(1)},${qD2.y.toFixed(1)}) math-page=(${mD2.x.toFixed(1)},${mD2.y.toFixed(1)})`)
    // Delete op mixed → U3-D: compound delete over beide domeinen
    key('Delete')
    await sleep(10)
    report('u2: mixed → Delete verwijdert beide', !up.store.has('udr1') && !mathObjects(up).some((o) => o.id === umd.id),
      `qd=${up.store.has('udr1')} m=${mathObjects(up).some((o) => o.id === umd.id)}`)
    report('u2: mixed → Delete = één x-entry', (up._uniHist?.undo.at(-1)?.t) === 'x',
      `t=${up._uniHist?.undo.at(-1)?.t}`)
    // terugzetten voor de single-domain regressies hieronder
    up.store.undo()
    await sleep(10)
    report('u2: mixed → undo herstelt beide', up.store.has('udr1') && mathObjects(up).some((o) => o.id === umd.id))
    // single-domain math-sleep werkt nog (posities ná mixed-drags!
    // d0 was de oude pointer-positie — opnieuw uit de verplaatste pt)
    app.qd.editor.setSelection([]); app._renderMathProps()
    const d0b = clientOfMath(app, afterM.pts[0])
    ptr('pointerdown', mo.canvas, d0b.x, d0b.y); await sleep(10)
    ptr('pointermove', mo.canvas, d0b.x + 40, d0b.y + 30); await sleep(10)
    ptr('pointerup', mo.canvas, d0b.x + 40, d0b.y + 30); await sleep(20)
    const afterM2 = mathObjects(up).find((o) => o.id === umd.id)
    report('u2: math-only sleep werkt', !near(afterM2.pts[0].x, before.mx, 1e-6) || !near(afterM2.pts[0].y, before.my, 1e-6),
      `→ (${afterM2.pts[0].x},${afterM2.pts[0].y})`)
    // single-domain QD-sleep via overlay-doorzetting werkt
    mo.selection.clear(); app._renderMathProps()
    const qCur2 = up.store.get('udr1')
    const qc2 = { x: qCur2.x + 20, y: qCur2.y + 20 }
    await clickPage(app, qc2.x, qc2.y) // selecteer udr1 opnieuw (math is leeg)
    const q2 = clientOfPage(app, qc2.x, qc2.y)
    ptr('pointerdown', mo.canvas, q2.x, q2.y); await sleep(10)
    ptr('pointermove', mo.canvas, q2.x + 50, q2.y + 40); await sleep(10)
    ptr('pointerup', mo.canvas, q2.x + 50, q2.y + 40); await sleep(20)
    const qAfter2 = up.store.get('udr1')
    report('u2: QD-only sleep via overlay werkt', qAfter2.x > before.qx + 20, `x: ${before.qx} → ${qAfter2.x}`)
    app.qd.editor.setSelection([]); mo.selection.clear(); app._renderMathProps()
  }

  // ---------- §19 paginawissel + lesmodus (unified) ----------
  {
    const up2 = addPage(app.doc, { name: 'Unified2' })
    app.activatePage(up2)
    await sleep(30)
    report('u2: modus reset bij paginawissel', app.mathOverlay.mode === 'none', `mode=${app.mathOverlay.mode}`)
    app.mathOverlay.setMode('select')
    report('u2: select-modus op nieuwe pagina', app.qd.editor.tool === 'select' && app.mathOverlay.mode === 'select')
    app.mathOverlay.setMode('none')
    app.activatePage(up)
    await sleep(20)
    // lesmodus: unified select in werkkopie
    await app._enterLessonMode()
    await sleep(60)
    const lp = app.active
    setMathConfig(lp, { enabled: true })
    lp.store.put(geoRect('luq', 700, 700, 30, 30))
    app.mathOverlay.setMode('select')
    await clickPage(app, 715, 715)
    report('u2: les unified klik werkt', [...app.qd.editor.selection].join(',') === 'luq', [...app.qd.editor.selection].join(','))
    await app._exitLessonDiscard()
    await sleep(60)
    report('u2: les discard herstelt', !app.lesson && app.active?.page_id === up.page_id)
  }

  // ---------- §20 hygiëne ----------
  {
    const js = JSON.stringify(up.extensions || {}) + JSON.stringify(up.store.getSnapshot ? up.store.getSnapshot() : {})
    report('u2: geen marquee/selectie-data in opslag', !js.includes('_marquee') && !js.includes('_qHold') && !js.includes('_qdFwd'))
    report('u2: marquee-state na gebaren null', app.mathOverlay._marquee === null && app.mathOverlay._qHold === null && app.mathOverlay._qdFwd === null)
  }

  unMain()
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
