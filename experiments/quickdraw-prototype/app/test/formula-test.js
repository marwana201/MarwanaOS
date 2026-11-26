// Gerichte formule-objecttests (3C.6.4) — equivalent van sectie 16 in
// test.js, maar zonder pdf.js zodat de suite headless én snel draait.
// Dekt: objectmodel, raster-render, cache-herstel, GC, overlay-toetsen
// bij open modal, editor-dialog en mathjson-canonicaliteit.

import { WhiteboardDocument, Page, duplicatePage } from '../src/document.js'
import { mathConfig } from '../src/math/config.js'
import {
  createObject, hitTestObject, objectMathBounds, translateObject,
  mathObjects, mutateMath,
} from '../src/math/objects.js'
import { cloneDocumentForLesson } from '../src/lesson.js'
import { MathOverlay } from '../src/math/interact.js'
import {
  MemoryArchive, storePdfImage, ensureImage, decodedImage, _resetImageStore,
  gcImageArchive, imageRefsInPages,
} from '../src/pdf/images.js'
import { rasterizeFormula, ensureFormulaImage, formulaLayerFor } from '../src/math/formula.js'
import { openFormulaEditor } from '../src/math/formulaEditor.js'

const results = []
const out = document.getElementById('results')
let passed = 0, failed = 0

function report(name, ok, detail = '') {
  results.push({ name, ok, detail })
  if (ok) passed++; else failed++
  const d = document.createElement('div')
  d.className = ok ? 'pass' : 'fail'
  d.textContent = `${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  — ' + detail : ''}`
  out.appendChild(d)
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  — ' + detail : ''}`)
}

async function run() {
  // ---------- objectmodel ----------
  {
    const f1 = createObject('formule', [{ x: 3, y: -2 }], { latex: 'x^2+\\frac{1}{2}' })
    report('formule: type + anchor', f1.type === 'formule' && f1.pts[0].x === 3 && f1.pts[0].y === -2)
    report('formule: canonieke data (v/latex, geen imgRef)', f1.props.v === 1 && f1.props.latex.includes('frac') && f1.props.imgRef === null)
    report('formule: afmetingen in math-eenheden', f1.props.w > 0 && f1.props.h > 0)
    let noData = null
    try { createObject('formule', [{ x: 0, y: 0 }], {}) } catch (e) { noData = e }
    report('formule: zonder data → error', !!noData)

    report('formule: hit in rect', hitTestObject(f1, { x: 3.1, y: -2 }, 0.15))
    report('formule: miss buiten rect', !hitTestObject(f1, { x: 30, y: 30 }, 0.15))
    const fb = objectMathBounds(f1)
    report('formule: bounds = anker ± w/h', Math.abs(fb.x0 - (3 - f1.props.w / 2)) < 1e-9 && Math.abs(fb.y1 - (-2 + f1.props.h / 2)) < 1e-9)

    const f1moved = JSON.parse(JSON.stringify(f1))
    translateObject(f1moved, 1, 1)
    report('formule: translateObject verplaatst anker', f1moved.pts[0].x === 4 && f1moved.pts[0].y === -1)

    const pdoc = WhiteboardDocument.create('formuledoc')
    mutateMath(pdoc.pages[0], (objs) => objs.push(f1))
    const rt = Page.fromJSON(pdoc.pages[0].toJSON())
    const fro = mathObjects(rt)[0]
    report('formule: props overleven save/load', fro.props.latex === f1.props.latex && fro.props.v === 1)
    const lesF = cloneDocumentForLesson(pdoc)
    report('formule: lesmodus-kopie behoudt data', mathObjects(lesF.pages[0])[0].props.latex === f1.props.latex)
    const dupP = duplicatePage(pdoc, pdoc.pages[0])
    report('formule: duplicaat deelt props (imgRef-dedupeklaar)', mathObjects(dupP)[0].props.latex === f1.props.latex)
  }

  // ---------- echte raster-render (browser, offline vendor) ----------
  _resetImageStore(new MemoryArchive())
  const ras = await rasterizeFormula({ latex: 'x^2+\\frac{1}{2}' })
  report('rasterizeFormula: PNG-blob + afmetingen', ras.blob.size > 500 && ras.pxW > 10 && ras.pxH > 10,
    `${ras.pxW}x${ras.pxH}px, ${(ras.blob.size / 1024).toFixed(0)}KB`)

  const ras2 = await rasterizeFormula({ latex: '\\frac{a}{b+\\sqrt{c^2+d^2}}=\\alpha' })
  report('rasterizeFormula: geneste breuk/grieks', ras2.blob.size > 500)

  const ras3 = await rasterizeFormula({ latex: 'x^{n+1}=\\sum_{k=0}^{n}\\binom{n}{k}' })
  report('rasterizeFormula: machts/som/binomiaal', ras3.blob.size > 500)

  // imgRef + cache + her-stel bij missende archief
  const fObj = createObject('formule', [{ x: 0, y: 0 }], { latex: 'e^{i\\pi}+1=0' })
  report('formule: initieel geen imgRef', fObj.props.imgRef === null)
  await ensureFormulaImage(fObj)
  report('ensureFormulaImage: imgRef gezet (sha256)', /^[0-9a-f]{64}$/.test(fObj.props.imgRef || ''))
  report('ensureFormulaImage: aspectratio overgenomen', Math.abs(fObj.props.w - fObj.props.h * (fObj.props.pxW / fObj.props.pxH)) < 0.01)
  // 3C.6.4-fix: verse render moet direct gedecodeerd zijn (geen placeholder)
  report('ensureFormulaImage: bitmap direct beschikbaar', !!formulaLayerFor(fObj))

  _resetImageStore(new MemoryArchive())
  report('formulaLayerFor: na cache-wis → null', formulaLayerFor(fObj) === null)
  await ensureFormulaImage(fObj)
  report('cache-herstel: imgRef opnieuw beschikbaar', !!formulaLayerFor(fObj))

  // ---------- 16b. cache-GC ----------
  {
    const arch = new MemoryArchive()
    _resetImageStore(arch)
    const mkPng = (color) => new Promise((res) => {
      const c = document.createElement('canvas'); c.width = c.height = 4
      const x = c.getContext('2d'); x.fillStyle = color; x.fillRect(0, 0, 4, 4)
      c.toBlob(res, 'image/png')
    })
    const blobA = await mkPng('#ff0000'), blobB = await mkPng('#00ff00'), blobC = await mkPng('#0000ff')
    const refA = await storePdfImage(blobA), refB = await storePdfImage(blobB), refC = await storePdfImage(blobC)
    await ensureImage(refA); await ensureImage(refC)
    const gcDoc = WhiteboardDocument.create('gcdoc')
    gcDoc.pages[0].extensions = {
      pdf: { ref: refA, w: 10, h: 10 },
      math: { objects: [{ id: 'm1', type: 'formule', pts: [{ x: 0, y: 0 }], props: { imgRef: refB } }] },
    }
    const keep = imageRefsInPages(gcDoc.pages)
    report('imageRefsInPages: pdf + formule refs', keep.has(refA) && keep.has(refB) && !keep.has(refC))
    const gcRes = await gcImageArchive(keep)
    report('gcImageArchive: alleen refC verwijderd', gcRes.removed === 1 && (await arch.has(refA)) && (await arch.has(refB)) && !(await arch.has(refC)))
    report('gcImageArchive: decoded-cache gesnoeid', decodedImage(refC) === null && (await ensureImage(refA)) !== null)
    const keep2 = new Set([...imageRefsInPages(gcDoc.pages), refC])
    const gcRes2 = await gcImageArchive(keep2)
    report('gcImageArchive: lege run verwijdert niets', gcRes2.removed === 0)
  }

  // ---------- 16c. overlay-toetsen bij open modal ----------
  {
    const odoc = WhiteboardDocument.create('overlaydoc')
    const opage = odoc.pages[0]
    const of = createObject('formule', [{ x: 0, y: 0 }], { latex: 'x' })
    mutateMath(opage, (objs) => objs.push(of))
    const board = document.createElement('div')
    board.style.cssText = 'position:relative;width:400px;height:300px'
    document.body.appendChild(board)
    const fakeEd = {
      camera: { z: 1 }, requestRender() {},
      screenToPage: (x, y) => ({ x, y }), pageToScreen: (x, y) => ({ x, y }),
    }
    const ov = new MathOverlay(board, {
      getEditor: () => fakeEd, getPage: () => opage, getCfg: () => mathConfig(opage),
    })
    ov.setMode('select')
    ov.selection.add(of.id)
    const backdrop = document.createElement('div')
    backdrop.className = 'modal-backdrop'
    document.body.appendChild(backdrop)
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Backspace', bubbles: true }))
    report('overlay: Backspace tijdens modal verwijdert NIET', mathObjects(opage).length === 1)
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    report('overlay: Escape tijdens modal wist selectie NIET', ov.selection.has(of.id))
    backdrop.remove()
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Backspace', bubbles: true }))
    report('overlay: Backspace zonder modal verwijdert wel', mathObjects(opage).length === 0)
    ov.destroy(); board.remove()
  }

  // ---------- 16d. formule-editor dialog ----------
  let edMathJson = null, edLatex = null
  {
    const waitFor = async (sel, n = 100) => {
      for (let i = 0; i < n; i++) {
        const el = document.querySelector(sel)
        if (el) return el
        await new Promise((r) => setTimeout(r, 30))
      }
      return null
    }
    const p1 = openFormulaEditor()
    const mfEl = await waitFor('#formula-editor math-field')
    report('editor: math-field gemount', !!mfEl)
    mfEl.value = 'x^2'
    const okBtn = [...document.querySelectorAll('#formula-editor .modal-actions button')].find((b) => b.textContent === 'OK')
    okBtn.click()
    const res = await p1
    // mathjson mag null zijn: MathLive 0.111 removed getValue('math-json')
    // zonder Compute Engine; latex is de vereiste canonieke basis
    report('editor: OK → {latex, mathjson?}', !!res && res.latex.includes('x') && (res.mathjson == null || typeof res.mathjson === 'object'),
      res ? `latex=${JSON.stringify(res.latex)} mj=${res.mathjson == null ? 'null' : typeof res.mathjson}` : 'res=null')
    edLatex = res?.latex || null
    edMathJson = res?.mathjson || null
    const p2 = openFormulaEditor({ latex: 'y+1' })
    await waitFor('#formula-editor .modal-actions button')
    const cancelBtn = [...document.querySelectorAll('#formula-editor .modal-actions button')].find((b) => b.textContent === 'Annuleren')
    cancelBtn.click()
    report('editor: Annuleren → null', (await p2) === null)
    const p3 = openFormulaEditor()
    await waitFor('#formula-editor math-field')
    const p4 = openFormulaEditor()
    await new Promise((r) => setTimeout(r, 80))
    report('editor: dubbele open sluit eerste', (await p3) === null)
    document.querySelector('#formula-editor .modal-actions button:last-child')?.click()
    await p4
  }

  // canonieke data → identieke render (content-hash equality)
  if (edLatex) {
    const direct = await rasterizeFormula({ latex: edLatex, mathjson: edMathJson })
    const directRef = await storePdfImage(direct.blob)
    const fCanon = createObject('formule', [{ x: 0, y: 0 }], {
      latex: edLatex, mathjson: edMathJson,
    })
    await ensureFormulaImage(fCanon)
    report('formule: canonieke data → identieke render', fCanon.props.imgRef === directRef)
  }
  // mathjson-preferentie (alleen als CE mathjson leverde)
  if (edMathJson) {
    const direct = await rasterizeFormula({ mathjson: edMathJson })
    const directRef = await storePdfImage(direct.blob)
    const fCanon = createObject('formule', [{ x: 0, y: 0 }], {
      latex: 'zzz@@@ongeldig', mathjson: edMathJson,
    })
    await ensureFormulaImage(fCanon)
    report('formule: mathjson gaat vóór latex (canoniek)', fCanon.props.imgRef === directRef)
  }
}

run().then(() => {
  const summary = document.getElementById('summary')
  summary.textContent = `${passed}/${passed + failed} tests geslaagd`
  summary.className = failed ? 'fail' : 'pass'
  window.__testResults = { passed, failed, results }
  console.log(`SUMMARY ${passed}/${passed + failed} tests geslaagd`)
}).catch((e) => {
  const d = document.createElement('div')
  d.className = 'fail'
  d.textContent = 'TESTFRAMEWORK FOUT: ' + (e && e.stack || e)
  out.appendChild(d)
  window.__testResults = { passed, failed: failed + 1, results, error: String(e) }
})
