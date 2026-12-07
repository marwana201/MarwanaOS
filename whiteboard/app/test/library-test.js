// WP-Library + WP-Background tests.
// Boot de echte App via src/main.js (window.__wb) — zelfde patroon
// als de overige suites. De bibliotheek is het startscherm; tests
// verbergen hem waar het board-focus nodig is.
import '../src/main.js'
import { WhiteboardDocument, Page } from '../src/document.js'
import { LibraryStore, LibraryView, emptyLibrary, sanitizeLibrary, libraryViewModel, librarySearch, LIBRARY_KEY } from '../src/library.js'
import { themeOf, THEMES, THEME_IDS } from '../../quickdraw/packages/core/src/index.js'
import { patternInfo } from '../src/backgrounds.js'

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
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

async function main() {
  const app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  const store = app.docStore
  const lib = app.library
  const ls = app.libraryStore

  // ===================== A. OPSTARTEN + STARTSCHERM =====================
  {
    report('boot: bibliotheek zichtbaar', !!document.getElementById('library-view'))
    report('boot: libraryStore geladen', ls instanceof LibraryStore && Array.isArray(ls.data.books))
    report('boot: huidige doc in recent', ls.data.recent.includes(app.doc.document_id), JSON.stringify(ls.data.recent.slice(0, 3)))
    // sluit voor board-tests
    lib.hide()
    report('hide: bibliotheek verdwijnt', !document.getElementById('library-view'))
    lib.show()
    report('show: bibliotheek terug', !!document.getElementById('library-view'))
    lib.hide()
  }

  // ===================== B. MODEL (puur) =====================
  {
    const mem = { _m: new Map(), getItem(k) { return this._m.get(k) ?? null }, setItem(k, v) { this._m.set(k, v) }, removeItem(k) { this._m.delete(k) } }
    const s = new LibraryStore(mem, 'test.lib')
    const b1 = s.addBook('Havo 1')
    const b2 = s.addBook('Havo 2')
    const c1 = s.addChapter(b1.id, 'Rekenen')
    const c2 = s.addChapter(b1.id, 'Breuken')
    const c3 = s.addChapter(b2.id, 'Meetkunde')
    report('model: boek aanmaken', !!b1.id && s.data.books.length === 2)
    report('model: hoofdstuk aanmaken', !!c1.id && c2.id !== c1.id)
    s.moveLesson('d1', { chapter: c1 })
    s.moveLesson('d2', { chapter: c1 })
    s.moveLesson('d3', { chapter: c2 })
    s.moveLesson('d4', { chapter: c3 })
    report('model: lessen in hoofdstuk', c1.lessons.join() === 'd1,d2' && c3.lessons[0] === 'd4')
    report('model: locate', s.locate('d3').chapter.id === c2.id && s.locate('d9') === null)
    // verplaatsen tussen hoofdstukken
    s.moveLesson('d3', { chapter: c3 })
    report('model: verplaats tussen hoofdstukken', c2.lessons.length === 0 && c3.lessons.join() === 'd4,d3')
    // hoofdstuk tussen boeken
    s.moveChapterToBook(b1.id, c3.id, b2.id) // c3 zit in b2 al → false
    report('model: chapter-verplaats zelfde boek geweigerd', s.moveChapterToBook(b1.id, c3.id, b2.id) === false)
    s.moveChapterToBook(b2.id, c3.id, b1.id)
    report('model: chapter-verplaats tussen boeken', b1.chapters.map((c) => c.id).includes(c3.id) && !b2.chapters.length)
    // herordenen
    s.moveBook(b1.id, 1); s.moveBook(b1.id, -1)
    report('model: boek-volgorde', s.data.books[0].id === b1.id)
    s.moveLessonInChapter(b1.id, c1.id, 'd2', -1)
    report('model: les-volgorde in hoofdstuk', c1.lessons.join() === 'd2,d1')
    // unorganize → losse les
    s.unorganize('d1')
    report('model: haal uit boek → losse les', !s.isOrganized('d1') && s.data.loose.includes('d1') && c1.lessons.join() === 'd2')
    // verwijderen: lessen → los
    const nLoose = s.data.loose.length
    s.deleteChapter(b1.id, c1.id)
    report('model: chapter-verwijder → lessen los', s.data.loose.filter((x) => x === 'd2').length === 1)
    s.deleteBook(b1.id)
    report('model: boek-verwijder → alles los', s.data.books.length === 1 && s.data.loose.includes('d3'))
    // persistence-roundtrip
    const s2 = new LibraryStore(mem, 'test.lib')
    report('model: herlaad behoudt structuur', s2.data.books.length === 1 && s2.data.recent.length === s.data.recent.length)
    // sanitize: kapotte data
    const bad = sanitizeLibrary({ books: [{ id: 'x', name: 'B', chapters: [{ id: 'y', name: 'C', lessons: ['a', 'a', 5, 'b'] }] }], loose: ['a', 'a'], recent: 'x' })
    report('model: sanitize dedupe', bad.books[0].chapters[0].lessons.join() === 'a,b' && bad.loose.join() === 'a' && bad.recent.length === 0)
    // recent cap
    const s3 = new LibraryStore(mem, 'test.lib2')
    for (let i = 0; i < 20; i++) s3.recordOpen('r' + i)
    report('model: recent cap ≤12', s3.data.recent.length === 12 && s3.data.recent[0] === 'r19')
  }

  // ===================== C. VIEW-MODEL + ZOEKEN =====================
  {
    const mem = { _m: new Map(), getItem(k) { return this._m.get(k) ?? null }, setItem(k, v) { this._m.set(k, v) } }
    const s = new LibraryStore(mem, 'test.vm')
    const docs = [
      { document_id: 'L1', document_name: 'Getallen en verzamelingen', modified_at: '2025-01-02T00:00:00Z' },
      { document_id: 'L2', document_name: 'Breuken optellen', modified_at: '2025-01-03T00:00:00Z' },
      { document_id: 'L3', document_name: 'Losse les', modified_at: '2025-01-01T00:00:00Z' },
      { document_id: 'L4', document_name: 'Verwijderde les', modified_at: '2025-01-04T00:00:00Z' },
    ]
    const b = s.addBook('Havo 1')
    const c = s.addChapter(b.id, 'Rekenen')
    s.moveLesson('L1', { chapter: c })
    s.moveLesson('L2', { chapter: c })
    const vm = libraryViewModel(s, docs)
    report('vm: boek met lessen', vm.books.length === 1 && vm.books[0].chapters[0].lessons.length === 2)
    // ongeregistreerde docs sorteren modified-aflopend (L4=01-04 > L3=01-01)
    report('vm: losse lessen automatisch', vm.loose.map((l) => l.id).join() === 'L4,L3', vm.loose.map((l) => l.id).join())
    const hits = librarySearch(s, docs, 'breuken')
    report('vm: zoeken lesnaam', hits.length === 1 && hits[0].id === 'L2' && hits[0].path.includes('Havo 1'))
    const hits2 = librarySearch(s, docs, 'rekenen')
    report('vm: zoeken hoofdstuknaam', hits2.length === 2, String(hits2.length))
    const hits3 = librarySearch(s, docs, 'havo')
    report('vm: zoeken boeknaam', hits3.length === 2)
    const hits4 = librarySearch(s, docs, 'bestaat niet')
    report('vm: zoeken geen hit', hits4.length === 0)
  }

  // ===================== D. LIVE BIBLIOTHEEK UI =====================
  {
    // extra docs in de backend zetten (zonder te openen)
    const extra = []
    for (const [nm, id] of [['Testles Alpha', 't-alpha'], ['Testles Beta', 't-beta'], ['Testles Gamma', 't-gamma']]) {
      const d = WhiteboardDocument.create(nm)
      d.document_id = id
      store.backend.save(JSON.stringify(d.toJSON()))
      extra.push(id)
    }
    lib.show()
    await sleep(30)
    const items = [...document.querySelectorAll('#library-view .lib-item')]
    const names = items.map((el) => el.querySelector('.lib-item-title')?.textContent || '')
    report('ui: nieuwe lessen zichtbaar als losse les', extra.every((id) => names.some((n) => n.includes('Testles'))), names.slice(0, 6).join('|'))
    report('ui: secties aanwezig', !!document.querySelector('.lib-sec-title'))
    // boek aanmaken via store + her-renderen
    const bk = ls.addBook('Testboek')
    const ch = ls.addChapter(bk.id, 'Testhoofdstuk')
    ls.moveLesson('t-alpha', { chapter: ch })
    lib.render()
    await sleep(20)
    const bookCard = [...document.querySelectorAll('#library-view .lib-item')].find((el) => el.querySelector('.lib-item-title')?.textContent === 'Testboek')
    report('ui: boekkaart zichtbaar', !!bookCard)
    // boek openen → hoofdstukzicht
    bookCard.querySelector('.lib-item-main').click()
    await sleep(20)
    const chRow = [...document.querySelectorAll('#library-view .lib-item')].find((el) => el.querySelector('.lib-item-title')?.textContent === 'Testhoofdstuk')
    report('ui: boek→hoofdstuk overzicht', !!chRow)
    chRow.querySelector('.lib-item-main').click()
    await sleep(20)
    const lesRow = [...document.querySelectorAll('#library-view .lib-item')].find((el) => el.querySelector('.lib-item-title')?.textContent === 'Testles Alpha')
    report('ui: hoofdstuk→lessen', !!lesRow)
    // les openen → bibliotheek sluit + doc laadt
    lesRow.querySelector('.lib-item-main').click()
    await sleep(60)
    report('ui: les openen sluit bibliotheek', !document.getElementById('library-view'))
    report('ui: juiste doc geladen', app.doc.document_id === 't-alpha', app.doc.document_id)
    report('ui: recent bijgewerkt', ls.data.recent[0] === 't-alpha')
    lib.show(); await sleep(20)
    // terug naar home
    if (lib.level) { lib.level = null; lib.render() }
  }

  // ===================== E. ACHTERGRONDKLEUREN (WP-Background) =====================
  {
    report('bg: cream hex', themeOf('cream').background === '#FFEACD', themeOf('cream').background)
    report('bg: sage hex', themeOf('sage').background === '#D0F0C0', themeOf('sage').background)
    report('bg: aqua hex', themeOf('aqua').background === '#BCD4E6', themeOf('aqua').background)
    // RGB-check via hex→rgb
    const rgb = (hex) => { const n = parseInt(hex.slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255] }
    report('bg: crème RGB 255,234,205', rgb(themeOf('cream').background).join() === '255,234,205')
    report('bg: groen RGB 208,240,192', rgb(themeOf('sage').background).join() === '208,240,192')
    report('bg: aqua RGB 188,212,230', rgb(themeOf('aqua').background).join() === '188,212,230')
    report('bg: Theme_ids bevat alle vijf', ['light', 'dark', 'cream', 'sage', 'aqua'].every((t) => THEME_IDS.includes(t)), THEME_IDS.join())
    // inkt/raster geërfd van light → consistent met bestaande pastel-papers
    report('bg: cream erft light-ink', themeOf('cream').colors === themeOf('light').colors && themeOf('cream').grid === themeOf('light').grid)
    // setTheme → selfde crossfade-pad als light/dark
    const ed = app.qd?.editor
    if (ed) {
      const before = ed.theme.id
      ed.setTheme('cream')
      await sleep(30)
      report('bg: setTheme cream werkt', ed.theme.id === 'cream' && ed.theme.background === '#FFEACD')
      report('bg: theme-event per pagina opgeslagen', app.active.background.theme === 'cream', app.active.background.theme)
      const rm = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
      const fade = document.querySelector('.qd-theme-fade')
      report('bg: crossfade-animatie zelfde pad', !!rm || !!fade, rm ? 'reduced-motion' : 'fade-element')
      ed.setTheme(before)
      await sleep(20)
      report('bg: terugzetten werkt', ed.theme.id === before)
    } else report('bg: editor aanwezig', false)
    // bg-popover toont 5 opties
    lib.hide()
    const fakeAnchor = { getBoundingClientRect: () => ({ left: 100, bottom: 100, right: 120, top: 90, width: 20, height: 20 }) }
    app._openBgPopover(fakeAnchor)
    await sleep(20)
    const opts = [...document.querySelectorAll('#bg-pop .bg-theme .bg-opt')]
    report('bg: popover 5 themaopties', opts.length === 5, String(opts.length))
    report('bg: popover labels', opts.map((b) => b.textContent).join('|').includes('Warm crème') && opts.map((b) => b.textContent).join('|').includes('Aqua'))
    app._closeBgPopover()
    // patronen werken nog (grid + cream)
    const page = app.active
    page.background.theme = 'cream'; page.background.pattern = 'grid-fine'; page._contentV++
    app.qd.editor.requestRender()
    await sleep(30)
    // combi is geldig: page lost zijn eigen theme op aan de renderer;
    // de editor.theme wisselt pas bij paginawissel/herlaad — geen crash.
    report('bg: patroon+thema combi geen crash',
      page.effectiveTheme(app.doc.settings.theme) === 'cream' &&
      patternInfo(page.effectivePattern(app.doc.settings.grid)).kind === 'grid')
    page.background.pattern = null
    page.background.theme = null
    page._contentV++
  }

  // ===================== F. ONAFHANKELIJKE ACHTERGROND PER PAGINA =====================
  {
    // doc met 5 pagina's, elk een eigen theme
    const doc = WhiteboardDocument.create('BG-test')
    doc.document_id = 'bg-test-doc'
    const themes = ['dark', 'light', 'cream', 'sage', 'aqua']
    // create() maakt 1 pagina; voeg er 4 toe
    const { addPage } = await import('../src/document.js')
    for (let i = 1; i < 5; i++) addPage(doc, { name: 'P' + (i + 1) })
    doc.pages.forEach((p, i) => { p.background.theme = themes[i]; p.page_name = 'Dia ' + (i + 1) })
    store.backend.save(JSON.stringify(doc.toJSON()))
    await app.openDocumentById('bg-test-doc')
    await sleep(30)
    report('bg5: doc geladen', app.doc.document_id === 'bg-test-doc' && app.doc.pages.length === 5)
    const got = []
    for (let i = 0; i < 5; i++) {
      app.activatePage(app.doc.pages[i])
      await sleep(40)
      got.push(app.qd.editor.theme.id)
      // sla camera op zoals activatePage doet
      app.doc.pages[i].camera = { ...app.qd.editor.camera }
    }
    report('bg5: vijf paging fondo', got.join() === themes.join(), got.join())
    // pagina 2 (wit) wijzigen naar zwart → anderen mogen niet meebewegen
    app.activatePage(app.doc.pages[1])
    await sleep(30)
    app.qd.editor.setTheme('dark')
    await sleep(20)
    const themesAfter = app.doc.pages.map((p) => p.background.theme)
    report('bg5: wijziging alleen eigen pagina', themesAfter[1] === 'dark' && themesAfter[0] === 'dark' && themesAfter[2] === 'cream' && themesAfter[3] === 'sage' && themesAfter[4] === 'aqua', themesAfter.join())
    // serialize → fromJSON → themes behouden
    const json = JSON.parse(JSON.stringify(app.doc.toJSON()))
    const doc2 = WhiteboardDocument.fromJSON(json)
    report('bg5: roundtrip behoudt themes', doc2.pages.map((p) => p.background.theme).join() === themesAfter.join(), doc2.pages.map((p) => p.background.theme).join())
    // ondubbelzinnig: pagina's mét null-theme erven doc-default
    doc2.pages[0].background.theme = null
    report('bg5: null-theme → docdefault', doc2.pages[0].effectiveTheme(doc2.settings.theme) === doc2.settings.theme)
    // opslaan+heropen via backend
    store.backend.save(JSON.stringify(app.doc.toJSON()))
    await app.openDocumentById('bg-test-doc')
    await sleep(30)
    report('bg5: heropen behaalt eigen thema\'s', app.doc.pages.map((p) => p.background.theme).join() === themesAfter.join())
    app.activatePage(app.doc.pages[4])
    await sleep(30)
    report('bg5: editor aqua actief', app.qd.editor.theme.background === '#BCD4E6', app.qd.editor.theme.background)
    // paginawissel terug: geen "verkeerde" kleur
    app.activatePage(app.doc.pages[0])
    await sleep(30)
    report('bg5: terug naar pagina1 eigen kleur', app.qd.editor.theme.id === 'dark')
    // nieuwe pagina krijgt docdefault (geen override)
    const np = new Page({ page_name: 'Nieuw' })
    report('bg5: nieuwe pagina theme=null', np.background.theme === null)
    // duplicaat behoudt achtergrond
    const { duplicatePage } = await import('../src/document.js')
    const dup = duplicatePage(app.doc, app.doc.pages[4])
    report('bg5: duplicaat aqua', dup.background.theme === 'aqua')
    // : ongeldige theme-id → null (fallback), geen crash
    const old = new Page({ page_name: 'Oud', background: { theme: 'sepia' } })
    report('bg5: onbekende theme → null', old.background.theme === null)
  }

  // ===================== G. OPSCHONING =====================
  {
    // verwijder testdocs
    for (const id of ['t-alpha', 't-beta', 't-gamma', 'bg-test-doc']) {
      try { store.backend.remove(id) } catch {}
    }
    // library opschonen van testrefs
    ls.data.books = ls.data.books.filter((b) => b.name !== 'Testboek')
    ls.data.loose = ls.data.loose.filter((id) => !['t-alpha', 't-beta', 't-gamma'].includes(id))
    ls.save()
    lib.hide()
    report('cleanup: testobjecten opgeruimd', true)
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
