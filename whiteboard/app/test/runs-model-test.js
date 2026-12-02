// Rich Text run-model tests (3C.9R1-B) — normalisatie, plaintext-
// mirror, range-operaties, opslag- en compatibiliteit (snapshot,
// duplicaat, paste, lesmodus). Boot de echte App via src/main.js.

import '../src/main.js'
import { addPage, removePage } from '../src/document.js'
import { cloneDocumentForLesson } from '../src/lesson.js'
import {
  normalizeRuns, mergeAdjacentRuns, runsToPlainText, plainTextToRuns,
  splitRunAt, applyStyleToRange, effectiveRuns, plainTextOf,
  runsForStorage, propsWithRuns, propsWithPlainText, syncRichText,
  RUN_STYLE_KEYS,
} from '../../quickdraw/packages/core/src/richtext.js'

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
const j = (x) => JSON.stringify(x)

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

// shape-fabriek voor text/note met optionele runs
function textShape(id, props = {}) {
  return { id, typeName: 'shape', type: 'text', x: 100, y: 100, rot: 0, z: 1,
    props: { text: '', color: 'black', size: 'm', font: 'draw', autosize: true, scale: 1, ...props } }
}
function runsOf(...segs) {
  // shorthand: runsOf('a', {b:1}, 'bc') → afwisselend tekst/style
  const out = []
  for (const s of segs) {
    if (typeof s === 'string') { const l = out[out.length - 1]; if (l && !l.style) l.text += s; else out.push({ text: s }) }
    else { const prev = out[out.length - 1]; if (prev && !prev.style) prev.style = s; else out.push({ text: '', style: s }) }
  }
  return out.filter((r) => r.text)
}

async function run() {
  const app = await waitApp()
  if (!app) { report('boot', false); return }
  const addedPages = []
  const page = addPage(app.doc, { name: 'RunsModel' })
  addedPages.push(page)
  app.activatePage(page)
  await sleep(40)
  const ed = app.qd.editor

  // ============ A. Normalisatie ============
  {
    report('norm: lege runs verwijderd',
      normalizeRuns([{ text: '' }, { text: 'a' }, { text: '', style: { b: 1 } }]).length === 1)
    report('norm: identieke aangrenzende stijlen gemerged',
      j(normalizeRuns([{ text: 'a', style: { b: 1 } }, { text: 'b', style: { b: 1 } }])) ===
      j([{ text: 'ab', style: { b: true } }]))
    report('norm: verschillende stijlen behouden',
      normalizeRuns([{ text: 'a', style: { b: 1 } }, { text: 'b' }]).length === 2)
    report('norm: ontbrekende style → canoniek zonder style-key',
      !('style' in normalizeRuns([{ text: 'a' }])[0]))
    report('norm: onbeduidende style-waarden gestript',
      j(normalizeRuns([{ text: 'a', style: { b: false, i: null, u: '', color: '', font: 'sans' } }])[0]) ===
      j({ text: 'a', style: { font: 'sans' } }))
    report('norm: mergeAdjacentRuns ≡ normalizeRuns',
      j(mergeAdjacentRuns([{ text: 'a', style: { i: 1 } }, { text: 'b', style: { i: 1 } }])) ===
      j([{ text: 'ab', style: { i: true } }]))
    report('norm: niet-array → []', normalizeRuns(undefined).length === 0 && normalizeRuns('x').length === 0)
    report('norm: lege array → []', normalizeRuns([]).length === 0)
    // niet-mutatie
    const src = [{ text: 'a', style: { b: 1 } }, { text: '', style: {} }]
    const frozen = JSON.parse(JSON.stringify(src))
    normalizeRuns(src)
    report('norm: input niet gemuteerd', j(src) === j(frozen))
    const out = normalizeRuns(src)
    out[0].text = 'XX'; out[0].style.b = false
    report('norm: output is eigen object (diepe clones)',
      src[0].text === 'a' && src[0].style.b === 1)
  }

  // ============ B. Tekst & mirror ============
  {
    report('text: runsToPlainText concat', runsToPlainText([{ text: 'a' }, { text: 'b' }]) === 'ab')
    report('text: plainTextToRuns leeg → []', plainTextToRuns('').length === 0)
    report('text: plainTextToRuns met style',
      j(plainTextToRuns('hi', { b: 1 })) === j([{ text: 'hi', style: { b: true } }]))
    const uni = 'Café — naïve 🚀🚀\nTweede regel Ω≈ç'
    const rs = plainTextToRuns(uni)
    report('text: unicode/emoji/accente/regels behouden',
      runsToPlainText(rs) === uni && rs[0].text.length === uni.length)
    // mirror
    const styled = runsOf('Hello ', { b: 1 }, 'world', { i: 1 }, '!')
    const props = propsWithRuns({ color: 'red', size: 'l' }, styled)
    report('mirror: props.text = concat', props.text === 'Hello world!')
    report('mirror: runs genormaliseerd opgeslagen', props.runs.length === 3)
    report('mirror: object-defaults behouden', props.color === 'red' && props.size === 'l')
    // onstyled → runs weggelaten
    const plain = propsWithRuns({ text: 'x' }, [{ text: 'abc' }])
    report('mirror: ongestyleerde runs → runs-prop weggelaten', !('runs' in plain) && plain.text === 'abc')
    report('mirror: lege runs → text leeg, runs weg',
      (() => { const p = propsWithRuns({ text: 'oud' }, []); return p.text === '' && !('runs' in p) })())
    report('mirror: propsWithPlainText verwijdert runs',
      (() => { const p = propsWithPlainText({ runs: styled, text: 'x' }, 'nieuw'); return p.text === 'nieuw' && !('runs' in p) })())
    // effectiveRuns / plainTextOf
    const legacy = { text: 'legacy' }
    report('compat: effectiveRuns legacy → impliciete run',
      j(effectiveRuns(legacy)) === j([{ text: 'legacy' }]))
    report('compat: plainTextOf legacy', plainTextOf(legacy) === 'legacy')
    report('compat: plainTextOf met runs', plainTextOf(props) === 'Hello world!')
    report('compat: effectiveRuns met runs', effectiveRuns(props).length === 3)
    report('compat: syncRichText invariant',
      (() => { const s = syncRichText({ text: 'abc', runs: [{ text: 'a' }, { text: 'bc', style: { u: 1 } }] });
        return s.text === 'abc' && s.runs.length === 2 })())
    report('compat: runsForStorage null bij onstyled', runsForStorage([{ text: 'a' }]) === null)
    report('compat: runsForStorage array bij styled', Array.isArray(runsForStorage([{ text: 'a', style: { b: 1 } }])))
    report('compat: RUN_STYLE_KEYS compleet', j([...RUN_STYLE_KEYS].sort()) === j(['b', 'color', 'font', 'i', 'size', 'u']))
  }

  // ============ C. Range-operaties ============
  {
    const base = normalizeRuns(runsOf('abcdef'))
    // split begin/einde/midden
    report('split: offset 0 → before leeg', splitRunAt(base, 0).before.length === 0)
    report('split: offset einde → after leeg', splitRunAt(base, 6).after.length === 0)
    const mid = splitRunAt(base, 3)
    report('split: midden → twee runs', mid.before.length === 1 && mid.after.length === 1 &&
      mid.before[0].text === 'abc' && mid.after[0].text === 'def')
    const styledBase = normalizeRuns(runsOf('ab', { b: 1 }, 'cd'))
    const bSplit = splitRunAt(styledBase, 3) // in 'cd'
    report('split: style loopt mee naar beide zijden',
      bSplit.before[1].text === 'c' && bSplit.after[0].text === 'd' &&
      !('style' in bSplit.before[1]) && !('style' in bSplit.after[0]))
    const midStyled = splitRunAt(styledBase, 2) // exact grens a|b
    report('split: op run-grens geen onnodige deling',
      midStyled.before.length === 1 && midStyled.after.length === 1 &&
      midStyled.after[0].text === 'cd' && !('style' in midStyled.after[0]))
    // applyStyleToRange
    const s1 = applyStyleToRange(base, 1, 4, { b: 1 })
    report('style: deel-range splitst in 3', s1.length === 3 &&
      s1[0].text === 'a' && s1[1].text === 'bcd' && s1[2].text === 'ef' &&
      s1[1].style?.b === true)
    const s2 = applyStyleToRange(s1, 1, 3, { i: 1 })
    report('style: range over runs', s2.length === 4 &&
      s2[1].text === 'bc' && s2[1].style?.b === true && s2[1].style?.i === true &&
      s2[2].text === 'd' && s2[2].style?.b === true && !s2[2].style?.i)
    const s3 = applyStyleToRange(s1, 1, 4, { b: null })
    report('style: verwijderen (null) → run smelt samen', s3.length === 1 && s3[0].text === 'abcdef')
    report('style: clamps buiten tekst',
      j(applyStyleToRange(base, -5, 999, { b: 1 })) === j([{ text: 'abcdef', style: { b: true } }]))
    report('style: lege range → ongewijzigd',
      j(applyStyleToRange(base, 3, 3, { b: 1 })) === j(base))
    report('style: mirrored text consistent',
      runsToPlainText(applyStyleToRange(styledBase, 0, 4, { u: 1 })) === 'abcd')
    // unicode offsets (UTF-16): '🚀' = 2 units
    const uniRuns = plainTextToRuns('a🚀b')
    const uSplit = splitRunAt(uniRuns, 3) // ná de emoji (a=1, 🚀=2)
    report('unicode: UTF-16 offsetsplit na emoji',
      uSplit.before[0].text === 'a🚀' && uSplit.after[0].text === 'b')
    const uStyle = applyStyleToRange(uniRuns, 0, 3, { b: 1 })
    report('unicode: style-range over emoji correct',
      runsToPlainText(uStyle) === 'a🚀b' && uStyle[0].text === 'a🚀' && uStyle[0].style?.b === true &&
      uStyle[1].text === 'b' && !uStyle[1].style)
  }

  // ============ D. Opslag & compatibiliteit ============
  {
    // shape met runs in de echte store
    const props = propsWithRuns({ color: 'black', size: 'm', font: 'draw', autosize: true, scale: 1 },
      runsOf('Hallo ', { b: 1 }, 'wereld'))
    page.store.put(textShape('rt1', props))
    // snapshot roundtrip
    const snap = page.store.getSnapshot()
    const json = JSON.parse(JSON.stringify(snap))
    page.store.loadSnapshot(json, 'remote')
    const back = page.store.get('rt1')
    report('opslag: snapshot roundtrip runs+text',
      back && back.props.text === 'Hallo wereld' && back.props.runs?.length === 2 &&
      back.props.runs[0].style?.b === true)
    // duplicaat
    ed.setSelection(['rt1'])
    ed.duplicateSelection()
    await sleep(15)
    const dups = page.store.all().filter((s) => s.type === 'text' && s.id !== 'rt1')
    report('opslag: duplicateSelection kopieert runs',
      dups.length === 1 && dups[0].props.text === 'Hallo wereld' && dups[0].props.runs?.length === 2)
    // paste-payload
    const payload = { quickdraw: 1, shapes: [textShape('rtSrc', propsWithRuns({}, runsOf('X', { i: 1 }, 'Y')))] }
    const before = new Set(page.store.ids())
    ed._pasteShapes(payload)
    await sleep(15)
    const pasted = page.store.all().find((s) => s.type === 'text' && !before.has(s.id) && s.props.text === 'XY')
    report('opslag: _pasteShapes behoudt runs',
      !!pasted && pasted.props.runs?.length === 2 && pasted.props.runs[0].style?.i === true)
    // lesmodus-klon
    const work = cloneDocumentForLesson(app.doc)
    const lp = work.pages.find((p) => p === work.pages[work.pages.indexOf(page)] || p.store.has('rt1')) || work.pages[0]
    const lp2 = work.pages.find((p) => p.store.has('rt1'))
    const cloned = lp2 ? lp2.store.get('rt1') : null
    report('opslag: lesklon behoudt runs+text',
      !!cloned && cloned.props.text === 'Hallo wereld' && cloned.props.runs?.length === 2)
    // legacy shape (geen runs) blijft valide in dezelfde store
    page.store.put(textShape('rtLegacy', { text: 'oud zonder runs' }))
    report('opslag: legacy shape zonder runs ongewijzigd',
      page.store.get('rtLegacy').props.text === 'oud zonder runs' &&
      !('runs' in page.store.get('rtLegacy').props))
    ed.setSelection([])
    // serialize-heel-document (document.toJSON)
    const docJson = JSON.parse(JSON.stringify(app.doc.toJSON()))
    report('opslag: document.toJSON roundtrip runs',
      JSON.stringify(docJson).includes('"runs"'))
  }

  // ============ E. Opruiming ============
  try {
    const keep = app.doc.pages.find((p) => !addedPages.includes(p)) || app.doc.pages[0]
    if (keep) app.activatePage(keep)
    for (const p of app.doc.pages.filter((x) => (x.page_name || x.name) === 'RunsModel'))
      if (app.doc.pages.includes(p)) removePage(app.doc, p)
    app.renderSidebar?.(); app.docStore?.scheduleSave?.()
  } catch (e) { /* best-effort */ }

  summary.textContent = `${passed}/${passed + failed} tests geslaagd`
  document.title = `DONE ${passed}/${passed + failed}`
  window.__testResults = { passed, failed }
  console.log(`SUMMARY ${passed}/${passed + failed} tests geslaagd`)
}

run().catch((e) => {
  report('suite-fout', false, String(e && e.stack || e))
  window.__testResults = { passed, failed: failed + 1 }
  console.log(`SUMMARY ${passed}/${passed + failed + 1} tests geslaagd`)
})
