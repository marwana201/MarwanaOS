// WP-SHARE-02A tests: desktop WhiteboardDocument → canoniek v5.
// Pure module-test (geen app-boot nodig); document.js + share/canonical.js
// + pdf/images.js test-hooks.
import { WhiteboardDocument, Page } from '../src/document.js'
import {
  documentToCanonical, documentInstanceToCanonical,
  canonicalPageToPageJson, canonicalImages, validateCanonical,
  CANONICAL_FORMAT, CANONICAL_VERSION,
  KIND_SHAPE, KIND_ASSET, KIND_MATH, KIND_PDF, KIND_IMAGE,
} from '../src/share/canonical.js'
import { MemoryArchive, _resetImageStore } from '../src/pdf/images.js'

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
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b)

function buildDoc() {
  const doc = WhiteboardDocument.create('Deel-test')
  const p = doc.pages[0]
  p.page_name = 'Blad 1'
  p.background = { theme: 'cream', pattern: 'grid', spacing: 40 }
  p.format = { preset: 'a4-portrait', width: 794, height: 1123 }
  p.camera = { x: 10, y: -5, z: 1.5 }
  p.store.put({
    id: 'shape:rect1', typeName: 'shape', type: 'geo',
    x: 0, y: 0, z: 2, rot: 0,
    props: { geo: 'rect', w: 120, h: 60, fill: 'solid', color: 'blue', size: 'm' },
  })
  p.store.put({
    id: 'shape:ink1', typeName: 'shape', type: 'draw',
    x: 5, y: 5, z: 3, rot: 0,
    props: { pts: [0, 0, 10, 10, 20, 0], size: 'm', color: 'red', dash: 'draw' },
  })
  p.store.put({
    id: 'asset:img1', typeName: 'asset',
    src: 'data:image/png;base64,iVBORw0KGgo=', w: 10, h: 10,
  })
  // onbekend typeName-mag niet stilverdwijnen
  p.store.put({
    id: 'shape:weird', typeName: 'shape', type: 'hologram',
    x: 1, y: 1, z: 4, rot: 0, props: { exotic: true },
  })
  p.extensions.math = {
    cfg: { enabled: true, showGrid: true },
    objects: [
      { id: 'mpt1', type: 'point', visible: true, locked: false,
        color: null, label: 'A', pts: [{ x: 1, y: 2 }], props: {} },
      { id: 'mseg1', type: 'segment', visible: true, locked: false,
        color: null, label: '', pts: [{ x: 0, y: 0 }, { x: 3, y: 4 }],
        props: {}, anchors: ['mpt1', null] },
    ],
    history: { undo: ['legacy'], redo: [] }, // mag niet meereizen
  }
  // WP-SHARE-24: conceptmap-data reist als extensions-passthrough mee
  p.extensions.conceptmap = {
    version: 1,
    maps: [{
      id: 'cm1',
      nodes: [
        { id: 'n1', text: 'Macht', x: 0, y: 0, w: 80, h: 30, color: 'blue' },
        { id: 'n2', text: 'Kennis', x: 120, y: 40, w: 90, h: 30, color: 'green' },
      ],
      connections: [{ id: 'c1', from: 'n1', to: 'n2' }],
      settings: {},
    }],
  }
  const p2 = Page.fromJSON({
    page_id: 'page-2', page_name: 'Blad 2',
    background: { theme: 'aqua', pattern: 'dots' },
    store_snapshot: { document: { store: {} } },
    extensions: {},
  })
  doc.pages.push(p2)
  return doc
}

async function main() {
  // ---- A. basisconversie + validatie ----
  const doc = buildDoc()
  const before = JSON.stringify(doc.toJSON())
  const canon = await documentInstanceToCanonical(doc, { author: 'Mevr. Test' })
  report('oorspronkelijk document onaangeroerd',
    JSON.stringify(doc.toJSON()) === before)

  report('canoniek format', canon.format === CANONICAL_FORMAT)
  report('canoniek version', canon.version === CANONICAL_VERSION)
  report('metadata titel', canon.metadata?.title === 'Deel-test')
  report('metadata auteur', canon.metadata?.author === 'Mevr. Test')
  report('twee pagina\'s', canon.pages.length === 2)

  let stats = null
  try { stats = validateCanonical(canon) } catch (e) {
    report('validateCanonical', false, e.message)
  }
  report('validateCanonical ok', !!stats, stats ? `${stats.pages}p/${stats.objects}o` : '')

  // ---- B. objectsoorten op pagina 1 ----
  const objs = canon.pages[0].objects
  const kinds = objs.map((o) => o.kind)
  report('wb.shape aanwezig', kinds.includes(KIND_SHAPE))
  report('wb.asset aanwezig', kinds.includes(KIND_ASSET))
  report('wb.math aanwezig (2x)', kinds.filter((k) => k === KIND_MATH).length === 2)
  report('onbekend shape-type bewaard',
    objs.some((o) => o.kind === KIND_SHAPE && o.record?.type === 'hologram'))
  report('asset-dataURL meegeleverd',
    objs.some((o) => o.kind === KIND_ASSET && String(o.record?.src).startsWith('data:image/')))
  report('math anchors bewaard',
    objs.some((o) => o.object?.id === 'mseg1' && Array.isArray(o.object?.anchors)))

  const mathObj = objs.find((o) => o.kind === KIND_MATH && o.object?.id === 'mpt1')
  report('math object pts bewaard', eq(mathObj?.object?.pts, [{ x: 1, y: 2 }]))

  // z_index oplopend voor shapes
  const shapeZ = objs.filter((o) => o.kind === KIND_SHAPE).map((o) => o.z_index)
  report('z_index oplopend', eq(shapeZ, [...shapeZ].sort((a, b) => a - b)))

  // ---- C. pagina-achtergrond/format/viewport ----
  const cp = canon.pages[0]
  report('achtergrond theme', cp.background?.theme === 'cream')
  report('achtergrond pattern', cp.background?.pattern === 'grid')
  report('achtergrond spacing', cp.background?.spacing === 40)
  report('formaat a4', cp.format?.preset === 'a4-portrait' && cp.format?.width === 794)
  report('viewport=camera', eq(cp.viewport, { x: 10, y: -5, z: 1.5 }))
  report('extensions.math.cfg bewaard', cp.extensions?.math?.cfg?.enabled === true)
  report('extensions.math.objects verplaatst',
    cp.extensions?.math?.objects === undefined)
  report('legacy math.history weggelaten',
    !('history' in (cp.extensions?.math || {})))
  report('extensions.conceptmap bewaard',
    cp.extensions?.conceptmap?.maps?.length === 1 &&
    cp.extensions.conceptmap.maps[0].nodes.length === 2 &&
    cp.extensions.conceptmap.maps[0].connections[0].from === 'n1')

  // ---- D. pagina 2: leeg, geen objects-problemen ----
  report('pagina 2 background aqua', canon.pages[1].background?.theme === 'aqua')
  report('pagina 2 objects array', Array.isArray(canon.pages[1].objects))

  // ---- E. wb.pdf + wb.image via IDB-archief ----
  {
    _resetImageStore(new MemoryArchive())
    const { imageArchive } = await import('../src/pdf/images.js')
    const arch = await imageArchive()
    const pngBytes = new Uint8Array([0x89, 0x50, 0x4e, 0x47])
    await arch.put('deadbeef', new Blob([pngBytes], { type: 'image/png' }))

    const d2 = WhiteboardDocument.create('PDF-les')
    const pg = d2.pages[0]
    pg.extensions.pdf = { ref: 'deadbeef', w: 612, h: 792 }
    pg.extensions.math = { objects: [
      { id: 'mfo1', type: 'formule', visible: true, locked: false,
        color: null, label: '', pts: [{ x: 0, y: 0 }],
        props: { v: 1, latex: 'x^2', w: 2, h: 0.9, imgRef: 'deadbeef', pxW: 96, pxH: 44 } },
    ] }
    const c2 = await documentInstanceToCanonical(d2)
    const o2 = c2.pages[0].objects
    report('wb.pdf object', o2.some((o) => o.kind === KIND_PDF && o.ref === 'deadbeef'))
    report('wb.image object met dataURL',
      o2.some((o) => o.kind === KIND_IMAGE && o.ref === 'deadbeef' && String(o.src).startsWith('data:image/png')))
    report('slechts één wb.image (dedupe ref)',
      o2.filter((o) => o.kind === KIND_IMAGE && o.ref === 'deadbeef').length === 1)
    report('formule imgRef bewaard in object',
      o2.some((o) => o.object?.props?.imgRef === 'deadbeef'))
    _resetImageStore(null)
  }

  // ---- F. roundtrip: canoniek → page-JSON ----
  {
    const back = canonicalPageToPageJson(canon.pages[0])
    report('roundtrip page_id', back.page_id === 'page-1' || typeof back.page_id === 'string')
    report('roundtrip background', back.background?.theme === 'cream' && back.background?.spacing === 40)
    report('roundtrip camera→viewport', eq(back.camera, { x: 10, y: -5, z: 1.5 }))
    const store = back.store_snapshot?.document?.store || {}
    report('roundtrip store records',
      store['shape:rect1']?.props?.geo === 'rect' &&
      store['shape:ink1']?.type === 'draw' &&
      store['asset:img1']?.typeName === 'asset' &&
      store['shape:weird']?.type === 'hologram')
    const mobs = back.extensions?.math?.objects || []
    report('roundtrip math objects', mobs.length === 2 && mobs[0].id === 'mpt1')
    report('roundtrip math cfg', back.extensions?.math?.cfg?.enabled === true)
    report('roundtrip conceptmap',
      back.extensions?.conceptmap?.maps?.[0]?.nodes?.length === 2)
    report('roundtrip format', back.format?.preset === 'a4-portrait')
  }

  // ---- G. canonicalImages helper ----
  {
    const imgs = canonicalImages(canon)
    report('canonicalImages leeg doc', imgs.length === 0)
  }

  // ---- H. validateCanonical foutpaden ----
  {
    const bad = [
      [{}, 'root'],
      [{ format: 'X', version: 5, pages: [{}] }, 'format'],
      [{ format: CANONICAL_FORMAT, version: 0, pages: [{}] }, 'version'],
      [{ format: CANONICAL_FORMAT, version: 5, pages: [] }, 'pages'],
      [{ format: CANONICAL_FORMAT, version: 5,
         pages: [{ objects: [{ id: '', kind: 'wb.shape' }] }] }, 'id'],
    ]
    for (const [docBad, label] of bad) {
      let threw = false
      try { validateCanonical(docBad) } catch { threw = true }
      report(`validateCanonical weigert ${label}`, threw)
    }
  }

  // ---- I. determinisme ----
  {
    const c1 = await documentToCanonical(doc.toJSON())
    const c2 = await documentToCanonical(doc.toJSON())
    report('deterministisch', eq(c1, c2))
    // id's zijn stabiel (page_id's uit document, object-id's uit records)
    report('object-id stabiel',
      c1.pages[0].objects.map((o) => o.id).join() ===
      c2.pages[0].objects.map((o) => o.id).join())
  }

  // ---- J. onbekende objecttypen (WP-SHARE-03) ----
  {
    const c = {
      format: CANONICAL_FORMAT, version: CANONICAL_VERSION,
      pages: [{
        id: 'p1', name: 'x',
        objects: [
          { id: 'o1', kind: 'wb.future', z_index: 0,
            payload: { a: 1 } },
          { id: 'o2', kind: 'wb.shape', z_index: 1,
            record: { id: 'r1', typeName: 'shape', type: 'draw' } },
        ],
      }],
    }
    // canonieke validator accepteert onbekende kinds (toekomstbestendig)
    const stats = validateCanonical(c)
    report('validateCanonical accepteert onbekende kind',
      stats.objects === 2)
    // runtime-conversie slaat het object over zonder crash; het
    // canonieke document zelf blijft volledig bewaard
    const pj = canonicalPageToPageJson(c.pages[0])
    const store = pj.store_snapshot.document.store
    report('onbekend object niet in runtime-store',
      !store['o1'] && Object.keys(store).length === 1)
    report('bekend shape blijft in runtime-store', !!store['r1'])
    report('canonieke payload onaangeroerd',
      c.pages[0].objects[0].kind === 'wb.future' &&
      c.pages[0].objects[0].payload.a === 1)
    // resolve-images negeert onbekende kinds ook
    report('canonicalImages negeert onbekende kinds',
      canonicalImages(c).length === 0)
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
