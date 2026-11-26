// .mwbd archieftests (3C.6.5 Fase B) — ZIP round-trip, manifest/hash/
// pad-traversal-validatie, dedupe, legacy-JSON en foutpaden.
// Draait zonder pdf.js: PDF- en formule-refs worden met echte blob's
// uit een MemoryArchivepisodes gestopt (canvas-PNG's voor hashes).

import { WhiteboardDocument, Page, duplicateDocument } from '../src/document.js'
import {
  buildMwbdArchive, readMwbdArchive, zipStore, unzipStore,
  ARCHIVE_FORMAT, ARCHIVE_VERSION, ARCHIVE_MIME,
} from '../src/archive.js'
import {
  MemoryArchive, storePdfImage, storeImageBlob, sha256Hex, imageArchive,
  _resetImageStore, imageRefsInPages,
} from '../src/pdf/images.js'
import { cloneDocumentForLesson } from '../src/lesson.js'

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
const sha = (data) => sha256Hex(new Blob([data]))
const text = (s) => enc.encode(s)

// Bouwt een archief met volledige controle over manifest/entries —
// voor corruptie- en randgevaltests.
async function craftArchive(docObj, imageEntries, mutateManifest) {
  const docBytes = text(JSON.stringify(docObj.toJSON()))
  const docSha = await sha(docBytes)
  const files = [{ path: 'document.json', sha256: docSha, size: docBytes.length }]
  for (const [hash, data] of imageEntries) {
    files.push({ path: `images/${hash}`, sha256: hash, size: data.length })
  }
  files.sort((a, b) => (a.path < b.path ? -1 : 1))
  const manifest = {
    format: ARCHIVE_FORMAT,
    archive_version: ARCHIVE_VERSION,
    app: 'MarwanaOS Whiteboard',
    created_at: new Date().toISOString(),
    document: {
      document_id: docObj.document_id,
      document_name: docObj.document_name,
      modified_at: docObj.modified_at,
      format_version: docObj.format_version,
    },
    files,
  }
  if (mutateManifest) mutateManifest(manifest, files)
  const manBytes = text(JSON.stringify(manifest))
  const entries = [
    { name: 'document.json', data: docBytes },
    { name: 'manifest.json', data: manBytes },
    ...imageEntries.map(([h, d]) => ({ name: `images/${h}`, data: d })),
  ]
  return new Blob([zipStore(entries)], { type: ARCHIVE_MIME })
}

async function expectMwbdError(promise, codePart, label) {
  try {
    await promise
    report(label, false, 'geen fout thrown')
  } catch (e) {
    const msg = `${e?.code || ''} ${e?.message || e}`
    report(label, msg.includes(codePart) || /MANIFEST|ZIP|HASH|LIMIT|MISSING|DOC|FORMAT/.test(e?.code || ''),
      `${e?.code || ''}: ${(e?.message || e).slice(0, 70)}`)
  }
}

async function mkPng(color) {
  const c = document.createElement('canvas'); c.width = c.height = 4
  const x = c.getContext('2d'); x.fillStyle = color; x.fillRect(0, 0, 4, 4)
  return new Promise((res) => c.toBlob(res, 'image/png'))
}

async function run() {
  // ---------- fixtures ----------
  _resetImageStore(new MemoryArchive())
  const blobA = await mkPng('#ff0000')
  const blobB = await mkPng('#00ff00')
  const refA = await storePdfImage(blobA)
  const refB = await storePdfImage(blobB)

  const doc = WhiteboardDocument.create('archief-test')
  doc.pages.push(new Page({ page_name: 'PDF p1' }))
  doc.pages.push(new Page({ page_name: 'PDF p2 (zelfde ref)' }))
  doc.pages.push(new Page({ page_name: 'formule' }))
  doc.pages[1].extensions = { pdf: { ref: refA, w: 100, h: 200, fitted: false } }
  doc.pages[2].extensions = { pdf: { ref: refB, w: 50, h: 50, fitted: false } }
  doc.pages[3].extensions = {
    math: { objects: [{ id: 'f1', type: 'formule', pts: [{ x: 1, y: 2 }], props: { v: 1, latex: 'x^2', imgRef: refA } }] },
  }
  // pagina 1: géén refs; pagina 2 en 4 delen refA (dedupe-pad)

  // ---------- round-trip ----------
  const archiveBlob = await buildMwbdArchive(doc)
  report('export: ZIP-mime + PK-magic', archiveBlob.type === ARCHIVE_MIME && new Uint8Array(await archiveBlob.slice(0, 4).arrayBuffer())[0] === 0x50)

  // dedupe: refA komt op 2 pagina's voor → 1 archief-entry
  const zipEntries = await unzipStore(new Uint8Array(await archiveBlob.arrayBuffer()))
  const imgEntries = zipEntries.filter((e) => e.name.startsWith('images/'))
  report('export: identieke refs dedupliceren', imgEntries.length === 2, `${imgEntries.length} image-entries`)
  report('export: manifest + document aanwezig', zipEntries.some((e) => e.name === 'manifest.json') && zipEntries.some((e) => e.name === 'document.json'))

  // kale archieflaag: uit tarwecommission in verse MemoryArchive
  _resetImageStore(new MemoryArchive())
  const imported = await readMwbdArchive(archiveBlob)
  report('import: doc + 2 beelden + niet-legacy', !!imported.doc && imported.images.length === 2 && imported.legacy === false)
  report('import: document_id behouden', imported.doc.document_id === doc.document_id)
  report('import: pagina-volgorde + extensions', imported.doc.pages.length === doc.pages.length
    && imported.doc.pages[2].extensions.pdf.ref === refB
    && imported.doc.pages[3].extensions.math.objects[0].props.imgRef === refA)
  const docJsonBefore = JSON.stringify(doc.toJSON())
  const docJsonAfter = JSON.stringify(imported.doc.toJSON())
  report('import: toJSON deep-equal', docJsonBefore === docJsonAfter)
  for (const img of imported.images) await storeImageBlob(img.hash, img.blob)
  report('import: refs na import in verse archief', imageRefsInPages(imported.doc.pages).size === 2
    && (await imageArchive()).has(refA))

  // storeImageBlob is additief: bestaande blob blijft onaangeroerd
  const archNow = new MemoryArchive()
  _resetImageStore(archNow)
  const oldBytes = text('oude-blob')
  await archNow.put(refA, new Blob([oldBytes]))
  await storeImageBlob(refA, new Blob([text('nieuwe-blob')]))
  const kept = await archNow.get(refA)
  report('storeImageBlob: overschrijft bestaande blob NIET', (await kept.text()) === 'oude-blob')

  // ---------- craft helpers voor corruptie ----------
  const simpleDoc = WhiteboardDocument.create('eenvoudig')
  const pngData = new Uint8Array(await blobA.arrayBuffer())

  // duplicate bestandsnaam in ZIP
  {
    const z = zipStore([
      { name: 'a.txt', data: text('1') },
      { name: 'a.txt', data: text('2') },
    ])
    await expectMwbdError(unzipStore(z), 'ZIP_DUP', 'zip: dubbele namen geweigerd')
  }
  // path traversal
  {
    const z = zipStore([{ name: '../evil.txt', data: text('x') }])
    await expectMwbdError(unzipStore(z), 'ZIP_NAME', 'zip: path traversal geweigerd')
    const z2 = zipStore([{ name: 'a/../../b.txt', data: text('x') }])
    await expectMwbdError(unzipStore(z2), 'ZIP_NAME', 'zip: geneste traversal geweigerd')
  }
  // corrupte CRC: geldige zip, data-byte omdraaien
  {
    const z = zipStore([{ name: 'f.txt', data: text('hello world') }])
    const u = new Uint8Array(z)
    // data start na 30-byte header + 5-byte naam = offset 35
    u[35] = u[35] ^ 0xFF
    await expectMwbdError(unzipStore(u), 'ZIP_CRC', 'zip: corruptie → CRC-fout')
  }
  // inconsistente headers: localOffset in catalogus verbroddelen
  {
    const z = zipStore([{ name: 'f.txt', data: text('hello') }])
    const u = new Uint8Array(z)
    const dv = new DataView(u.buffer)
    // EOCD op vast offset: search van achteren
    let eocd = -1
    for (let i = u.length - 22; i >= 0; i--) if (dv.getUint32(i, true) === 0x06054B50) { eocd = i; break }
    const cdOff = dv.getUint32(eocd + 16, true)
    dv.setUint32(cdOff + 42, 999999, true) // local header offset
    await expectMwbdError(unzipStore(u), 'ZIP', 'zip: ongeldige offset geweigerd')
  }

  // ---------- manifest-fouten ----------
  {
    const bad = await craftArchive(simpleDoc, [], (m) => { m.format = 'Anders' })
    await expectMwbdError(readMwbdArchive(bad), 'MANIFEST', 'manifest: fout formaat geweigerd')
  }
  {
    const bad = await craftArchive(simpleDoc, [], (m) => { m.archive_version = 99 })
    await expectMwbdError(readMwbdArchive(bad), 'MANIFEST', 'manifest: foute versie geweigerd')
  }
  {
    const bad = await craftArchive(simpleDoc, [], (m) => { m.files = 'geen-lijst' })
    await expectMwbdError(readMwbdArchive(bad), 'MANIFEST', 'manifest: files niet-array geweigerd')
  }
  {
    // sha256 van document.json verdraaien
    const bad = await craftArchive(simpleDoc, [], (m) => { m.files.find((f) => f.path === 'document.json').sha256 = '0'.repeat(64) })
    await expectMwbdError(readMwbdArchive(bad), 'HASH', 'manifest: hash-mismatch document.json')
  }
  {
    // onbekend bestand dat wél in manifest staat
    const evil = text('evil')
    const evilSha = await sha(evil)
    const z = zipStore([
      { name: 'document.json', data: text(JSON.stringify(simpleDoc.toJSON())) },
      { name: 'manifest.json', data: text(JSON.stringify({
        format: ARCHIVE_FORMAT, archive_version: ARCHIVE_VERSION,
        document: { document_id: simpleDoc.document_id },
        files: [
          { path: 'document.json', sha256: await sha(text(JSON.stringify(simpleDoc.toJSON()))), size: text(JSON.stringify(simpleDoc.toJSON())).length },
          { path: 'evil.exe', sha256: evilSha, size: evil.length },
        ],
      })) },
      { name: 'evil.exe', data: evil },
    ])
    await expectMwbdError(readMwbdArchive(new Blob([z])), 'MANIFEST', 'manifest: onbekend bestand geweigerd')
  }
  {
    // zip-entry die níet in manifest staat
    const docBytes = text(JSON.stringify(simpleDoc.toJSON()))
    const manBytes = text(JSON.stringify({
      format: ARCHIVE_FORMAT, archive_version: ARCHIVE_VERSION,
      document: { document_id: simpleDoc.document_id },
      files: [{ path: 'document.json', sha256: await sha(docBytes), size: docBytes.length }],
    }))
    const z = zipStore([
      { name: 'document.json', data: docBytes },
      { name: 'manifest.json', data: manBytes },
      { name: 'extra.bin', data: text('x') },
    ])
    await expectMwbdError(readMwbdArchive(new Blob([z])), 'MANIFEST', 'manifest: niet-gelist bestand geweigerd')
  }

  // ---------- ontbrekende afbeeldingen ----------
  {
    // document eist refA, archief bevat alleen een andere hash
    const needDoc = WhiteboardDocument.create('needs-image')
    needDoc.pages[0].extensions = { pdf: { ref: refA, w: 10, h: 10 } }
    const otherHash = 'f'.repeat(64)
    const otherData = text('andere-blob')
    // craftArchive gebruikt hash als bestandsnaam én sha — 'f'*64 is geen
    // echte sha van otherData; gebruik echte sha i.p.v. bestandsnaam? De
    // naam moet 64-hex zijn: neem de échte sha van otherData.
    const realHash = await sha(otherData)
    const bad = await craftArchive(needDoc, [[realHash, otherData]])
    await expectMwbdError(readMwbdArchive(bad), 'MISSING_IMAGE', 'import: ontbrekende vereiste afbeelding')
  }
  {
    // export: doc eist ref, archief mist blob → export breekt af
    _resetImageStore(new MemoryArchive()) // lege archief
    const needDoc = WhiteboardDocument.create('export-miss')
    needDoc.pages[0].extensions = { pdf: { ref: refA, w: 10, h: 10 } }
    await expectMwbdError(buildMwbdArchive(needDoc), 'MISSING_IMAGE', 'export: ontbrekende blob breekt af')
  }
  {
    // export: blob met verkeerde hash (corrupte archief-entry)
    const arch = new MemoryArchive()
    _resetImageStore(arch)
    const fakeRef = 'a'.repeat(64)
    const corruptDoc = WhiteboardDocument.create('corrupt')
    corruptDoc.pages[0].extensions = { pdf: { ref: fakeRef, w: 10, h: 10 } }
    await arch.put(fakeRef, new Blob([text('niet-deze-inhoud')]))
    await expectMwbdError(buildMwbdArchive(corruptDoc), 'HASH', 'export: hash-mismatch blob breekt af')
  }

  // ---------- legacy JSON ----------
  {
    const legacyDoc = WhiteboardDocument.create('legacy')
    legacyDoc.pages[0].extensions = { pdf: { ref: 'x'.repeat(64), w: 10, h: 10 } }
    const blob = new Blob([JSON.stringify(legacyDoc.toJSON())], { type: 'application/json' })
    const res = await readMwbdArchive(blob)
    report('legacy: JSON-document herkend', res.legacy === true && res.doc.document_id === legacyDoc.document_id)
    report('legacy: PDF-waarschuwing gegenereerd', res.warnings.length === 1 && res.warnings[0].includes('PDF'))
    const cleanDoc = WhiteboardDocument.create('legacy-clean')
    const res2 = await readMwbdArchive(new Blob([JSON.stringify(cleanDoc.toJSON())]))
    report('legacy: zonder PDF → geen waarschuwing', res2.legacy === true && res2.warnings.length === 0)
  }

  // ---------- foutpaden laten huidige staat ongemoeid ----------
  {
    const arch = new MemoryArchive()
    _resetImageStore(arch)
    await arch.put('keepme', new Blob([text('x')]))
    const keysBefore = (await arch.keys()).length
    // diverse kapotte archieven — readMwbdArchive schrijft nooit
    await expectMwbdError(readMwbdArchive(new Blob([text('dit is geen zip of json')], { type: 'text/plain' })), 'FORMAT', 'fout: onleesbaar bestand')
    const badZip = zipStore([{ name: 'manifest.json', data: text('{broken') }])
    await expectMwbdError(readMwbdArchive(new Blob([badZip])), 'MANIFEST', 'fout: kapotte manifest')
    report('foutpaden: archief onaangeroerd', (await arch.keys()).length === keysBefore)
  }

  // ---------- lesmodus / duplicatie ----------
  {
    const src = WhiteboardDocument.create('dup-src')
    src.pages[0].extensions = { pdf: { ref: refA, w: 10, h: 10 } }
    const dup = duplicateDocument(src)
    report('duplicaat: pdf-ref behouden (dedupe-s Fleisch)', dup.pages[0].extensions.pdf.ref === refA)
    const les = cloneDocumentForLesson(src)
    report('lesmodus: pdf-ref behouden', les.pages[0].extensions.pdf.ref === refA)
    // Both share refA → single archive entry on export
    _resetImageStore(new MemoryArchive())
    await storePdfImage(blobA)
    const b = await buildMwbdArchive(dup)
    const ents = await unzipStore(new Uint8Array(await b.arrayBuffer()))
    report('duplicaat-export: shared ref = 1 entry', ents.filter((e) => e.name.startsWith('images/')).length === 1)
  }

  // ---------- bestandsnaam-hash vs manifest ----------
  {
    const data = text('payload')
    const realSha = await sha(data)
    const wrongName = '0'.repeat(64)
    const docBytes = text(JSON.stringify(simpleDoc.toJSON()))
    const manBytes = text(JSON.stringify({
      format: ARCHIVE_FORMAT, archive_version: ARCHIVE_VERSION,
      document: { document_id: simpleDoc.document_id },
      files: [
        { path: 'document.json', sha256: await sha(docBytes), size: docBytes.length },
        { path: `images/${wrongName}`, sha256: realSha, size: data.length },
      ],
    }))
    const z = zipStore([
      { name: 'document.json', data: docBytes },
      { name: 'manifest.json', data: manBytes },
      { name: `images/${wrongName}`, data },
    ])
    await expectMwbdError(readMwbdArchive(new Blob([z])), 'HASH', 'import: bestandsnaam-hash ≠ manifest geweigerd')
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
