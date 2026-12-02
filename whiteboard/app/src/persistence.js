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
  remove(id) {
    localStorage.removeItem(this.docKey(id))
    this._writeIndex(this._index().filter((e) => e.document_id !== id))
    if (this.currentId() === id) localStorage.removeItem(this.currentKey)
  }
  currentId() { return localStorage.getItem(this.currentKey) }
  setCurrent(id) { localStorage.setItem(this.currentKey, id) }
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
    this._timer = null
    this._listeners = new Set()
    this.suspended = false // lesmodus: geen autosave/flush tot resume()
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

    const currentId = this.backend.currentId()
    if (currentId) {
      try {
        const raw = this.backend.load(currentId)
        if (raw) {
          this.doc = WhiteboardDocument.fromJSON(raw) // migreert v1→v2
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
    if (!this.doc) return null
    this.doc.modified_at = new Date().toISOString()
    return JSON.stringify(this.doc.toJSON())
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
      this._setState('saved')
      return true
    } catch (e) {
      this.lastError = e
      this._setState('error')
      console.error('Opslaan mislukt:', e)
      return false
    }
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
