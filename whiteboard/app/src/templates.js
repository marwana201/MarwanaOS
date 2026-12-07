// Les-sjablonen — herbruikbare documentsnapshots als startpunt voor
// nieuwe lessen (WP-tools). Een sjabloon is een exacte
// WhiteboardDocument-serialisatie (zelfde vorm als .mwbd); alleen de
// metadata (naam, bron, tijdstip) leeft in een eigen localStorage-model.
//
// Opslag: één key met een kleine lijst:
//   { version:1, items:[{id,name,source_name,page_count,doc,created_at}] }
//
// 'doc' is doc.toJSON() — inclusief pagina's, camera's, backgrounds en
// math-objecten. Bij aanmaken wordt een NIEUW document_id assigned;
// het sjabloon zelf blijft onaangeroerd (meerdere lessen kunnen van
// hetzelfde sjabloon starten).

import { WhiteboardDocument } from './document.js'

export const TEMPLATE_KEY = 'marwanaos.wb.templates.v1'
export const TEMPLATE_VERSION = 1
const CAP = 60

const uid = () =>
  (typeof crypto !== 'undefined' && crypto.randomUUID)
    ? crypto.randomUUID()
    : 'id-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10)

const cleanName = (s, fallback) => {
  const t = String(s || '').trim()
  return t ? t.slice(0, 120) : fallback
}

export function emptyTemplates() {
  return { version: TEMPLATE_VERSION, items: [] }
}

// Defensieve normalisatie: ongeldige items vallen weg; doc moet een
// object met pages-array zijn (verdere validatie gebeurt pas bij
// documentFromTemplate via WhiteboardDocument.fromJSON).
export function sanitizeTemplates(raw) {
  const out = emptyTemplates()
  if (!raw || typeof raw !== 'object' || !Array.isArray(raw.items)) return out
  const seen = new Set()
  for (const it of raw.items) {
    if (!it || typeof it.id !== 'string' || seen.has(it.id)) continue
    if (!it.doc || typeof it.doc !== 'object' || !Array.isArray(it.doc.pages)) continue
    seen.add(it.id)
    out.items.push({
      id: it.id,
      name: cleanName(it.name, 'Sjabloon'),
      source_name: cleanName(it.source_name, ''),
      page_count: Number.isInteger(it.page_count) ? it.page_count : it.doc.pages.length,
      created_at: typeof it.created_at === 'string' ? it.created_at : '',
      doc: it.doc,
    })
    if (out.items.length >= CAP) break
  }
  return out
}

export class TemplateStore {
  constructor(storage, key = TEMPLATE_KEY) {
    this.key = key
    this._storage = storage !== undefined ? storage
      : (typeof localStorage !== 'undefined' ? localStorage : null)
    this.data = emptyTemplates()
    this._load()
  }

  _load() {
    try {
      const raw = this._storage?.getItem(this.key)
      this.data = sanitizeTemplates(raw ? JSON.parse(raw) : null)
    } catch { this.data = emptyTemplates() }
  }

  save() {
    try { this._storage?.setItem(this.key, JSON.stringify(this.data)) }
    catch (e) { console.warn('Sjablonen opslaan mislukt:', e) }
  }

  list() { return this.data.items.map((i) => ({ ...i })) }
  get(id) { return this.data.items.find((i) => i.id === id) || null }
  count() { return this.data.items.length }

  /** docJson = WhiteboardDocument.toJSON() van het brondocument. */
  add({ name, doc, source_name = '' }) {
    if (!doc || typeof doc !== 'object' || !Array.isArray(doc.pages)) return null
    const item = {
      id: uid(),
      name: cleanName(name, 'Nieuw sjabloon'),
      source_name: cleanName(source_name, ''),
      page_count: doc.pages.length,
      created_at: new Date().toISOString(),
      doc: JSON.parse(JSON.stringify(doc)), // diepe kopie: latere mutaties
                                              // aan het brondoc raken
                                              // het sjabloon niet
    }
    this.data.items.unshift(item)
    if (this.data.items.length > CAP) this.data.items.length = CAP
    this.save()
    return { ...item }
  }

  rename(id, name) {
    const it = this.get(id)
    if (!it) return null
    it.name = cleanName(name, it.name)
    this.save()
    return { ...it }
  }

  remove(id) {
    const i = this.data.items.findIndex((x) => x.id === id)
    if (i < 0) return false
    this.data.items.splice(i, 1)
    this.save()
    return true
  }
}

/** Maak een vers WhiteboardDocument van een sjabloon-item.
 *  Gooi bij ongeldige data (vanJSON valideert format_version). */
export function documentFromTemplate(tpl) {
  if (!tpl || !tpl.doc) throw new Error('Ongeldig sjabloon')
  const obj = JSON.parse(JSON.stringify(tpl.doc))
  obj.document_id = uid()
  obj.document_name = tpl.name
  const now = new Date().toISOString()
  obj.created_at = now
  obj.modified_at = now
  return WhiteboardDocument.fromJSON(obj)
}
