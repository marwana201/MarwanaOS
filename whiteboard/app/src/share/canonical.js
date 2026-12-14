// WP-SHARE-02A — desktop WhiteboardDocument → canoniek 'MarwanaOS Whiteboard' v5.
//
// De conversie is PURE en deterministisch: invoer is de JSON-export van
// WhiteboardDocument.toJSON() (of een kale document-dict), uitvoer is het
// canonieke publicatie-formaat dat de share-backend valideert
// (format + integer version + pages[]). Het oorspronkelijke document wordt
// nooit aangeraakt — alles is deep-copied.
//
// Object-kinds in pages[].objects:
//   wb.shape  { record }  — Quickdraw-shape-record (typeName 'shape',
//                           typen: geo/line/arrow/text/note/image/draw/highlight)
//   wb.asset  { record }  — Quickdraw-beeldasset (typeName 'asset', inline
//                           dataURL in record.src; image-shapes verwijzen
//                           ernaar via props.assetId)
//   wb.math   { object }  — math-object uit extensions.math.objects
//                           (alle ~27 types, inclusief constructie-anchors)
//   wb.pdf    { ref,w,h } — PDF-pagina-achtergrondlaag
//                           (blob reist mee als wb.image met dezelfde ref)
//   wb.image  { ref,src } — sha256-referentie + dataURL voor PDF/formule-
//                           caches die normaliter in IndexedDB leven
//
// Onbekende record-typen worden NIET weggelaten: elk record in de store
//_snapshot wordt als wb.shape/wb.asset meegeleverd, en onbekende
// extensions-sleutels blijven in page.extensions staan. De viewer rendert
// wat hij kent en toont een melding voor de rest — nooit stilzwijgend
// verdwijnen.

export const CANONICAL_FORMAT = 'MarwanaOS Whiteboard'
export const CANONICAL_VERSION = 5

export const KIND_SHAPE = 'wb.shape'
export const KIND_ASSET = 'wb.asset'
export const KIND_MATH = 'wb.math'
export const KIND_PDF = 'wb.pdf'
export const KIND_IMAGE = 'wb.image'

const MAX_ID = 64 // canonieke object-id's blijven binnen collab-grenzen

const uid = () =>
  (typeof crypto !== 'undefined' && crypto.randomUUID)
    ? crypto.randomUUID()
    : 'id-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10)

function clipId(id, fallback) {
  const s = String(id || '')
  return s.length >= 1 && s.length <= MAX_ID ? s : fallback
}

// deterministische volgorde voor z_index: sorteer op numerieke z,
// bij gelijke z stabiel op recordvolgorde
function zOrdered(records) {
  return records
    .map((rec, i) => ({ rec, i }))
    .sort((a, b) => (a.rec.z - b.rec.z) || (a.i - b.i))
    .map((e) => e.rec)
}

// extensions gekopieerd zónder runtime-only/afgeleide velden; de
// math-objecten zelf verhuizen naar objects[] (kind wb.math), de pdf-ref
// blijft als extensions.pdf én als wb.pdf-object.
function pageExtensions(ext) {
  if (!ext || typeof ext !== 'object') return {}
  const out = JSON.parse(JSON.stringify(ext))
  if (out.math && typeof out.math === 'object') {
    delete out.math.objects
    delete out.math.history // runtime-only legacy, mag nooit meereizen
    if (!Object.keys(out.math).length) delete out.math
  }
  return out
}

function storeRecords(pageJson) {
  const store = pageJson?.store_snapshot?.document?.store
  return store && typeof store === 'object' ? Object.values(store) : []
}

// ---------- canoniek → page-JSON (viewer/test-side) -------------------------

// Bouwt uit één canonieke pagina weer een Page-JSON zoals
// WhiteboardDocument.fromJSON expected. Verliestcamera/uitgebreide
// extensions uit extensions-pass-through; objeten keren terug naar hun
// oorspronkelijke vorm (store_snapshot + extensions.math.objects).
export function canonicalPageToPageJson(cpage) {
  const store = {}
  const mathObjects = []
  const images = []
  for (const obj of Array.isArray(cpage?.objects) ? cpage.objects : []) {
    if (!obj || typeof obj !== 'object') continue
    if (obj.kind === KIND_SHAPE || obj.kind === KIND_ASSET) {
      const rec = obj.record
      if (rec && rec.id) store[rec.id] = rec
    } else if (obj.kind === KIND_MATH && obj.object) {
      mathObjects.push(obj.object)
    } else if (obj.kind === KIND_IMAGE && obj.ref) {
      images.push({ ref: obj.ref, src: obj.src })
    }
    // wb.pdf is informatief; de laag zit al in extensions.pdf
  }
  const ext = pageExtensionsInverse(cpage.extensions, mathObjects)
  return {
    page_id: cpage.id,
    page_name: cpage.name || '',
    camera: { ...(cpage.viewport || {}) },
    background: { ...(cpage.background || {}) },
    format: { ...(cpage.format || { preset: 'infinite' }) },
    extensions: ext,
    store_snapshot: { document: { store } },
    _shareImages: images,
  }
}

function pageExtensionsInverse(ext, mathObjects) {
  const out = ext && typeof ext === 'object'
    ? JSON.parse(JSON.stringify(ext)) : {}
  if (mathObjects.length) {
    out.math = out.math && typeof out.math === 'object' ? out.math : {}
    out.math.objects = mathObjects
  }
  return out
}

// Alle wb.image-referenties in een canoniek document (voor de viewer-archief).
export function canonicalImages(doc) {
  const out = []
  for (const p of Array.isArray(doc?.pages) ? doc.pages : []) {
    for (const obj of Array.isArray(p?.objects) ? p.objects : []) {
      if (obj?.kind === KIND_IMAGE && obj.ref && obj.src) {
        out.push({ ref: obj.ref, src: obj.src })
      }
    }
  }
  return out
}

// ---------- desktop → canoniek ------------------------------------------------

// docJson: WhiteboardDocument.toJSON()-output. Optioneel {author}.
// Async omdat IDB-archief-blobs (pdf-pagina's, formule-caches) naar
// dataURL's worden haal.
export async function documentToCanonical(docJson, { author = '' } = {}) {
  const pages = []
  const images = [] // {ref, src} — één per unieke sha256
  const seenRefs = new Set()

  const pushImage = async (ref) => {
    if (!ref || seenRefs.has(ref)) return
    seenRefs.add(ref)
    try {
      const { imageArchive } = await import('../pdf/images.js')
      const arch = await imageArchive()
      const blob = await arch.get(ref)
      if (!blob) return
      const src = await blobToDataUrl(blob)
      images.push({ ref, src })
    } catch {
      // ontbrekende/ongeladbare archief-entry: object houdt zijn ref,
      // de viewer toont een placeholder — publicatie mag niet falen
    }
  }

  for (const p of Array.isArray(docJson?.pages) ? docJson.pages : []) {
    if (!p || typeof p !== 'object') continue
    const objects = []
    let zi = 0

    const recs = storeRecords(p)
    for (const rec of zOrdered(recs)) {
      if (!rec || typeof rec !== 'object' || !rec.id) continue
      const isAsset = rec.typeName === 'asset'
      const record = JSON.parse(JSON.stringify(rec))
      // 'wb-asset:<hash>'-bronnen leven in IndexedDB, niet in het
      // document — de canonieke bundle rekent op inline dataURL's,
      // dus hier resolven (blob ontbreekt → ref blijft, viewer toont
      // placeholder; publicatie mag niet falen)
      if (isAsset && typeof record.src === 'string' && record.src.startsWith('wb-asset:')) {
        try {
          const { imageArchive, assetRefHash } = await import('../pdf/images.js')
          const hash = assetRefHash(record.src)
          const blob = hash ? await (await imageArchive()).get(hash) : null
          if (blob) record.src = await blobToDataUrl(blob)
        } catch { /* ref blijft staan */ }
      }
      objects.push({
        id: clipId(rec.id, uid()),
        kind: isAsset ? KIND_ASSET : KIND_SHAPE,
        z_index: isAsset ? -1 : zi++,
        record,
      })
    }

    const mathObjs = p?.extensions?.math?.objects
    if (Array.isArray(mathObjs)) {
      for (const mo of mathObjs) {
        if (!mo || typeof mo !== 'object' || !mo.id) continue
        objects.push({
          id: clipId(String(mo.id), uid()),
          kind: KIND_MATH,
          z_index: zi++,
          object: JSON.parse(JSON.stringify(mo)),
        })
        await pushImage(mo?.props?.imgRef)
      }
    }

    const pdf = p?.extensions?.pdf
    if (pdf && typeof pdf === 'object' && pdf.ref) {
      objects.push({
        id: clipId('pdf:' + pdf.ref, uid()),
        kind: KIND_PDF,
        z_index: -2,
        ref: pdf.ref, w: pdf.w, h: pdf.h,
      })
      await pushImage(pdf.ref)
    }

    for (const im of images) {
      objects.push({
        id: clipId('img:' + im.ref, uid()),
        kind: KIND_IMAGE,
        z_index: -3,
        ref: im.ref, src: im.src,
      })
    }
    images.length = 0 // images werden al als objecten op déze pagina gezet

    pages.push({
      id: clipId(p.page_id, uid()),
      name: typeof p.page_name === 'string' ? p.page_name : '',
      background: JSON.parse(JSON.stringify(p.background || {})),
      format: JSON.parse(JSON.stringify(p.format || { preset: 'infinite' })),
      viewport: JSON.parse(JSON.stringify(p.camera || {})),
      extensions: pageExtensions(p.extensions),
      objects,
    })
  }

  // canonieke validator eist ≥1 pagina
  if (!pages.length) {
    pages.push({
      id: uid(), name: 'Pagina 1',
      background: {}, format: { preset: 'infinite' },
      viewport: {}, extensions: {}, objects: [],
    })
  }

  return {
    format: CANONICAL_FORMAT,
    version: CANONICAL_VERSION,
    metadata: {
      title: String(docJson?.document_name || 'Naamloos document'),
      author: String(author || ''),
      created_at: docJson?.created_at || null,
      updated_at: docJson?.modified_at || null,
      source_format: docJson?.format || null,
      source_version: docJson?.format_version ?? null,
    },
    pages,
    active_page_index: 0,
  }
}

// Synchrone wrapper voor documentinstanties: doc.toJSON() → canoniek.
// Async prototypes blijven async; gebruik await documentInstanceToCanonical.
export async function documentInstanceToCanonical(doc, opts = {}) {
  const json = typeof doc?.toJSON === 'function' ? doc.toJSON() : doc
  return documentToCanonical(json, opts)
}

function blobToDataUrl(blob) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader()
    fr.onload = () => resolve(String(fr.result || ''))
    fr.onerror = () => reject(fr.error || new Error('blob niet leesbaar'))
    fr.readAsDataURL(blob)
  })
}

// ---------- validatie ---------------------------------------------------------

// Gooit Error metincode Upon mislukking; returnt {pages, objects} stats.
export function validateCanonical(doc) {
  const fail = (msg) => { throw new Error('canoniek document ongeldig: ' + msg) }
  if (!doc || typeof doc !== 'object' || Array.isArray(doc)) fail('root moet object zijn')
  if (doc.format !== CANONICAL_FORMAT) fail(`format '${doc.format}' ≠ '${CANONICAL_FORMAT}'`)
  if (!Number.isInteger(doc.version) || doc.version < 1) fail('version moet een geheel getal ≥1 zijn')
  if (!Array.isArray(doc.pages) || !doc.pages.length) fail('pages ontbreekt of is leeg')
  let objects = 0
  for (const [i, p] of doc.pages.entries()) {
    if (!p || typeof p !== 'object') fail(`pagina ${i} is geen object`)
    if (p.objects !== undefined && !Array.isArray(p.objects)) fail(`pagina ${i}: objects is geen array`)
    for (const o of p.objects || []) {
      objects++
      if (!o || typeof o !== 'object') fail(`pagina ${i}: object is geen object`)
      if (typeof o.id !== 'string' || !o.id || o.id.length > MAX_ID) fail(`pagina ${i}: ongeldige object-id`)
      if (typeof o.kind !== 'string' || !o.kind || o.kind.length > 64) fail(`pagina ${i}: ongeldige object-kind`)
    }
  }
  // serialiseer-check: canoniek moet pure JSON zijn
  try { JSON.stringify(doc) } catch { fail('niet JSON-serialiseerbaar') }
  return { pages: doc.pages.length, objects }
}
