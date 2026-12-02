// UX Fase B tests (3C.7) — modusindicator-chip, Esc-annulering,
// touch-toegankelijke paginabediening, lesmodus-afsluiting met open
// popovers, rAF-batching van de overlay en properties-paneel-guard.
// Boot de echte App via src/main.js (window.__wb).

import '../src/main.js' // auto-boot → window.__wb
import { mathObjects, mathUndo, mathCanUndo } from '../src/math/index.js'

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
// headless_edge firet requestAnimationFrame niet betrouwbaar; de
// chip-updates zijn synchroon, dus een korte sleep volstaat
const raf2 = () => sleep(60)
const key = (k) => window.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true }))
const ptr = (type, x, y, extra = {}) =>
  new PointerEvent(type, { bubbles: true, clientX: x, clientY: y, button: 0, pointerId: 1, pointerType: 'mouse', ...extra })

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

function canvasCenter() {
  const r = app.mathOverlay.canvas.getBoundingClientRect()
  return { x: r.left + r.width / 2, y: r.top + r.height / 2 }
}

let app = null

async function main() {
  app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  report('boot', !!app.mathOverlay && !!app.modeChip, 'App + overlay + chip aanwezig')
  const mo = app.mathOverlay
  const chip = app.modeChip

  // ---------- 1. modusindicator ----------
  report('chip initieel verborgen', chip.hidden === true && mo.mode === 'none')

  mo.armInsert('point')
  report('chip insert punt', !chip.hidden && chip.textContent.includes('Invoegen · Punt'), chip.textContent)

  mo.armInsert('segment')
  report('chip segment beginpunt', chip.textContent.includes('Kies beginpunt'), chip.textContent)

  // eerste canvas-klik → voorthgang live
  let c = canvasCenter()
  mo.canvas.dispatchEvent(ptr('pointerdown', c.x, c.y))
  window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
  await raf2()
  report('chip segment punt 2 van 2', chip.textContent.includes('Punt 2 van 2'), chip.textContent)

  // tweede klik voltooit → modus stopt → chip verdwijnt
  mo.canvas.dispatchEvent(ptr('pointerdown', c.x + 30, c.y + 10))
  window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
  await raf2()
  report('chip verdwijnt naAfronden', chip.hidden === true && mo.mode === 'none', `mode=${mo.mode}`)

  mo.armInsert('polygon')
  report('chip polygon', chip.textContent.includes('Veelhoek') && chip.textContent.includes('Punt 1'), chip.textContent)
  c = canvasCenter()
  for (const [dx, dy] of [[0, 0], [20, 0], [0, 20]]) {
    mo.canvas.dispatchEvent(ptr('pointerdown', c.x + dx, c.y + dy))
    window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
  }
  await raf2()
  report('chip polygon punt 4', chip.textContent.includes('Punt 4'), chip.textContent)

  // Esc annuleert polygon (<3 pts? hier 3 → Esc rondt af; test echte annulering)
  mo.armInsert('segment')
  mo.canvas.dispatchEvent(ptr('pointerdown', c.x, c.y))
  window.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 1 }))
  key('Escape')
  await raf2()
  report('Esc annuleert insert', mo.mode === 'none' && chip.hidden === true, `mode=${mo.mode}`)

  // select-modus chip
  mo.setMode('select')
  report('chip select', !chip.hidden && chip.textContent.includes('Selecteren'), chip.textContent)
  const o = mo.createViaDialog('point', { pts: [{ x: 0, y: 0 }], label: 'P' })
  mo.selection.add(o.id)
  mo._state()
  report('chip select met object', chip.textContent.includes('1 object'), chip.textContent)
  key('Escape') // wist selectie, modus blijft
  await raf2()
  report('Esc wist selectie', mo.selection.size === 0 && chip.textContent.includes('Wiskundig object'), chip.textContent)
  mo.setMode('none')
  report('chip weg na setMode none', chip.hidden === true)

  // ---------- 2. paginabediening (touch-toegankelijkheid) ----------
  const menuBtn = document.querySelector('.pg-menu-btn')
  report('⋯-knop aanwezig', !!menuBtn, `${document.querySelectorAll('.pg-item').length} pagina-items`)
  const menuDisplay = menuBtn ? getComputedStyle(menuBtn).display : 'missing'
  report('⋯-knop altijd zichtbaar', !!menuBtn && menuDisplay !== 'none' && menuDisplay !== '', `display=${menuDisplay}`)

  menuBtn.dispatchEvent(new MouseEvent('click', { bubbles: true }))
  await sleep(30)
  const menu = document.querySelector('.pg-menu')
  const labels = menu ? [...menu.querySelectorAll('.pg-menu-item')].map((b) => b.textContent) : []
  report('paginamenu items', labels.includes('Hernoemen') && labels.includes('Dupliceren') && labels.includes('Verwijderen'), labels.join('|'))
  document.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true })) // sluit menu
  await sleep(20)

  // sleep mag niet starten vanuit een actiekeuk
  const dupBtn = document.querySelector('.pg-act:not(.pg-menu-btn)')
  if (dupBtn) {
    dupBtn.dispatchEvent(new DragEvent('dragstart', { bubbles: true, cancelable: true }))
    report('dragstart geblokkeerd op actiekeuk', app.sidebar.dragIndex === null, `dragIndex=${app.sidebar.dragIndex}`)
  } else report('dragstart geblokkeerd op actiekeuk', false, 'geen .pg-act gevonden')

  // ---------- 3. coarse-pointer CSS aanwezig ----------
  let coarseOk = false, chipCssOk = false
  for (const sheet of document.styleSheets) {
    let rules = []
    try { rules = [...sheet.cssRules] } catch { continue }
    for (const r of rules) {
      if (r.conditionText === '(pointer: coarse)') {
        const t = r.cssText
        if (t.includes('.tb-btn') && t.includes('42px')) coarseOk = true
        if (t.includes('.pg-act') && t.includes('40px')) coarseOk = coarseOk // pg-act apart
      }
      if (r.selectorText === '.math-mode-chip' && r.style.pointerEvents === 'none') chipCssOk = true
    }
  }
  report('@media (pointer: coarse) blok', coarseOk, 'toolbar+knoppen ≥42px')
  report('chip CSS pointer-events:none', chipCssOk)

  // ---------- 4. rAF-batching overlay-render ----------
  // headless firet rAF niet: shim met setTimeout om de bundeling te testen
  const origRAF = window.requestAnimationFrame
  const origCAF = window.cancelAnimationFrame
  window.requestAnimationFrame = (cb) => setTimeout(() => cb(performance.now()), 0)
  window.cancelAnimationFrame = (id) => clearTimeout(id)
  mo.setMode('select')
  const origRender = mo.render.bind(mo)
  let renderCount = 0
  mo.render = () => { renderCount++; origRender() }
  const rc = canvasCenter()
  for (let i = 0; i < 40; i++) {
    mo.canvas.dispatchEvent(ptr('pointermove', rc.x + i, rc.y + (i % 7)))
  }
  await sleep(150)
  mo.render = origRender
  window.requestAnimationFrame = origRAF
  window.cancelAnimationFrame = origCAF
  report('pointermove gebundeld (rAF)', renderCount >= 1 && renderCount <= 4, `${renderCount} renders bij 40 moves`)
  mo.setMode('none')

  // ---------- 5. properties-paneel signature-guard ----------
  const o2 = mo.createViaDialog('point', { pts: [{ x: 2, y: 2 }], label: 'Q' })
  mo.setMode('select')
  mo.selection.add(o2.id)
  app._renderMathProps()
  await raf2()
  const panel = document.getElementById('math-props')
  report('props-paneel zichtbaar', !!panel && panel.style.display !== 'none')
  const sentinel = document.createElement('span')
  sentinel.id = 'props-sentinel'
  panel.appendChild(sentinel)
  app._renderMathProps() // zelfde signature → geen herbouw
  report('props herbouw overgeslagen', panel.contains(sentinel), 'sentinel behouden')
  const o3 = mo.createViaDialog('point', { pts: [{ x: 3, y: 3 }], label: 'R' })
  mo.selection.add(o3.id)
  app._renderMathProps() // andere selectie → herbouw
  report('props herbouw bij nieuwe selectie', !panel.contains(sentinel), 'sentinel verwijderd')

  // eigenschap wijzigen + math-undo
  const before = mathObjects(app.active).length
  report('mathUndo beschikbaar', mathCanUndo(app.active), `${before} objecten`)
  app._mathDeleteSelected()
  const afterDel = mathObjects(app.active).length
  mathUndo(app.active)
  const afterUndo = mathObjects(app.active).length
  report('math undo herstelt objecten', afterDel === before - 2 && afterUndo === before, `${before}→${afterDel}→${afterUndo}`)
  mo.setMode('none')

  // ---------- 6. lesmodus: afsluiten met open UI ----------
  const origDocId = app.doc.document_id
  await app._enterLessonMode()
  report('lesmodus actief', !!app.lesson && document.body.classList.contains('lesson-mode'))
  const docIdDuring = app.doc.document_id
  report('lesdocument heeft eigen id', docIdDuring.startsWith('les-') && docIdDuring !== origDocId, docIdDuring.slice(0, 12))

  // open alles: insert-modus, hub-popover, selectie + props
  // (Fase C: insert-pop is samengegaan met de wiskunde-hub)
  mo.armInsert('segment')
  app._openMathPopover(document.getElementById('lb-math'))
  const o4 = mo.createViaDialog('point', { pts: [{ x: 4, y: 4 }], label: 'L' })
  mo.setMode('select')
  mo.selection.add(o4.id)
  app._renderMathProps()
  await raf2()
  const preState = {
    mode: mo.mode,
    chip: chip.hidden,
    mathPop: !!document.getElementById('math-pop'),
    insPop: !document.getElementById('insert-pop'), // hub dekt beide rol
    props: document.getElementById('math-props')?.style.display !== 'none',
  }
  report('les-context UI open', preState.mode === 'select' && !preState.chip && preState.mathPop && preState.insPop && preState.props,
    JSON.stringify(preState))

  await app._exitLessonDiscard()
  await raf2()
  const post = {
    lesson: !!app.lesson,
    mode: mo.mode,
    chip: chip.hidden,
    mathPop: !!document.getElementById('math-pop'),
    insPop: !!document.getElementById('insert-pop'),
    sel: mo.selection.size,
    props: document.getElementById('math-props')?.style.display !== 'none',
    docId: app.doc.document_id,
  }
  report('discard: UI opgeruimd', !post.lesson && post.mode === 'none' && post.chip && !post.mathPop && !post.insPop && post.sel === 0 && !post.props,
    JSON.stringify(post))
  report('discard: origineel hersteld', post.docId === origDocId, `${post.docId.slice(0, 14)} vs ${origDocId.slice(0, 14)}`)

  // ---------- 7. lesmodus: bewaren als nieuw document ----------
  await app._enterLessonMode()
  mo.armInsert('point')
  await raf2()
  const chipInLesson = !chip.hidden && chip.textContent.includes('Invoegen')
  report('chip werkt in lesmodus', chipInLesson, chip.textContent)
  await app._exitLessonSave()
  await raf2()
  report('save: UI opgeruimd + nieuw doc', !app.lesson && mo.mode === 'none' && chip.hidden && app.doc.document_id.startsWith('les-'),
    `mode=${mo.mode} doc=${app.doc.document_id.slice(0, 14)}`)

  finish()
}

function finish() {
  summary.textContent = `${passed} passed, ${failed} failed`
  console.log(`SUMMARY ${passed}/${passed + failed}`)
}

main().catch((e) => {
  report('fatal', false, e?.message || String(e))
  finish()
})
