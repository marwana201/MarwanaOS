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
    // eenmalige migratie van de Fase-2 single-slot localStorage
    this._migrateLegacy()
    // BQ-2: genezing bij startup — verweesde docs van eerdere
    // index-fouten komen hier terug in de bibliotheek.
    if (typeof this.backend.reconcileIndex === 'function') {
      try { this.backend.reconcileIndex() } catch { /* niet-fataal */ }
    }

    const currentId = this.backend.currentId()
    if (currentId) {
      try {
        const raw = this.backend.load(currentId)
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
    const recent = this.backend.list()[0]
    if (recent) {
      try {
        const raw = this.backend.load(recent.document_id)
        if (raw) {
          this.doc = WhiteboardDocument.fromJSON(raw)
          this.backend.setCurrent(recent.document_id)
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

  _migrateLegacy() {
    // localStorage is hier bewust: de legacy-key is een Fase-2
    // localStorage-concept dat aan de backend-interface voorbijgaat
    // (backend kent alleen document-keys, geen willekeurige raw keys).
    try {
      const raw = localStorage.getItem(LEGACY_KEY)
      if (!raw) return
      const obj = JSON.parse(raw)
      const doc = WhiteboardDocument.fromJSON(obj) // v1→v2 migratie
      const json = JSON.stringify(doc.toJSON())
      this.backend.save(json)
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

  // BQ-3 (4D.9): compacte, gesanitizeerde opslagstatus voor UI-chip
  // en /__wb_state_report. Bevat GEEN documentinhoud.
  storageInfo() {
    const st = this.state
    return {
      save_state: st,
      doc_bytes: this.lastDocBytes,
      has_unsaved_changes: st === 'dirty' || st === 'error',
      storage_warning: this.lastDocBytes >= STORAGE_WARN_BYTES,
      last_save_error: this.lastError
        ? String(this.lastError.name || 'Error') + ': ' +
          String(this.lastError.message || '').slice(0, 160)
        : null,
    }
  }

  async flush() {
    if (this.suspended) return false // lesmodus: geen writes
    this.cancelScheduled()
    const json = this.serialize()
    if (json == null) return false
    this._setState('saving')
    try {
      await this.backend.save(json)
      this.lastError = null
      this.lastSavedBytes = this.lastDocBytes
      this._reconcileIndex()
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
      this._reconcileIndex()
      return false
    }
  }

  // BQ-2: bescheiden genezing na elke save-poging. De routine is
  // idempotent en schrijft alleen bij werkelijke drift; normale
  // autosaves blijven dus cheap (alleen key-enumeratie).
  _reconcileIndex() {
    try {
      if (typeof this.backend.reconcileIndex === 'function') {
        this.backend.reconcileIndex()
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
    const raw = this.backend.load(id)
    if (!raw) return null
    const doc = WhiteboardDocument.fromJSON(raw)
    await this.replace(doc)
    return doc
  }

  async removeDocument(id) {
    await this.flush().catch(() => {})
    this.backend.remove(id)
    if (this.doc?.document_id === id) {
      const recent = this.backend.list()[0]
      if (recent) return this.openDocument(recent.document_id)
      const fresh = WhiteboardDocument.create('Naamloos document')
      await this.replace(fresh)
      return fresh
    }
    return this.doc
  }
}
