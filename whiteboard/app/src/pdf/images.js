// PDF-pagina-archief + gedecodeerde afbeeldingscache.
//
// PDF-beelden leven NIET in het document-JSON: lokale opslag is één
// localStorage-string per document (~5MB-quota) — inline dataURL's zouden
// multi-pagina-imports onhoudbaar maken. In plaats daarvan:
//
//   page.extensions.pdf = { ref: <sha256-hex>, w: <pt>, h: <pt> }
//
// en de blob zit in IndexedDB onder dezelfde hash. SHA-256 dedupliceert
// automatisch: twee identieke PDF-pagina's (of een gedupliceerde pagina)
// verwijzen naar één archief-entry.
//
// _drawGrid is synchroon, dus tekent de hook een gedecodeerde
// ImageBitmap uit `decoded` — die wordt async geprefetcht bij documentopen
// en direct na import. Ontbreekt de bitmap (nog niet geladen), dan tekent
// de hook gewoon niets; de thumbnail wordt bij de volgende refresh goed.

const DB_NAME = 'marwanaos-wb-images'
const STORE = 'images'
const CACHE_MAX = 48 // gedecodeerde bitmaps in geheugen (LRU-achtig)

export async function sha256Hex(blob) {
  const buf = await blob.arrayBuffer()
  const hash = await crypto.subtle.digest('SHA-256', buf)
  return [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

// ---------- archief-backends ---------------------------------------------------

class IdbArchive {
  constructor() {
    this._db = null
  }
  _open() {
    if (this._db) return Promise.resolve(this._db)
    return new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, 1)
      req.onupgradeneeded = () => req.result.createObjectStore(STORE)
      req.onsuccess = () => { this._db = req.result; resolve(this._db) }
      req.onerror = () => reject(req.error || new Error('IndexedDB niet beschikbaar'))
    })
  }
  async _tx(mode, fn) {
    const db = await this._open()
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, mode)
      const out = fn(tx.objectStore(STORE))
      tx.oncomplete = () => resolve(out?.result !== undefined ? out.result : out)
      tx.onerror = () => reject(tx.error)
      tx.onabort = () => reject(tx.error || new Error('IndexedDB-transactie afgebroken'))
    })
  }
  async put(hash, blob) {
    await this._tx('readwrite', (s) => s.put(blob, hash))
    return hash
  }
  async get(hash) {
    const v = await this._tx('readonly', (s) => s.get(hash))
    return v instanceof Blob ? v : null
  }
  async has(hash) {
    const v = await this._tx('readonly', (s) => s.count(hash))
    return v > 0
  }
  async keys() {
    const db = await this._open()
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readonly')
      const req = tx.objectStore(STORE).getAllKeys()
      req.onsuccess = () => resolve(req.result || [])
      req.onerror = () => reject(req.error)
    })
  }
  async delete(hash) {
    await this._tx('readwrite', (s) => s.delete(hash))
  }
}

// Test-/fallback-backend: MemoryArchive als IndexedDB ontbreekt
// (oudere webviews, file://-contexten).
export class MemoryArchive {
  constructor() { this.map = new Map() }
  async put(hash, blob) { this.map.set(hash, blob); return hash }
  async get(hash) { return this.map.get(hash) || null }
  async has(hash) { return this.map.has(hash) }
  async keys() { return [...this.map.keys()] }
  async delete(hash) { this.map.delete(hash) }
}

// ---------- singleton + decode-cache -------------------------------------------

let archive = null
let archiveKind = null // 'idb' | 'memory'

export async function imageArchive() {
  if (archive) return archive
  try {
    if (typeof indexedDB === 'undefined') throw new Error('geen IndexedDB')
    archive = new IdbArchive()
    await archive._open() // faalt vroeg als de browser het weigert
    archiveKind = 'idb'
  } catch {
    archive = new MemoryArchive()
    archiveKind = 'memory'
  }
  return archive
}

export function archiveKindNow() { return archiveKind }

// Test-hook: vervang archief + leeg de decode-cache.
export function _resetImageStore(arch) {
  archive = arch || null
  archiveKind = arch ? (arch instanceof MemoryArchive ? 'memory' : 'idb') : null
  decoded.clear()
  pending.clear()
}

// ref (sha256) -> ImageBitmap | null ; pending: ref -> Promise
const decoded = new Map()
const pending = new Map()

async function decodeBlob(blob) {
  // createImageBitmap is snel en werkt headless; fallback op <img>
  if (typeof createImageBitmap === 'function') {
    try { return await createImageBitmap(blob) } catch { /* val terug */ }
  }
  const url = URL.createObjectURL(blob)
  try {
    const img = new Image()
    img.decoding = 'async'
    await new Promise((res, rej) => {
      img.onload = res; img.onerror = () => rej(new Error('afbeelding niet te decoderen'))
      img.src = url
    })
    return img
  } finally {
    URL.revokeObjectURL(url)
  }
}

// Retourneert de gedecodeerde bitmap als die al in cache staat
// (anders null — de async variant is `ensureImage`).
export function decodedImage(ref) {
  const v = decoded.get(ref)
  return v instanceof Promise ? null : (v || null)
}

// Haalt (en decodeert) de bitmap voor ref; cachetook promises zodat
// parallelle aanroepen gedeeld worden.
export async function ensureImage(ref) {
  if (decoded.has(ref)) {
    const v = decoded.get(ref)
    return v instanceof Promise ? v : v
  }
  if (pending.has(ref)) return pending.get(ref) // gedeelde decode
  const p = (async () => {
    const arch = await imageArchive()
    const blob = await arch.get(ref)
    if (!blob) return null
    return decodeBlob(blob)
  })()
  pending.set(ref, p)
  try {
    const img = await p
    // null (blob ontbreekt/niet decodeerbaar) NIET cachen: een latere
    // storePdfImage/prefetch moet dezelfde ref gewoon opnieuw kunnen
    // proberen — een gecachte null zou de laag permanent verbergen
    if (img) {
      decoded.set(ref, img)
      // simpele LRU: bij overflow oudste entry droppen
      if (decoded.size > CACHE_MAX) {
        const oldest = decoded.keys().next().value
        const old = decoded.get(oldest)
        if (old && !(old instanceof Promise)) { try { old.close?.() } catch { /* noop */ } }
        decoded.delete(oldest)
      }
    }
    return img
  } finally {
    pending.delete(ref)
  }
}

// Prefetch voor een set pagina's —_used bij documentopen en na import.
export async function prefetchPdfImages(pages, { onProgress } = {}) {
  const refs = []
  for (const p of pages) {
    const ref = p?.extensions?.pdf?.ref
    if (ref && !decoded.has(ref)) refs.push(ref)
    // formule-rendercache's (math-objecten) meetellen
    const objs = p?.extensions?.math?.objects
    if (Array.isArray(objs)) {
      for (const o of objs) {
        const r = o?.props?.imgRef
        if (r && !decoded.has(r)) refs.push(r)
      }
    }
  }
  const uniq = [...new Set(refs)]
  let done = 0
  // sequentieel houdt het geheugengebruik beheersbaar
  for (const ref of uniq) {
    try { await ensureImage(ref) } catch (e) { console.warn('PDF-afbeelding laden mislukt:', ref, e) }
    done++
    onProgress?.(done, uniq.length)
  }
}

// Sla een gerenderde PDF-pagina op; returned de ref (hash).
export async function storePdfImage(blob) {
  const hash = await sha256Hex(blob)
  const arch = await imageArchive()
  // dedupe: hash bestaat al → niet opnieuw schrijven
  if (!(await arch.has(hash))) await arch.put(hash, blob)
  return hash
}

// Slaat een reeds geverifieerde hash→blob mapping additief op
// (.mwbd-importpad): bestaande entries worden nooit overschreven of
// verwijderd — content-addressed storage maakt dat toch overbodig.
export async function storeImageBlob(hash, blob) {
  const arch = await imageArchive()
  if (!(await arch.has(hash))) await arch.put(hash, blob)
  return hash
}

// ---------- Quickdraw-beeldassets (typeName 'asset') -----------------------------
// Assets zaten normaal inline dataURL's in het document-JSON —
// één foto is al gauw honderden KB base64 en een halve les met wat
// afbeeldingen haalde zo de ~4 MB opslagsignaal-grens. Zelfde
// content-addressed archief als PDF's/formules: de record houdt alleen
// `src: 'wb-asset:<sha256>'` over; de blob leeft in IndexedDB en de
// renderer lost de ref async op tot een object-URL (shapes.js
// assetImage, resolver geïnjecteerd vanuit deze module).

export const ASSET_REF_PREFIX = 'wb-asset:'
export const isAssetRefSrc = (src) =>
  typeof src === 'string' && src.startsWith(ASSET_REF_PREFIX)

export function assetRefHash(src) {
  return isAssetRefSrc(src) ? src.slice(ASSET_REF_PREFIX.length) : null
}

// dataURL → Blob (assets leven als data:image/...;base64,...)
export function dataUrlToBlob(src) {
  const m = /^data:([^;,]+)?(;base64)?,(.*)$/s.exec(String(src || ''))
  if (!m) return null
  const type = m[1] || 'application/octet-stream'
  const data = m[3] || ''
  if (m[2]) {
    const bin = atob(data)
    const bytes = new Uint8Array(bin.length)
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
    return new Blob([bytes], { type })
  }
  return new Blob([decodeURIComponent(data)], { type })
}

const assetObjectUrls = new Map() // hash -> blob object-URL (sessie-leven)

// Async: ref → renderbare URL (blob:). Gedeelde decode-cache wordt hier
// NIET gebruikt — assets hebben hun eigen object-URL-pad; een missende
// blob geeft null (renderer toont dan de bestaande placeholder).
export async function ensureAssetObjectUrl(ref) {
  const hash = typeof ref === 'string' && ref.startsWith(ASSET_REF_PREFIX)
    ? ref.slice(ASSET_REF_PREFIX.length) : ref
  if (!hash) return null
  if (assetObjectUrls.has(hash)) return assetObjectUrls.get(hash)
  try {
    const arch = await imageArchive()
    const blob = await arch.get(hash)
    if (!blob) return null
    const url = URL.createObjectURL(blob)
    assetObjectUrls.set(hash, url)
    return url
  } catch { return null }
}

// Sweep: elke asset-record met een inline dataURL wordt gehogen naar
// het archief. Directe record-mutatie (geen store.put) — de src-wissel
// is géén gebruikersedit (geen undo-entry, geen store-diff) en is
// visueel identiek: de resolver levert dezelfde bitmappixels.
const assetSweepInflight = new WeakSet()
export async function offloadStoreAssets(store) {
  if (!store || typeof store.all !== 'function') return 0
  // GEEN offload naar de MemoryArchive-fallback: blobs in geheugen
  // overleven geen herstart — een opgeslagen 'wb-asset:'-ref zou de
  // afbeelding permanent laten verdwijnen. Zonder IndexedDB blijven
  // dataURL's dus inline (groter doc, maar correct).
  // imageArchive() initialiseert archiveKind — pas dán is de check
  // meaningful (vóór de eerste call is hij null).
  const arch = await imageArchive()
  if (archiveKindNow() !== 'idb') return 0
  if (assetSweepInflight.has(store)) return 0
  assetSweepInflight.add(store)
  try {
    let moved = 0
    for (const rec of store.all()) {
      if (rec?.typeName !== 'asset') continue
      const src = rec.src
      if (typeof src !== 'string' || !src.startsWith('data:image')) continue
      try {
        const blob = dataUrlToBlob(src)
        if (!blob) continue
        const hash = await sha256Hex(blob)
        if (!(await arch.has(hash))) await arch.put(hash, blob)
        // record kan intussen vervangen/verdwenzen zijn → herlezen
        const cur = store.asset?.(rec.id) || store.get?.(rec.id)
        if (cur && cur.typeName === 'asset' && cur.src === src) {
          cur.src = ASSET_REF_PREFIX + hash
          moved++
        }
      } catch (e) { console.warn('Beeldasset-archivering mislukt:', e) }
    }
    return moved
  } finally {
    assetSweepInflight.delete(store)
  }
}

// ---------- opschoning (GC) -----------------------------------------------------
// Blob's zijn content-addressed en kunnen door MEERDERE documenten
// gedeeld worden (duplicaten, les-kopieën). Veilig opruimen vereist
// daarom de volledige ref-verzameling over álle opgeslagen documents —
// dat doet de aanroeper (main.js); deze functie verwijdert alleen wat
// níet in `keepRefs` staat.

// Alle archief-refs van één document (of pagina-set): PDF-achtergronden
// plus formule-rendercache's in math-objecten.
export function imageRefsInPages(pages) {
  const refs = new Set()
  for (const p of pages || []) {
    const r = p?.extensions?.pdf?.ref
    if (typeof r === 'string') refs.add(r)
    const objs = p?.extensions?.math?.objects
    if (Array.isArray(objs)) {
      for (const o of objs) {
        const ir = o?.props?.imgRef
        if (typeof ir === 'string') refs.add(ir)
      }
    }
    // Quickdraw-beeldassets: src 'wb-asset:<hash>' → archief-ref
    // (de blob moet mee in GC-keep én .mwbd-export)
    const store = p?.store
    if (store && typeof store.all === 'function') {
      for (const rec of store.all()) {
        const h = rec?.typeName === 'asset' ? assetRefHash(rec.src) : null
        if (h) refs.add(h)
      }
    }
  }
  return refs
}

// Verwijdert archief-entries die in géén enkel document voorkomen.
// Ook de gedecodeerde LRU-cache wordt gesnoeid. Returns {scanned, removed}.
export async function gcImageArchive(keepRefs) {
  const arch = await imageArchive()
  if (typeof arch.keys !== 'function' || typeof arch.delete !== 'function') {
    return { scanned: 0, removed: 0 }
  }
  const keep = keepRefs instanceof Set ? keepRefs : new Set(keepRefs || [])
  const keys = await arch.keys()
  let removed = 0
  for (const k of keys) {
    if (keep.has(k)) continue
    try { await arch.delete(k); removed++ } catch { /* laat staan */ }
  }
  // gedecodeerde cache consistent houden
  for (const ref of [...decoded.keys()]) {
    if (keep.has(ref)) continue
    const v = decoded.get(ref)
    if (v && !(v instanceof Promise)) { try { v.close?.() } catch { /* noop */ } }
    decoded.delete(ref)
  }
  return { scanned: keys.length, removed }
}

// ---------- sync hook voor _drawGrid ---------------------------------------------

// Geeft {img, w, h} terug als de PDF-laag van deze pagina gedecodeerd is;
// anders null. w/h zijn in PAGINA-eenheden (= PDF-punten).
export function pdfLayerFor(page) {
  const pdf = page?.extensions?.pdf
  if (!pdf?.ref) return null
  const img = decodedImage(pdf.ref)
  if (!img) return null
  return { img, w: pdf.w, h: pdf.h }
}

// Async variant: zorg dat de laag beschikbaar is, return pdfLayerFor.
export async function ensurePdfLayer(page) {
  const pdf = page?.extensions?.pdf
  if (!pdf?.ref) return null
  await ensureImage(pdf.ref)
  return pdfLayerFor(page)
}
