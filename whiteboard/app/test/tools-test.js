// WP-Tools tests: les-sjablonen, lesklok (timer), rekenmachine.
// Boot de echte App via src/main.js (window.__wb); pure helpers
// (calcEval, parseDuration, TemplateStore) worden direct getest.
import '../src/main.js'
import { WhiteboardDocument } from '../src/document.js'
import { TemplateStore, documentFromTemplate, sanitizeTemplates, TEMPLATE_KEY } from '../src/templates.js'
import { calcEval, fmtCalc } from '../src/calculator.js'
import { LessonTimer, fmtDuration, parseDuration } from '../src/timer.js'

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
