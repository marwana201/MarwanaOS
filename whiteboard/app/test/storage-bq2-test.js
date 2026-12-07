// BQ-2 (4D.10) — fault-injection tests voor WebStorageBackend.
// Draait in de echte WebView2 op een geïsoleerde origin: localStorage
// is de echte implementatie, _writeIndex wordt gemonkeypatcht om de
// index-fout te forceren. Resultaten POSTen naar /__wb_state_report
// zodat de Python-driver ze kan uitlezen.

import { DocumentStore, WebStorageBackend } from '../src/persistence.js'
import { WhiteboardDocument } from '../src/document.js'

const results = []
const out = document.getElementById('results')
const sum = document.getElementById('summary')

function render() {
  out.innerHTML = ''
  for (const r of results) {
    const d = document.createElement('div')
    d.className = r.pass ? 'pass' : 'fail'
    d.textContent = (r.pass ? 'PASS ' : 'FAIL ') + r.name +
      (r.detail ? ' — ' + r.detail : '')
    out.appendChild(d)
  }
}
function check(name, cond, detail = '') {
  results.push({ name, pass: !!cond, detail: String(detail).slice(0, 300) })
  render()
}

const PREFIX = 'marwanaos.wb.'
const docKeys = () => {
  const ids = []
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i)
    if (k && k.startsWith(PREFIX + 'doc.')) ids.push(k)
  }
  return ids
}
const indexIds = () => {
  try { return JSON.parse(localStorage.getItem(PREFIX + 'index') || '[]') }
  catch { return [] }
}
const idxHas = (id) => indexIds().some((e) => e.document_id === id)

async function postResults() {
  const passed = results.filter((r) => r.pass).length
  const failed = results.length - passed
  sum.textContent = `${passed} geslaagd, ${failed} gefaald`
  try {
    await fetch('/__wb_state_report', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        __bq2_test: true,
        passed, failed, total: results.length, results,
      }),
    })
  } catch (e) { console.error('report mislukt', e) }
}

async function run() {
  const backend = new WebStorageBackend()
  const store = new DocumentStore(backend, { autosaveMs: 5 })

  // --- fault helpers: prototype-patch dekt álle backend-instances ---
  const realProtoWrite = WebStorageBackend.prototype._writeIndex
  let indexBroken = false
  WebStorageBackend.prototype._writeIndex = function (...a) {
    if (indexBroken) throw new Error('injected-index-failure')
    return realProtoWrite.apply(this, a)
  }
  const breakIndex = () => { indexBroken = true }
  const healIndex = () => { indexBroken = false }

  // ===== Scenario B: index-write faalt, doc-write slaagt ==============
  breakIndex()
  const docA = WhiteboardDocument.create('BQ2-A weiger')
  const okA = await store.replace(docA)   // flush → save → index faalt
  check('B1: flush keert false bij index-fout', okA === false)
  check('B2: state is error', store.state === 'error')
  const idA = docA.document_id
  check('B3: doc fysiek aanwezig',
    !!localStorage.getItem(PREFIX + 'doc.' + idA))
  check('B4: doc NIET in index (verweesd)', !idxHas(idA),
    JSON.stringify(indexIds()))
  check('B5: currentId niet gezet', backend.currentId() === null,
    String(backend.currentId()))

  // ===== Reconciliatie geneest direct (flush-error pad) ==============
  // De fout is nog actief; de auto-reconcile in flush() faalt dus
  // stil. Handmatige call NA herstel:
  healIndex()
  const healed = backend.reconcileIndex()
  check('D1: reconcileIndex retourneert true bij drift', healed === true)
  check('D2: verweesde doc nu in index', idxHas(idA))
  const entryA = indexIds().find((e) => e.document_id === idA)
  check('D3: index-entry heeft naam+modified_at',
    !!entryA && entryA.document_name === 'BQ2-A weiger' &&
    typeof entryA.modified_at === 'string')
  check('D4: currentId opgeruimd/gebleven consistent',
    backend.currentId() === null || backend.currentId() === idA)

  // ===== Scenario C: "herstart" — nieuwe backend+store, zelfde storage ==
  const backend2 = new WebStorageBackend()
  const store2 = new DocumentStore(backend2, { autosaveMs: 5 })
  const opened = await store2.open('Naamloos document')
  check('C1: open() na "herstart" vindt verweesde doc',
    opened && opened.document_id === idA,
    opened && opened.document_id)
  check('C2: geladen doc heeft inhoud',
    opened && Array.isArray(opened.pages) && opened.pages.length > 0)

  // ===== Scenario A: normale opslag blijft correct ====================
  const docB = WhiteboardDocument.create('BQ2-B normal')
  const okB = await store2.replace(docB)
  check('A1: normal saven slaagt', okB === true && store2.state === 'saved')
  check('A2: index bevat beide docs',
    idxHas(idA) && idxHas(docB.document_id))
  check('A3: currentId = nieuwste doc',
    backend2.currentId() === docB.document_id)
  check('A4: geen duplicaat-indexregels',
    indexIds().filter((e) => e.document_id === docB.document_id)
      .length === 1)

  // ===== Scenario E: meerdere docs — fout raakt alleen nieuwe =========
  breakIndex()
  const docC = WhiteboardDocument.create('BQ2-C orphan')
  await store2.replace(docC)
  check('E1: docC verweesd, A+B intact in index',
    !idxHas(docC.document_id) && idxHas(idA) && idxHas(docB.document_id))
  healIndex()
  backend2.reconcileIndex()
  check('E2: reconcile voegt C toe, A+B onaangeroerd',
    idxHas(docC.document_id) &&
    indexIds().find((e) => e.document_id === idA).document_name ===
      'BQ2-A weiger' &&
    indexIds().find((e) => e.document_id === docB.document_id)
      .document_name === 'BQ2-B normal')

  // ===== Scenario F: herhaalde fouten — geen growth ===================
  breakIndex()
  const keysBefore = docKeys().length
  const idxBefore = indexIds().length
  const docD = WhiteboardDocument.create('BQ2-D repeat')
  for (let i = 0; i < 3; i++) {
    docD.document_name = 'BQ2-D repeat ' + i
    await store2.replace(docD)
  }
  check('F1: doc-key count stabiel (geen duplicaten)',
    docKeys().length === keysBefore + 1, // +1 = docD zelf
    `${keysBefore} -> ${docKeys().length}`)
  check('F2: index-regels stabiel', indexIds().length === idxBefore,
    `${idxBefore} -> ${indexIds().length}`)
  healIndex()
  backend2.reconcileIndex()
  check('F3: na herstel precies één regel voor docD',
    indexIds().filter((e) => e.document_id === docD.document_id)
      .length === 1)

  // ===== Scenario G: herstel na fout ==================================
  // backend2._writeIndex is nog de gemonkeypatchte wrapper; de
  // fault flag staat uit → writes gaan weer naar realWriteIndex.
  const okG = await store2.flush()
  check('G1: volgende save slaagt na herstel', okG === true)
  check('G2: index consistent (A,B,C,D)',
    [idA, docB.document_id, docC.document_id, docD.document_id]
      .every(idxHas))

  // ===== Scenario D-extra: corrupt/fake docs worden NIET geïndexeerd =
  localStorage.setItem(PREFIX + 'doc.fake-corrupt', '{not json')
  localStorage.setItem(PREFIX + 'doc.fake-mismatch',
    JSON.stringify({ document_id: 'andere-id', document_name: 'x' }))
  backend2.reconcileIndex()
  check('D5: corrupt doc niet in index',
    !indexIds().some((e) => e.document_id === 'fake-corrupt'))
  check('D6: id-mismatch doc niet in index',
    !indexIds().some((e) => e.document_id === 'fake-mismatch' ||
      e.document_id === 'andere-id'))
  localStorage.removeItem(PREFIX + 'doc.fake-corrupt')
  localStorage.removeItem(PREFIX + 'doc.fake-mismatch')
  backend2.reconcileIndex()

  // ===== Scenario H: rename/remove/open blijven werken ================
  const docE = WhiteboardDocument.create('BQ2-E themed')
  await store2.replace(docE)
  docE.document_name = 'BQ2-E hernoemd'
  await store2.flush()
  const entryE = indexIds().find((e) => e.document_id === docE.document_id)
  check('H1: hernoemenUpdate index', entryE &&
    entryE.document_name === 'BQ2-E hernoemd')
  await store2.removeDocument(docB.document_id)
  check('H2: verwijderen wist doc+index',
    !localStorage.getItem(PREFIX + 'doc.' + docB.document_id) &&
    !idxHas(docB.document_id))
  const reopened = await store2.openDocument(idA)
  check('H3: openDocument herlaadt bestaand doc',
    reopened && reopened.document_id === idA)

  // ===== Scenario I: autosave produceert geen duplicaten ===============
  const idxCountBefore = indexIds().length
  const cur = store2.doc
  cur.document_name = 'BQ2-I autosave'
  store2.scheduleSave()
  await new Promise((r) => setTimeout(r, 60))
  store2.scheduleSave()
  await new Promise((r) => setTimeout(r, 60))
  await store2.flush()
  const eI = indexIds().filter((e) => e.document_id === cur.document_id)
  check('I1: autosave → exact één indexregel', eI.length === 1,
    `${eI.length} regels`)
  check('I2: index groeyt niet door autosave',
    indexIds().length <= idxCountBefore + 1,
    `${idxCountBefore} -> ${indexIds().length}`)

  // ===== Scenario J: "crash" = nieuwe store-instance, zelfde storage ====
  const backend3 = new WebStorageBackend()
  const store3 = new DocumentStore(backend3, { autosaveMs: 5 })
  const afterCrash = await store3.open('fallback')
  check('J1: crash-herstart laadt consistent doc',
    afterCrash && idxHas(afterCrash.document_id) &&
    afterCrash.pages.length > 0)
  check('J2: geen verweesde docs over na herstart',
    docKeys().every((k) => idxHas(k.slice((PREFIX + 'doc.').length))))

  await postResults()
}

run().catch(async (e) => {
  check('FATAL: ' + (e && e.message || e), false)
  await postResults()
})
