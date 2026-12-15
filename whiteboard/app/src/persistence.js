// Opslaglaag — uitbreidbaar voor toekomstige MarwanaOS-integratie.
//
// Backend-interface (WebStorageBackend is de browser-implementatie):
//   list()                 -> [{document_id, document_name, modified_at}]
//   load(id)               -> object|null  (gedeserializeerde doc-JSON)
//   save(json: string)     -> void|Promise (gooit bij fouten)
//   remove(id)             -> void
//   currentId()/setCurrent(id)
//
// DocumentStore beheert het "huidige" document: autosave-debounce,
// serialize/deserialize, foutstatussen en document-switches.
// Elke save schrijft het volledige document (alle pagina's, volgorde
// behouden) onder een eigen localStorage-key — meerdere documenten
// bestaan naast elkaar; het indexbestand bevat de bibliotheek.

import { WhiteboardDocument } from './document.js'

export const WB_PREFIX = 'marwanaos.wb.'
export const LEGACY_KEY = 'marwanaos.whiteboard.document.v1'

// BQ-1 (4D.9): proactieve waarschuwingsdrempel. 4 MiB is een
// conservatieve INDICATIE dat de localStorage-quota (origin-breed,
// typischer ~5–10 MiB) in zicht komt — géén exacte browsergrens.
export const STORAGE_WARN_BYTES = 4 * 1024 * 1024
// De localStorage-quota (~5 MiB) geldt origin-breed over álle keys —
// het originates niet van het actieve document. Twee grote lessen
// kunnen de grens al bereiken terwijl elk doc onder de doc-drempel
// blijft; opslaan faalt dan met QuotaExceededError.
export const ORIGIN_WARN_BYTES = 4 * 1024 * 1024

// Volledige documenten horen niet in localStorage thuis: WebView2 beperkt
// die origin-brede stringopslag doorgaans tot ongeveer 5 MiB. IndexedDB heeft
// een veel ruimere, browser-beheerde quota en is al de opslagbasis voor PDF-
// en formule-assets. De document-JSON blijft ongewijzigd.
export const DOCUMENT_DB_NAME = 'marwanaos-whiteboard-documents'
const DOCUMENT_DB_VERSION = 1
const DOCUMENT_STORE = 'documents'

// UTF-8-grootte van een string (doc-JSON ≈ opslagpayload per key).
function utf8Len(s) {
  try { return new TextEncoder().encode(s).length } catch { return s.length }
}

// ---------- WebStorage-backend (localStorage) ---------------------------------

export class WebStorageBackend {
  constructor(prefix = WB_PREFIX) {
    this.prefix = prefix
    this.indexKey = prefix + 'index'
    this.currentKey = prefix + 'current'
  }
  _index() {
    try { return JSON.parse(localStorage.getItem(this.indexKey) || '[]') } catch { return [] }
  }
  _writeIndex(arr) { localStorage.setItem(this.indexKey, JSON.stringify(arr)) }
  docKey(id) { return this.prefix + 'doc.' + id }

  list() {
    return this._index()
      .map((e) => ({ ...e }))
      .sort((a, b) => String(b.modified_at).localeCompare(String(a.modified_at)))
  }
  load(id) {
    const raw = localStorage.getItem(this.docKey(id))
    return raw ? JSON.parse(raw) : null
  }
  save(json) {
    const doc = JSON.parse(json) // parse voor index-metadata
    localStorage.setItem(this.docKey(doc.document_id), json)
    const idx = this._index().filter((e) => e.document_id !== doc.document_id)
    idx.push({
      document_id: doc.document_id,
      document_name: doc.document_name || 'Naamloos document',
      modified_at: doc.modified_at || new Date().toISOString(),
    })
    this._writeIndex(idx)
    this.setCurrent(doc.document_id)
  }
  // Hernoemen zonder het document te laden in de editor: doc-JSON
  // plus indexregel bijwerken; 'current' blijft onaangeroerd.
  rename(id, name) {
    const clean = String(name || '').trim()
    if (!clean) return false
    const raw = localStorage.getItem(this.docKey(id))
    if (!raw) return false
    try {
      const doc = JSON.parse(raw)
      doc.document_name = clean.slice(0, 200)
      localStorage.setItem(this.docKey(id), JSON.stringify(doc))
      this._writeIndex(this._index().map((e) =>
        e.document_id === id ? { ...e, document_name: doc.document_name } : e))
      return true
    } catch { return false }
  }
  remove(id) {
    localStorage.removeItem(this.docKey(id))
    this._writeIndex(this._index().filter((e) => e.document_id !== id))
    if (this.currentId() === id) localStorage.removeItem(this.currentKey)
  }
  currentId() { return localStorage.getItem(this.currentKey) }
  setCurrent(id) { localStorage.setItem(this.currentKey, id) }

  // Totaal van álle localStorage-waarden in deze origin — de echte
  // quota-eenheid. Retourneert null als localStorage onleesbaar is.
  usageBytes() {
    let total = 0
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i)
        if (!k) continue
        const v = localStorage.getItem(k)
        if (v != null) total += v.length + k.length
      }
    } catch { return null }
    return total
  }

  // BQ-2 (4D.10): herstel van verweesde documentkeys. De save-volgorde
  // is doc → index → current; faalt de index-write, blijft het doc
  // fysiek present maar onvindbaar in de bibliotheek. Deze routine
  // enumereert alle doc-keys, voegt ontbrekende indexregels toe
  // (metadata uit de doc-JSON) en verwijdert stale regels waarvan de
  // doc-key verdween. Idempotent, gooit nooit, alleen localStorage.
  reconcileIndex() {
    try {
      const prefix = this.prefix + 'doc.'
      const onDisk = new Set()
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i)
        if (k && k.startsWith(prefix)) onDisk.add(k.slice(prefix.length))
      }
      const idx = this._index()
      const idxIds = new Set(
        idx.map((e) => (e && typeof e.document_id === 'string'
          ? e.document_id : null)))
      // stale regels: reële document_id zonder bijbehorende doc-key.
      // Regels zonder bruikbare id blijven onaangeroerd (geen dataverlies).
      const kept = idx.filter((e) =>
        !e || typeof e.document_id !== 'string' || onDisk.has(e.document_id))
      const removed = idx.length - kept.length
      const additions = []
      for (const id of onDisk) {
        if (idxIds.has(id)) continue
        try {
          const raw = localStorage.getItem(this.docKey(id))
          if (!raw) continue
          const doc = JSON.parse(raw)
          // identiteitscheck: de doc-JSON moet bij zijn key passen
          if (!doc || typeof doc !== 'object' ||
              doc.document_id !== id) continue
          additions.push({
            document_id: id,
            document_name: doc.document_name || 'Naamloos document',
            modified_at: doc.modified_at || new Date().toISOString(),
          })
        } catch { /* corrupt doc-JSON — niet indexeerbaar */ }
      }
      // currentIdCleanup: wijst current naar een verdwenen doc, dan
      // loslaten zodat open() via de bibliotheek valt.
      const cur = this.currentId()
      if (cur && !onDisk.has(cur)) {
        try { localStorage.removeItem(this.currentKey) } catch { /* negeer */ }
      }
      if (!additions.length && !removed) return false
      this._writeIndex([...kept, ...additions])
      return true
    } catch { return false }
  }
}

// ---------- IndexedDB-documentbackend ------------------------------------------
// De index blijft als kleine cache in geheugen; daardoor kan de bestaande
// bibliotheek synchroon lijstjes lezen nadat ready() bij boot is afgewacht.
// De volledige documentpayload leeft uitsluitend in IndexedDB.
export class IndexedDbBackend {
  constructor() {
    this._db = null
    this._index = []
    this._currentKey = WB_PREFIX + 'current'
  }

  async ready() {
    if (this._db) return this
    if (typeof indexedDB === 'undefined') throw new Error('IndexedDB niet beschikbaar')
    const db = await new Promise((resolve, reject) => {
      const req = indexedDB.open(DOCUMENT_DB_NAME, DOCUMENT_DB_VERSION)
      req.onupgradeneeded = () => {
        if (!req.result.objectStoreNames.contains(DOCUMENT_STORE)) {
          req.result.createObjectStore(DOCUMENT_STORE, { keyPath: 'document_id' })
        }
      }
      req.onsuccess = () => resolve(req.result)
      req.onerror = () => reject(req.error || new Error('IndexedDB openen mislukt'))
    })
    this._db = db
    this._index = await this._allMetadata()
    return this
  }

  async _transaction(mode, action) {
    await this.ready()
    return new Promise((resolve, reject) => {
      const tx = this._db.transaction(DOCUMENT_STORE, mode)
      const store = tx.objectStore(DOCUMENT_STORE)
      let request
      try { request = action(store) } catch (error) { reject(error); return }
      tx.oncomplete = () => resolve(request?.result)
      tx.onerror = () => reject(tx.error || new Error('IndexedDB-transactie mislukt'))
      tx.onabort = () => reject(tx.error || new Error('IndexedDB-transactie afgebroken'))
    })
  }

  async _allMetadata() {
    const docs = await this._transaction('readonly', (store) => store.getAll())
    return (docs || []).map((doc) => ({
      document_id: doc.document_id,
      document_name: doc.document_name || 'Naamloos document',
      modified_at: doc.modified_at || '',
    })).sort((a, b) => String(b.modified_at).localeCompare(String(a.modified_at)))
  }

  list() { return this._index.map((entry) => ({ ...entry })) }
  async load(id) { return (await this._transaction('readonly', (store) => store.get(id))) || null }

  async save(json) {
    const doc = typeof json === 'string' ? JSON.parse(json) : json
    if (!doc || typeof doc.document_id !== 'string' || !doc.document_id) {
      throw new Error('Document zonder geldige document_id')
    }
    await this._transaction('readwrite', (store) => store.put(doc))
    this._index = this._index.filter((entry) => entry.document_id !== doc.document_id)
    this._index.push({
      document_id: doc.document_id,
      document_name: doc.document_name || 'Naamloos document',
      modified_at: doc.modified_at || new Date().toISOString(),
    })
    this._index.sort((a, b) => String(b.modified_at).localeCompare(String(a.modified_at)))
    this.setCurrent(doc.document_id)
  }

  async rename(id, name) {
    const clean = String(name || '').trim()
    if (!clean) return false
    const doc = await this.load(id)
    if (!doc) return false
    doc.document_name = clean.slice(0, 200)
    await this.save(doc)
    return true
  }

  async remove(id) {
    await this._transaction('readwrite', (store) => store.delete(id))
    this._index = this._index.filter((entry) => entry.document_id !== id)
    if (this.currentId() === id) {
      try { localStorage.removeItem(this._currentKey) } catch { /* niet fataal */ }
    }
  }

  currentId() { try { return localStorage.getItem(this._currentKey) } catch { return null } }
  setCurrent(id) { try { localStorage.setItem(this._currentKey, id) } catch { /* niet fataal */ } }
  usageBytes() { return null }
  async reconcileIndex() { this._index = await this._allMetadata(); return false }
}

// Migreer elk oud document afzonderlijk. Een bronrecord verdwijnt pas NA een
// geslaagde IndexedDB-write; een crash of quota-fout laat de resterende oude
// documenten dus intact voor de volgende start.
export async function migrateWebStorageDocuments(source, target) {
  const currentId = source.currentId?.() || null
  const entries = await source.list()
  for (const entry of entries) {
    const raw = await source.load(entry.document_id)
    if (!raw) continue
    await target.save(JSON.stringify(raw))
    await source.remove(entry.document_id)
  }
  if (currentId && await target.load(currentId)) target.setCurrent(currentId)
}

// Gebruik IndexedDB waar beschikbaar, maar behoud een werkende fallback voor
// omgevingen zonder IndexedDB. Dit maakt de overgang transparant voor bestaande
// gebruikersdocumenten en breekt headless/oudere browsers niet.
export async function createPersistentBackend() {
  try {
    const target = await new IndexedDbBackend().ready()
    const legacy = new WebStorageBackend()
    await migrateWebStorageDocuments(legacy, target)
    return target
  } catch (error) {
    console.warn('IndexedDB-opslag niet beschikbaar; localStorage-fallback:', error)
    return new WebStorageBackend()
  }
}

// Testbackend zonder localStorage.
export class MemoryBackend {
  constructor() { this.docs = new Map(); this.idx = []; this._current = null }
  list() { return this.idx.map((e) => ({ ...e })).sort((a, b) => String(b.modified_at).localeCompare(String(a.modified_at))) }
  load(id) { const d = this.docs.get(id); return d ? JSON.parse(JSON.stringify(d)) : null }
  save(json) {
    const doc = JSON.parse(json)
    this.docs.set(doc.document_id, doc)
    this.idx = this.idx.filter((e) => e.document_id !== doc.document_id)
    this.idx.push({ document_id: doc.document_id, document_name: doc.document_name, modified_at: doc.modified_at })
    this._current = doc.document_id
  }
  rename(id, name) {
    const clean = String(name || '').trim()
    const d = this.docs.get(id)
    if (!clean || !d) return false
    d.document_name = clean.slice(0, 200)
    this.idx = this.idx.map((e) => e.document_id === id ? { ...e, document_name: d.document_name } : e)
    return true
  }
  remove(id) { this.docs.delete(id); this.idx = this.idx.filter((e) => e.document_id !== id); if (this._current === id) this._current = null }
  currentId() { return this._current }
  setCurrent(id) { this._current = id }
  usageBytes() { return null } // geen echte quota — onbekend
}

// 'empty' | 'saved' | 'dirty' | 'saving' | 'error'
export class DocumentStore {
  constructor(backend, { autosaveMs = 600 } = {}) {
    this.backend = backend
    this.autosaveMs = autosaveMs
    this.doc = null
    this.state = 'empty'
    this.lastError = null
    this.lastDocBytes = 0   // UTF-8-grootte van het laatst geserialiseerde doc
    this.lastSavedBytes = 0 // idem, bij de laatst successfulle save
    this._originBytes = null // laatst gemeten origin-brede localStorage-grootte
    this._timer = null
    this._listeners = new Set()
    this.suspended = false // lesmodus: geen autosave/flush tot resume()
    this.saveListeners = new Set() // WP-SHARE-02: post-save hooks
  }

  // Lesmodus: blokkeert alle persistente writes. bewusste flush()
  // calls (bv. "bewaren als nieuw document")-herkrijgen pas na resume().
  suspend() {
    this.suspended = true
    this.cancelScheduled()
  }
  resume() { this.suspended = false }

  onState(fn) {
    this._listeners.add(fn)
    return () => this._listeners.delete(fn)
  }

  _setState(s) {
    if (this.state === s) return
    this.state = s
    for (const fn of [...this._listeners]) {
      try { fn(s, this.lastError) } catch (e) { console.warn('state listener failed', e) }
    }
  }

  // Laadt het "huidige" document, migreert een eventueel legacy-v1 document
  // eenmalig, of maakt een nieuw document aan.
  async open(documentName) {
    this._refreshOriginBytes()
    // eenmalige migratie van de Fase-2 single-slot localStorage
    await this._migrateLegacy()
    // BQ-2: genezing bij startup — verweesde docs van eerdere
    // index-fouten komen hier terug in de bibliotheek.
    if (typeof this.backend.reconcileIndex === 'function') {
      try { await this.backend.reconcileIndex() } catch { /* niet-fataal */ }
    }

    const currentId = this.backend.currentId()
    if (currentId) {
      try {
        const raw = await this.backend.load(currentId)
        if (raw) {
          this.doc = WhiteboardDocument.fromJSON(raw) // migreert v1→v2
          this._measureDoc()
          this._setState('saved')
          return this.doc
        }
      } catch (e) {
        this.lastError = e
        console.warn('Huidig document onleesbaar:', e)
      }
    }
    // geen current of onleesbaar: meest recente bibliotheek-entry, anders nieuw
    const recent = (await this.backend.list())[0]
    if (recent) {
      try {
        const raw = await this.backend.load(recent.document_id)
        if (raw) {
          this.doc = WhiteboardDocument.fromJSON(raw)
          await this.backend.setCurrent(recent.document_id)
          this._measureDoc()
          this._setState('saved')
          return this.doc
        }
      } catch (e) { this.lastError = e }
    }
    this.doc = WhiteboardDocument.create(documentName)
    await this.flush() // direct opslaan zodat het document in de bibliotheek staat
    this._setState('saved')
    return this.doc
  }

  async _migrateLegacy() {
    // localStorage is hier bewust: de legacy-key is een Fase-2
    // localStorage-concept dat aan de backend-interface voorbijgaat
    // (backend kent alleen document-keys, geen willekeurige raw keys).
    if (typeof localStorage === 'undefined') return
    try {
      const raw = localStorage.getItem(LEGACY_KEY)
      if (!raw) return
      const obj = JSON.parse(raw)
      const doc = WhiteboardDocument.fromJSON(obj) // v1→v2 migratie
      const json = JSON.stringify(doc.toJSON())
      await this.backend.save(json)
      localStorage.removeItem(LEGACY_KEY)
      console.info('Legacy document gemigreerd naar multi-doc opslag')
    } catch (e) {
      console.warn('Legacy-migratie overgeslagen:', e)
    }
  }

  // markeer als gewijzigd; autosave volgt na autosaveMs rust
  scheduleSave() {
    if (!this.doc || this.suspended) return
    this._setState('dirty')
    clearTimeout(this._timer)
    this._timer = setTimeout(() => { this.flush() }, this.autosaveMs)
  }

  cancelScheduled() { clearTimeout(this._timer); this._timer = null }

  serialize() {
    if (!this.doc) { this.lastDocBytes = 0; return null }
    this.doc.modified_at = new Date().toISOString()
    const json = JSON.stringify(this.doc.toJSON())
    this.lastDocBytes = utf8Len(json)
    return json
  }

  // Maakt de doc-grootte ook correct direct na open()/replace()
  // (serialize() wordt pas bij de eerstvolgende flush aangeroepen).
  // toJSON() is puur — geen modified_at-bump, geen side effects.
  _measureDoc() {
    try {
      this.lastDocBytes = this.doc
        ? utf8Len(JSON.stringify(this.doc.toJSON())) : 0
    } catch { /* onleesbare doc — grootte onbekend, geen warn */ }
  }

  // Heroopt de origin-brede opslag  — de quota (~5 MiB) telt álle
  // keys, dus het actieve doc is maar een deel van de puzzel.
  _refreshOriginBytes() {
    if (typeof this.backend.usageBytes === 'function') {
      this._originBytes = this.backend.usageBytes()
    }
  }

  // BQ-3 (4D.9): compacte, gesanitizeerde opslagstatus voor UI-chip
  // en /__wb_state_report. Bevat GEEN documentinhoud.
  storageInfo() {
    const st = this.state
    const originBytes = this._originBytes
    const originWarn = originBytes != null && originBytes >= ORIGIN_WARN_BYTES
    return {
      save_state: st,
      doc_bytes: this.lastDocBytes,
      origin_bytes: originBytes,
      has_unsaved_changes: st === 'dirty' || st === 'error',
      storage_warning: this.lastDocBytes >= STORAGE_WARN_BYTES || originWarn,
      last_save_error: this.lastError
        ? String(this.lastError.name || 'Error') + ': ' +
          String(this.lastError.message || '').slice(0, 160)
        : null,
    }
  }

  async flush() {
    if (this.suspended) return false // lesmodus: geen writes
    this.cancelScheduled()
    let json
    try {
      json = this.serialize()
    } catch (e) {
      // serialize() (bv. circulaire refs in extensions) gooit buiten
      // de backend.try — zonder deze tak bleef de state 'dirty' en
      // was het datatypeverlies onzichtbaar voor de UI.
      this.lastError = e
      this._setState('error')
      console.error('Opslaan mislukt:', e)
      return false
    }
    if (json == null) return false
    this._setState('saving')
    try {
      await this.backend.save(json)
      this.lastError = null
      this.lastSavedBytes = this.lastDocBytes
      await this._reconcileIndex()
      this._refreshOriginBytes()
      this._setState('saved')
      // WP-SHARE-02: listeners (bv. live-publicatie-sync) vuurt ná de
      // geslaagde persistente write — nooit bij dirty/error.
      for (const fn of this.saveListeners || []) {
        try { fn(this.doc) } catch (e) { console.error('save-listener:', e) }
      }
      return true
    } catch (e) {
      this.lastError = e
      this._setState('error')
      console.error('Opslaan mislukt:', e)
      // BQ-2: was de index-write de fout, dan is het doc wel fysiek
      // opgeslagen — reconcile maakt de bibliotheek direct weer heel.
      await this._reconcileIndex()
      this._refreshOriginBytes()
      return false
    }
  }

  // BQ-2: bescheiden genezing na elke save-poging. De routine is
  // idempotent en schrijft alleen bij werkelijke drift; normale
  // autosaves blijven dus cheap (alleen key-enumeratie).
  async _reconcileIndex() {
    try {
      if (typeof this.backend.reconcileIndex === 'function') {
        await this.backend.reconcileIndex()
      }
    } catch { /* genezing is best-effort, nooit fataal */ }
  }

  // Vervangt het runtime-document (open/dupliceer/nieuw) en persistente direct.
  async replace(doc) {
    this.cancelScheduled()
    this.doc = doc
    return this.flush()
  }

  async openDocument(id) {
    const raw = await this.backend.load(id)
    if (!raw) return null
    const doc = WhiteboardDocument.fromJSON(raw)
    await this.replace(doc)
    return doc
  }

  async removeDocument(id) {
    await this.flush().catch(() => {})
    await this.backend.remove(id)
    if (this.doc?.document_id === id) {
      const recent = (await this.backend.list())[0]
      if (recent) return this.openDocument(recent.document_id)
      const fresh = WhiteboardDocument.create('Naamloos document')
      await this.replace(fresh)
      return fresh
    }
    return this.doc
  }
}
