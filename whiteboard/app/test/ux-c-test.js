// UX Fase C tests (3C.7) — verenigde wiskundewerkplek, paginainoverzicht
// in normale modus, statusbalk-navigatie, lesmodus-hub en toast-actie.
// Boot de echte App via src/main.js (window.__wb). Vereist een
// voorste plans Chromium-tab (rAF/timers).

import '../src/main.js'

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
const click = (el) => el && el.dispatchEvent(new MouseEvent('click', { bubbles: true }))
const key = (k) => window.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true }))

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

function popButtons(pop) {
  return [...pop.querySelectorAll('.bg-opt')].map((b) => b.textContent)
}

let app = null

async function main() {
  app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  const mo = app.mathOverlay

  // ---------- 1. verenigde wiskundewerkplek ----------
  report('tb-insert verwijderd', !document.getElementById('tb-insert'))
  report('tb-math = Wiskunde', document.getElementById('tb-math')?.textContent === 'Wiskunde')
  report('lb-insert verwijderd', !document.getElementById('lb-insert'))

  click(document.getElementById('tb-math'))
  await sleep(30)
  const pop = document.getElementById('math-pop')
  report('hub popover opent', !!pop)
  const cats = [...pop.querySelectorAll('.ins-cat')].map((c) => c.textContent)
  report('hub secties', cats.includes('Veel gebruikt') && cats.includes('Objecten') && cats.includes('Weergave & instellingen'), cats.join('|'))
  const labels = popButtons(pop)
  const need = ['Punt', 'Lijnstuk', 'Rechte', 'Halve rechte', 'Vector', 'Cirkel', 'Driehoek', 'Veelhoek', 'Hoek',
    'Coördinatenpunt', 'Vector uit oorsprong', 'Getallenlijn',
    'Formule invoegen', 'Functie / grafiek', 'Wiskundige tekst',
    'Coördinatenstelsel', 'Raster', 'X-as', 'Y-as', 'Objecten selecteren/verplaatsen']
  const missing = need.filter((n) => !labels.some((l) => l.includes(n)))
  report('hub alle items', missing.length === 0, missing.join(',') || `${labels.length} items`)
  // geen aparte insert-pop meer
  report('geen insert-pop', !document.getElementById('insert-pop'))

  // object invoegen via hub → armInsert + chip
  const segBtn = [...pop.querySelectorAll('.bg-opt')].find((b) => b.textContent.includes('Lijnstuk'))
  click(segBtn)
  await sleep(30)
  report('hub→Lijnstuk armed', mo.mode === 'insert' && mo.armed?.type === 'segment', `mode=${mo.mode} type=${mo.armed?.type}`)
  report('chip na hub-insert', app.modeChip.textContent.includes('Lijnstuk'), app.modeChip.textContent)
  key('Escape')
  await sleep(20)

  // dialog-item via hub → math-prompt modal
  click(document.getElementById('tb-math'))
  await sleep(30)
  const pop2 = document.getElementById('math-pop')
  const fnBtn = [...pop2.querySelectorAll('.bg-opt')].find((b) => b.textContent.includes('Functie'))
  click(fnBtn)
  await sleep(30)
  report('Functie→prompt-dialog', !!document.getElementById('math-prompt'))
  document.getElementById('math-prompt')?.querySelector('.modal-actions .btn.ghost')?.dispatchEvent(new MouseEvent('click', { bubbles: true }))
  await sleep(20)

  // coördinaten-toggle via hub werkt
  click(document.getElementById('tb-math'))
  await sleep(30)
  const pop3 = document.getElementById('math-pop')
  const cb = pop3.querySelector('.bg-math-toggle input[type=checkbox]')
  const was = cb.checked
  cb.checked = !was
  cb.dispatchEvent(new Event('change', { bubbles: true }))
  await sleep(20)
  const { mathConfig } = await import('../src/math/index.js')
  report('hub→coördinatenstelsel toggle', mathConfig(app.active).enabled === !was, `enabled=${mathConfig(app.active).enabled}`)
  // toggle terug
  cb.checked = was
  cb.dispatchEvent(new Event('change', { bubbles: true }))
  document.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
  await sleep(20)

  // ---------- 2. statusbalk-navigatie ----------
  const stPos = document.getElementById('st-pos')
  report('st-pos toont paginanummer', /\d+ \/ \d+/.test(stPos.textContent), stPos.textContent)
  const nPages = app.doc.pages.length
  app.addPage(); app.addPage() // ≥3 pagina's voor navigatie-test
  await sleep(30)
  app.activatePage(app.doc.pages[1]) // deterministische startpositie
  await sleep(30)
  report('st-pos na add', stPos.textContent === `2 / ${nPages + 2}`, stPos.textContent)
  const activeBefore = app.active
  click(document.getElementById('st-prev'))
  await sleep(30)
  report('st-prev wisselt pagina', app.active !== activeBefore && app.active === app.doc.pages[0])
  // PageUp/PageDown behouden
  key('PageDown')
  await sleep(30)
  report('PageDown nav', app.active === app.doc.pages[1], `active idx=${app.doc.pages.indexOf(app.active)}`)

  // ---------- 3. paginainoverzicht ----------
  click(stPos)
  await sleep(40)
  const ov = document.getElementById('page-overview')
  report('overzicht opent via st-pos', !!ov)
  const cards = [...ov.querySelectorAll('.po-card')]
  report('overzicht cards = paginatelling', cards.length === app.doc.pages.length, `${cards.length} vs ${app.doc.pages.length}`)
  report('overzicht thumbnails', cards.every((c) => c.querySelector('canvas')))
  report('actieve card gemarkeerd', cards.filter((c) => c.classList.contains('current')).length === 1)
  report('toevoeg-knop', [...ov.querySelectorAll('button')].some((b) => b.textContent.includes('Pagina toevoegen')))

  // klik op card → pagina opent + modal sluit
  const target = app.doc.pages[0]
  cards[0].dispatchEvent(new MouseEvent('click', { bubbles: true }))
  await sleep(30)
  report('card-klik opent pagina', app.active === target && !document.getElementById('page-overview'))

  // dupliceren via card-icoon
  click(stPos); await sleep(40)
  const ov2 = document.getElementById('page-overview')
  const before = app.doc.pages.length
  ov2.querySelector('.po-card .po-act:not(.danger)').dispatchEvent(new MouseEvent('click', { bubbles: true }))
  await sleep(30)
  report('card dupliceren', app.doc.pages.length === before + 1, `${before}→${app.doc.pages.length}`)

  // herschikken via drag & drop (card 0 → onder card 2)
  const ov3 = document.getElementById('page-overview')
  const cards3 = [...ov3.querySelectorAll('.po-card')]
  const firstName = app.doc.pages[0].page_name
  const thirdName = app.doc.pages[2].page_name
  const fakeDt = { effectAllowed: '', dropEffect: '', _d: {},
    setData(k, v) { this._d[k] = v }, getData(k) { return this._d[k] } }
  const dnd = (type, clientY = 0) => {
    const e = new Event(type, { bubbles: true, cancelable: true })
    e.dataTransfer = fakeDt
    e.clientY = clientY
    return e
  }
  cards3[0].dispatchEvent(dnd('dragstart'))
  const r3 = cards3[2].getBoundingClientRect()
  cards3[2].dispatchEvent(dnd('dragover', r3.bottom - 2))
  cards3[2].dispatchEvent(dnd('drop', r3.bottom - 2))
  await sleep(30)
  report('card herschikken', app.doc.pages[2].page_name === firstName, `${firstName} → pos 2`)

  // verwijderen via card-icoon: eerst een lege pagina toevoegen via
  // de overview-knop, verwijder daarna precies díe card (geen confirm)
  const ov4 = document.getElementById('page-overview')
  const cntBefore = app.doc.pages.length
  const addOvBtn = [...ov4.querySelectorAll('button')].find((b) => b.textContent.includes('Pagina toevoegen'))
  click(addOvBtn)
  await sleep(40)
  const ov4b = document.getElementById('page-overview')
  const emptyP = app.doc.pages.find((p) => p.isEmpty)
  const emptyCard = ov4b.querySelector(`.po-card[data-pid="${emptyP.page_id}"]`)
  emptyCard.querySelector('.po-act.danger').dispatchEvent(new MouseEvent('click', { bubbles: true }))
  await sleep(60)
  report('card verwijderen', app.doc.pages.length === cntBefore, `${cntBefore}→${app.doc.pages.length} (nieuwe pagina verwijderd)`)
  void cntBefore

  // overview sluit via backdrop (overview is na delete nog open;
  // nogmaals op st-pos klikken zou togglen en sluiten)
  const ov5 = document.getElementById('page-overview')
  report('overzicht open na delete', !!ov5)
  ov5.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
  await sleep(20)
  report('overzicht sluit via backdrop', !document.getElementById('page-overview'))

  // ---------- 4. lesmodus: hub + toast-actie ----------
  await app._enterLessonMode()
  report('lesmodus actief', !!app.lesson)
  report('lb-math = Wiskunde', document.getElementById('lb-math')?.textContent === 'Wiskunde')
  click(document.getElementById('lb-math'))
  await sleep(30)
  const lpop = document.getElementById('math-pop')
  report('lesmodus→hub', !!lpop && lpop.textContent.includes('Objecten'))
  document.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
  await sleep(20)

  // lesmodus: overzicht via lb-overview
  click(document.getElementById('lb-overview'))
  await sleep(40)
  report('lesmodus overzicht grid', !!document.getElementById('page-overview')?.querySelector('.po-grid'))
  document.getElementById('page-overview')?.remove()

  // humbn: chip zichtbaar in lesmodus
  mo.armInsert('point')
  await sleep(20)
  report('chip in lesmodus', !app.modeChip.hidden, app.modeChip.textContent)
  key('Escape')
  await sleep(20)

  await app._exitLessonSave()
  await sleep(50)
  const toast = document.getElementById('wb-toast')
  const actBtn = toast?.querySelector('.toast-act')
  report('toast met Openen-actie', !!actBtn && actBtn.textContent === 'Openen', actBtn?.textContent)
  if (actBtn) {
    const savedId = app.doc.document_id
    click(actBtn)
    await sleep(250)
    report('Openen→document herladen', app.doc.document_id === savedId && app.doc.document_id.startsWith('les-'), app.doc.document_id.slice(0, 16))
  }

  // ---------- 5. responsive CSS ----------
  let maxW = false, portrait = false, coarseNav = false
  for (const sheet of document.styleSheets) {
    let rules = []
    try { rules = [...sheet.cssRules] } catch { continue }
    for (const r of rules) {
      if (r.conditionText === '(max-width: 1280px)' && r.cssText.includes('#sidebar')) maxW = true
      if (r.conditionText === '(orientation: portrait) and (max-width: 900px)') portrait = true
      if (r.conditionText === '(pointer: coarse)' && r.cssText.includes('.st-btn')) coarseNav = true
    }
  }
  report('responsive sidebar CSS', maxW)
  report('portrait CSS', portrait)
  report('coarse nav CSS', coarseNav)

  // ---------- ⋮-menu submenu's (WP-menu-overzicht) ----------
  {
    const btn = document.getElementById('doc-menu-btn')
    btn?.click()
    await sleep(30)
    const menu = document.getElementById('doc-menu')
    report('docmenu: opent', !!menu)
    const topText = menu?.textContent || ''
    report('docmenu: compacte top-level (geen Les/Presentatie-items)',
      !!menu && !/Opdrachtblok|Lesklok|Aandacht-scherm|Whiteboard herladen/.test(topText))
    report('docmenu: submenu-knoppen', !!menu?.querySelector('.doc-sub-btn'))
    const subBtns = [...(menu?.querySelectorAll('.doc-sub-btn') || [])]
    const lesBtn = subBtns.find((b) => b.textContent.includes('Les'))
    lesBtn?.click()
    await sleep(20)
    const sub = document.querySelector('#doc-menu .doc-sub')
    report('docmenu: Les-submenu opent', !!sub)
    report('docmenu: submenu-inhoud', /Lesklok/.test(sub?.textContent || '') && /MathDa/.test(sub?.textContent || ''))
    report('docmenu: submenu past in viewport', (() => {
      const r = sub?.getBoundingClientRect()
      return !!r && r.right <= window.innerWidth + 1 && r.bottom <= window.innerHeight + 1
    })())
    // submenu-item klik sluit alles
    const clk = [...(sub?.querySelectorAll('.doc-menu-item') || [])].find((b) => b.textContent.includes('Klok') && !b.textContent.includes('Lesklok'))
    clk?.click()
    await sleep(30)
    report('docmenu: item-klik sluit menu', !document.getElementById('doc-menu'))
    report('docmenu: klok-overlay staat', !!document.getElementById('wall-clock'))
    app.wallClock?.hide()
    // max-height/scroll vangnet
    btn?.click()
    await sleep(30)
    const m2 = document.getElementById('doc-menu')
    report('docmenu: max-height vangnet', (() => {
      if (!m2) return false
      const cs = getComputedStyle(m2)
      return cs.maxHeight !== 'none' && cs.overflowY === 'auto'
    })())
    app._closeDocMenu?.()
  }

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
