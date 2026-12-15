// .mwbd Fase C tests — legacy/migratie, extra archiefvalidatie,
// importveiligheid (geïsoleerde archief-backend), documentintegriteit
// (12 pagina's) en performance. Draait zonder pdf.js.

import { WhiteboardDocument, Page } from '../src/document.js'
import {
  buildMwbdArchive, readMwbdArchive, zipStore, unzipStore,
  crc32, ARCHIVE_FORMAT, ARCHIVE_VERSION, ARCHIVE_READ_VERSIONS, ARCHIVE_MIME, LIMITS,
} from '../src/archive.js'
import {
  MemoryArchive, storePdfImage, storeImageBlob, sha256Hex, imageArchive,
  _resetImageStore, imageRefsInPages, ensureImage, gcImageArchive,
} from '../src/pdf/images.js'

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

const enc = new TextEncoder()
const dec = new TextDecoder()
const sha = (data) => sha256Hex(new Blob([data]))
const text = (s) => enc.encode(s)
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b)

async function expectError(promise, needle, label) {
  try {
    await promise
    report(label, false, 'geen fout thrown')
  } catch (e) {
    const msg = `${e?.code || ''} ${e?.message || e}`
    report(label, msg.includes(needle), `${e?.code || e?.name || ''}: ${(e?.message || e).slice(0, 80)}`)
  }
}

// Volledige controle over zip-inhoud (handig voor flag-/methode-tests).
async function rawZip(entries) {
  return new Blob([zipStore(entries)], { type: ARCHIVE_MIME })
}

// Deflate-raw variant van zipStore voor methode-8-dekking.
async function deflateRaw(data) {
  const cs = new Blob([data]).stream().pipeThrough(new CompressionStream('deflate-raw'))
  return new Uint8Array(await new Response(cs).arrayBuffer())
}
async function zipStoreMixed(entries) {
  // entries: [{name, data, method?}] — method 8 = deflate-raw
  const now = new Date()
  const dosTime = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1)
  const dosDate = (((now.getFullYear() - 1980) & 0x7F) << 9) | ((now.getMonth() + 1) << 5) | now.getDate()
  const packed = []
  for (const e of entries) {
    const name = enc.encode(e.name)
    const method = e.method || 0
    const payload = method === 8 ? await deflateRaw(e.data) : e.data
    packed.push({ name, method, payload, crc: crc32(e.data), usize: e.data.length })
  }
  const localSize = packed.reduce((s, e) => s + 30 + e.name.length + e.payload.length, 0)
  const cdSize = packed.reduce((s, e) => s + 46 + e.name.length, 0)
  const out = new Uint8Array(localSize + cdSize + 22)
  const dv = new DataView(out.buffer)
  let p = 0
  const offsets = []
  for (const e of packed) {
    offsets.push(p)
    dv.setUint32(p, 0x04034B50, true); p += 4
    dv.setUint16(p, 20, true); p += 2
    dv.setUint16(p, 0, true); p += 2
    dv.setUint16(p, e.method, true); p += 2
    dv.setUint16(p, dosTime, true); p += 2
    dv.setUint16(p, dosDate, true); p += 2
    dv.setUint32(p, e.crc, true); p += 4
    dv.setUint32(p, e.payload.length, true); p += 4
    dv.setUint32(p, e.usize, true); p += 4
    dv.setUint16(p, e.name.length, true); p += 2
    dv.setUint16(p, 0, true); p += 2
    out.set(e.name, p); p += e.name.length
    out.set(e.payload, p); p += e.payload.length
  }
  const cdStart = p
  packed.forEach((e, i) => {
    dv.setUint32(p, 0x02014B50, true); p += 4
    dv.setUint16(p, 20, true); p += 2
    dv.setUint16(p, 20, true); p += 2
    dv.setUint16(p, 0, true); p += 2
    dv.setUint16(p, e.method, true); p += 2
    dv.setUint16(p, dosTime, true); p += 2
    dv.setUint16(p, dosDate, true); p += 2
    dv.setUint32(p, e.crc, true); p += 4
    dv.setUint32(p, e.payload.length, true); p += 4
    dv.setUint32(p, e.usize, true); p += 4
    dv.setUint16(p, e.name.length, true); p += 2
    dv.setUint16(p, 0, true); p += 2
    dv.setUint16(p, 0, true); p += 2
    dv.setUint16(p, 0, true); p += 2
    dv.setUint16(p, 0, true); p += 2
    dv.setUint32(p, 0, true); p += 4
    dv.setUint32(p, offsets[i], true); p += 4
    out.set(e.name, p); p += e.name.length
  })
  const cdLen = p - cdStart
  dv.setUint32(p, 0x06054B50, true); p += 4
  dv.setUint16(p, 0, true); p += 2
  dv.setUint16(p, 0, true); p += 2
  dv.setUint16(p, packed.length, true); p += 2
  dv.setUint16(p, packed.length, true); p += 2
  dv.setUint32(p, cdLen, true); p += 4
  dv.setUint32(p, cdStart, true); p += 4
  dv.setUint16(p, 0, true); p += 2
  return new Blob([out], { type: ARCHIVE_MIME })
}

// Manifest-only archief voor missing-entry-tests.
async function manifestOnlyZip(manifestObj, extraEntries = []) {
  const manBytes = text(JSON.stringify(manifestObj))
  return rawZip([{ name: 'manifest.json', data: manBytes }, ...extraEntries])
}

async function mkPng(w, h, seed) {
  const c = document.createElement('canvas'); c.width = w; c.height = h
  const x = c.getContext('2d')
  x.fillStyle = `hsl(${seed * 47 % 360},60%,50%)`; x.fillRect(0, 0, w, h)
  for (let i = 0; i < 30; i++) {
    x.fillStyle = `hsla(${(seed * 91 + i * 13) % 360},70%,60%,0.7)`
    x.fillRect((i * 37 + seed * 11) % w, (i * 53 + seed * 7) % h, 6, 6)
  }
  return new Promise((res) => c.toBlob(res, 'image/png'))
}

function stroke(store, x = 0, y = 0, seed = 0) {
  store.put({
    id: `s-${seed}-${Math.random().toString(36).slice(2, 8)}`,
    typeName: 'shape', type: 'draw', x, y, rot: 0, z: store.maxZ() + 1,
    props: { pts: [0, 0, 0.5, 60, 40, 0.5, 120, 10, 0.5], color: 'black', size: 'm', done: true },
  })
}

async function run() {
  // ═══ A. LEGACY-COMPATIBILITEIT ═══════════════════════════════════════

  // A1. Documentversie 1 (theme top-level, geen settings/grid/format/pattern)
  {
    const v1 = {
      format: 'MarwanaOSWhiteboardDocument',
      format_version: 1,
      document_id: 'v1-doc-1',
      document_name: 'Oud v1 document',
      created_at: '2024-01-01T00:00:00.000Z',
      modified_at: '2024-02-01T00:00:00.000Z',
      theme: 'light',
      pages: [{
        page_id: 'v1p1', page_name: 'Blad 1',
        camera: { x: 5, y: -3, z: 2 },
        background: { theme: 'dark' },
        store_snapshot: { document: { store: {} } },
      }],
    }
    const res = await readMwbdArchive(new Blob([JSON.stringify(v1)]))
    report('legacy v1: herkend + gemigreerd', res.legacy === true && res.doc.format_version === 2)
    report('legacy v1: theme light behouden', res.doc.settings.theme === 'light')
    report('legacy v1: grid-default blank', res.doc.settings.grid === 'blank')
    report('legacy v1: camera + naam + background', res.doc.pages[0].camera.z === 2
      && res.doc.pages[0].page_name === 'Blad 1'
      && res.doc.pages[0].background.theme === 'dark'
      && res.doc.pages[0].background.pattern === null)
    report('legacy v1: format default infinite', res.doc.pages[0].format.preset === 'infinite')
  }

  // A2. v2-document zonder extensions / zonder optionele velden
  {
    const min = {
      format_version: 2,
      document_id: 'min-doc',
      pages: [{}],
    }
    const res = await readMwbdArchive(new Blob([JSON.stringify(min)]))
    report('legacy min: naamloos doc + auto-pagina', res.doc.document_name === 'Naamloos document'
      && res.doc.pages.length === 1 && res.doc.pages[0].page_name === 'Pagina 1')
    report('legacy min: geen extensions → {}', eq(res.doc.pages[0].extensions, {}))
    report('legacy min: lege store', res.doc.pages[0].store.size === 0)
  }

  // A3. Oud document met wiskundige objecten (LaTeX-canoniek, imgRef dangles)
  {
    const mathDoc = {
      format_version: 2, document_id: 'math-legacy', document_name: 'Formules',
      pages: [{
        page_id: 'mp1',
        extensions: {
          math: { objects: [{ id: 'f1', type: 'formule', pts: [{ x: 1, y: 2 }],
                              props: { v: 1, latex: '\\frac{a}{b}', imgRef: 'a'.repeat(64) } }] },
        },
        store_snapshot: { document: { store: {} } },
      }],
    }
    const res = await readMwbdArchive(new Blob([JSON.stringify(mathDoc)]))
    const obj = res.doc.pages[0].extensions.math.objects[0]
    report('legacy math: object + LaTeX behouden', obj.props.latex === '\\frac{a}{b}' && obj.props.imgRef === 'a'.repeat(64))
    report('legacy math: imgRef zonder blob → zelfherstellend pad (geen warning)', res.warnings.length === 0)
  }

  // A4. Oud document mét PDF-ref → waarschuwing, doc importeert tóch
  {
    const pdfDoc = {
      format_version: 2, document_id: 'pdf-legacy',
      pages: [
        { page_id: 'p1', extensions: { pdf: { ref: 'b'.repeat(64), w: 10, h: 10 } }, store_snapshot: { document: { store: {} } } },
        { page_id: 'p2', extensions: { pdf: { ref: 'c'.repeat(64), w: 20, h: 20 } }, store_snapshot: { document: { store: {} } } },
      ],
    }
    const res = await readMwbdArchive(new Blob([JSON.stringify(pdfDoc)]))
    report('legacy pdf: 2 pagina\'s + waarschuwing', res.doc.pages.length === 2
      && res.warnings.length === 1 && res.warnings[0].includes('2'))
  }

  // A5. Ongeldige documentstructuren → fout, geen crash-loze import
  {
    await expectError(readMwbdArchive(new Blob([JSON.stringify({ format_version: 99, pages: [] })])), 'versie', 'legacy: format_version 99 geweigerd')
    // pages ontbreekt volledig → fromJSON maakt auto-pagina (geen fout)
    const res = await readMwbdArchive(new Blob([JSON.stringify({ format_version: 2, document_id: 'nopages' })]))
    report('legacy: ontbrekende pages → auto-pagina', res.doc.pages.length === 1 && res.doc.pages[0].page_name === 'Pagina 1')
  }

  // A6. Onzin-JSON / array / primitive
  {
    await expectError(readMwbdArchive(new Blob(['{kapot json'])), '', 'legacy: kapotte JSON geweigerd')
    await expectError(readMwbdArchive(new Blob([JSON.stringify([1, 2, 3])])), 'document', 'legacy: array geweigerd')
    await expectError(readMwbdArchive(new Blob(['42'])), 'document', 'legacy: primitief geweigerd')
  }

  // ═══ B. ARCHIEFVALIDATIE (extra) ══════════════════════════════════════

  const simpleDoc = WhiteboardDocument.create('compat-eenvoudig')
  const docBytes = text(JSON.stringify(simpleDoc.toJSON()))
  const docSha = await sha(docBytes)
  const baseManifest = {
    format: ARCHIVE_FORMAT, archive_version: ARCHIVE_VERSION,
    document: { document_id: simpleDoc.document_id },
    files: [{ path: 'document.json', sha256: docSha, size: docBytes.length }],
  }

  // B1. PK-magic maar onzin → ZIP-fout (niet FORMAT)
  {
    const junk = new Uint8Array([0x50, 0x4B, 0x03, 0x04, ...new Uint8Array(100).fill(0xAB)])
    await expectError(readMwbdArchive(new Blob([junk])), 'ZIP', 'zip: PK+garbage → ZIP-fout')
    await expectError(readMwbdArchive(new Blob([])), 'JSON', 'zip: leeg bestand → FORMAT-fout')
    // truncatie van een geldige zip
    const good = await buildMwbdArchive(simpleDoc)
    const buf = new Uint8Array(await good.arrayBuffer())
    await expectError(readMwbdArchive(new Blob([buf.slice(0, buf.length - 15)])), 'ZIP', 'zip: getruncateerd archief geweigerd')
  }

  // B2. Ontbrekende kerndelen
  {
    await expectError(readMwbdArchive(await manifestOnlyZip({ ...baseManifest, files: [] })), 'document.json', 'manifest: document.json ontbreekt')
    const onlyDoc = await rawZip([{ name: 'document.json', data: docBytes }])
    await expectError(readMwbdArchive(onlyDoc), 'manifest.json', 'manifest: manifest.json ontbreekt')
  }

  // B3. Manifest-intern
  {
    await expectError(readMwbdArchive(await manifestOnlyZip({ ...baseManifest, archive_version: 0 })), 'versie', 'manifest: versie 0 geweigerd')
    // unsupported = net buiten ARCHIVE_READ_VERSIONS (v2 is sinds
    // WP-GEOGEBRA-03 een geldige versie; hardcoded '2' was stale)
    await expectError(readMwbdArchive(await manifestOnlyZip({ ...baseManifest, archive_version: Math.max(...ARCHIVE_READ_VERSIONS) + 1 })), 'versie', 'manifest: niet-ondersteunde versie geweigerd')
    const docEntry = { name: 'document.json', data: docBytes }
    await expectError(readMwbdArchive(await manifestOnlyZip({ ...baseManifest, files: [{ path: 'document.json' }] }, [docEntry])), 'bestandsentry', 'manifest: incomplete file-entry geweigerd')
    await expectError(readMwbdArchive(await manifestOnlyZip({
      ...baseManifest,
      files: [baseManifest.files[0], baseManifest.files[0]],
    }, [docEntry])), 'Dubbele', 'manifest: dubbele pad-vermelding geweigerd')
    await expectError(readMwbdArchive(await manifestOnlyZip({ ...baseManifest, document: { document_id: 'andere-id' } }, [docEntry])), 'manifest', 'manifest: document_id-mismatch')
  }

  // B4. document.json ongeldige JSON / ongeldige doc-versie
  {
    const badJson = text('{geen json')
    const badSha = await sha(badJson)
    const z = await rawZip([
      { name: 'document.json', data: badJson },
      { name: 'manifest.json', data: text(JSON.stringify({ ...baseManifest, files: [{ path: 'document.json', sha256: badSha, size: badJson.length }] })) },
    ])
    await expectError(readMwbdArchive(z), 'document.json', 'doc: ongeldige JSON geweigerd')

    const badVer = text(JSON.stringify({ format_version: 99, pages: [] }))
    const badVerSha = await sha(badVer)
    const z2 = await rawZip([
      { name: 'document.json', data: badVer },
      { name: 'manifest.json', data: text(JSON.stringify({ ...baseManifest, document: {}, files: [{ path: 'document.json', sha256: badVerSha, size: badVer.length }] })) },
    ])
    await expectError(readMwbdArchive(z2), 'versie', 'doc: format_version 99 in archief geweigerd')
  }

  // B5. ZIP-vlaggen: encryptie + data-descriptor geweigerd
  {
    const z = zipStore([{ name: 'f.txt', data: text('x') }])
    const u = new Uint8Array(z); const dv = new DataView(u.buffer)
    let eocd = -1
    for (let i = u.length - 22; i >= 0; i--) if (dv.getUint32(i, true) === 0x06054B50) { eocd = i; break }
    const cdOff = dv.getUint32(eocd + 16, true)
    dv.setUint16(cdOff + 8, dv.getUint16(cdOff + 8, true) | 0x0001, true) // encryptie
    await expectError(unzipStore(u), 'Versleutelde', 'zip: encryptie geweigerd')

    const z2 = zipStore([{ name: 'f.txt', data: text('x') }])
    const u2 = new Uint8Array(z2); const dv2 = new DataView(u2.buffer)
    let eocd2 = -1
    for (let i = u2.length - 22; i >= 0; i--) if (dv2.getUint32(i, true) === 0x06054B50) { eocd2 = i; break }
    const cdOff2 = dv2.getUint32(eocd2 + 16, true)
    dv2.setUint16(cdOff2 + 8, dv2.getUint16(cdOff2 + 8, true) | 0x0008, true) // data-descriptor
    await expectError(unzipStore(u2), 'descriptor', 'zip: data-descriptor geweigerd')
  }

  // B6. Deflate-methode (8) geaccepteerd als archief-entry
  {
    const payload = text('{"hello":"deflate wereld"}'.repeat(20))
    const blob = await zipStoreMixed([{ name: 'document.json', data: payload, method: 8 }])
    const entries = await unzipStore(new Uint8Array(await blob.arrayBuffer()))
    report('zip: deflate-raw entry correct gedecodeerd', entries.length === 1 && dec.decode(entries[0].data) === dec.decode(payload))
  }

  // B7. Limieten (via monkeypatch van de gedroppelde constanten)
  {
    const savedEntries = LIMITS.maxEntries, savedBytes = LIMITS.maxEntryBytes
    try {
      LIMITS.maxEntries = 2
      const z = zipStore([
        { name: 'a', data: text('1') }, { name: 'b', data: text('2') }, { name: 'c', data: text('3') },
      ])
      await expectError(unzipStore(z), 'Te veel', 'limiet: te veel entries geweigerd')
      LIMITS.maxEntries = savedEntries
      LIMITS.maxEntryBytes = 4
      const z2 = zipStore([{ name: 'big.bin', data: text('meer-dan-vier-bytes') }])
      await expectError(unzipStore(z2), 'groot', 'limiet: te grote entry geweigerd')
    } finally {
      LIMITS.maxEntries = savedEntries
      LIMITS.maxEntryBytes = savedBytes
    }
  }

  // ═══ C. IMPORTVEILIGHEID + GEÏSOLEERDE "ANDERE COMPUTER" ═══════════════

  // C1. Compleet 12-pagina document
  const bigDoc = WhiteboardDocument.create('groot-document')
  bigDoc.document_name = 'Fase C Integriteit'
  // verwijder de auto-pagina en bouw 12 pagina's met variatie
  bigDoc.pages = []
  const FORMATS = ['infinite', 'a4-portrait', 'a4-landscape', 'free', 'letter', 'a3-portrait', 'infinite', 'free', 'a4-portrait', 'infinite', 'letter', 'infinite']
  const PATS = ['blank', 'grid-fine', 'grid-coarse', 'dots', null, 'grid-fine', 'blank', 'dots', 'grid-coarse', null, 'grid-fine', 'blank']
  const THEMES = ['dark', 'light', null, 'dark', 'light', null, 'dark', 'light', 'dark', null, 'light', 'dark']
  const pdfRefs = []
  _resetImageStore(new MemoryArchive())
  for (let i = 0; i < 3; i++) {
    const b = await mkPng(40 + i * 30, 60 + i * 20, i + 1)
    pdfRefs.push(await storePdfImage(b))
  }
  const formulaBlob = await mkPng(24, 24, 99)
  const formulaRef = await storePdfImage(formulaBlob) // formule-cache blob

  for (let i = 0; i < 12; i++) {
    const p = new Page({
      page_name: `Pagina ${i + 1}`,
      camera: { x: i * 7 - 20, y: i * -3 + 5, z: 0.8 + i * 0.05 },
      background: {
        theme: THEMES[i],
        pattern: PATS[i] === 'dots-test' ? 'dots' : PATS[i],
        spacing: i % 3 === 0 ? 33 : null,
      },
      format: FORMATS[i] === 'free'
        ? { preset: 'free', width: 500 + i * 10, height: 700 + i * 15 }
        : { preset: FORMATS[i] },
    })
    stroke(p.store, i * 11, i * 17, i)
    if (i % 3 === 0) stroke(p.store, i * 30, i * 40, i + 100)
    if (i % 4 === 0) {
      p.extensions.pdf = { ref: pdfRefs[(i / 4) % 3 | 0], w: 200 + i, h: 300 - i, fitted: i % 8 === 0 }
    }
    if (i % 5 === 1) {
      p.extensions.math = { objects: [{ id: `fx${i}`, type: 'formule', pts: [{ x: 5, y: 5 }],
        props: { v: 1, latex: `x^{${i}}+1`, imgRef: formulaRef } }] }
    }
    bigDoc.pages.push(p)
  }

  // export + isolatie: verse archief-backend = "andere computer"
  const t0 = performance.now()
  const archiveBlob = await buildMwbdArchive(bigDoc)
  const exportMs = performance.now() - t0
  const archiveBytes = archiveBlob.size

  _resetImageStore(new MemoryArchive()) // lege opslag
  const t1 = performance.now()
  const imported = await readMwbdArchive(archiveBlob)
  for (const img of imported.images) await storeImageBlob(img.hash, img.blob)
  const importMs = performance.now() - t1

  report('integriteit: 12 pagina\'s + volgorde', imported.doc.pages.length === 12
    && imported.doc.pages.map((p) => p.page_name).join('|') === bigDoc.pages.map((p) => p.page_name).join('|'))
  report('integriteit: toJSON deep-equal', JSON.stringify(imported.doc.toJSON()) === JSON.stringify(bigDoc.toJSON()))

  let pageOk = true, detail = ''
  for (let i = 0; i < 12; i++) {
    const a = bigDoc.pages[i], b = imported.doc.pages[i]
    if (!eq(a.camera, b.camera) || !eq(a.background, b.background) || a.format.preset !== b.format.preset
        || a.store.size !== b.store.size) { pageOk = false; detail = `pagina ${i}`; break }
    const ar = a.extensions?.pdf?.ref, br = b.extensions?.pdf?.ref
    if (ar !== br) { pageOk = false; detail = `pdf-ref p${i}`; break }
    const am = a.extensions?.math?.objects?.[0]?.props?.imgRef
    const bm = b.extensions?.math?.objects?.[0]?.props?.imgRef
    if (am !== bm) { pageOk = false; detail = `math-ref p${i}`; break }
  }
  report('integriteit: camera/achtergrond/formaat/store per pagina', pageOk, detail)

  // alle refs Volunteers in verse archief + decodable
  const refs = imageRefsInPages(imported.doc.pages)
  const arch = await imageArchive()
  let allPresent = true
  for (const r of refs) {
    const blob = await arch.get(r)
    if (!blob) { allPresent = false; break }
    const h = await sha256Hex(blob)
    if (h !== r) { allPresent = false; break }
    const bmp = await ensureImage(r)
    if (!bmp) { allPresent = false; break }
  }
  report('integriteit: alle refs aanwezig + hash + decodeerbaar', allPresent && refs.size === 4, `${refs.size} refs`)

  // C2. Herhaald importeren = idempotent (geen dubbele blobs)
  const keysBefore = (await arch.keys()).length
  const again = await readMwbdArchive(archiveBlob)
  for (const img of again.images) await storeImageBlob(img.hash, img.blob)
  const keysAfter = (await arch.keys()).length
  report('herimport: blobs niet gedupliceerd', keysAfter === keysBefore, `${keysBefore}→${keysAfter}`)

  // C3. Gedeeltelijk mislukte import → archief onaangeroerd
  {
    const keep = new MemoryArchive()
    _resetImageStore(keep)
    await keep.put('bestaand', new Blob([text('x')]))
    // archief met doc die ref eist die NIET in zip zit
    const needDoc = WhiteboardDocument.create('halve-import')
    needDoc.pages[0].extensions = { pdf: { ref: pdfRefs[0], w: 1, h: 1 } }
    // zip bevat document.json + manifest maar GEEN images → MISSING_IMAGE
    const nb = text(JSON.stringify(needDoc.toJSON()))
    const nm = {
      format: ARCHIVE_FORMAT, archive_version: ARCHIVE_VERSION,
      document: { document_id: needDoc.document_id },
      files: [{ path: 'document.json', sha256: await sha(nb), size: nb.length }],
    }
    const z = await rawZip([
      { name: 'document.json', data: nb },
      { name: 'manifest.json', data: text(JSON.stringify(nm)) },
    ])
    await expectError(readMwbdArchive(z), 'ontbreken', 'veiligheid: ontbrekende afbeelding → fout')
    const keys = await keep.keys()
    report('veiligheid: mislukte import schrijft niets', keys.length === 1 && keys[0] === 'bestaand')
  }

  // C4. GC: gedeelde refs overleven als ánder document ze nog gebruikt.
  // verse backend + blobs opnieuw laden (C3 heeft de store gereset)
  {
    _resetImageStore(new MemoryArchive())
    const refill = await readMwbdArchive(archiveBlob)
    for (const img of refill.images) await storeImageBlob(img.hash, img.blob)
    const gcArch = await imageArchive()
    const shared = pdfRefs[0]
    const keepSet = imageRefsInPages(bigDoc.pages.slice(0, 4)) // p0 pdf-ref + p1 formula-ref
    const res = await gcImageArchive(keepSet)
    const stillThere = await gcArch.has(shared) && await gcArch.has(formulaRef)
    report('GC: blobs in keep-set blijven', stillThere && res.removed === 2, `${res.removed} verwijderd`)
    const res2 = await gcImageArchive(new Set())
    report('GC: lege keep-set ruimt rest op', res2.removed === 2 && !(await gcArch.has(shared)), `${res2.removed} verwijderd`)
    // herlaad voor vervolgtests: blobs opnieuw importeren
    _resetImageStore(new MemoryArchive())
    const re = await readMwbdArchive(archiveBlob)
    for (const img of re.images) await storeImageBlob(img.hash, img.blob)
  }

  // ═══ D. PERFORMANCE ═══════════════════════════════════════════════════
  report('perf: export', exportMs < 15000, `${exportMs.toFixed(0)}ms · ${archiveBytes} bytes · ${(archiveBytes / 1048576).toFixed(2)}MB`)
  report('perf: import+store', importMs < 15000, `${importMs.toFixed(0)}ms · ${imported.images.length} afbeeldingen`)
  console.log(`PERF export=${exportMs.toFixed(0)}ms import=${importMs.toFixed(0)}ms size=${archiveBytes}B images=${imported.images.length}`)

  // nogmaals: export→import round-trip stabiliteit (zelfde doc-inhoud)
  const reBlob = await buildMwbdArchive(imported.doc)
  const reEntries = await unzipStore(new Uint8Array(await reBlob.arrayBuffer()))
  const expectedEntries = 2 + imageRefsInPages(imported.doc.pages).size
  report('her-export: zelfde archiefstructuur', reEntries.length === expectedEntries,
    `${reEntries.length} entries (verwacht ${expectedEntries})`)
  const reImport = await readMwbdArchive(reBlob)
  report('her-export→import: deep-equal', JSON.stringify(reImport.doc.toJSON()) === JSON.stringify(bigDoc.toJSON()))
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
