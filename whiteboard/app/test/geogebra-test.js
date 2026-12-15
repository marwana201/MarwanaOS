// GeoGebra-objecten tests (WP-MARWANAOS-GEOGEBRA-02) — model,
// serialisatie, sync-logica, duplicatie-koppeling, undo/redo,
// missing-state en document-herstel. De host-brug wordt ge-
// mockt via window.fetch (geen echte GeoGebra-host nodig).

// ---- fetch-mock: /__wb_geogebra/*-antwoorden -------------------------
// Moet VÓÓR main.js-import staan? De import statements hieronder
// worden gehost vóór de module-body, maar geoRefreshPage debounced
// 350ms — de mock is ruim op tijd.
const GEO_MOCK = {
  files: [
    { id: 'f-alpha', name: 'cirkel.ggb', mtime: 1700000000, size: 1234, has_thumb: true },
    { id: 'f-beta', name: 'parabool.ggb', mtime: 1700000100, size: 2345, has_thumb: true },
  ],
  clones: 0,
  thumbCalls: 0,
  // WP-03: download-able fileId's; 'f-missing' geeft 404
  downloadIds: new Set(['f-alpha', 'f-beta', 'clone-1', 'f-new2', 'f-p', 'f-shared2']),
  importFails: new Set(),
  imported: [],
}
// fake .ggb-payload: PK\x03\x04-magic + dummy-inhoud (isGgbPayload-eis)
const GGB_BYTES = new Uint8Array([0x50, 0x4B, 0x03, 0x04, 1, 2, 3, 4, 5, 6, 7, 8])
// 1x1 transparante PNG als thumbnail-bytes
const TINY_PNG = Uint8Array.from(atob(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
), (c) => c.charCodeAt(0))
const _realFetch = window.fetch.bind(window)
window.fetch = (url, opts) => {
  const u = String(url)
  if (!u.startsWith('/__wb_geogebra')) return _realFetch(url, opts)
  const path = u.slice('/__wb_geogebra'.length)
  const json = (obj, status = 200) => Promise.resolve(new Response(
    JSON.stringify(obj), { status, headers: { 'Content-Type': 'application/json' } }))
  if (path.startsWith('/status')) return json({ ok: true, running: true })
  if (path.startsWith('/files')) return json({ ok: true, files: GEO_MOCK.files })
  if (path.startsWith('/thumb')) {
    GEO_MOCK.thumbCalls++
    return Promise.resolve(new Response(TINY_PNG, {
      status: 200, headers: { 'Content-Type': 'image/png' } }))
  }
  if (path.startsWith('/clone')) {
    GEO_MOCK.clones++
    return json({ ok: true, id: 'clone-' + GEO_MOCK.clones })
  }
  if (path === '/open') return json({ ok: true })
  if (path.startsWith('/download')) {
    const id = new URLSearchParams(path.split('?')[1] || '').get('id') || ''
    if (!GEO_MOCK.downloadIds.has(id)) {
      return json({ ok: false, error: 'not_found' }, 404)
    }
    return Promise.resolve(new Response(GGB_BYTES, {
      status: 200, headers: { 'Content-Type': 'application/octet-stream' } }))
  }
  if (path === '/import') {
    let fid = ''
    try { fid = JSON.parse(opts?.body || '{}').fileId || '' } catch {}
    GEO_MOCK.imported.push(fid)
    if (GEO_MOCK.importFails.has(fid)) {
      return json({ ok: false, error: 'write_failed' }, 500)
    }
    return json({ ok: true, id: fid, name: fid })
  }
  return json({ ok: false, error: 'unmocked' }, 404)
}

import '../src/main.js'
import { Page, WhiteboardDocument, addPage } from '../src/document.js'
import { DocumentStore, MemoryBackend } from '../src/persistence.js'
import { buildMwbdArchive, readMwbdArchive } from '../src/archive.js'
import {
  geoBag, geoEntry, geoList, geoFindByFile, geoRegister, geoUnregister,
  geoInsert, geoInsertFile, geoPendingInsert, geoSwapThumb,
  geoFindAllByFile,
  geoRefreshPage, geoContextExtra, geoPendingActive, geoNewInStudio,
  geoExportPayload, geoImportFiles, geoFetchGgb,
} from '../src/geogebra.js'
import { geoReferencedIds, isGgbPayload, zipStore, unzipStore } from '../src/archive.js'
import { sha256Hex } from '../src/pdf/images.js'
import { uniUndo, uniRedo } from '../src/history.js'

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
const THUMB = 'data:image/png;base64,' + btoa(String.fromCharCode(...TINY_PNG))

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

// ================= A. model (geen app nodig) =================
{
  const pg = new Page({ page_name: 'GEO-MODEL' })
  const bag = geoBag(pg)
  report('geoBag initialiseert version+objects+stash',
    bag.version === 1 && bag.objects && bag.stash)
  geoRegister(pg, 's1', { fileId: 'f1', name: 'a.ggb', title: 'A' })
  report('geoRegister maakt entry', geoEntry(pg, 's1')?.fileId === 'f1')
  report('geoList zonder store = alle entries', geoList(pg).length === 1)
  report('geoFindByFile vindt fileId', !!geoFindByFile(pg, 'f1'))
  report('geoFindByFile mist andere fileId', !geoFindByFile(pg, 'f2'))
  geoUnregister(pg, 's1')
  report('geoUnregister verwijdert entry', !geoEntry(pg, 's1'))

  // serialisatie: extensions.geogebra overleeft doc-roundtrip
  const doc = WhiteboardDocument.create('GEOM')
  doc.pages[0] = Page.fromJSON(pg.toJSON())
  geoRegister(doc.pages[0], 's9', { fileId: 'f9', name: 'x.ggb' })
  const doc2 = WhiteboardDocument.fromJSON(JSON.parse(JSON.stringify(doc.toJSON())))
  report('document roundtrip behoudt geo-entry',
    geoEntry(doc2.pages[0], 's9')?.fileId === 'f9')
  report('stash serialiseert mee', 'stash' in (doc2.pages[0].extensions.geogebra || {}))

  // orphan → stash (shape ontbreekt in store)
  geoRegister(doc.pages[0], 'ghost', { fileId: 'fg', name: 'g.ggb' })
  const fakeStore = { get: () => null }
  const live = geoList(doc.pages[0], fakeStore)
  report('orphan shape → niet in geoList', !live.some((g) => g.shapeId === 'ghost'))
  report('orphan shape → stash', !!doc.pages[0].extensions.geogebra.stash?.ghost)
}

// ================= B. app: insert + sync =================
const app = await waitApp()
if (app) {
  const page = app.active
  const ed = app.qd.editor
  const store = page.store

  report('app gearriveerd', !!app)
  report('editor.store === page.store', ed.store === store)

  // --- 1. insert: shape + asset + entry in één transact ---
  // NB: page.store._pushUndo is herleid naar page._uniHist — de
  // unified history stack is de juiste teller, niet store.undos.
  const undoBefore = page._uniHist?.undo.length || 0
  const sid = await geoInsert(page, ed, {
    fileId: 'f-alpha', name: 'cirkel.ggb', title: 'Cirkel', thumbSrc: THUMB,
  })
  report('geoInsert retourneert shapeId', typeof sid === 'string' && sid.startsWith('geo-'))
  const shape = sid && store.get(sid)
  report('shape is image-type', shape?.typeName === 'shape' && shape?.type === 'image')
  const asset = shape && store.asset(shape.props.assetId)
  report('asset bevat thumb dataURL', typeof asset?.src === 'string' && asset.src.startsWith('data:image'))
  report('entry geregistreerd', geoEntry(page, sid)?.fileId === 'f-alpha')
  report('insert = precies één undo-entry',
    (page._uniHist?.undo.length || 0) === undoBefore + 1)
  report('insert selecteert object', ed.selection?.has?.(sid))

  // --- 2. bestaand bestand: dedupe ---
  const nShapes = store.shapes().length
  await geoInsertFile(app, { id: 'f-alpha', name: 'cirkel.ggb', mtime: 1 })
  report('zelfde fileId → geen tweede shape', store.shapes().length === nShapes)
  report('zelfde fileId → bestaande entry FOUND via geoFindByFile',
    geoFindByFile(page, 'f-alpha', store)?.shapeId === sid)

  // --- 3. geoSwapThumb: nieuwe assetId, geen undo-step ---
  const oldAid = shape.props.assetId
  const u2 = page._uniHist?.undo.length || 0
  const okSwap = geoSwapThumb(ed, sid, THUMB)
  const shape2 = store.get(sid)
  report('geoSwapThumb ok', okSwap === true)
  report('geoSwapThumb → nieuwe assetId', shape2.props.assetId !== oldAid)
  report('geoSwapThumb → oude asset weg', !store.asset(oldAid))
  report('geoSwapThumb → geen undo-entry',
    (page._uniHist?.undo.length || 0) === u2)

  // --- 4. pending-insert: nieuwe constructie via Studio-save ---
  // simuleer "Nieuwe GeoGebra-concept…" — pending actief zetten kan
  // alleen via geoNewInStudio (fetch-mock /open faalt → pending
  // wordt gecanceld). Daarom direct pending-state testen via
  // geoPendingInsert zonder pending →_thumb-pad, én met pending via
  // interne state: we testen beide takken die bereikbaar zijn.
  // Tak A (geen pending): save van onbekend fileId → geen insert.
  const nBeforePending = store.shapes().length
  const r1 = await app.geoPendingInsert({ fileId: 'f-zeta', name: 'zeta.ggb' })
  report('notify zonder pending → ok, géén insert',
    r1.ok === true && store.shapes().length === nBeforePending)

  // Tak B: pending actief — we forceren via geoNewInStudio NIET
  // (die doet fetch). In plaats daarvan: pendingInsert met
  // __pending via module? pending is module-private. Test via
  // "bestaand object"-pad: object met fileId f-alpha bestaat al.
  const r2 = await app.geoPendingInsert({
    fileId: 'f-alpha', name: 'cirkel.ggb', thumb_b64: btoa(String.fromCharCode(...TINY_PNG)),
    prevId: 'f-alpha',
  })
  report('notifyExisting → ok', r2.ok === true)
  report('notifyExisting → shape count stabiel', store.shapes().length === nBeforePending)

  // --- 5. prevId-relink (Opslaan-als) ---
  // object op f-alpha; simuleer Opslaan-als → fileId f-beta, prevId f-alpha
  const aidBefore = store.get(sid).props.assetId
  const r3 = await app.geoPendingInsert({
    fileId: 'f-beta', prevId: 'f-alpha', name: 'cirkel2.ggb',
    thumb_b64: btoa(String.fromCharCode(...TINY_PNG)),
  })
  const entryAfter = geoEntry(page, sid)
  report('Opslaan-als → entry.fileId herleid', entryAfter?.fileId === 'f-beta',
    `fileId=${entryAfter?.fileId}`)
  report('Opslaan-als → thumb geswapt', store.get(sid).props.assetId !== aidBefore)
  report('Opslaan-als → naam bijgewerkt', entryAfter?.name === 'cirkel2.ggb')
  void r3

  // --- 6. duplicaat → eigen .ggb-kloon + eigen asset ---
  const nClones = GEO_MOCK.clones
  ed.setSelection([sid])
  ed.duplicateSelection()
  await sleep(120)   // clone-binding is async (fetch /clone)
  const geoItems = geoList(page, store)
  report('dup → twee geo-objecten', geoItems.length === 2, `n=${geoItems.length}`)
  const dup = geoItems.find((g) => g.shapeId !== sid)
  report('dup → eigen fileId (klon)', dup?.entry.fileId === `clone-${nClones + 1}`,
    `fileId=${dup?.entry.fileId} clones=${GEO_MOCK.clones - nClones}`)
  report('dup → eigen assetId',
    dup && store.get(dup.shapeId).props.assetId !== store.get(sid).props.assetId)

  // --- 7. undo/redo van insert → stash → restore ---
  // nieuwe insert voor schone undo-test
  const sid2 = await geoInsert(page, ed, {
    fileId: 'f-beta', name: 'b.ggb', thumbSrc: THUMB,
  })
  const shapesBefore = store.shapes().length
  uniUndo(page)
  await sleep(30)
  geoList(page, store)   // orphan→stash-verplaatsing forceren
  report('undo insert → shape weg', !store.get(sid2))
  report('undo insert → .ggb blijft (fileId in stash)',
    !!page.extensions.geogebra.stash?.[sid2])
  uniRedo(page)
  await sleep(60)
  const restored = store.get(sid2)
  report('redo insert → shape terug', !!restored)
  report('redo insert → geo-koppeling hersteld',
    geoEntry(page, sid2)?.fileId === 'f-beta')
  void shapesBefore

  // --- 7a. WP-04: meerdere objecten op dezelfde fileId ---
  // twee shapes, zelfde fileId — geoInsert dedupt niet (dedupe zit in
  // geoInsertFile). Sync moet dan álle matches updaten. Moet VÓÓR de
  // pending-flow (7b) draaien: pending-active routert elke notify naar
  // de pending-tak i.p.v. de multi-match-pad.
  const b64 = btoa(String.fromCharCode(...TINY_PNG))
  const sidA = await geoInsert(page, ed, {
    fileId: 'f-shared', name: 'gedeeld.ggb', thumbSrc: THUMB })
  const sidB = await geoInsert(page, ed, {
    fileId: 'f-shared', name: 'gedeeld.ggb', thumbSrc: THUMB })
  report('7a: twee objecten zelfde fileId', !!sidA && !!sidB && sidA !== sidB)
  report('7a: findAllByFile vindt beide',
    geoFindAllByFile(page, 'f-shared', store).length === 2)
  const aidA = store.get(sidA).props.assetId
  const aidB = store.get(sidB).props.assetId
  const r7a = await app.geoPendingInsert({
    fileId: 'f-shared', name: 'gedeeld.ggb', thumb_b64: b64 })
  report('7a: save → updated=2', r7a.updated === 2, `updated=${r7a.updated}`)
  report('7a: asset A ververst', store.get(sidA).props.assetId !== aidA)
  report('7a: asset B ververst', store.get(sidB).props.assetId !== aidB)

  // Opslaan-als met prevId → BEIDE objecten herleiden naar nieuw bestand
  await app.geoPendingInsert({
    fileId: 'f-shared2', prevId: 'f-shared', name: 'gedeeld2.ggb',
    thumb_b64: b64 })
  const relinked = geoFindAllByFile(page, 'f-shared2', store)
  report('7a: save-as → beide fileId herleid', relinked.length === 2,
    `n=${relinked.length}`)
  report('7a: beide namen bijgewerkt',
    relinked.every((g) => g.entry.name === 'gedeeld2.ggb'))
  report('7a: oude fileId leeg', geoFindAllByFile(page, 'f-shared', store).length === 0)

  // --- 7b. pending-flow: "Nieuwe GeoGebra-concept…" ---
  // geoNewInStudio zet _pending + opent Studio (mock /open → ok).
  // Eerste Opslaan-melding plaatst het object; volgende meldingen
  // binnen de pending-sessie updaten fileId+thumb (Opslaan-als-keten).
  const shapesPrePending = store.shapes().length
  await geoNewInStudio(app)
  report('geoNewInStudio → pending actief', geoPendingActive())
  const rP1 = await app.geoPendingInsert({
    fileId: 'f-new1', name: 'nieuw.ggb',
    thumb_b64: btoa(String.fromCharCode(...TINY_PNG)),
  })
  report('pending → eerste save plaatst object',
    rP1.ok === true && rP1.shapeId && store.shapes().length === shapesPrePending + 1)
  const sidP = rP1.shapeId
  report('pending → entry met fileId f-new1',
    geoEntry(page, sidP)?.fileId === 'f-new1')
  const rP2 = await app.geoPendingInsert({
    fileId: 'f-new2', name: 'nieuw2.ggb',
    thumb_b64: btoa(String.fromCharCode(...TINY_PNG)),
  })
  report('pending → tweede save updatet zelfde object',
    rP2.ok === true && rP2.updated === true)
  report('pending → fileId herleid naar f-new2',
    geoEntry(page, sidP)?.fileId === 'f-new2')
  report('pending → géén extra shape', store.shapes().length === shapesPrePending + 1)

  // --- 8. missing-state via geoRefreshPage ---
  GEO_MOCK.files = []   // alle files weg
  geoRefreshPage(app, page)
  await sleep(600)
  const miss = geoList(page, store).filter((g) => g.entry.missing)
  report('missing files → missing-flag', miss.length >= 1, `missing=${miss.length}`)
  GEO_MOCK.files = [
    { id: 'f-beta', name: 'b.ggb', mtime: 1700000200, size: 1, has_thumb: true },
    { id: 'clone-1', name: 'cirkel.ggb kopie.ggb', mtime: 1700000300, size: 1, has_thumb: true },
    { id: 'f-new2', name: 'nieuw2.ggb', mtime: 1700000400, size: 1, has_thumb: true },
    { id: 'f-shared2', name: 'gedeeld2.ggb', mtime: 1700000500, size: 1, has_thumb: true },
  ]
  geoRefreshPage(app, page)
  await sleep(600)
  const stillMiss = geoList(page, store).filter((g) => g.entry.missing)
  report('files terug → missing gecleard', stillMiss.length === 0,
    `missing=${stillMiss.length}`)

  // --- 9. serialisatie: doc roundtrip met live shapes ---
  const docJson = JSON.parse(JSON.stringify(app.doc.toJSON()))
  const docRT = WhiteboardDocument.fromJSON(docJson)
  const rtPage = docRT.pages.find((p) => p.page_name === page.page_name) || docRT.pages[0]
  const rtEntries = Object.keys(rtPage.extensions?.geogebra?.objects || {})
  report('doc roundtrip → geo-entries behouden', rtEntries.length >= 2,
    `entries=${rtEntries.length}`)
  const rtStore = rtPage.store.getSnapshot ? rtPage.store.getSnapshot() : null
  report('doc roundtrip → store_snapshot present', !!rtStore)

  // --- 10. multi-page: geo op p2, p1 schoon ---
  const p2 = addPage(app.doc, { name: 'P2' })
  app.docStore.scheduleSave?.()
  // switch niet fysiek — test model-level: register op p2
  geoRegister(p2, 'px', { fileId: 'f-x', name: 'x.ggb' })
  const p1Entries = Object.keys(page.extensions.geogebra.objects)
  report('multi-page: p1 entries onaangeroerd', p1Entries.length >= 1)
  report('multi-page: p2 heeft eigen entry', !!geoEntry(p2, 'px'))

  // --- 11. contextmenu-hook ---
  const geoShape = store.get(sid)
  const cm = geoContextExtra(app, geoShape)
  report('geoContextExtra → label voor geo-shape',
    typeof cm?.label === 'string' && cm.label.length > 0)
  const plainImg = { id: 'plain', type: 'image' }
  report('geoContextExtra → null voor gewone image', geoContextExtra(app, plainImg) === null)

  // --- 12. .mwbd archief roundtrip ---
  try {
    const blob = await buildMwbdArchive(app.doc)
    const back = await readMwbdArchive(blob)
    const bp = back.doc.pages.find((p) => p.page_name === page.page_name) || back.doc.pages[0]
    const bEntries = Object.keys(bp.extensions?.geogebra?.objects || {})
    report('.mwbd roundtrip → geo-entries in archief', bEntries.length >= 2,
      `entries=${bEntries.length}`)
  } catch (e) {
    report('.mwbd roundtrip → geo-entries in archief', false, String(e?.message || e))
  }

  // --- 13. ontbrekende thumb → fallback rendert (model-level) ---
  // geoThumbDataUrl faalt → geoInsert zonder thumbSrc werkt nog
  const sid3 = await geoInsert(page, ed, { fileId: 'f-beta', name: 'zonder-thumb.ggb' })
  const sh3 = store.get(sid3)
  report('insert zonder thumb → shape met lege asset-src',
    !!sh3 && store.asset(sh3.props.assetId)?.src === '')

  // ================= C. WP-03: portable .mwbd =================
  {
    const enc = new TextEncoder()
    const sha = async (d) => sha256Hex(new Blob([d]))
    // referenced ids: object's + stash; 'f-missing' registreren als
    // extra referentie (geen live shape nodig voor geoReferencedIds)
    geoRegister(page, 'ghost-miss', { fileId: 'f-missing', name: 'weg.ggb' })

    const payload = await geoExportPayload(app.doc)
    report('exportPayload → files gevonden', payload.files.length >= 3,
      `files=${payload.files.length}`)
    report('exportPayload → missing gerapporteerd',
      payload.missing.includes('f-missing'), `missing=${payload.missing}`)
    report('exportPayload → data is bytes',
      payload.files.every((f) => f.data instanceof Uint8Array))

    // onreferenced + duplicate fileId's in de argumenten
    const geoArg = [
      ...payload.files,
      { fileId: 'f-unused', name: 'onreferenced.ggb', data: GGB_BYTES },
      { fileId: 'f-beta', name: 'dup.ggb', data: GGB_BYTES },
    ]
    const blob = await buildMwbdArchive(app.doc, { geogebra: geoArg })
    const zip = await unzipStore(new Uint8Array(await blob.arrayBuffer()))
    const geoEntries = zip.filter((e) => e.name.startsWith('geogebra/'))
    report('.mwbd bevat geogebra-entries', geoEntries.length >= 3,
      `entries=${geoEntries.length}`)
    report('dedupe: f-beta 1× in archief',
      geoEntries.filter((e) => e.name === 'geogebra/f-beta.ggb').length === 1)
    report('onreferenced file NIET in archief',
      !geoEntries.some((e) => e.name === 'geogebra/f-unused.ggb'))
    report('missing file NIET in archief',
      !geoEntries.some((e) => e.name === 'geogebra/f-missing.ggb'))

    // manifest heeft sha256+size voor elke geo-entry
    const manEntry = zip.find((e) => e.name === 'manifest.json')
    const man = JSON.parse(new TextDecoder().decode(manEntry.data))
    report('manifest archive_version = 2', man.archive_version === 2)
    report('manifest.geogebra namen', typeof man.geogebra?.['f-beta'] === 'string'
      && man.geogebra['f-beta'].length > 0)
    report('manifest files dekt geo-entries',
      geoEntries.every((e) => man.files.some((f) => f.path === e.name)))

    // herimport: geogebra array + warnings
    const back = await readMwbdArchive(blob)
    report('import → geogebra array', Array.isArray(back.geogebra)
      && back.geogebra.length >= 3, `n=${back.geogebra?.length}`)
    report('import → fileId + naam behouden',
      back.geogebra.some((g) => g.fileId === 'f-beta' && typeof g.name === 'string' && g.name.length > 0))
    report('import → warning voor missing ref',
      back.warnings.some((w) => w.includes('GeoGebra')))
    report('import → .ggb bytes intact',
      back.geogebra.every((g) => isGgbPayload(g.data)))

    // geoImportFiles → mock-host
    GEO_MOCK.imported = []
    const imp = await geoImportFiles(back.geogebra)
    report('geoImportFiles → alles restored',
      imp.restored === back.geogebra.length && imp.failed.length === 0,
      `restored=${imp.restored} failed=${imp.failed.length}`)
    report('geoImportFiles → fileIds gepost',
      back.geogebra.every((g) => GEO_MOCK.imported.includes(g.fileId)))

    // import-failure pad
    GEO_MOCK.importFails.add('clone-1')
    const imp2 = await geoImportFiles([
      { fileId: 'clone-1', name: 'x', data: GGB_BYTES },
      { fileId: 'f-beta', name: 'y', data: GGB_BYTES },
    ])
    report('geoImportFiles → failed gerapporteerd',
      imp2.failed.length === 1 && imp2.failed[0].fileId === 'clone-1'
      && imp2.restored === 1)
    GEO_MOCK.importFails.delete('clone-1')

    // corrupt .ggb → export geweigerd (geen stille corruptie in archief)
    let threw = ''
    try {
      await buildMwbdArchive(app.doc, {
        geogebra: [{ fileId: 'f-beta', name: 'x', data: new Uint8Array([1, 2, 3, 4]) }],
      })
    } catch (e) { threw = e.code || e.message }
    report('corrupte .ggb → export geweigerd', threw === 'GEO', String(threw))

    // v1-compat: handgemaakte v1-manifest zonder geo-entries
    const docBytes = enc.encode(JSON.stringify(app.doc.toJSON()))
    const docSha = await sha(docBytes)
    const v1zip = zipStore([
      { name: 'document.json', data: docBytes },
      { name: 'manifest.json', data: enc.encode(JSON.stringify({
        format: 'MarwanaOSWhiteboardArchive', archive_version: 1,
        app: 'test', created_at: '', document: {},
        files: [{ path: 'document.json', sha256: docSha, size: docBytes.length }],
      })) },
    ])
    const v1 = await readMwbdArchive(new Blob([v1zip]))
    report('v1 archief → parseert + geo-warning',
      v1.legacy === false && v1.geogebra.length === 0
      && v1.warnings.some((w) => w.includes('GeoGebra')))

    // vals geo-entry pad: ongeldige naam → MANIFEST-fout
    const badBytes = enc.encode('x')
    const badSha = await sha(badBytes)
    const badzip = zipStore([
      { name: 'document.json', data: docBytes },
      { name: 'geogebra/bad!.ggb', data: badBytes },
      { name: 'manifest.json', data: enc.encode(JSON.stringify({
        format: 'MarwanaOSWhiteboardArchive', archive_version: 2,
        app: 'test', created_at: '', document: {},
        files: [
          { path: 'document.json', sha256: docSha, size: docBytes.length },
          { path: 'geogebra/bad!.ggb', sha256: badSha, size: badBytes.length },
        ],
      })) },
    ])
    let badErr = ''
    try { await readMwbdArchive(new Blob([badzip])) } catch (e) { badErr = e.code || '' }
    report('ongeldige geo-entry → MANIFEST-fout', badErr === 'MANIFEST', badErr)

    // doc zonder GeoGebra → archief zonder geo-entries
    const plainDoc = WhiteboardDocument.create('Plain')
    const plainBlob = await buildMwbdArchive(plainDoc)
    const plainZip = await unzipStore(new Uint8Array(await plainBlob.arrayBuffer()))
    report('document zonder geo → geen geo-entries',
      !plainZip.some((e) => e.name.startsWith('geogebra/')))
    const plainBack = await readMwbdArchive(plainBlob)
    report('document zonder geo → import ok',
      plainBack.geogebra.length === 0 && plainBack.warnings.length === 0)
  }

  // --- visuele QA: objecten uit elkaar leggen (na alle asserts) ---
  // alléén voor de screenshot-artifact; geen test-effect
  let qi = 0
  for (const g of geoList(page, store)) {
    if (store.get(g.shapeId)) {
      store.update(g.shapeId, { x: -360 + qi * 400, y: -160 }, 'remote')
      qi++
    }
  }
  ed.requestRender?.()
  window.__geoQA = { count: qi }

  // --- 14. DocumentStore persistentie (MemoryBackend) ---
  const mem = new MemoryBackend()
  const ds = new DocumentStore(mem, { autosaveMs: 5 })
  await ds.open('GEOPersist')
  const tp = ds.doc.pages[0]
  geoRegister(tp, 'sp', { fileId: 'f-p', name: 'p.ggb' })
  tp._contentV = (tp._contentV || 0) + 1
  await ds.flush()
  const re = WhiteboardDocument.fromJSON(mem.load(ds.doc.document_id))
  report('DocumentStore roundtrip → geo-entry',
    !!geoEntry(re.pages[0], 'sp'))
}

summary.textContent = `${passed} passed, ${failed} failed`
summary.className = failed ? 'fail' : 'pass'
document.title = failed ? `FAIL (${failed})` : 'ALL PASS'
