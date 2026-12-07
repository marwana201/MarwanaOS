// Lesson IPC tests (G4.7.4) — insertLesson(), payload-validatie,
// documentlevenscyclus, atomiciteit en read-back hooks.
// Boot de echte App via src/main.js (zelfde patroon als
// history-unified-test.js); window.__wb is de App-instantie.

import '../src/main.js'
import { mathObjects } from '../src/math/index.js'
import { uniUndo, uniCanUndo } from '../src/history.js'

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

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

function qdCount(page) { return page ? page.store.size : -1 }
function mathCount(page) { return page ? mathObjects(page).length : -1 }

// ---------- fixtures ----------
const GOOD_SPEC = {
  spec_version: '1.0',
  title: 'Les: testles',
  pages: [
    { name: 'Intro', items: [
      { kind: 'text', x: 40, y: 40, text: 'Titel van de les', size: 22, color: '#EAF3F8' },
      { kind: 'text', x: 40, y: 90, text: 'Uitleg alinea', size: 15 },
      { kind: 'formula', x: 40, y: 140, latex: 'E = mc^2' },
    ]},
    { name: 'Oefeningen', items: [
      { kind: 'function', x: 40, y: 40, expr: 'x^2', label: 'f(x) = x^2' },
      { kind: 'segment', pts: [[40, 300], [300, 300]], color: '#2563EB' },
      { kind: 'text', x: 40, y: 340, text: 'Opgave 1', size: 16 },
    ]},
  ],
}

const BAD_SPECS = [
  ['geen object', null],
  ['array', []],
  ['lege titel', { title: '  ', pages: [{ name: 'p', items: [] }] }],
  ['geen pagina\'s', { title: 't', pages: [] }],
  ['te veel pagina\'s', { title: 't', pages: Array.from({ length: 31 }, () => ({ name: 'p', items: [] })) }],
  ['onbekend kind', { title: 't', pages: [{ name: 'p', items: [{ kind: 'script', text: 'x' }] }] }],
  ['x niet numeriek', { title: 't', pages: [{ name: 'p', items: [{ kind: 'text', x: 'abc', y: 0, text: 'x' }] }] }],
  ['items ontbreekt', { title: 't', pages: [{ name: 'p' }] }],
  ['text ontbreekt', { title: 't', pages: [{ name: 'p', items: [{ kind: 'text', x: 0, y: 0 }] }] }],
]

// ---------- tests ----------
async function main() {
  const app = await waitApp()
  report('app geBOOT', !!app)
  if (!app) { summary.textContent = 'FAIL — geen app'; return }

  // --- validatie ---
  const v = app._validateLessonPayload(GOOD_SPEC)
  report('valid payload geaccepteerd', v.ok === true && v.pages.length === 2)

  for (const [name, spec] of BAD_SPECS) {
    const r = app._validateLessonPayload(spec)
    report(`reject: ${name}`, r.ok === false && typeof r.error === 'string')
  }

  // te veel items op één pagina
  const tooMany = { title: 't', pages: [{ name: 'p', items:
    Array.from({ length: 401 }, () => ({ kind: 'text', x: 0, y: 0, text: 'x' })) }] }
  report('reject: >400 items/pagina', app._validateLessonPayload(tooMany).ok === false)

  // --- baseline: bestaand document blijft bewaard ---
  const oldDocId = app.doc.document_id
  const oldDocName = app.doc.document_name
  // percentual van het oude doc in de store
  const oldPages = app.doc.pages.length

  // --- insertLesson happy path ---
  const beforeDocs = app.docStore.backend.list().length
  const res = await app.insertLesson(GOOD_SPEC)
  report('insertLesson ok', res.ok === true, JSON.stringify(res).slice(0, 120))
  report('resultaatvelden',
    typeof res.document_id === 'string' && res.document_id !== oldDocId &&
    res.page_count === 2 && res.object_count > 0)
  report('doc is NIEUW document', app.doc.document_id === res.document_id &&
    app.doc.document_name === 'Les: testles')
  report('pagina-namen', app.doc.pages[0].page_name === 'Intro' &&
    app.doc.pages[1].page_name === 'Oefeningen')
  // p1: 2× text (QD) + formula (math-object) → qd=2, math=1
  report('QD-records p1', qdCount(app.doc.pages[0]) === 2,
    `qd=${qdCount(app.doc.pages[0])}`)
  report('math object p1 (formula)', mathCount(app.doc.pages[0]) === 1,
    `math=${mathCount(app.doc.pages[0])}`)
  // p2: function + segment (math) + text (QD) → qd=1, math=2
  report('math object p2 (function+segment)', mathCount(app.doc.pages[1]) === 2,
    `math=${mathCount(app.doc.pages[1])}`)
  report('QD-records p2', qdCount(app.doc.pages[1]) === 1,
    `qd=${qdCount(app.doc.pages[1])}`)
  report('uni-history per pagina', uniCanUndo(app.doc.pages[0]) === true &&
    uniCanUndo(app.doc.pages[1]) === true)

  // --- oude doc onaangeroerd in bibliotheek ---
  await app.docStore.flush().catch(() => {})
  const docs = app.docStore.backend.list()
  report('oude doc nog in bibliotheek', docs.length >= beforeDocs &&
    docs.some((d) => d.document_id === oldDocId),
    `docs=${docs.length}`)
  const reopened = await app.docStore.openDocument(oldDocId)
  report('oude doc heropenbaar', !!reopened &&
    reopened.pages.length === oldPages &&
    reopened.document_name === oldDocName)

  // --- persist: lesdocument opslaan + heropenen ---
  await app.docStore.flush()
  const lesDoc = await app.docStore.openDocument(res.document_id)
  report('lesdocument heropenbaar', !!lesDoc &&
    lesDoc.pages.length === 2 &&
    lesDoc.pages[1].page_name === 'Oefeningen' &&
    qdCount(lesDoc.pages[0]) === 2 &&
    mathCount(lesDoc.pages[1]) === 2,
    lesDoc ? `p0qd=${qdCount(lesDoc.pages[0])} p1math=${mathCount(lesDoc.pages[1])}` : 'geen doc')

  // --- undo op lespagina ---
  app.activatePage(app.doc.pages[1])
  await sleep(60)
  const qdBefore = qdCount(app.active)
  const mathBefore = mathCount(app.active)
  const undone = uniUndo(app.active)
  report('undo werkt op lespagina', undone === true &&
    (qdCount(app.active) < qdBefore || mathCount(app.active) < mathBefore),
    `qd ${qdBefore}→${qdCount(app.active)} math ${mathBefore}→${mathCount(app.active)}`)

  // --- invalid payload: geen nieuw document ---
  const docIdBefore = app.doc.document_id
  const badRes = await app.insertLesson({ title: 'x', pages: [
    { name: 'p', items: [{ kind: 'hacker', x: 0, y: 0 }] }] })
  report('invalid payload geweigerd', badRes.ok === false &&
    app.doc.document_id === docIdBefore,
    badRes.error)

  // --- gestructureerde errors voor overgeslagen items ---
  const skipRes = await app.insertLesson({ title: 'Les: skips', pages: [
    { name: 'p', items: [
      { kind: 'text', x: 0, y: 0, text: 'oké' },
      { kind: 'function', x: 0, y: 50, expr: '((((', label: 'slecht' },
    ] }] })
  // slechter expr → createObject gooit → item overgeslagen, document komt er
  report('deels overgeslagen items gemeld', skipRes.ok === true &&
    Array.isArray(skipRes.errors),
    JSON.stringify(skipRes.errors || []))

  // --- G: fout tijdens documentopbouw → origen document intact ---
  const docIdPreFail = app.doc.document_id
  // R1: backend is localStorage-persistent over runs — legacy
  // 'Les: testles'-docs van eerdere runs zijn legitim; de assert
  // geldt voor NIEUWE ids sinds vóór deze falende insert.
  const lessonIdsBefore = new Set(app.docStore.backend.list()
    .filter((d) => d.document_name === 'Les: testles')
    .map((d) => d.document_id))
  const origCommit = app._commitExternalParts
  let calls = 0
  app._commitExternalParts = function (page, q, m, opts) {
    calls++
    if (calls === 2) throw new Error('gesimuleerde commit-fout p2')
    return origCommit.call(this, page, q, m, opts)
  }
  const failRes = await app.insertLesson(GOOD_SPEC)
  app._commitExternalParts = origCommit
  report('fout halverwege → ok:false', failRes.ok === false,
    failRes.error)
  report('origineel document intact na fout',
    app.doc.document_id === docIdPreFail)
  // en het half-gebouwde lesdocument is nooit persisted:
  await app.docStore.flush().catch(() => {})
  const docsAfterFail = app.docStore.backend.list()
  const lessonDocs = docsAfterFail.filter(
    (d) => d.document_name === 'Les: testles')
  const newLessonDocs = lessonDocs.filter(
    (d) => !lessonIdsBefore.has(d.document_id))
  report('geen half document in bibliotheek',
    newLessonDocs.length === 0 &&
    lessonDocs.some((d) => d.document_id === res.document_id),
    `new=${newLessonDocs.length} total=${lessonDocs.length}`)

  // --- _reportState / _postLessonResult zijn fire-and-forget ---
  let threw = false
  try { app._reportState(); app._postLessonResult('x', { ok: true }) }
  catch { threw = true }
  report('state/report hooks niet-fataal', !threw)

  // ================= M6-4: durable request_id dedup =================
  // De host is in-memory; na hostherstart kent hij een rid niet meer.
  // De webapp moet een herhaalde les-job met een bekende rid NOOIT
  // opnieuw inserten — het opgeslagen resultaat wordt her-POSTt.
  localStorage.removeItem('marwanaos.whiteboard.lesson_results')

  // store roundtrip + corruptie-bestendigheid
  app._lessonResultPut('m64-a', { ok: true, document_id: 'd1' })
  report('M6-4 result store roundtrip',
    app._lessonResultGet('m64-a')?.document_id === 'd1')
  localStorage.setItem('marwanaos.whiteboard.lesson_results', '{{{')
  report('M6-4 corrupte store → graceful',
    app._lessonResultGet('m64-a') === null &&
    Object.keys(app._lessonResultsRead()).length === 0)
  localStorage.removeItem('marwanaos.whiteboard.lesson_results')

  // FIFO-grens: 105 rids → oudste verdwijnt, nieuwste blijft
  for (let i = 0; i < 105; i++) {
    app._lessonResultPut(`m64-fifo-${i}`, { ok: true, i })
  }
  report('M6-4 result store FIFO ≤100',
    app._lessonResultGet('m64-fifo-0') === null &&
    app._lessonResultGet('m64-fifo-104')?.i === 104)
  localStorage.removeItem('marwanaos.whiteboard.lesson_results')

  // end-to-end via drainQueue: zelfde rid twee keer → één document,
  // resultaat twee keer ge-POSTt (tweede keer = replay na "herstart")
  const docsBeforeDedup = app.docStore.backend.list().length
  const posted = []
  const origFetch = window.fetch
  window.fetch = (url, opts) => {
    if (typeof url === 'string' && url.includes('__wb_lesson_result')) {
      try { posted.push(JSON.parse(opts && opts.body)) } catch {}
      return Promise.resolve({ ok: true })
    }
    return origFetch(url, opts)
  }
  const dedupRid = 'm64-dedup-e2e'
  window.__wbDrainQueue([{ __lesson__: true, request_id: dedupRid,
                           payload: GOOD_SPEC }])
  await sleep(400)
  const docsAfterFirst = app.docStore.backend.list().length
  window.__wbDrainQueue([{ __lesson__: true, request_id: dedupRid,
                           payload: GOOD_SPEC }])
  await sleep(400)
  const docsAfterSecond = app.docStore.backend.list().length
  window.fetch = origFetch
  localStorage.removeItem('marwanaos.whiteboard.lesson_results')
  report('M6-4 dedup: geen dubbel document',
    docsAfterFirst === docsBeforeDedup + 1 &&
    docsAfterSecond === docsAfterFirst,
    `docs ${docsBeforeDedup}→${docsAfterFirst}→${docsAfterSecond}`)
  report('M6-4 dedup: resultaat her-POSTt',
    posted.filter((p) => p && p.request_id === dedupRid).length >= 2,
    `posts=${posted.filter((p) => p && p.request_id === dedupRid).length}`)

  // ================= M6-5: lesprofiel-payload (thema/dia-eigenschappen) =====
  localStorage.removeItem('marwanaos.whiteboard.lesson_results')

  const PROFILE_SPEC = {
    spec_version: '1.0',
    profile: 'personalized_nine_slide',
    title: 'Les: profilettest',
    theme: 'light',
    pages: [
      { name: '01 — Welkom',
        background: { theme: 'light', pattern: 'blank' },
        format: { preset: 'free', width: 1280, height: 720 },
        items: [{ kind: 'text', x: 56, y: 56, text: 'Welkom! 👋',
                  size: 30, color: '#111827' }] },
      { name: '02 — Quiz',
        background: { theme: 'light', pattern: 'blank' },
        format: { preset: 'free', width: 1280, height: 720 },
        items: [{ kind: 'text', x: 56, y: 52,
                  text: 'Weten jullie het nog?', size: 30 }] },
    ],
  }

  // validatie accepteert_profiel/thema/background/format
  const pv = app._validateLessonPayload(PROFILE_SPEC)
  report('M6-5 profiel-spec geaccepteerd',
    pv.ok === true && pv.theme === 'light' && pv.profile ===
      'personalized_nine_slide' &&
    pv.pages[0].background?.theme === 'light' &&
    pv.pages[0].format?.preset === 'free',
    JSON.stringify(pv).slice(0, 140))

  // ongeldige varianten worden geweigerd
  const badTheme = { ...PROFILE_SPEC, theme: 'sepia' }
  report('M6-5 reject: ongeldig thema',
    app._validateLessonPayload(badTheme).ok === false)
  const badBg = JSON.parse(JSON.stringify(PROFILE_SPEC))
  badBg.pages[0].background.theme = 'neon'
  report('M6-5 reject: ongeldige background.theme',
    app._validateLessonPayload(badBg).ok === false)
  const badFmt = JSON.parse(JSON.stringify(PROFILE_SPEC))
  badFmt.pages[0].format.width = -5
  report('M6-5 reject: ongeldige format.width',
    app._validateLessonPayload(badFmt).ok === false)
  const badProf = { ...PROFILE_SPEC, profile: 42 }
  report('M6-5 reject: ongeldig profile-type',
    app._validateLessonPayload(badProf).ok === false)

  // generieke spec zonder de nieuwe velden blijft werken
  const gv = app._validateLessonPayload(GOOD_SPEC)
  report('M6-5 generieke spec nog geldig',
    gv.ok === true && gv.theme === null && gv.profile === null)

  // insertLesson passt theme/background/format toe op het document
  const profRes = await app.insertLesson(PROFILE_SPEC)
  report('M6-5 insertLesson ok + profile-echo',
    profRes.ok === true &&
    profRes.profile === 'personalized_nine_slide' &&
    profRes.theme === 'light',
    JSON.stringify(profRes).slice(0, 160))
  if (profRes.ok) {
    const p0 = app.doc.pages[0]
    report('M6-5 doc-thema light + dia-achtergrond light/blank',
      app.doc.settings.theme === 'light' &&
      p0.background.theme === 'light' &&
      p0.background.pattern === 'blank',
      `theme=${app.doc.settings.theme} bg=${p0.background.theme}/` +
      `${p0.background.pattern}`)
    report('M6-5 dia-formaat 1280x720',
      p0.format?.preset === 'free' && p0.format?.width === 1280 &&
      p0.format?.height === 720,
      JSON.stringify(p0.format))
    report('M6-5 pagina-namen van profieldia\'s',
      app.doc.pages[0].page_name === '01 — Welkom' &&
      app.doc.pages[1].page_name === '02 — Quiz',
      app.doc.pages.map((p) => p.page_name).join(' | '))
  }

  summary.textContent = `${passed} passed, ${failed} failed`
  summary.className = failed ? 'fail' : 'pass'
}

main().catch((e) => {
  report('uitzondering', false, String(e?.stack || e))
  summary.textContent = 'uitzondering — zie console'
})
