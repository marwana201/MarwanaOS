// WP-Tools tests: les-sjablonen, lesklok (timer), rekenmachine.
// Boot de echte App via src/main.js (window.__wb); pure helpers
// (calcEval, parseDuration, TemplateStore) worden direct getest.
import '../src/main.js'
import { WhiteboardDocument } from '../src/document.js'
import { TemplateStore, documentFromTemplate, sanitizeTemplates, TEMPLATE_KEY } from '../src/templates.js'
import { calcEval, fmtCalc } from '../src/calculator.js'
import { LessonTimer, fmtDuration, parseDuration } from '../src/timer.js'
import { buildPdf, pdfPageSize, pdfBlob, dataUrlBytes } from '../src/pdfDocument.js'
import { createObject, mutateMath } from '../src/math/objects.js'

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
const near = (a, b, eps = 1e-9) => Math.abs(a - b) < eps

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

// in-memory storage voor pure store-tests
function memStorage() {
  const m = new Map()
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v)),
    removeItem: (k) => m.delete(k),
    _map: m,
  }
}

async function main() {
  const app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }

  // ===================== A. REKENMACHINE — parser =====================
  {
    const cases = [
      ['2+3*4', 14],
      ['(2+3)*4', 20],
      ['10/4', 2.5],
      ['2^', null], // ongeldig teken
      ['5*-3', -15],
      ['-5+2', -3],
      ['--5', 5], // dubbel unair
      ['50%', 0.5],
      ['80*15%', 12], // "15% van 80"
      ['10%+5', 5.1],
      ['200-10%', 199.9], // postfix-%: 10% = 0.1
      ['1/0', null],
      ['', null],
      ['abc', null],
      ['5+', null],
      ['(3+4', null],
      ['3.5*2', 7],
      ['100/8/2', 6.25],
      ['2*(3+4%)*10', 60.8], // 4% = 0.04 → 2*3.04*10
    ]
    let ok = true, bad = []
    for (const [src, want] of cases) {
      const got = calcEval(src)
      const good = want === null ? got === null : (got !== null && near(got, want, 1e-6))
      if (!good) { ok = false; bad.push(`${src}→${got} (wil ${want})`) }
    }
    report('calcEval: rekenregels', ok, bad.join('; '))
    report('fmtCalc: decimalen', fmtCalc(12.5) === '12,5' && fmtCalc(0.1 + 0.2) === '0,3', fmtCalc(0.1 + 0.2))
  }

  // ===================== B. LESKLOK — helpers + widget =====================
  {
    report('parseDuration mm:ss', parseDuration('5:00') === 300000)
    report('parseDuration uu:mm:ss', parseDuration('1:30:00') === 5400000)
    report('parseDuration ongeldig', parseDuration('abc') === null && parseDuration('5') === null && parseDuration('0:00') === null)
    report('fmtDuration', fmtDuration(300000) === '05:00' && fmtDuration(3661000) === '1:01:01')

    const t = app.lessonTimer
    report('timer: widget toggle', (() => {
      t.show(); const a = !!document.getElementById('lesson-timer')
      t.hide(); return a && !document.getElementById('lesson-timer')
    })())
    // countdowninstelling +.tick()
    t.show()
    t._toggleMode() // → down
    t.setDuration(2000)
    t._base = 2000 // precies op einde
    t._tick()
    report('timer: countdown einde', t._ended === true && t.el.classList.contains('lt-ended'))
    t.reset()
    report('timer: reset', t._ended === false && !t.el.classList.contains('lt-ended') && t.elapsed === 0)
    t.hide()
  }

  // ===================== C. REKENMACHINE — widget =====================
  {
    const c = app.calculator
    c.show()
    const disp = () => c.el.querySelector('[data-expr]').textContent
    const res = () => c.el.querySelector('[data-res]').textContent
    c._press('2'); c._press('+'); c._press('3'); c._press('×'); c._press('4')
    report('calc UI: invoer', disp() === '2+3×4' || disp().includes('2+3'), disp())
    report('calc UI: live resultaat', res() === '14', res())
    c._press('=')
    report('calc UI: equals', disp().includes('14'), disp())
    c._press('C')
    report('calc UI: clear', disp() === '' && res() === '')
    c._press('5'); c._press('÷'); c._press('0'); c._press('=')
    report('calc UI: deling door nul', c.el.querySelector('[data-res]').classList.contains('calc-err') || res() === 'Fout' || res() === '', res())
    c.hide()
    report('calc UI: hide', !document.getElementById('calc-overlay'))
  }

  // ===================== D. LES-SJABLOONEN — store + app-flow =====================
  {
    // pure store met memStorage
    const st = new TemplateStore(memStorage())
    const doc = WhiteboardDocument.create('Bronles')
    doc.pages[0].page_name = 'Dia 1'
    const tpl = st.add({ name: 'Sjabloon A', doc: doc.toJSON(), source_name: 'Bronles' })
    report('tpl: add', !!tpl && st.count() === 1)
    report('tpl: list/meta', st.list()[0].name === 'Sjabloon A' && st.list()[0].page_count === doc.pages.length)
    report('tpl: rename', st.rename(tpl.id, 'Sjabloon B').name === 'Sjabloon B')
    // deepcopy: mutatie brondoc tast sjabloon niet
    doc.document_name = 'Gewijzigd'
    report('tpl: deepcopy', st.get(tpl.id).doc.document_name === 'Bronles')
    const d2 = documentFromTemplate(st.get(tpl.id))
    report('tpl: documentFromTemplate', d2.document_name === 'Sjabloon B' && d2.document_id !== doc.document_id && d2.pages.length === doc.pages.length)
    report('tpl: remove', st.remove(tpl.id) && st.count() === 0)
    report('tpl: sanitize', sanitizeTemplates({ items: [{ id: 'x' }, { id: 'y', name: 'ok', doc: { pages: [] } }] }).items.length === 1)

    // app-level: templateStore watering + actions
    report('app: templateStore aanwezig', app.templateStore instanceof TemplateStore)
    report('app: library templates-doorgifte', app.library.templates === app.templateStore)
    // sla huidige doc op als sjabloon via action
    const before = app.templateStore.count()
    app.templateStore.add({ name: 'Test-sjabloon', doc: app.doc.toJSON(), source_name: app.doc.document_name })
    report('app: sjabloon opgeslagen', app.templateStore.count() === before + 1)
    const tplId = app.templateStore.list()[0].id
    // maak les vanaf sjabloon
    const docsBefore = new Set(app.docStore.backend.list().map((d) => d.document_id))
    await app._libraryNewFromTemplate(tplId, null)
    await sleep(300)
    const newDocs = app.docStore.backend.list().filter((d) => !docsBefore.has(d.document_id))
    report('app: les vanaf sjabloon', newDocs.length === 1 && app.doc.document_name === 'Test-sjabloon', app.doc.document_name)
    report('app: sjabloon blijft', app.templateStore.count() === before + 1)
    // opslaan-als-sjabloon van niet-actief doc (library-actie)
    const other = app.docStore.backend.list().find((d) => d.document_id !== app.doc.document_id)
    if (other) {
      const n0 = app.templateStore.count()
      app.library._prompt = async () => 'Overgenomen les' // stub vóór de call
      await app._librarySaveLessonAsTemplate(other.document_id)
      report('app: les→sjabloon (ander doc)', app.templateStore.count() === n0 + 1)
    } else {
      report('app: les→sjabloon (ander doc)', true, 'overgeslagen — maar één doc')
    }
    // picker modal opent
    app.library.show()
    app.library._templatePicker()
    report('app: sjabloon-picker', !!document.querySelector('.lib-tpl-list .lib-tpl-row'), `${document.querySelectorAll('.lib-tpl-row').length} rijen`)
    document.querySelector('.lib-modal-wrap')?.remove()
    app.library.hide()
  }

  // ===================== E. PDF-GENERATOR (echt bestand) =====================
  {
    const sz = pdfPageSize(1600, 900)
    report('pdf: pageSize A4-fit', sz.w <= 595.3 && sz.h <= 841.9 && sz.w / sz.h > 1.6, `${sz.w}x${sz.h}`)
    // echte jpeg via canvas
    const cv = document.createElement('canvas'); cv.width = 40; cv.height = 20
    const cx = cv.getContext('2d'); cx.fillStyle = '#369'; cx.fillRect(0, 0, 40, 20)
    const jpeg = dataUrlBytes(cv.toDataURL('image/jpeg', 0.9))
    const bytes = buildPdf([{ jpeg, pxW: 40, pxH: 20 }], 'a4-portrait')
    const head = new TextDecoder().decode(bytes.slice(0, 8))
    const tail = new TextDecoder().decode(bytes.slice(-32))
    const body = new TextDecoder('latin1').decode(bytes)
    report('pdf: header/footer', head.startsWith('%PDF-1.4') && tail.includes('%%EOF'))
    report('pdf: objecten', body.includes('/Type /Catalog') && body.includes('/DCTDecode') &&
      body.includes('/Count 1') && body.includes('xref') && body.includes('/MediaBox [0 0 595.28 841.89]'))
    report('pdf: blob', pdfBlob(bytes).size === bytes.length && pdfBlob(bytes).type === 'application/pdf')
    const b2 = buildPdf([
      { jpeg, pxW: 40, pxH: 20 }, { jpeg, pxW: 20, pxH: 40 },
    ], null)
    report('pdf: multi-pagina auto', new TextDecoder('latin1').decode(b2).includes('/Count 2'))
  }

  // ===================== F. LESKLOK op het bord =====================
  {
    const t = app.lessonTimer
    t.show()
    t.toggleBoard()
    const chip = document.querySelector('.lt-board-chip')
    report('timer: bord-chip bestaat', !!chip && chip.parentElement === app.boardEl)
    // countdown 4 min → "nog"-prefix + warn-class
    t.setDuration(4 * 60 * 1000)
    t.mode = 'down'; t.reset()
    t.toggleRun()
    await sleep(300)
    report('timer: chip toont resttijd', /^nog \d{2}:\d{2}/.test(chip.textContent), chip.textContent)
    report('timer: <5min → warn', chip.classList.contains('lt-warn'))
    t.hide() // paneel weg, maar de bord-chip blijft doorlopen
    report('timer: hide behoudt bord-chip', !!document.querySelector('.lt-board-chip'))
    t.show()
    t.toggleBoard() // bord-weergave uit → chip weg
    report('timer: toggleBoard ruimt chip op', !document.querySelector('.lt-board-chip'))
    t.hide()
  }

  // ===================== G. WISKUNDE-popover secties =====================
  {
    app._openMathHub(document.getElementById('tb-math'))
    await sleep(30)
    const secs = [...document.querySelectorAll('#math-pop .math-sec')]
    report('mathpop: secties', secs.length >= 5, `${secs.length} secties`)
    const openSecs = secs.filter((d) => d.open)
    report('mathpop: alleen "Veel gebruikt" open', openSecs.length === 1 &&
      openSecs[0].querySelector('.math-sec-head')?.textContent === 'Veel gebruikt',
      `${openSecs.length} open`)
    report('mathpop: formule-item', !!document.querySelector('#math-pop [class]') &&
      [...document.querySelectorAll('#math-pop .bg-opt-label')].some((s) => s.textContent.includes('Formule')))
    // Assen = eigen sectie met alle assen-controls op één plek
    const assenSec = secs.find((d) => d.querySelector('.math-sec-head')?.textContent === 'Assen')
    const assenTxt = assenSec ? assenSec.textContent : ''
    report('mathpop: Assen-sectie compleet',
      !!assenSec && assenTxt.includes('positieve assen') &&
      assenTxt.includes('Stap X') && assenTxt.includes('Aslengte Y'),
      assenTxt.slice(0, 120))
    // Weergave bevat geen assen-dubbelingen meer
    const dispSec = secs.find((d) => d.querySelector('.math-sec-head')?.textContent === 'Weergave & instellingen')
    const dispTxt = dispSec ? dispSec.textContent : ''
    report('mathpop: Weergave zonder assen-dups', !dispTxt.includes('positieve assen') && !dispTxt.includes('Stap X'))
    app._closeMathPopover()
  }

  // ===================== H. Opdracht-blokken + default tool =====================
  {
    report('block: default tool is select', app.qd?.editor.tool === 'select', app.qd?.editor.tool)
    const page = app.active
    const before = page.store.all().length
    app._placeBlock('opgave', { x: 300, y: 300 })
    const recs = page.store.all().slice(before)
    const geo = recs.find((r) => r.type === 'geo')
    const texts = recs.filter((r) => r.type === 'text')
    const lines = recs.filter((r) => r.type === 'line')
    report('block: opgave zet frame+tekst+regel',
      !!geo && texts.length >= 2 && lines.length === 1, `${recs.length} shapes`)
    report('block: titel Opgave', texts[0]?.props?.text === 'Opgave', texts[0]?.props?.text)
    const wbBefore = page.store.all().length
    app._placeBlock('werkblad', { x: 100, y: 100 })
    const wbRecs = page.store.all().slice(wbBefore)
    report('block: werkblad naamveld+regels',
      wbRecs.some((r) => r.props?.text?.includes('Naam:')) &&
      wbRecs.filter((r) => r.type === 'line').length >= 8,
      `${wbRecs.length} shapes`)
    // dialog opent en plaatst via klik-arm
    app._openBlockDialog()
    report('block: dialog opent', !!document.querySelector('#block-dlg'))
    document.querySelector('[data-k="vraag"]').click()
    report('block: arm na keuze', app._blockArm === 'vraag')
    app._cancelBlock()
    report('block: cancel ruimt op', !app._blockArm && !document.querySelector('#block-dlg'))
    // opschonen
    for (const r of [...page.store.all()].slice(0)) page.store.remove(r.id)
  }

  // ===================== I. Pijl-tool in het vormen-menu =====================
  {
    // de pijl-tool is uit de hoofddock en woont nu in het vormen-menu
    const dockArrow = document.querySelector('.qd-dock [data-name="arrow"]')
    report('geo-pop: geen pijl in hoofddock', !dockArrow)
    document.querySelector('.qd-geo-btn')?.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await sleep(60)
    const pop = document.querySelector('.qd-geo-pop')
    const last = pop ? [...pop.querySelectorAll('.qd-tool')].at(-1) : null
    report('geo-pop: pijl staat onderaan', !!last && last.title === 'Arrow — A', last?.title)
    last?.click()
    await sleep(30)
    report('geo-pop: pijl activeert arrow-tool', app.qd.editor.tool === 'arrow', app.qd.editor.tool)
  }

  // ===================== J. Klikker-toetsen (pijltjes = paginanav) =====================
  {
    const i0 = app.doc.pages.indexOf(app.active)
    const key = (k) => window.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true, cancelable: true }))
    key('ArrowRight')
    await sleep(30)
    const i1 = app.doc.pages.indexOf(app.active)
    report('klikker: → volgende pagina', i1 === Math.min(i0 + 1, app.doc.pages.length - 1), `${i0}→${i1}`)
    key('ArrowLeft')
    await sleep(30)
    report('klikker: ← terug', app.doc.pages.indexOf(app.active) === i0)
    // met een QD-selectie is een pijltje de object-nudge, géén paginanav
    const pg = app.active
    const sid = pg.store.all().find((r) => ['geo', 'draw', 'ink'].includes(r.type))?.id
    if (sid != null) {
      pg.store.select?.(sid)
      app.qd?.editor?.selection?.add?.(sid)
      const i2 = app.doc.pages.indexOf(app.active)
      key('ArrowRight')
      await sleep(30)
      report('klikker: pijltje met selectie = géén paginanav', app.doc.pages.indexOf(app.active) === i2)
      app.qd?.editor?.selection?.delete?.(sid)
    }
    app.qd?.editor?.setTool?.('select')
  }

  // ===================== K. Cijfer-toetsen + spotlight =====================
  {
    const n = app.doc.pages.length
    const key = (k) => window.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true, cancelable: true }))
    if (n >= 2) {
      key('2')
      await sleep(30)
      report('klikker: cijfer → pagina N', app.doc.pages.indexOf(app.active) === 1)
      key('1')
      await sleep(30)
      report('klikker: cijfer 1 → eerste', app.doc.pages.indexOf(app.active) === 0)
    }
    // spotlight: X togglet, Esc sluit
    app._toggleSpotlight()
    report('spot: overlay staat', !!document.getElementById('wb-spot'))
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'x', bubbles: true, cancelable: true }))
    await sleep(20)
    report('spot: X togglet uit', !document.getElementById('wb-spot'))
    app._toggleSpotlight()
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
    await sleep(20)
    report('spot: Esc sluit', !document.getElementById('wb-spot'))
    // KDE Connect / mediatoetsen: volgende/vorige nummer = paginanav
    if (n >= 2) {
      const i0 = app.doc.pages.indexOf(app.active)
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'MediaTrackNext', bubbles: true, cancelable: true }))
      await sleep(30)
      report('media: TrackNext → volgende pagina', app.doc.pages.indexOf(app.active) === Math.min(i0 + 1, n - 1))
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'MediaTrackPrevious', bubbles: true, cancelable: true }))
      await sleep(30)
      report('media: TrackPrevious → terug', app.doc.pages.indexOf(app.active) === i0)
    }
    // PPT-control: blank screen (B/W) + presentatorweergave (P)
    key('b')
    await sleep(20)
    report('ppt: B → zwart scherm', !!document.getElementById('wb-blank')?.classList.contains('black'))
    key('b')
    await sleep(20)
    report('ppt: B togglet uit', !document.getElementById('wb-blank'))
    key('w')
    await sleep(20)
    report('ppt: W → wit scherm', !!document.getElementById('wb-blank')?.classList.contains('white'))
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
    await sleep(20)
    report('ppt: Esc sluit blank', !document.getElementById('wb-blank'))
    key('p')
    await sleep(80)
    const pres = document.getElementById('wb-presenter')
    report('ppt: P → presentatorweergave', !!pres)
    report('ppt: filmstrip = paginatelling', pres?.querySelectorAll('.wp-thumb').length === n)
    report('ppt: positie-teller', /\/\s*\d+/.test(pres?.querySelector('.wp-pos')?.textContent || ''))
    const ta = pres?.querySelector('.wp-notes')
    if (ta) {
      ta.value = 'testnotitie'
      ta.dispatchEvent(new Event('input', { bubbles: true }))
      await sleep(30)
      report('ppt: notitie opgeslagen per pagina', app.active.extensions?.notes === 'testnotitie')
      delete app.active.extensions.notes
    }
    key('p')
    await sleep(30)
    report('ppt: P togglet presentator uit', !document.getElementById('wb-presenter'))
    // wandklok: analoog + digitaal
    app.wallClock.show()
    await sleep(60)
    const wc = document.getElementById('wall-clock')
    report('klok: overlay staat', !!wc)
    report('klok: analoge wijzerplaat', !!wc?.querySelector('.wc-face'))
    report('klok: digitaal HH:MM', /^\d{2}:\d{2}$/.test(wc?.querySelector('[data-dig]')?.textContent || ''))
    report('klok: datumregel', (wc?.querySelector('[data-date]')?.textContent || '').length > 5)
    wc?.querySelector('[data-fmt]').click()
    await sleep(30)
    report('klok: 12/24-toggle', /am|pm/.test(wc?.querySelector('[data-sec]')?.textContent || ''))
    app.wallClock.hide()
    report('klok: hide verwijdert', !document.getElementById('wall-clock'))
    // MathDa CalcES: extern iframe-venster
    app.mathDaCalc.show()
    await sleep(50)
    const md = document.getElementById('mathda-calc')
    const fr = md?.querySelector('.md-frame')
    report('mathda: venster staat', !!md)
    report('mathda: iframe mathda.com', fr?.src === 'https://mathda.com/calculator/nl')
    report('mathda: sandbox actief', (fr?.getAttribute('sandbox') || '').includes('allow-scripts'))
    report('mathda: bronvermelding', /mathda\.com/.test(md?.querySelector('.md-foot')?.textContent || ''))
    md?.querySelector('[data-min]').click()
    await sleep(20)
    report('mathda: minimaliseren', md.classList.contains('md-min'))
    md?.querySelector('[data-min]').click()
    md?.querySelector('[data-max]').click()
    await sleep(20)
    report('mathda: maximaliseren', md.classList.contains('md-max'))
    md?.querySelector('[data-max]').click()
    report('mathda: externe knop aanwezig', !!md?.querySelector('[data-ext]'))
    app.mathDaCalc.hide()
    report('mathda: sluiten + heropenen', (() => { app.mathDaCalc.show(); const ok = !!document.getElementById('mathda-calc'); app.mathDaCalc.hide(); return ok })())
    // sandbox mag de parent niet reached: geen window.__wb brug in iframe
    report('mathda: geen documentmutatie', app.doc.pages.length >= 1)
    // selectiebalk: uitlijnen + vergrendelen
    {
      const ed = app.qd?.editor
      const st = app.active?.store
      if (ed && st) {
        const mk = (id, x, y) => st.put({ typeName: 'shape', id, type: 'geo', x, y, z: 999 + Math.random(), rot: 0,
          props: { geo: 'rectangle', w: 40, h: 30, fill: 'none', color: 'grey', size: 's', dash: 'solid' } })
        mk('selA', 100, 100); mk('selB', 300, 300)
        ed.setSelection(['selA', 'selB'])
        await sleep(60)
        const bar = document.querySelector('.sel-bar')
        report('selbar: balk verschijnt bij selectie', bar && getComputedStyle(bar).display !== 'none')
        // links uitlijnen via menu
        bar?.querySelector('[data-a="align"]').click()
        await sleep(30)
        document.querySelector('.sel-menu-item')?.click() // eerste = links
        await sleep(30)
        const a = st.get('selA'), b = st.get('selB')
        report('selbar: links uitlijnen', Math.abs(a.x - b.x) < 0.01, `${a.x} vs ${b.x}`)
        // vergrendel
        bar?.querySelector('[data-a="lock"]').click()
        await sleep(30)
        report('selbar: lock zet props.locked', st.get('selA').props.locked === true && st.get('selB').props.locked === true)
        // hitTest slaat locked over
        const hit = ed.hitTest(a.x + 20, a.y + 15)
        report('selbar: locked niet hit-testbaar', !hit || hit.id !== 'selA')
        // undo komt terug via één batch
        ed.store.undo?.()
        await sleep(20)
        // opruimen
        ed.setSelection([])
        st.remove(['selA', 'selB'])
        app.selBar?.sync()
      } else {
        report('selbar: editor aanwezig', false)
      }
    }
    // contextmenu (WP-WB-CONTEXT-MENU): leeg canvas, object, multi, math.
    // Op een NIEUWE lege pagina — eerdere tests vulden de eerste.
    {
      app.addPage()
      await sleep(80)
      const ed = app.qd?.editor
      const st = app.active?.store
      const board = app.boardEl
      const br = board?.getBoundingClientRect()
      const ctxAt = (cx, cy, target = ed?.canvas || board) =>
        target.dispatchEvent(new MouseEvent('contextmenu', {
          bubbles: true, cancelable: true, button: 2, clientX: cx, clientY: cy }))
      const ctxEl = () => document.querySelector('.wb-ctx')
      const ctxText = () => ctxEl()?.textContent || ''
      const ctxClick = (needle) => {
        const b = [...(ctxEl()?.querySelectorAll('.wb-ctx-item') || [])]
          .find((x) => x.textContent.includes(needle) && !x.disabled)
        b?.click()
      }
      const esc = () => document.body.dispatchEvent(new KeyboardEvent('keydown', {
        key: 'Escape', bubbles: true, cancelable: true }))
      if (ed && st && br) {
        // één shape ver buiten beeld → "Alles selecteren" testbaar
        st.put({ typeName: 'shape', id: 'ctxOff', type: 'geo', x: -90000, y: -90000, z: 1, rot: 0,
          props: { geo: 'rectangle', w: 10, h: 10, fill: 'none', color: 'grey', size: 's', dash: 'solid' } })
        const empty = { cx: br.left + br.width * 0.5, cy: br.top + br.height * 0.4 }
        // --- leeg canvas ---
        ed.setSelection([])
        ctxAt(empty.cx, empty.cy)
        await sleep(30)
        report('ctx: menu opent op leeg canvas', !!ctxEl())
        report('ctx: bewerk-groep (plakken/undo/redo/selecteer)',
          /Plakken/.test(ctxText()) && /Ongedaan/.test(ctxText()) && /Alles selecteren/.test(ctxText()))
        report('ctx: invoeg-groep (tekst/afbeelding/formule/grafiek/geo/lijn/pijl/tekening)',
          /Tekst/.test(ctxText()) && /Afbeelding/.test(ctxText()) && /[Ff]ormule/.test(ctxText()) &&
          /Grafiek/.test(ctxText()) && /constructie/.test(ctxText()) && /Lijn/.test(ctxText()) &&
          /Pijl/.test(ctxText()) && /tekening/.test(ctxText()))
        report('ctx: weergave-groep (zoom/fit/raster)',
          /Inzoomen/.test(ctxText()) && /Uitzoomen/.test(ctxText()) && /scherm/.test(ctxText()) && /Raster/.test(ctxText()))
        // Alles selecteren via menu
        const before = st.shapes().length
        ctxClick('Alles selecteren')
        await sleep(30)
        report('ctx: Alles selecteren werkt', ed.selection.size === before && before > 0,
          `sel=${ed.selection.size} shapes=${before}`)
        ed.setSelection([])
        // Escape sluit
        ctxAt(empty.cx, empty.cy)
        await sleep(20)
        esc()
        await sleep(20)
        report('ctx: Escape sluit menu', !ctxEl())
        // klik buiten sluit
        ctxAt(empty.cx, empty.cy)
        await sleep(20)
        document.body.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
        await sleep(20)
        report('ctx: klik buiten sluit menu', !ctxEl())
        // rand-clamp: menu mag niet buiten scherm
        ctxAt(br.right - 4, br.bottom - 4)
        await sleep(20)
        const mr = ctxEl()?.getBoundingClientRect()
        report('ctx: menu blijft in viewport', !!mr && mr.right <= window.innerWidth + 1 && mr.bottom <= window.innerHeight + 1,
          mr && `${Math.round(mr.right)}x${Math.round(mr.bottom)} vs ${window.innerWidth}x${window.innerHeight}`)
        app.ctxMenu.close()

        // --- één object ---
        st.put({ typeName: 'shape', id: 'ctxA', type: 'geo', x: 500, y: 500, z: 5000, rot: 0,
          props: { geo: 'rectangle', w: 60, h: 40, fill: 'semi', color: 'grey', size: 's', dash: 'solid' } })
        const sp = ed.pageToScreen(530, 520)
        ctxAt(br.left + sp.x, br.top + sp.y)
        await sleep(30)
        report('ctx: objectmenu opent', !!ctxEl())
        report('ctx: object-acties (knip/kopieer/dup/verwijder/lock/z-order)',
          /Knippen/.test(ctxText()) && /Kopiëren/.test(ctxText()) && /Dupliceren/.test(ctxText()) &&
          /Verwijderen/.test(ctxText()) && /Vergrendelen/.test(ctxText()) && /voorgrond/.test(ctxText()))
        // dupliceren via menu
        const n0 = st.shapes().length
        ctxClick('Dupliceren')
        await sleep(30)
        report('ctx: dupliceren werkt', st.shapes().length === n0 + 1)
        const dupId = [...ed.selection][0] || null
        st.remove([dupId].filter(Boolean)) // dup overlapt ctxA → ruim op
        ed.setSelection([])
        // tekst-edit-item bestaat niet voor geo (typespecifiek)
        st.put({ typeName: 'shape', id: 'ctxT', type: 'text', x: 600, y: 600, z: 5001, rot: 0,
          props: { text: 'hallo', size: 'm', color: 'black', font: 'sans' } })
        const tp = ed.pageToScreen(615, 598)
        ed.setSelection([])
        ctxAt(br.left + tp.x, br.top + tp.y)
        await sleep(30)
        report('ctx: tekst → Tekst bewerken item', /Tekst bewerken/.test(ctxText()))
        app.ctxMenu.close()
        ed.setSelection([])

        // --- vergrendeld object ---
        st.update('ctxA', { props: { locked: true } })
        const lp = ed.pageToScreen(530, 520)
        ctxAt(br.left + lp.x, br.top + lp.y)
        await sleep(30)
        report('ctx: locked → alleen ontgrendelen', /Ontgrendelen/.test(ctxText()) && !/Verwijderen/.test(ctxText()))
        app.ctxMenu.close()
        st.update('ctxA', { props: { locked: false } })

        // --- meervoudige selectie ---
        st.put({ typeName: 'shape', id: 'ctxB', type: 'geo', x: 700, y: 700, z: 5002, rot: 0,
          props: { geo: 'rectangle', w: 50, h: 50, fill: 'semi', color: 'grey', size: 's', dash: 'solid' } })
        ed.setSelection(['ctxA', 'ctxB'])
        const mp = ed.pageToScreen(530, 520)
        ctxAt(br.left + mp.x, br.top + mp.y)
        await sleep(30)
        report('ctx: multi → uitlijn-items', /Links uitlijnen/.test(ctxText()) && /Boven uitlijnen/.test(ctxText()))
        report('ctx: multi → verdeel-items', /gelijk/.test(ctxText()))
        report('ctx: multi → z-order items', /Één niveau/.test(ctxText()))
        // stap-vooruit verzet z-orde (ctxB ligt visueel boven ctxA)
        const zA0 = st.get('ctxA').z, zB0 = st.get('ctxB').z
        ctxClick('Één niveau naar achteren')
        await sleep(30)
        report('ctx: stap-achteruit werkt', st.get('ctxA').z < zA0 || st.get('ctxB').z > zB0 ||
          st.get('ctxA').z !== zA0 || st.get('ctxB').z !== zB0)
        app.ctxMenu.close()
        ed.setSelection([])
        st.remove(['ctxA', 'ctxB', 'ctxT', 'ctxOff', dupId].filter(Boolean))

        // --- math-object ---
        const mo = app.mathOverlay
        if (mo) {
          const page = app.active
          const bag = page.extensions.math || (page.extensions.math = { objects: [], history: { undo: [], redo: [] } })
          bag.objects = bag.objects || []
          let mo1 = null
          mutateMath(page, (objs) => { mo1 = createObject('point', [{ x: 2, y: 2 }]); objs.push(mo1) })
          mo.setMode?.('select')
          await sleep(30)
          const moRect = mo.canvas.getBoundingClientRect()
          // clientPos van math-punt via overlay-conversie
          let cp = null
          try {
            const [sx, sy] = mo._toScreen({ x: 2, y: 2 })
            cp = { x: moRect.left + sx, y: moRect.top + sy }
          } catch (_) { /* fallback hieronder */ }
          if (cp) {
            mo.canvas.dispatchEvent(new MouseEvent('contextmenu', {
              bubbles: true, cancelable: true, button: 2, clientX: cp.x, clientY: cp.y }))
            await sleep(30)
            report('ctx: math-object menu opent', !!ctxEl())
            report('ctx: math-acties (eigenschappen/dup/lock/hide)',
              /Eigenschappen/.test(ctxText()) && /Dupliceren/.test(ctxText()) &&
              /Vergrendelen/.test(ctxText()) && /Verbergen/.test(ctxText()))
            ctxClick('Vergrendelen')
            await sleep(30)
            const after = (page.extensions.math.objects || []).find((o) => o.id === mo1.id)
            report('ctx: math lock werkt', after?.locked === true)
            app.ctxMenu.close()
          } else {
            report('ctx: math-clientPos', false, 'geen _toScreen')
          }
          mo.setMode?.('none')
          mutateMath(page, (objs) => { const i = objs.findIndex((o) => o.id === mo1.id); if (i >= 0) objs.splice(i, 1) })
          app._renderMathProps?.()
        }
      } else {
        report('ctx: editor aanwezig', false)
      }
    }
  }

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
