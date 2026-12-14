// WP-WHITEBOARD-UX-01: regressietests voor het board-contextmenu
// (contextmenu.js + main.js-wiring) en het clipboard-paste pad
// (quickdraw editor._paste: files én items).
// Deel A boot de echte App (window.__wb); deel B test de Editor
// standalone voor clipboard-edge-cases.
import '../src/main.js'
import { createObject, mathObjects } from '../src/math/index.js'
import { pageBounds } from '../../quickdraw/packages/core/src/index.js'
import { Editor } from '../../quickdraw/packages/core/src/editor.js'

const results = document.getElementById('results')
const summary = document.getElementById('summary')
let passed = 0, failed = 0
function report(name, ok, detail = '') {
  const d = document.createElement('div')
  d.className = ok ? 'pass' : 'fail'
  d.textContent = (ok ? 'PASS ' : 'FAIL ') + name + (detail ? '  — ' + detail : '')
  results.appendChild(d)
  if (ok) passed++; else failed++
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
async function waitApp() {
  for (let i = 0; i < 200 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

const ctxAt = (x, y, opts = {}) =>
  new MouseEvent('contextmenu', { clientX: x, clientY: y, bubbles: true, cancelable: true, button: 2, ...opts })
const ctxMenuEl = () => document.querySelector('.wb-ctx')
const ctxItems = () => [...document.querySelectorAll('.wb-ctx-item')]
const ctxLabels = () => ctxItems().map((b) => b.textContent.trim())
const closeCtx = () => window.__wb?.ctxMenu?.close()

function clientForPagePoint(ed, boardEl, px, py) {
  const s = ed.pageToScreen(px, py)
  const r = boardEl.getBoundingClientRect()
  return { x: r.left + s.x, y: r.top + s.y }
}

async function makePngFile(name = 'px.png', color = '#3366ff') {
  const c = document.createElement('canvas'); c.width = 8; c.height = 8
  const x = c.getContext('2d'); x.fillStyle = color; x.fillRect(0, 0, 8, 8)
  const blob = await new Promise((res) => c.toBlob(res, 'image/png'))
  return new File([blob], name, { type: 'image/png' })
}

const app = await waitApp()
report('app boot', !!app, app ? '' : 'window.__wb ontbreekt')

if (app) {
  const ed = app.qd.editor
  const board = app.boardEl
  const r = board.getBoundingClientRect()
  const vw = r.width, vh = r.height

  // ---------- A. contextmenu: leeg canvas ----------
  closeCtx()
  const empty = { x: r.left + vw * 0.15, y: r.top + vh * 0.15 }
  const preventedEmpty = !board.dispatchEvent(ctxAt(empty.x, empty.y))
  await sleep(30)
  report('ctx: menu opent op leeg canvas', !!ctxMenuEl())
  report('ctx: native menu onderdrukt (preventDefault)', preventedEmpty)
  const nItems = ctxItems().length
  report('ctx: canvas-menu bevat 16 items', nItems === 16, `${nItems} knoppen`)
  report('ctx: plak-item aanwezig', ctxLabels().some((l) => /plak/i.test(l)))
  report('ctx: insert-groep (text/afbeelding/formule/grafiek/geo/lijn/pijl/pen)',
    ['tekst','afbeelding','formule','grafiek','constructie','lijn','pijl','tekening'].filter((k) =>
      ctxLabels().some((l) => l.toLowerCase().includes(k))).length >= 6,
    ctxLabels().join(' | '))

  // sluiten via Escape
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
  await sleep(20)
  report('ctx: Escape sluit menu', !ctxMenuEl())

  // heropen + sluiten via buiten-klik
  board.dispatchEvent(ctxAt(empty.x, empty.y))
  await sleep(20)
  document.body.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
  await sleep(20)
  report('ctx: klik-buiten sluit menu', !ctxMenuEl())

  // ---------- B. contextmenu: objecten & selectie ----------
  const putNote = (id, px, py, text) => {
    ed.store.put({ id, typeName: 'shape', type: 'note', x: px, y: py, rot: 0, z: ed.store.maxZ() + 1,
      props: { text, size: 'm' } })
  }
  const c = ed.screenToPage(vw / 2, vh / 2)
  const NOTE_W = 180, NOTE_H = 120
  putNote('ctxn1', c.x - NOTE_W / 2, c.y - NOTE_H / 2, 'Ctx A')
  putNote('ctxn2', c.x + 260, c.y - NOTE_H / 2, 'Ctx B')
  ed.requestRender?.()
  await sleep(60)

  const centerOf = (id) => {
    const s = ed.store.get(id)
    const b = pageBounds(s)
    return clientForPagePoint(ed, board, b.x + b.w / 2, b.y + b.h / 2)
  }

  // rechtsklik op n1 → selecteert + single-menu
  const p1 = centerOf('ctxn1')
  board.dispatchEvent(ctxAt(p1.x, p1.y))
  await sleep(30)
  report('ctx: object-menu opent op shape', !!ctxMenuEl())
  report('ctx: shape wordt geselecteerd', ed.selection.has('ctxn1'), [...ed.selection].join(','))
  report('ctx: single-menu (knippen/kopiëren/dupliceren/verwijderen/volgorde)',
    ctxLabels().some((l) => /verwijder|delete/i.test(l)) &&
    ctxLabels().some((l) => /duplic/i.test(l)) &&
    ctxLabels().some((l) => /sluiten|vergrendel|lock/i.test(l)),
    `${ctxItems().length} items`)
  closeCtx()

  // multi-select behouden bij rechtsklik op lid
  ed.setSelection(['ctxn1', 'ctxn2'])
  board.dispatchEvent(ctxAt(p1.x, p1.y))
  await sleep(30)
  const selAfter = [...ed.selection].sort().join(',')
  report('ctx: multi-selectie blijft bij rechtsklik op lid',
    selAfter === 'ctxn1,ctxn2', selAfter)
  report('ctx: multi-menu (uitlijnen/distribueren)',
    ctxLabels().some((l) => /uitlijn|align/i.test(l)) || ctxItems().length > 10,
    ctxLabels().join(' | ').slice(0, 120))
  closeCtx()

  // shift+rechtsklik togglet lid eraf
  const p2 = centerOf('ctxn2')
  board.dispatchEvent(ctxAt(p2.x, p2.y, { shiftKey: true }))
  await sleep(30)
  report('ctx: shift+rechtsklik deselecteert lid',
    ed.selection.has('ctxn1') && !ed.selection.has('ctxn2'), [...ed.selection].join(','))
  board.dispatchEvent(ctxAt(p2.x, p2.y, { shiftKey: true }))
  await sleep(30)
  report('ctx: shift+rechtsklik selecteert lid er weer bij',
    ed.selection.has('ctxn1') && ed.selection.has('ctxn2'), [...ed.selection].join(','))
  closeCtx()
  ed.setSelection([])

  // tekstbewerking → native menu (geen preventDefault, geen .wb-ctx)
  ed.editing = { fake: true }
  const notPrevented = board.dispatchEvent(ctxAt(p1.x, p1.y))
  await sleep(20)
  report('ctx: tekstbewerking behoudt native menu', notPrevented && !ctxMenuEl())
  ed.editing = null

  // ---------- C. math-overlay menuprioriteit ----------
  const mo = app.mathOverlay
  const page = app.active
  const objs = mathObjects(page)
  const mc = r // hergebruik board-rect voor client-coords
  const ccx = mc.left + mc.width / 2, ccy = mc.top + mc.height / 2
  const m = mo._toMath({ clientX: ccx, clientY: ccy })
  const moObj = createObject('point', [{ x: m.x, y: m.y }])
  objs.push(moObj)
  mo.setMode('select')
  await sleep(80)
  let ctxSelectCalls = 0
  const origCtxSel = app._ctxSelectShape.bind(app)
  app._ctxSelectShape = (...a) => { ctxSelectCalls++; return origCtxSel(...a) }
  mo.canvas.dispatchEvent(ctxAt(ccx, ccy))
  await sleep(60)
  const mathMenuItems = ctxItems().length
  report('ctx: math-object menu opent (overlay-prioriteit)', !!ctxMenuEl() && mathMenuItems > 0 && mathMenuItems < 16,
    `${mathMenuItems} items`)
  report('ctx: board-pad (_ctxSelectShape) niet aangeroepen bij math-hit',
    ctxSelectCalls === 0, `${ctxSelectCalls} calls`)
  closeCtx()
  app._ctxSelectShape = origCtxSel
  objs.splice(objs.indexOf(moObj), 1)
  mo.setMode('none')
  await sleep(50)

  // opschoning test-shapes
  try { ed.store.remove(['ctxn1', 'ctxn2']) } catch {}
}

// ---------- D. clipboard: standalone Editor ----------
{
  const host = document.createElement('div')
  host.style.cssText = 'position:fixed;left:-9999px;top:0;width:400px;height:300px'
  document.body.appendChild(host)
  const ed1 = new Editor({ container: host })
  const file1 = await makePngFile('a.png', '#ff0000')
  const file2 = await makePngFile('b.png', '#00ff00')
  const textFile = new File(['plain'], 'no.txt', { type: 'text/plain' })

  const pasteMock = (clipboardData) => {
    let prevented = false
    ed1._paste({ clipboardData, preventDefault: () => { prevented = true } })
    return prevented
  }

  // files-pad
  let got = null
  ed1.importImageBlobs = async (blobs) => { got = blobs }
  const pd1 = pasteMock({ files: [file1], items: [] })
  report('clip: files-pad importeert afbeelding', pd1 && got?.length === 1 && got[0] === file1)

  // items-pad (WebView2-scenario: geen files, wel items)
  got = null
  const pd2 = pasteMock({ files: [], items: [{ kind: 'file', type: 'image/png', getAsFile: () => file2 }] })
  report('clip: items-pad importeert afbeelding (WebView2)', pd2 && got?.length === 1 && got[0] === file2)

  // meerdere afbeeldingen via items
  got = null
  const pd3 = pasteMock({ files: [], items: [
    { kind: 'file', type: 'image/png', getAsFile: () => file1 },
    { kind: 'file', type: 'image/jpeg', getAsFile: () => file2 },
    { kind: 'string', type: 'text/plain', getAsFile: () => null },
  ] })
  report('clip: meerdere items-afbeeldingen', pd3 && got?.length === 2)

  // niet-ondersteunde items Genegeerd
  got = null
  const pd4 = pasteMock({ files: [], items: [
    { kind: 'file', type: 'text/plain', getAsFile: () => textFile },
    { kind: 'string', type: 'text/html', getAsFile: () => null },
  ] })
  report('clip: niet-afbeelding items Genegeerd', !pd4 && got === null)

  // leeg clipboard
  got = null
  const pd5 = pasteMock({ files: [], items: [] })
  report('clip: leeg clipboard = no-op', !pd5 && got === null)

  // geen clipboardData
  const pd6 = pasteMock(undefined)
  report('clip: ontbrekende clipboardData = no-op', !pd6)

  // readonly
  const host2 = document.createElement('div')
  document.body.appendChild(host2)
  const edRo = new Editor({ container: host2, readonly: true })
  let roCalled = false
  edRo.importImageBlobs = async () => { roCalled = true }
  edRo._paste({ clipboardData: { files: [file1], items: [] }, preventDefault() {} })
  report('clip: readonly negeert paste', !roCalled)

  // editing
  let edCalled = false
  ed1.importImageBlobs = async () => { edCalled = true }
  ed1.editing = {}
  ed1._paste({ clipboardData: { files: [file1], items: [] }, preventDefault() {} })
  report('clip: editing negeert paste', !edCalled)
  ed1.editing = null

  // echte ClipboardEvent + DataTransfer integratie
  ed1.importImageBlobs = Editor.prototype.importImageBlobs.bind(ed1)
  const before = ed1.store.shapes().length
  const dt = new DataTransfer()
  dt.items.add(file1)
  dt.items.add(file2)
  const pev = new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })
  ed1.container.dispatchEvent(pev)
  await sleep(600)
  const imgs = ed1.store.shapes().filter((s) => s.type === 'image')
  report('clip: echte paste-event voegt 2 afbeeldingen toe',
    imgs.length === 2, `${imgs.length} image-shapes`)
  report('clip: assets opgeslagen',
    imgs.every((s) => ed1.store.asset(s.props.assetId)), '')

  // Ctrl+V shortcut pad ongewijzigd (pasteFromClipboard wordt aangeroepen)
  let pvc = 0
  ed1.pasteFromClipboard = async () => { pvc++ }
  ed1.container.dispatchEvent(new KeyboardEvent('keydown', { key: 'v', ctrlKey: true, bubbles: true, cancelable: true }))
  await sleep(30)
  report('clip: Ctrl+V routed naar pasteFromClipboard', pvc === 1, `${pvc} calls`)

  ed1.destroy?.(); edRo.destroy?.()
  host.remove(); host2.remove()
}

summary.textContent = `${passed} passed, ${failed} failed`
console.log(`SUMMARY ${passed}/${passed + failed}`)
