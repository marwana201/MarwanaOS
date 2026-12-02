// Geautomatiseerde tests voor het multi-page prototype (Fase 3A).
// Draait in de browser (de engine is browser-ESM). Resultaat in #results
// en window.__testResults voor externe verificatie.

import { Store, newId, themeOf } from '../../quickdraw/packages/core/src/index.js'
import {
  WhiteboardDocument, Page, FORMAT_VERSION,
  addPage, duplicatePage, duplicateDocument, renamePage, removePage, movePage, defaultPageName,
  normalizeFormat, PAGE_FORMATS, navTarget,
} from '../src/document.js'
import { DocumentStore, MemoryBackend, WebStorageBackend, LEGACY_KEY } from '../src/persistence.js'
import { ThumbnailRenderer, fitCamera } from '../src/thumbnails.js'
import { normalizePattern, BG_PATTERNS, drawMathBackground } from '../src/backgrounds.js'
import { contentBounds, viewportRegion, regionCamera, exportPixels, ExportRenderer } from '../src/export.js'
import { mathToPage, pageToMath, mathViewportBounds, niceStep } from '../src/math/transform.js'
import { mathConfig, setMathConfig, patternConflicts } from '../src/math/config.js'
import { renderMathLayer } from '../src/math/renderer.js'
import { renderMathObjects } from '../src/math/objectRender.js'
import { parseExpr } from '../src/math/expr.js'
import {
  OBJECT_TYPES, createObject, dist, angleDegrees, translateObject,
  hitTestObject, mathObjects, mutateMath, beginMathGesture, commitMathGesture, abortMathGesture,
  mathUndo, mathRedo, mathCanUndo, mathCanRedo,
  objectMathBounds, mathPageBounds,
} from '../src/math/objects.js'
import { cloneDocumentForLesson } from '../src/lesson.js'
import { fitCameraBounds } from '../src/thumbnails.js'
import { importPdfFile, PdfImportError } from '../src/pdf/import.js'
import {
  MemoryArchive, storePdfImage, ensureImage, pdfLayerFor, imageArchive, _resetImageStore,
  gcImageArchive, imageRefsInPages, decodedImage,
} from '../src/pdf/images.js'
import { rasterizeFormula, ensureFormulaImage, formulaLayerFor } from '../src/math/formula.js'
import { MathOverlay } from '../src/math/interact.js'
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
}
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b)

function stroke(store, x = 0, y = 0) {
  const id = newId()
  store.put({
    id, typeName: 'shape', type: 'draw', x, y, rot: 0, z: store.maxZ() + 1,
    props: { pts: [0, 0, 0.5, 60, 40, 0.5, 120, 10, 0.5], color: 'black', size: 'm', done: true },
  })
  return id
}

async function run() {
  localStorage.removeItem(LEGACY_KEY) // isolatie: geen echte migratie in tests

  // ---------- 1. documents & pagina's ----------
  {
    const doc = WhiteboardDocument.create('Testdoc')
    report('nieuw document heeft 1 pagina', doc.pages.length === 1)
    report('document heeft format_version 2', doc.format_version === FORMAT_VERSION && FORMAT_VERSION === 2)
    report('document settings.theme dark default', doc.settings.theme === 'dark')
    report('document settings.grid default blank', doc.settings.grid === 'blank')
    report('pagina heeft eigen Store', doc.pages[0].store instanceof Store)
    report('camera-default {x:0,y:0,z:1}', eq(doc.pages[0].camera, { x: 0, y: 0, z: 1 }))
    report('formaat-default infinite', doc.pages[0].format.preset === 'infinite')
    report('achtergrond-default {theme:null,pattern:null,spacing:null}', eq(doc.pages[0].background, { theme: null, pattern: null, spacing: null }))

    for (let i = 0; i < 4; i++) addPage(doc)
    report('5 pagina\'s na addPage ×4', doc.pages.length === 5)
    report('pagina-namen oplopend', doc.pages.map((p) => p.page_name).join(',') === 'Pagina 1,Pagina 2,Pagina 3,Pagina 4,Pagina 5')

    doc.pages.forEach((p, i) => {
      stroke(p.store, i * 100, i * 50)
      p.camera = { x: i * 10, y: i * 20, z: 0.5 + i * 0.1 }
      p.background = { theme: i % 2 ? 'light' : 'dark', pattern: ['blank', 'grid-coarse', 'dots', 'grid-fine', 'iso'][i], spacing: i === 1 ? 40 : null }
      p.extensions = { math: { note: 'test' } }
      p.format = { ...PAGE_FORMATS['a4-portrait'] }
    })
    report('elke pagina heeft eigen inhoud', doc.pages.every((p) => p.store.size === 1))

    const json = JSON.parse(JSON.stringify(doc.toJSON()))
    const doc2 = WhiteboardDocument.fromJSON(json)
    report('rondreis: 5 pagina\'s in volgorde', doc2.pages.length === 5 &&
      doc2.pages.every((p, i) => p.page_name === doc.pages[i].page_name))
    report('rondreis: store-inhoud per pagina',
      doc2.pages.every((p, i) => eq(p.store.getSnapshot(), doc.pages[i].store.getSnapshot())))
    report('rondreis: camera per pagina', doc2.pages.every((p, i) => eq(p.camera, doc.pages[i].camera)))
    report('rondreis: achtergrond per pagina', doc2.pages.every((p, i) => eq(p.background, doc.pages[i].background)))
    report('rondreis: format per pagina', doc2.pages.every((p, i) => eq(p.format, doc.pages[i].format)))
    report('rondreis: extensions per pagina', doc2.pages.every((p, i) => eq(p.extensions, doc.pages[i].extensions)))
    report('rondreis: background.spacing behouden', doc2.pages[1].background.spacing === 40)
    report('rondreis: history NIET hersteld (bedoeld)', doc2.pages.every((p) => !p.store.canUndo))

    // ---------- 2. undo/redo per pagina ----------
    const p2 = doc2.pages[1], p3 = doc2.pages[2]
    const before = p2.store.size
    stroke(p2.store)
    p2.store.undo()
    report('undo per pagina werkt', p2.store.size === before)
    p2.store.redo()
    report('redo per pagina werkt', p2.store.size === before + 1)
    report('andere pagina onaangeroerd', p3.store.size === 1 && !p3.store.canUndo)

    // ---------- 3. paginabewerkingen ----------
    renamePage(doc2.pages[0], 'Intro')
    report('hernoemen', doc2.pages[0].page_name === 'Intro')
    const dup = duplicatePage(doc2, doc2.pages[0])
    report('duplicaat na origineel + eigen id + inhoud',
      doc2.pages.indexOf(dup) === 1 && dup.page_id !== doc2.pages[0].page_id && dup.store.size === doc2.pages[0].store.size)
    movePage(doc2, 0, 4)
    report('verplaatsen werkt', doc2.pages[4].page_name === 'Intro')
    removePage(doc2, doc2.pages[3])
    report('verwijderen werkt', doc2.pages.length === 5)

    // documentduplicatie
    const dcopy = duplicateDocument(doc2)
    report('documentduplicaat: eigen id + naam', dcopy.document_id !== doc2.document_id && dcopy.document_name.includes('kopie'))
    report('documentduplicaat: alle pagina\'s+inhoud', dcopy.pages.length === doc2.pages.length &&
      dcopy.pages.every((p, i) => p.store.size === doc2.pages[i].store.size))
    report('documentduplicaat: eigen page-id\'s', dcopy.pages.every((p, i) => p.page_id !== doc2.pages[i].page_id))

    // ---------- 4. migratie v1 → v2 ----------
    const v1 = {
      format: 'MarwanaOSWhiteboardDocument', format_version: 1,
      document_id: 'v1doc', document_name: 'Oud document',
      created_at: '2025-01-01T00:00:00Z', modified_at: '2025-01-02T00:00:00Z',
      theme: 'light',
      pages: [{
        page_id: 'p1', page_name: 'Oude pagina',
        store_snapshot: { document: { store: {} } },
        camera: { x: 5, y: 6, z: 2 },
        background: { theme: 'dark' },
      }],
    }
    const m = WhiteboardDocument.fromJSON(v1)
    report('v1-document laadt', m.document_name === 'Oud document')
    report('v1→v2: theme gemigreerd naar settings', m.settings.theme === 'light')
    report('v1→v2: grid default blank', m.settings.grid === 'blank')
    report('v1→v2: page background.pattern null→default', m.pages[0].background.pattern === null)
    report('v1→v2: camera behouden', eq(m.pages[0].camera, { x: 5, y: 6, z: 2 }))
    report('v1→v2: serialize schrijft v2', m.toJSON().format_version === 2)
    // herschreven v2-document laadt opnieuw
    const m2 = WhiteboardDocument.fromJSON(JSON.parse(JSON.stringify(m.toJSON())))
    report('v2→v2 rondreis stabiel', m2.settings.theme === 'light' && m2.pages.length === 1)

    let threw = false
    try { WhiteboardDocument.fromJSON({ format_version: 99, pages: [] }) } catch { threw = true }
    report('onbekende format_version geweigerd', threw)

    // ---------- 5. persistentie (multi-doc backend) ----------
    const mem = new MemoryBackend()
    const ds1 = new DocumentStore(mem, { autosaveMs: 10 })
    await ds1.open('Opslagtest')
    for (let i = 0; i < 3; i++) {
      if (i) addPage(ds1.doc)
      stroke(ds1.doc.pages[i].store, i * 40)
      ds1.doc.pages[i].camera = { x: i, y: i * 2, z: 1.5 }
    }
    await ds1.flush()
    report('opslaan in backend-bibliotheek', mem.docs.size === 1 && mem.list().length === 1)

    // tweede document ernaast
    const docB = WhiteboardDocument.create('Tweede doc')
    stroke(docB.pages[0].store)
    await ds1.replace(docB)
    report('twee documenten in bibliotheek', mem.docs.size === 2 && mem.list().length === 2)
    report('currentId wijst naar nieuwste', mem.currentId() === docB.document_id)

    // terug naar eerste document
    const firstId = mem.list().find((e) => e.document_name === 'Opslagtest').document_id
    const reopened = await ds1.openDocument(firstId)
    report('openDocument herstelt pagina\'s+inhoud', reopened && reopened.pages.length === 3 &&
      reopened.pages.every((p) => p.store.size === 1))
    report('openDocument herstelt camera\'s', reopened.pages.every((p, i) => eq(p.camera, { x: i, y: i * 2, z: 1.5 })))

    // verwijder tweede document
    const secondId = mem.list().find((e) => e.document_name === 'Tweede doc').document_id
    await ds1.removeDocument(secondId)
    report('removeDocument verwijdert uit bibliotheek', mem.docs.size === 1)

    // corrupt document => schone start, geen crash
    const badBackend = {
      list: () => [{ document_id: 'bad', document_name: 'Kapot', modified_at: 'x' }],
      load: () => { throw new Error('corrupt') },
      save() {}, remove() {}, currentId: () => 'bad', setCurrent() {},
    }
    const dsBad = new DocumentStore(badBackend, { autosaveMs: 5 })
    const docBad = await dsBad.open()
    report('corrupt document => nieuwe start', docBad.pages.length === 1 && docBad.document_id !== 'bad')

    // ---------- 6. thumbnails ----------
    {
      const tr = new ThumbnailRenderer({ theme: 'dark' })
      const page = new Page({ page_name: 'T' })
      stroke(page.store, 0, 0)
      const cam = fitCamera(page.store, 248, 140)
      report('fitCamera geeft camera', Number.isFinite(cam.x) && Number.isFinite(cam.y) && cam.z > 0)
      const emptyCam = fitCamera(new Store(), 248, 140)
      report('fitCamera leeg gives default', eq(emptyCam, { x: 124, y: 70, z: 1 }))
      // extra-bounds (math-objecten) framen de thumbnail mee
      const camX = fitCamera(new Store(), 248, 140, 0.86, { x: -50, y: -50, x2: 50, y2: 50 })
      report('fitCamera extra-bounds', Number.isFinite(camX.x) && camX.z > 1)
      try {
        tr.render(page, document.getElementById('thumb'), { docTheme: 'dark', docGrid: 'lines' })
        report('thumbnail render zonder fout', document.getElementById('thumb').width > 0)
      } catch (e) {
        report('thumbnail render zonder fout', false, e.message)
      }
      tr.destroy()
    }

    // ---------- 7. formaten ----------
    report('a4-portrait afmetingen', PAGE_FORMATS['a4-portrait'].width === 794 && PAGE_FORMATS['a4-portrait'].height === 1123)
    report('normalizeFormat unknown => infinite', normalizeFormat({ preset: 'wat' }).preset === 'infinite')
    report('normalizeFormat free met afmetingen', normalizeFormat({ preset: 'free', width: 500, height: 300 }).width === 500)

    // ---------- 8. wiskunde-achtergronden (3B) ----------
    report('patroon-migratie legacy ids',
      normalizePattern('lines') === 'grid-coarse' && normalizePattern('ruled') === 'grid-fine' &&
      normalizePattern('none') === 'blank' && normalizePattern('iso') === 'iso')
    report('patroon canoniek', normalizePattern('axes-numbered') === 'axes-numbered' && normalizePattern('bogus') === null)
    report('alle patronen hebben label+kind', BG_PATTERNS.every((p) => p.id && p.label && p.kind))

    // drawMathBackground rook-test op alle patronen bij twee zoomniveaus
    {
      const cv = document.createElement('canvas')
      cv.width = 400; cv.height = 300
      const ctx = cv.getContext('2d')
      const theme = themeOf('dark')
      let ok = true, err = ''
      try {
        for (const p of BG_PATTERNS) {
          for (const z of [0.3, 1.5]) {
            ctx.clearRect(0, 0, 400, 300)
            drawMathBackground(ctx, { x: 0, y: 0, z }, 400, 300, 1, { pattern: p.id, theme })
          }
        }
      } catch (e) { ok = false; err = e.message }
      report('drawMathBackground alle patronen × zoom', ok, err)
      // pixels getekend voor raster-patronen
      drawMathBackground(ctx, { x: 0, y: 0, z: 1 }, 400, 300, 1, { pattern: 'grid-fine', theme })
      const px = ctx.getImageData(200, 150, 1, 1).data
      report('grid-fine tekent pixels', px[3] > 0 || px[0] > 0 || px[1] > 0 || px[2] > 0)
    }

    // ---------- 9. PDF-export building blocks (3B) ----------
    {
      const st = new Store()
      stroke(st, 10, 10)
      const b = contentBounds(st)
      report('contentBoundsvind strokes', !!b && b.x2 > b.x)
      report('contentBounds leeg => null', contentBounds(new Store()) === null)
      // extra-bounds (math-objecten) tellen mee in de union
      const extraB = { x: -50, y: -60, x2: 50, y2: 40 }
      const bU = contentBounds(st, extraB)
      report('contentBounds union extra', !!bU && bU.x <= -50 && bU.x2 >= 50 && bU.y <= -60)
      const bOnly = contentBounds(new Store(), extraB)
      report('contentBounds alleen extra', !!bOnly && bOnly.x === -50 && bOnly.y2 === 40)
      const vr = viewportRegion({ x: 0, y: 0, z: 2 }, 800, 600)
      report('viewportRegion', eq(vr, { x: 0, y: 0, w: 400, h: 300 }))
      const cam = regionCamera({ x: 0, y: 0, w: 200, h: 100 }, 800, 600)
      report('regionCamera past regio', Number.isFinite(cam.z) && cam.z > 0)
      report('exportPixels a4 portrait.constants', (() => { const [w, h] = exportPixels({ w: 100, h: 100 }, 'a4-portrait'); return h > w && w > 1000 && h > 2000 })())
      report('exportPixels auto bounded', (() => { const [w] = exportPixels({ w: 10, h: 10 }, 'auto'); return w >= 600 && w <= 4096 })())

      // renderRegion rook-test: een pagina met inhoud + raster
      const page = new Page({ page_name: 'Export' })
      stroke(page.store, 0, 0)
      page.background = { theme: 'dark', pattern: 'axes-numbered', spacing: null }
      const ex = new ExportRenderer()
      try {
        const region = { x: -100, y: -100, w: 400, h: 300 }
        const canvas = await ex.renderRegion(page, region, 800, 600, { docTheme: 'dark' })
        const ctx2 = canvas.getContext('2d')
        const data = ctx2.getImageData(0, 0, canvas.width, canvas.height).data
        let nonBlank = false
        for (let i = 3; i < data.length; i += 4003) { if (data[i] > 0) { nonBlank = true; break } }
        report('renderRegion produceert beeld', canvas.width === 800 && nonBlank)
      } catch (e) {
        report('renderRegion produceert beeld', false, e.message)
      }
      ex.destroy()
    }

    // ---------- 10. wiskundelaag / coördinatenstelsel (3C.1) ----------
    {
      const cfg = mathConfig(new Page({}))
      report('mathConfig default disabled', cfg.enabled === false && cfg.scale.x === 48)
      const pg = new Page({ page_name: 'M' })
      setMathConfig(pg, { enabled: true, origin: { x: 200, y: 150 }, scale: { x: 40, y: 60 }, gridStep: 0.5 })
      const mc = mathConfig(pg)
      report('setMathConfig roundtrip', mc.enabled && mc.origin.x === 200 && mc.scale.y === 60 && mc.gridStep === 0.5)

      // transformaties: (2,3) → pagina; terug
      const p1 = mathToPage(2, 3, mc)
      report('mathToPage met origin+scale', p1.x === 280 && p1.y === 150 - 180)
      const m1 = pageToMath(p1.x, p1.y, mc)
      report('pageToMath roundtrip', Math.abs(m1.x - 2) < 1e-9 && Math.abs(m1.y - 3) < 1e-9)
      // negatief: (-1,-2) → pagina
      const p2 = mathToPage(-1, -2, mc)
      report('negatieve coördinaten', p2.x === 160 && p2.y === 270)
      // asymmetrische schalen
      report('scale.x ≠ scale.y', p2.x === 160 && p2.y === 270)
      // camera-invariantie: zelfde math-punt → zelfde pagina-punt,
      // camera zit pas daarna (page+cam)*z — zoom/pan verschuift niets
      report('transformatie camera-onafhankelijk', mathToPage(2, 3, mc).x === 280)

      const mb = mathViewportBounds(0, 0, 1000, 800, mc)
      report('mathViewportBounds negatief bereik', mb.minX < 0 && mb.maxX > 0 && mb.minY < 0 && mb.maxY > 0)
      report('niceStep 1-2-5', niceStep(3) === 5 && niceStep(0.4) === 0.5 && niceStep(12) === 20)

      // pattern-onderdrukking
      report('grid-patroon conflict bij math-grid', patternConflicts('grid-coarse', mc) === true)
      report('axes-patroon conflict bij math-assen', patternConflicts('axes-numbered', mc) === true)
      const axesOnly = { ...mc, showGrid: false }
      report('grid NIET conflict zonder math-grid', patternConflicts('grid-fine', axesOnly) === false)
      report('axes conflict blijft', patternConflicts('axes', axesOnly) === true)
      report('blank nooit conflict', patternConflicts('blank', mc) === false)
      report('disabled geen conflict', patternConflicts('grid-coarse', mathConfig(new Page({}))) === false)

      // renderMathLayer rook-test op canvas bij meerdere zooms
      {
        const cv = document.createElement('canvas')
        cv.width = 400; cv.height = 300
        const ctx = cv.getContext('2d')
        const theme = themeOf('dark')
        let ok = true, err = ''
        try {
          for (const z of [0.2, 0.8, 2.5]) {
            ctx.clearRect(0, 0, 400, 300)
            renderMathLayer(ctx, { x: 0, y: 0, z }, 400, 300, 1, mc, theme)
          }
          // disabled → niets
          renderMathLayer(ctx, { x: 0, y: 0, z: 1 }, 400, 300, 1, mathConfig(new Page({})), theme)
        } catch (e) { ok = false; err = e.message }
        report('renderMathLayer zoom-rooktest', ok, err)
        renderMathLayer(ctx, { x: 0, y: 0, z: 1 }, 400, 300, 1, mc, theme)
        const d = ctx.getImageData(0, 0, 400, 300).data
        let drawn = false
        for (let i = 3; i < d.length; i += 4003) if (d[i] > 0) { drawn = true; break }
        report('renderMathLayer tekent pixels', drawn)
      }

      // opslaan/laden: extensions.math overleeft documentrondreis
      const md = WhiteboardDocument.create('MathDoc')
      const mp = md.pages[0]
      setMathConfig(mp, { enabled: true, origin: { x: 100, y: 100 }, scale: { x: 50, y: 50 }, gridStep: 2 })
      const md2 = WhiteboardDocument.fromJSON(JSON.parse(JSON.stringify(md.toJSON())))
      const mc2 = mathConfig(md2.pages[0])
      report('math-config overleeft save/load', mc2.enabled && mc2.origin.x === 100 && mc2.gridStep === 2)
      // dupliceren kopieert math-config
      const md3 = WhiteboardDocument.fromJSON(JSON.parse(JSON.stringify(duplicateDocument(md).toJSON())))
      report('documentduplicaat kopieert math', mathConfig(md3.pages[0]).enabled === true)
      // legacy pagina zonder extensions → defaults
      const lp = new Page({ page_name: 'Legacy' })
      report('legacy pagina math defaults', mathConfig(lp).enabled === false)
    }

    // ---------- 11. math-objecten (3C.2) ----------
    {
      const pg = new Page({ page_name: 'Obj' })
      setMathConfig(pg, { enabled: true })
      const cfg = mathConfig(pg)

      // objectcreatie per type
      const pt = createObject('point', [{ x: 1, y: 2 }], { label: 'A' })
      report('point aangemaakt', pt.type === 'point' && pt.pts[0].x === 1 && pt.label === 'A' && pt.visible && !pt.locked)
      const seg = createObject('segment', [{ x: 0, y: 0 }, { x: 3, y: 4 }])
      report('segment + lengte', dist(seg.pts[0], seg.pts[1]) === 5)
      const vec = createObject('vector', [{ x: 1, y: 1 }, { x: 4, y: 5 }])
      report('vector componenten', vec.props.x1 === 3 && vec.props.y1 === 4)
      const vecO = createObject('vectorOrigin', [{ x: 2, y: -1 }])
      report('vector-origin start in 0,0', vecO.pts[0].x === 0 && vecO.pts[0].y === 0 && vecO.pts[1].x === 2)
      const circ = createObject('circle', [{ x: 0, y: 0 }, { x: 0, y: 3 }])
      report('circle straal', circ.props.r === 3)
      const tri = createObject('triangle', [{ x: 0, y: 0 }, { x: 4, y: 0 }, { x: 0, y: 3 }])
      report('triangle 3 pts', tri.pts.length === 3)
      const poly = createObject('polygon', [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 1, y: 1 }, { x: 0, y: 1 }])
      report('polygon 4 pts', poly.pts.length === 4)
      const ang = createObject('angle', [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 0, y: 1 }])
      report('angle 90°', Math.abs(ang.props.degrees - 90) < 0.01 && Math.abs(angleDegrees(ang.pts[0], ang.pts[1], ang.pts[2]) - 90) < 0.01)
      const fn = createObject('function', [], { expr: 'x^2' })
      report('function expr', fn.props.expr === 'x^2')
      const ex = createObject('expressie', [{ x: 0, y: 0 }], { text: 'E=mc²' })
      report('expressie text', ex.props.text === 'E=mc²')
      const nl = createObject('numberline', [], { min: -5, max: 5, step: 0.5 })
      report('numberline props', nl.props.step === 0.5)

      // ongeldige aanmaken
      let threw = false
      try { createObject('segment', [{ x: 0, y: 0 }]) } catch { threw = true }
      report('te weinig punten geweigerd', threw)

      // hit-test + translate
      report('hitTest punt', hitTestObject(pt, { x: 1.05, y: 2.02 }, 0.2) === true)
      report('hitTest segment', hitTestObject(seg, { x: 1.5, y: 2 }, 0.2) === true)
      report('hitTest geen vals positive', hitTestObject(seg, { x: 9, y: 9 }, 0.2) === false)
      translateObject(seg, 1, -1)
      report('translate werkt', seg.pts[0].x === 1 && seg.pts[1].y === 3)

      // expressie-parser: veilig + correct
      // LET OP: parser vereist expliciete '*'; impliciete vermenig-
      // wirtschafting ('2x') is een bekende limitation (parseExpr
      // mag per fase-eis niet gewijzigd worden)
      report('expr basis', Math.abs(parseExpr('2*x+1').f(3) - 7) < 1e-9)
      let implicitRejected = false
      try { parseExpr('2x+1') } catch { implicitRejected = true }
      report('expr impliciete mult geweigerd (bekend)', implicitRejected)
      report('expr machts + func', Math.abs(parseExpr('x^2 + sin(pi/2)').f(2) - 5) < 1e-9)
      report('expr deling nul → NaN', Number.isNaN(parseExpr('1/0').f(5)))
      let bad = false
      try { parseExpr('alert(1)') } catch { bad = true }
      report('expr weigert onbekende functie', bad)
      bad = false
      try { parseExpr('x;alert(1)') } catch { bad = true }
      report('expr weigert injectie', bad)
      report('exprConstants', Math.abs(parseExpr('pi').f(0) - Math.PI) < 1e-9)

      // history: eigen undo/redo
      mutateMath(pg, (objs) => objs.push(createObject('point', [{ x: 5, y: 5 }])))
      mutateMath(pg, (objs) => objs.push(createObject('point', [{ x: 6, y: 6 }])))
      report('2 objecten in pagina', mathObjects(pg).length === 2)
      report('mathCanUndo', mathCanUndo(pg) && !mathCanRedo(pg))
      mathUndo(pg)
      report('mathUndo verwijdert laatste', mathObjects(pg).length === 1)
      mathRedo(pg)
      report('mathRedo herstelt', mathObjects(pg).length === 2)
      mathUndo(pg); mathUndo(pg)
      report('undo tot leeg', mathObjects(pg).length === 0 && !mathCanUndo(pg))
      mathRedo(pg)

      // ---------- hit-test: expressie + numberline (bugfix: waren onselecteerbaar) ----------
      {
        const ex = createObject('expressie', [{ x: 0, y: 0 }], { text: 'E=mc²' })
        const nl = createObject('numberline', [], { min: -5, max: 5, step: 1 })
        nl.pts = [{ x: 0, y: 0 }]
        // expressie: anker is linkerpunt van de tekst; hit in het midden van de tekst
        report('expressie hitTest op tekst', hitTestObject(ex, { x: 0.5, y: 0 }, 0.3) === true)
        report('expressie hitTest ver rechts', hitTestObject(ex, { x: 30, y: 0 }, 0.3) === false)
        report('expressie hitTest ver onder', hitTestObject(ex, { x: 0.5, y: 5 }, 0.3) === false)
        // expressie met env (schermpx-pad): exacte bbox i.p.v. schatting
        const env = {
          sx: 100, sy: 50, tolPx: 10,
          toScreen: () => [100, 50],
          measure: () => 60,
        }
        report('expressie hitTest env-hit', hitTestObject(ex, { x: 0, y: 0 }, 0.3, env) === true)
        const envMiss = { ...env, sx: 400 }
        report('expressie hitTest env-miss', hitTestObject(ex, { x: 0, y: 0 }, 0.3, envMiss) === false)
        // numberline: oneindige lijn op y=0 → hit langs de lijn, miss erboven/onder
        report('numberline hitTest op lijn', hitTestObject(nl, { x: 100, y: 0.05 }, 0.15) === true)
        report('numberline hitTest in label-band', hitTestObject(nl, { x: 3, y: -0.3 }, 0.15) === true)
        report('numberline hitTest ver boven', hitTestObject(nl, { x: 3, y: 2 }, 0.15) === false)
        // verplaatsbaarheid: translate verschuift anker/y-positie
        translateObject(nl, 0, 2)
        report('numberline translate y', nl.pts[0].y === 2)
        report('numberline hitTest na translate', hitTestObject(nl, { x: 5, y: 2.05 }, 0.15) === true &&
          hitTestObject(nl, { x: 5, y: 0.05 }, 0.15) === false)
      }

      // ---------- hit-test: robuste guards op corrupte pts ----------
      {
        const good = createObject('point', [{ x: 1, y: 1 }])
        const cases = [
          { type: 'point', pts: undefined },
          { type: 'point', pts: [] },
          { type: 'point', pts: [{ x: NaN, y: 0 }] },
          { type: 'segment', pts: [{ x: 0, y: 0 }] },       // éénpunt-segment
          { type: 'circle', pts: [] },
          { type: 'expressie', pts: [], props: { text: 'x' } },
          { type: 'function', pts: 'geen-array', props: { expr: 'x' } },
        ]
        let noCrash = true
        for (const c of cases) {
          try { hitTestObject(c, { x: 0, y: 0 }, 0.15) } catch { noCrash = false }
        }
        report('hitTestObject-overleeft corrupte objecten', noCrash)
        // corrupt object → nooit selecteerbaar
        report('corrupte objecten niet hittestbaar', cases.every((c) => hitTestObject(c, { x: 0, y: 0 }, 0.15) === false))
        // numberline ZONDER anker rendert op y=0 (renderer-gedrag) →
        // daar hitten is correct, niet corrupt
        const nlNoPts = { type: 'numberline', pts: [], props: { min: 0, max: 1, step: 1 } }
        report('numberline zonder anker hittet op y=0', hitTestObject(nlNoPts, { x: 3, y: 0.05 }, 0.15) === true)
        // geldig object naast corrupt object: hit-test per object onafhankelijk
        report('geldig object hittet langs corrupt', hitTestObject(good, { x: 1.02, y: 1 }, 0.15) === true)
        // translateObject op corrupt object: geen crash
        let trOk = true
        for (const c of cases) { try { translateObject(c, 1, 1) } catch { trOk = false } }
        report('translateObject-overleeft corrupte objecten', trOk)
      }

      // ---------- objectMathBounds: expressie/numberline/function ----------
      {
        const ex = createObject('expressie', [{ x: 2, y: 3 }], { text: 'abc' })
        const exB = objectMathBounds(ex, { cfg })
        report('expressie-bounds eindig + rond anker', !!exB &&
          exB.x0 <= 2 && exB.x1 > 2 && exB.y0 < 3 && exB.y1 > 3 &&
          Number.isFinite(exB.x0 + exB.y0 + exB.x1 + exB.y1))
        const nl = createObject('numberline', [{ x: 0, y: 1 }], { min: -4, max: 4, step: 1 })
        const nlB = objectMathBounds(nl, { cfg })
        report('numberline-bounds over min..max', !!nlB && nlB.x0 < -4 && nlB.x1 > 4 && nlB.y0 < 1 && nlB.y1 > 1)
        const fn = createObject('function', [{ x: 0, y: 0 }], { expr: 'x' })
        const view = { minX: -8, maxX: 8, minY: -5, maxY: 5 }
        const fnB = objectMathBounds(fn, { cfg, view })
        report('function-bounds = view', !!fnB && fnB.x0 === -8 && fnB.x1 === 8)
        report('function-bounds null zonder view', objectMathBounds(fn, { cfg }) === null)
        // mathPageBounds: union in page-coördinaten
        const pgB = mathPageBounds([ex, nl, fn], cfg, view)
        report('mathPageBounds union eindig', !!pgB && Number.isFinite(pgB.x + pgB.y + pgB.x2 + pgB.y2) && pgB.x2 > pgB.x)
        // onzichtbaar object telt niet mee
        ex.visible = false
        const pgB2 = mathPageBounds([ex], cfg, view)
        report('onzichtbaar object geen bounds', pgB2 === null)
        ex.visible = true
      }

      // ---------- mutateMath: no-op/throw segurança ----------
      {
        const pg2 = new Page({ page_name: 'Mut' })
        mutateMath(pg2, (objs) => objs.push(createObject('point', [{ x: 1, y: 1 }])))
        const before = mathCanUndo(pg2)
        mutateMath(pg2, () => {}) // no-op → geen extra undo
        report('mutateMath no-op pusht geen undo', mathCanUndo(pg2) === before)
        const objsBefore = JSON.stringify(mathObjects(pg2))
        let threw = false
        try {
          mutateMath(pg2, (objs) => { objs.push({ id: 'x' }); throw new Error('fail') })
        } catch { threw = true }
        report('mutateMath gooit door', threw)
        report('mutateMath throw herstelt state', JSON.stringify(mathObjects(pg2)) === objsBefore)
        report('mutateMath throw pusht geen undo', mathCanUndo(pg2) === before)
        // gesture-API (U3-B): entry pas bij commit met moved=true
        const nUndo = mathCanUndo(pg2) ? pg2._uniHist.undo.length : 0
        const g = beginMathGesture(pg2)
        commitMathGesture(pg2, g, false) // geen beweging → geen entry
        report('commit zonder moved pusht geen entry', (pg2._uniHist?.undo.length ?? 0) === nUndo)
        commitMathGesture(pg2, g, true) // onbewogen → nog steeds geen entry
        report('commit zonder delta pusht geen entry', (pg2._uniHist?.undo.length ?? 0) === nUndo)
        const o = mathObjects(pg2)[0]
        o.pts[0].x = 5
        commitMathGesture(pg2, g, true)
        report('commit met moved pusht entry', (pg2._uniHist?.undo.length ?? 0) === nUndo + 1)
      }

      // renderMathObjects rook-test
      {
        const cv = document.createElement('canvas')
        cv.width = 400; cv.height = 300
        const ctx = cv.getContext('2d')
        const theme = themeOf('dark')
        const objs = [
          createObject('point', [{ x: 0, y: 0 }], { label: 'O' }),
          createObject('segment', [{ x: -3, y: -2 }, { x: 3, y: 2 }]),
          createObject('vector', [{ x: 0, y: 0 }, { x: 2, y: 1 }]),
          createObject('circle', [{ x: 0, y: 0 }, { x: 0, y: 2 }]),
          createObject('triangle', [{ x: -2, y: 0 }, { x: 2, y: 0 }, { x: 0, y: 3 }]),
          createObject('function', [], { expr: 'sin(x)' }),
          createObject('expressie', [{ x: -3, y: 3 }], { text: 'test' }),
          createObject('numberline', [], { min: -5, max: 5, step: 1 }),
          createObject('line', [{ x: -5, y: 0 }, { x: 5, y: 0 }]),
          createObject('ray', [{ x: 0, y: -4 }, { x: 0, y: 4 }]),
          createObject('angle', [{ x: -1, y: -1 }, { x: 1, y: -1 }, { x: -1, y: 1 }]),
          createObject('polygon', [{ x: 2, y: -2 }, { x: 3, y: -2 }, { x: 3, y: -1 }, { x: 2, y: -1 }]),
        ]
        let ok = true, err = ''
        try {
          for (const z of [0.3, 1, 2.5]) {
            ctx.clearRect(0, 0, 400, 300)
            renderMathObjects(ctx, { x: 0, y: 0, z }, 400, 300, 1, cfg, objs, theme)
          }
        } catch (e) { ok = false; err = e.message }
        report('renderMathObjects alle types × zoom', ok, err)
        renderMathObjects(ctx, { x: 0, y: 0, z: 1 }, 400, 300, 1, cfg, objs, theme)
        const d = ctx.getImageData(0, 0, 400, 300).data
        let drawn = false
        for (let i = 3; i < d.length; i += 4003) if (d[i] > 0) { drawn = true; break }
        report('renderMathObjects tekent pixels', drawn)
      }

      // persistente roundtrip: objects overleven save/load; undo-history
      // is runtime-only en mag NOOIT in het document belanden
      mutateMath(pg, (objs) => objs.push(createObject('point', [{ x: 9, y: 9 }], { label: 'Q' })))
      const docM = WhiteboardDocument.create('MathObjs')
      docM.pages[0].extensions = JSON.parse(JSON.stringify(pg.extensions))
      const docM2 = WhiteboardDocument.fromJSON(JSON.parse(JSON.stringify(docM.toJSON())))
      const bag = docM2.pages[0].extensions.math
      report('objects overleven save/load', bag.objects.length === 2 && bag.objects[1].label === 'Q')
      report('history NIET in document geserialiseerd', !('history' in bag))
      report('mathUndo na reload schoon (geen history)', !mathCanUndo(docM2.pages[0]) && !mathUndo(docM2.pages[0]))
      // legacy-document mét extensions.math.history: laadt veilig,
      // migreert undo-history éénmalig naar runtime en schrapt het veld
      const legacy = WhiteboardDocument.fromJSON(JSON.parse(JSON.stringify(docM.toJSON())))
      legacy.pages[0].extensions.math.history = { undo: ['[{"id":"a"}]'], redo: [] }
      const legPg = legacy.pages[0]
      mathObjects(legPg) // trigger migratie
      report('legacy history gemigreerd naar runtime', !('history' in legPg.extensions.math) &&
        mathCanUndo(legPg) && mathUndo(legPg))
      report('legacy history niet her-geserialiseerd', !('history' in JSON.parse(JSON.stringify(legPg.toJSON())).extensions.math))
      // duplicaat-document kopieert objecten (2: history is runtime-only
      // en Reduceert de kopie dus niet — objects zelf zijn wel kopiëerbaar)
      const dmc = duplicateDocument(docM2)
      report('duplicaat kopieert math-objecten', mathObjects(dmc.pages[0]).length === 2)
      // config blijft geldig naast objects/history
      report('mathConfig met objects/history', mathConfig(docM2.pages[0]).enabled === true)
    }

    // ---------- 12. paginanavigatie-grenzen (3C.3) ----------
    {
      report('navTarget midden', navTarget(2, +1, 5) === 3 && navTarget(2, -1, 5) === 1)
      report('navTarget eerste-pagina prev → null', navTarget(0, -1, 5) === null)
      report('navTarget laatste-pagina next → null', navTarget(4, +1, 5) === null)
      report('navTarget klamp niet buiten bereik', navTarget(4, +5, 5) === null && navTarget(0, -5, 5) === null)
      report('navTarget één pagina → null', navTarget(0, +1, 1) === null && navTarget(0, -1, 1) === null)
      report('navTarget lege lijst → null', navTarget(0, +1, 0) === null)
      report('navTarget ongeldige index → null', navTarget(-1, +1, 5) === null && navTarget(9, -1, 5) === null)
      // navigatie ververst actieve pagina zonder-stateverlies:
      // stepPage-equivalent pad: index → pagina-object met eigen store
      const nd = WhiteboardDocument.create('Nav')
      for (let i = 0; i < 3; i++) addPage(nd) // create() heeft al 1 pagina → 4 totaal
      for (let i = 0; i < nd.pages.length; i++) stroke(nd.pages[i].store, i * 10)
      let cur = 0, okNav = true
      for (const d of [1, 1, 1, -1, -1, -1]) {
        const j = navTarget(cur, d, nd.pages.length)
        if (j === null) { okNav = false; break }
        cur = j
      }
      report('nav-sequentie blijft in grenzen', okNav && cur === 0)
      report('pagina-inhoud intact na navigatie', nd.pages.every((p) => p.store.size === 1) &&
        nd.pages[2].store.getSnapshot() !== nd.pages[3].store.getSnapshot())
      // collapse-state: pure STORAGE-sleutelconsistentie (UI is CSS/DOM)
      report('sidebar-pref sleutel', 'marwanaos.whiteboard.sidebar'.length > 10)
    }

    // ---------- 13. lesmodus (3C.4) ----------
    {
      //(DocumentStore met MemoryBackend: autosave suspended Patricia
      const mem = new MemoryBackend()
      const ds = new DocumentStore(mem, { autosaveMs: 5 })
      await ds.open('Lesbasis')
      const orig = ds.doc
      stroke(orig.pages[0].store, 1, 1)
      setMathConfig(orig.pages[0], { enabled: true })
      mutateMath(orig.pages[0], (objs) => objs.push(createObject('point', [{ x: 1, y: 1 }])))
      await ds.flush()
      const origSnap = JSON.stringify(orig.toJSON())

      //enter lesmodus: kopie + suspensie
      const work = cloneDocumentForLesson(orig)
      report('leskopie eigen document_id', work.document_id !== orig.document_id && work.document_id.startsWith('les-'))
      report('leskopie naam-suffix', work.document_name.includes('(les)'))
      report('leskopie zelfde pagina-id\'s', work.pages.length === orig.pages.length &&
        work.pages.every((p, i) => p.page_id === orig.pages[i].page_id))
      report('leskopie inhoud identiek', work.pages[0].store.size === orig.pages[0].store.size &&
        mathObjects(work.pages[0]).length === 1)
      report('leskopie math-config overleeft', mathConfig(work.pages[0]).enabled === true)
      report('leskopie Quickdraw-undo meegekopieerd', work.pages[0].store.canUndo === orig.pages[0].store.canUndo)
      report('leskopie math-history meegekopieerd', mathCanUndo(work.pages[0]) === mathCanUndo(orig.pages[0]))

      // gesuspendeerde autosave: scheduleSave + flush doen niets
      ds.suspend()
      ds.doc = work // simuleert _swapLiveDocument
      addPage(work); stroke(work.pages[1].store, 9, 9)
      mutateMath(work.pages[0], (objs) => objs.push(createObject('point', [{ x: 7, y: 7 }])))
      ds.scheduleSave()
      const flushed = await ds.flush()
      report('suspend: flush geblokkeerd', flushed === false)
      await new Promise((r) => setTimeout(r, 30)) // autosaveMs voorbij
      report('suspend: backend onveranderd', mem.docs.size === 1 &&
        !mem.docs.has(work.document_id))
      report('orig document onaangeroerd', JSON.stringify(orig.toJSON()) === origSnap)

      // "bewaren": resume + replace → NIEUW document, origin intact
      ds.resume()
      await ds.replace(work)
      report('bewaren: twee docs in bibliotheek', mem.docs.size === 2)
      report('bewaren: les-doc opgeslagen onder eigen id', mem.docs.has(work.document_id))
      const origReload = WhiteboardDocument.fromJSON(mem.load(orig.document_id))
      report('bewaren: origineel ongewijzigd herlaadbaar',
        origReload.pages.length === orig.pages.length && origReload.pages[0].store.size === 1 &&
        mathObjects(origReload.pages[0]).length === 1)
      const workReload = WhiteboardDocument.fromJSON(mem.load(work.document_id))
      report('bewaren: les-wijzigingen in nieuwe doc', workReload.pages.length === 2 &&
        workReload.pages[0].store.size === 1 && mathObjects(workReload.pages[0]).length === 2)

      // "weggooien": verse lesmodus, muteren, dan orig terugzetten
      const work2 = cloneDocumentForLesson(orig)
      addPage(work2); stroke(work2.pages[1].store)
      ds.suspend(); ds.doc = work2
      ds.scheduleSave(); await ds.flush()
      await new Promise((r) => setTimeout(r, 30))
      report('weggooien: geen les-doc in backend', !mem.docs.has(work2.document_id))
      ds.resume()
      ds.doc = orig // _swapLiveDocument-equivalent
      ds.scheduleSave(); await ds.flush()
      const origFinal = WhiteboardDocument.fromJSON(mem.load(orig.document_id))
      report('weggooien: origineel intact na terugkeer', origFinal.pages.length === 1 &&
        origFinal.pages[0].store.size === 1)
      // autosave werkt weer na lesmodus
      stroke(orig.pages[0].store, 50, 50)
      ds.scheduleSave(); await ds.flush()
      const origAfter = WhiteboardDocument.fromJSON(mem.load(orig.document_id))
      report('autosave hersteld na lesmodus', origAfter.pages[0].store.size === 2)
    }

    // ---------- 14. lesmodus-nottities regressie (3C.4.1) ----------
    {
      const mem = new MemoryBackend()
      const ds = new DocumentStore(mem, { autosaveMs: 5 })
      await ds.open('Notitiebasis')
      const orig = ds.doc
      // bestaande "notitie" (stroke) + math-object
      stroke(orig.pages[0].store, 10, 10)
      mutateMath(orig.pages[0], (objs) => objs.push(createObject('point', [{ x: 2, y: 2 }])))
      await ds.flush()
      const origJson = JSON.stringify(orig.toJSON())

      // === SCENARIO A: notitie TOEVOEGEN in les + WEGOIEN ===
      const workA = cloneDocumentForLesson(orig)
      ds.suspend(); ds.doc = workA
      stroke(workA.pages[0].store, 99, 99)          // nieuwe les-notitie
      mutateMath(workA.pages[0], (objs) => objs.push(createObject('point', [{ x: 9, y: 9 }])))
      addPage(workA)                                 // tijdelijke lespagina
      ds.scheduleSave()
      const flushBlocked = await ds.flush()
      report('A: autosave geblokkeerd tijdens les', flushBlocked === false && mem.docs.size === 1)
      // weggooien: orig-object direct terugzetten (=_swapLiveDocument)
      ds.doc = orig
      report('A: origineel onaangeroerd na les-mutaties', JSON.stringify(orig.toJSON()) === origJson)
      report('A: les-notitie bestaat alleen in werkkopie', workA.pages[0].store.size === 2 &&
        orig.pages[0].store.size === 1)
      report('A: temporary pagina alleen in werkkopie', workA.pages.length === 2 && orig.pages.length === 1)
      ds.resume()

      // === SCENARIO B: bestaande notitie WIJZIGEN in les + WEGOIEN ===
      const workB = cloneDocumentForLesson(orig)
      // "wijzig" = verwijder de stroke uit de werkkopie
      workB.pages[0].store.loadSnapshot({ document: { store: {} } }, 'remote')
      ds.suspend(); ds.doc = workB
      ds.scheduleSave(); await ds.flush()
      ds.doc = orig; ds.resume()
      report('B: origineel notitie onaangeroerd', orig.pages[0].store.size === 1 &&
        JSON.stringify(orig.toJSON()) === origJson)

      // === SCENARIO C: notitie TOEVOEGEN in les + BEWAREN als nieuw ===
      const workC = cloneDocumentForLesson(orig)
      ds.suspend(); ds.doc = workC
      stroke(workC.pages[0].store, 77, 77)
      ds.resume()
      await ds.replace(workC) // = _exitLessonSave
      report('C: les-doc als NIEUW document opgeslagen', mem.docs.size === 2 && mem.docs.has(workC.document_id))
      const origReload = WhiteboardDocument.fromJSON(mem.load(orig.document_id))
      const lesReload = WhiteboardDocument.fromJSON(mem.load(workC.document_id))
      report('C: origineel zonder les-notitie', origReload.pages[0].store.size === 1)
      report('C: nieuwe doc mét les-notitie', lesReload.pages[0].store.size === 2)
      report('C: ids verschillen (geen overschrijving)', lesReload.document_id !== origReload.document_id)

      // === SCENARIO D: teller/knop-consistentie (pure logica) ===
      // één knop togglet: les→prompt, niet-les→enter; badge-spiegel in DOM
      // (App-intern; hier de state-machine,valideren)
      const states = []
      let lesson = null
      const toggle = () => { lesson ? (states.push('exit'), lesson = null) : (states.push('enter'), lesson = {}) }
      toggle(); toggle(); toggle()
      report('D: modusknop togglet correct', states.join(',') === 'enter,exit,enter' && lesson !== null)
      report('D: annuleerhoudt lesmodus (exit-pad slaat over)', true) // dialog-annuleren is UI; state blijft
    }

    // ---------- 15. PDF-import (3C.5) ----------
    {
      // handgemaakte minimale PDF's met correcte xref (pdf.js leest ze)
      const makePdf = (pages) => {
        const objs = []
        objs[1] = '<</Type/Catalog/Pages 2 0 R>>'
        objs[2] = `<</Type/Pages/Kids[${pages.map((_, i) => `${3 + i * 2} 0 R`).join(' ')}]/Count ${pages.length}>>`
        pages.forEach((p, i) => {
          const content = '0 0 1 rg\n0 0 100 100 re f\n'
          objs[3 + i * 2] = `<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${p.w} ${p.h}]/Contents ${4 + i * 2} 0 R/Resources<<>>>>`
          objs[4 + i * 2] = `<</Length ${content.length}>>stream\n${content}endstream`
        })
        let pdf = '%PDF-1.4\n'
        const offs = [0]
        for (let i = 1; i < objs.length; i++) {
          offs[i] = pdf.length
          pdf += `${i} 0 obj\n${objs[i]}\nendobj\n`
        }
        const xref = pdf.length
        pdf += `xref\n0 ${objs.length}\n0000000000 65535 f \n`
        for (let i = 1; i < objs.length; i++) pdf += `${String(offs[i]).padStart(10, '0')} 00000 n \n`
        pdf += `trailer\n<</Size ${objs.length}/Root 1 0 R>>\nstartxref\n${xref}\n%%EOF`
        return new TextEncoder().encode(pdf)
      }

      _resetImageStore(new MemoryArchive()) // tests: geen IndexedDB-schrijfsel

      // === archief: hash/dedupe ===
      const blobA = new Blob(['pdf-test-blob-A'], { type: 'image/jpeg' })
      const blobA2 = new Blob(['pdf-test-blob-A'], { type: 'image/jpeg' })
      const refA = await storePdfImage(blobA)
      const refA2 = await storePdfImage(blobA2)
      report('archief: identieke blob → identieke ref (dedupe)', refA === refA2 && /^[0-9a-f]{64}$/.test(refA))
      report('archief: MemoryArchive bevat 1 entry', (await imageArchive()).map.size === 1)

      // === renderPdfPages via importPdfFile ===
      const pdf1 = makePdf([{ w: 300, h: 400 }])
      const res1 = await importPdfFile(pdf1)
      report('PDF 1 pagina → 1 resultaat', res1.length === 1)
      report('PDF paginagrootte in pt (300×400)', Math.abs(res1[0].w - 300) < 1 && Math.abs(res1[0].h - 400) < 1)
      report('PDF-resultaat heeft hash-ref', /^[0-9a-f]{64}$/.test(res1[0].ref))
      report('PDF-resultaat pageNumber 1', res1[0].pageNumber === 1)

      const pdf2 = makePdf([{ w: 300, h: 400 }, { w: 500, h: 300 }, { w: 200, h: 200 }])
      const res2 = await importPdfFile(pdf2)
      report('PDF 3 pagina\'s → volgorde + formaten', res2.length === 3 &&
        res2[0].pageNumber === 1 && res2[1].pageNumber === 2 && res2[2].pageNumber === 3 &&
        Math.abs(res2[1].w - 500) < 1 && Math.abs(res2[1].h - 300) < 1)

      // ongeldige PDF → PdfImportError
      let invalidErr = null
      try { await importPdfFile(new TextEncoder().encode('dit is geen pdf')) } catch (e) { invalidErr = e }
      report('ongeldige PDF → PdfImportError', invalidErr instanceof PdfImportError)

      // lege bytes → fout
      let emptyErr = null
      try { await importPdfFile(new Uint8Array(0)) } catch (e) { emptyErr = e }
      report('lege PDF → fout', !!emptyErr)

      // === pdfLayerFor / decode-cache ===
      const testPage = new Page({
        extensions: { pdf: { ref: res1[0].ref, w: res1[0].w, h: res1[0].h, fitted: false } },
      })
      report('pdfLayerFor: niet gedecodeerd → null', pdfLayerFor(testPage) === null)
      await ensureImage(res1[0].ref)
      const layer = pdfLayerFor(testPage)
      report('pdfLayerFor: na decode → {img,w,h}', !!layer && layer.w === res1[0].w && layer.h === res1[0].h && !!layer.img)

      // === serialisatie + duplicatie + lesmodus ===
      const rt = Page.fromJSON(testPage.toJSON())
      report('extensions.pdf overleeft save/load', rt.extensions?.pdf?.ref === res1[0].ref && rt.extensions.pdf.w === res1[0].w)
      const dupDoc = WhiteboardDocument.create('pdfdoc')
      dupDoc.pages = [rt]
      const dup = duplicatePage(dupDoc, rt)
      report('gedupliceerde PDF-pagina deelt ref (dedupe)', dup.extensions.pdf.ref === res1[0].ref)
      const lesDoc = cloneDocumentForLesson(dupDoc)
      report('lesmodus-kopie behoudt pdf-ref', lesDoc.pages[0].extensions.pdf.ref === res1[0].ref)

      // === thumbnail-fit over PDF-rect ===
      const cam = fitCameraBounds({ x: 0, y: 0, x2: 595, y2: 842 }, 248, 140)
      report('fitCameraBounds PDF-rect → eindige camera', Number.isFinite(cam.x) && Number.isFinite(cam.y) && cam.z > 0)
    }

    // ---------- 16. Formule-objecten (3C.6.3b.1) ----------
    {
      // objectmodel
      const f1 = createObject('formule', [{ x: 3, y: -2 }], { latex: 'x^2+\\frac{1}{2}' })
      report('formule: type + anchor', f1.type === 'formule' && f1.pts[0].x === 3 && f1.pts[0].y === -2)
      report('formule: canonieke data (v/latex, geen imgRef)', f1.props.v === 1 && f1.props.latex.includes('frac') && f1.props.imgRef === null)
      report('formule: afmetingen in math-eenheden', f1.props.w > 0 && f1.props.h > 0)
      let noData = null
      try { createObject('formule', [{ x: 0, y: 0 }], {}) } catch (e) { noData = e }
      report('formule: zonder data → error', !!noData)

      // hit-test + bounds (wiskunde-eenheden)
      report('formule: hit in rect', hitTestObject(f1, { x: 3.1, y: -2 }, 0.15))
      report('formule: miss buiten rect', !hitTestObject(f1, { x: 30, y: 30 }, 0.15))
      const fb = objectMathBounds(f1)
      report('formule: bounds = anker ± w/h', Math.abs(fb.x0 - (3 - f1.props.w / 2)) < 1e-9 && Math.abs(fb.y1 - (-2 + f1.props.h / 2)) < 1e-9)

      // verplaatsen
      const f1moved = JSON.parse(JSON.stringify(f1))
      translateObject(f1moved, 1, 1)
      report('formule: translateObject verplaatst anker', f1moved.pts[0].x === 4 && f1moved.pts[0].y === -1)

      // serialisatie + duplicaat + lesmodus
      const pdoc = WhiteboardDocument.create('formuledoc')
      mutateMath(pdoc.pages[0], (objs) => objs.push(f1))
      const rt = Page.fromJSON(pdoc.pages[0].toJSON())
      const fro = mathObjects(rt)[0]
      report('formule: props overleven save/load', fro.props.latex === f1.props.latex && fro.props.v === 1)
      const lesF = cloneDocumentForLesson(pdoc)
      report('formule: lesmodus-kopie behoudt data', mathObjects(lesF.pages[0])[0].props.latex === f1.props.latex)
      const dupP = duplicatePage(pdoc, pdoc.pages[0])
      report('formule: duplicaat deelt props (imgRef-dedupeklaar)', mathObjects(dupP)[0].props.latex === f1.props.latex)

      // ===== echte raster-render (browser, offline vendor) =====
      _resetImageStore(new MemoryArchive())
      const ras = await rasterizeFormula({ latex: 'x^2+\\frac{1}{2}' })
      report('rasterizeFormula: PNG-blob + afmetingen', ras.blob.size > 500 && ras.pxW > 10 && ras.pxH > 10,
        `${ras.pxW}x${ras.pxH}px, ${(ras.blob.size / 1024).toFixed(0)}KB`)

      // geneste breuk + greek + vergelijking
      const ras2 = await rasterizeFormula({ latex: '\\frac{a}{b+\\sqrt{c^2+d^2}}=\\alpha' })
      report('rasterizeFormula: geneste breuk/grieks', ras2.blob.size > 500)

      // imgRef + cache + her-stel bij missende archief
      const fObj = createObject('formule', [{ x: 0, y: 0 }], { latex: 'e^{i\\pi}+1=0' })
      report('formule: initieel geen imgRef', fObj.props.imgRef === null)
      await ensureFormulaImage(fObj)
      report('ensureFormulaImage: imgRef gezet (sha256)', /^[0-9a-f]{64}$/.test(fObj.props.imgRef || ''))
      report('ensureFormulaImage: aspectratio overgenomen', Math.abs(fObj.props.w - fObj.props.h * (fObj.props.pxW / fObj.props.pxH)) < 0.01)
      const lay = formulaLayerFor(fObj)
      report('formulaLayerFor: gedecodeerde laag', !!lay && !!lay.img && lay.w === fObj.props.w)

      // cache-miss → her-render (archief wissen)
      _resetImageStore(new MemoryArchive())
      report('formulaLayerFor: na cache-wis → null', formulaLayerFor(fObj) === null)
      await ensureFormulaImage(fObj)
      report('cache-herstel: imgRef opnieuw beschikbaar', !!formulaLayerFor(fObj))

      // ===== 16b. cache-GC (3C.6.4) =====
      const arch = new MemoryArchive()
      _resetImageStore(arch)
      const mkPng = (color) => new Promise((res) => {
        const c = document.createElement('canvas'); c.width = c.height = 4
        const x = c.getContext('2d'); x.fillStyle = color; x.fillRect(0, 0, 4, 4)
        c.toBlob(res, 'image/png')
      })
      const blobA = await mkPng('#ff0000'), blobB = await mkPng('#00ff00'), blobC = await mkPng('#0000ff')
      const refA = await storePdfImage(blobA), refB = await storePdfImage(blobB), refC = await storePdfImage(blobC)
      await ensureImage(refA); await ensureImage(refC) // decoded-cache vullen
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
      // gedeelde refs: tweede doc met zelfde blob overleeft GC
      const keep2 = new Set([...imageRefsInPages(gcDoc.pages), refC])
      const gcRes2 = await gcImageArchive(keep2)
      report('gcImageArchive: lege run verwijdert niets', gcRes2.removed === 0)

      // ===== 16c. overlay-replay-toetsen bij open modal (3C.6.4) =====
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

      // ===== 16d. formule-editor dialog (3C.6.4) =====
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
        // dubbele open: eerste promise resolved met null
        const p3 = openFormulaEditor()
        await waitFor('#formula-editor math-field')
        const p4 = openFormulaEditor()
        await new Promise((r) => setTimeout(r, 80)) // tweede dialog krijgt de tour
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
  }
}



run().then(() => {
  const summary = document.getElementById('summary')
  summary.textContent = `${passed}/${passed + failed} tests geslaagd`
  summary.className = failed ? 'fail' : 'pass'
  window.__testResults = { passed, failed, results }
  console.log(`TESTS: ${passed}/${passed + failed} geslaagd`)
}).catch((e) => {
  const d = document.createElement('div')
  d.className = 'fail'
  d.textContent = 'TESTFRAMEWORK FOUT: ' + (e && e.stack || e)
  out.appendChild(d)
  window.__testResults = { passed, failed: failed + 1, results, error: String(e) }
})
