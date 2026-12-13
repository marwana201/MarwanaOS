// MarwanaOSWhiteboardDocument — eigen documentmodel bovenop Quickdraw.
//
// Document → Pages → Page → Quickdraw Store
// Elke pagina heeft een eigen Store (en dus een eigen undo/redo-geschiedenis),
// eigen camera {x,y,z}, eigen achtergrond ({theme, pattern}) en eigen
// paginaformaat ({preset, width?, height?}). De Store blijft in geheugen
// bestaan als van pagina gewisseld wordt, zodat de geschiedenis nooit
// verloren gaat.
//
// Formaatversies:
//   v1 (prototype Fase 2): { theme } op documentniveau, page.background={theme}
//   v2 (Fase 3):           document.settings={theme,grid}, page.background
//                          krijgt `pattern`, page.format voor papierformaten.
// fromJSON migreert v1→v2 in geheugen; toJSON schrijft altijd v2.

import { Store, COLOR_IDS, SIZE_IDS, DASH_IDS, THEMES } from '../../quickdraw/packages/core/src/index.js'
import { normalizePattern } from './backgrounds.js'
import { uniPush, uniUndo, uniRedo, uniCanUndo, uniCanRedo } from './history.js'

export const FORMAT_NAME = 'MarwanaOSWhiteboardDocument'
export const FORMAT_VERSION = 2
export const SUPPORTED_VERSIONS = [1, 2]

export const PAGE_FORMATS = {
  // 'infinite' = current Quickdraw-gedrag: oneindig canvas, geen paginarand.
  infinite: { preset: 'infinite' },
  // preview-definities voor Fase 3B; afmetingen in page-px (@96dpi-logica)
  'a4-portrait':  { preset: 'a4-portrait',  width: 794,  height: 1123 },
  'a4-landscape': { preset: 'a4-landscape', width: 1123, height: 794  },
  'a3-portrait':  { preset: 'a3-portrait',  width: 1123, height: 1587 },
  'a3-landscape': { preset: 'a3-landscape', width: 1587, height: 1123 },
  'letter':       { preset: 'letter',       width: 816,  height: 1056 },
  'free':         { preset: 'free' },       // width/height verplicht
}

const uid = () =>
  (typeof crypto !== 'undefined' && crypto.randomUUID)
    ? crypto.randomUUID()
    : 'id-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10)

export const nowIso = () => new Date().toISOString()

export function normalizeCamera(cam) {
  const c = cam && typeof cam === 'object' ? cam : {}
  const x = Number.isFinite(c.x) ? c.x : 0
  const y = Number.isFinite(c.y) ? c.y : 0
  const z = Number.isFinite(c.z) && c.z > 0 ? c.z : 1
  return { x, y, z }
}

const cleanPattern = (p) => normalizePattern(p)
// elke geregistreerde paper/thema-id (light, dark, cream, sage, aqua)
// is geldig; onbekende ids vallen terug op de documentdefault (null).
const cleanTheme = (t) =>
  (typeof t === 'string' && Object.prototype.hasOwnProperty.call(THEMES, t) ? t : null)

export function normalizeFormat(f) {
  if (!f || typeof f !== 'object') return { preset: 'infinite' }
  const preset = typeof f.preset === 'string' ? f.preset : 'infinite'
  if (preset === 'free') {
    const width = Number.isFinite(f.width) && f.width > 0 ? f.width : 794
    const height = Number.isFinite(f.height) && f.height > 0 ? f.height : 1123
    return { preset: 'free', width, height }
  }
  if (PAGE_FORMATS[preset]) return { ...PAGE_FORMATS[preset] }
  return { preset: 'infinite' }
}

// ---------- runtime paginamodel ----------------------------------------------

export class Page {
  constructor(fields = {}) {
    this.page_id = fields.page_id || uid()
    this.page_name = fields.page_name || ''
    this.camera = normalizeCamera(fields.camera)
    this.background = {
      theme: cleanTheme(fields.background?.theme),
      pattern: cleanPattern(fields.background?.pattern),
      // optionele rasterafstand in pagina-px; null = patroon-default
      spacing: Number.isFinite(fields.background?.spacing) && fields.background.spacing > 0
        ? fields.background.spacing : null,
    }
    this.format = normalizeFormat(fields.format)
    // runtime-only: tellers voor thumbnail-caching e.d.
    this._contentV = 0
    // extensie-hook voor toekomstige wiskunde-objecten (Fase 4+);
    // gescheiden van de Quickdraw-store zodat de engine onaangeroerd blijft
    this.extensions = fields.extensions && typeof fields.extensions === 'object' ? fields.extensions : {}
    this.store = new Store()
    // Unified Action History (3C.9U3-B): alle undo/redo loopt via
    // page._uniHist — de native QD-stacks worden overschreven zodat er
    // nooit dubbele registratic optreedt. Runtime-only: te json() /
    // .mwbd komt _uniHist nooit voor.
    this._uniHist = { undo: [], redo: [] }
    this._uniPush = (entry) => uniPush(this, entry)
    this._uniUndo = () => uniUndo(this)
    this._uniRedo = () => uniRedo(this)
    this._uniCanUndo = () => uniCanUndo(this)
    this._uniCanRedo = () => uniCanRedo(this)
    const store = this.store
    store._pushUndo = (diff) => this._uniPush({ t: 'q', diff })
    store.undo = () => this._uniUndo()
    store.redo = () => this._uniRedo()
    Object.defineProperty(store, 'canUndo', { get: () => this._uniCanUndo(), configurable: true })
    Object.defineProperty(store, 'canRedo', { get: () => this._uniCanRedo(), configurable: true })
    const origLoadSnapshot = store.loadSnapshot.bind(store)
    store.loadSnapshot = (snap, source) => {
      origLoadSnapshot(snap, source)
      // document-wissel invalideert de runtijd-geschiedenis
      this._uniHist.undo.length = 0
      this._uniHist.redo.length = 0
    }
    if (fields.store_snapshot) {
      // 'remote': het laden van een snapshot is geen gebruikersedit en mag de
      // (nog lege) history niet vervuilen.
      this.store.loadSnapshot(fields.store_snapshot, 'remote')
    }
  }

  get isEmpty() { return this.store.size === 0 }

  // effectieve weergavewaarden: pagina-eigen zetting, anders documentdefault
  effectiveTheme(docTheme) { return this.background.theme || docTheme }
  effectivePattern(docGrid) { return this.background.pattern || docGrid }

  toJSON() {
    // math-undo-history is runtime-only (page._mathHistory); een
    // legacy extensions.math.history uit een oud document mag nooit
    // opnieuw worden weggeschreven —(mathBag migreert hem lazily
    // zodra de math-laag van die pagina wordt aangeraakt).
    const ext = JSON.parse(JSON.stringify(this.extensions))
    if (ext.math && typeof ext.math === 'object') delete ext.math.history
    return {
      page_id: this.page_id,
      page_name: this.page_name,
      store_snapshot: this.store.getSnapshot(),
      camera: { ...this.camera },
      background: { ...this.background },
      format: { ...this.format },
      extensions: ext,
    }
  }

  static fromJSON(raw, index = 0) {
    if (!raw || typeof raw !== 'object') throw new Error('Ongeldige pagina in document')
    return new Page({
      page_id: typeof raw.page_id === 'string' ? raw.page_id : uid(),
      page_name: typeof raw.page_name === 'string' && raw.page_name ? raw.page_name : `Pagina ${index + 1}`,
      camera: raw.camera,
      background: raw.background,
      format: raw.format,
      extensions: raw.extensions,
      store_snapshot: raw.store_snapshot,
    })
  }
}

// ---------- document ----------------------------------------------------------

export class WhiteboardDocument {
  constructor(fields = {}) {
    this.format_version = FORMAT_VERSION
    this.document_id = fields.document_id || uid()
    this.document_name = fields.document_name || 'Naamloos document'
    this.created_at = fields.created_at || nowIso()
    this.modified_at = fields.modified_at || nowIso()
    this.settings = {
      // documentdefault-thema; alleen geregistreerde ids, anders 'dark'
      theme: (typeof fields.settings?.theme === 'string' &&
        Object.prototype.hasOwnProperty.call(THEMES, fields.settings.theme))
        ? fields.settings.theme : 'dark',
      grid: cleanPattern(fields.settings?.grid) || 'blank',
      // document-defaults (⋮-menu "Instellingen"): rasterafstand in
      // pagina-px (null = patrondefault), standaard penkleur/-dikte voor
      // nieuwe streken én de editor-stijlen bij paginawissel.
      gridSpacing: Number.isFinite(fields.settings?.gridSpacing) && fields.settings.gridSpacing > 0
        ? fields.settings.gridSpacing : null,
      penColor: COLOR_IDS.includes(fields.settings?.penColor)
        ? fields.settings.penColor : 'blue',
      penSize: SIZE_IDS.includes(fields.settings?.penSize)
        ? fields.settings.penSize : 'm',
      penDash: DASH_IDS.includes(fields.settings?.penDash)
        ? fields.settings.penDash : 'draw',
    }
    this.pages = Array.isArray(fields.pages) ? fields.pages : []
  }

  // legacy-v1 had theme top-level i.p.v. settings
  get theme() { return this.settings.theme }

  static create(name) {
    const doc = new WhiteboardDocument({ document_name: name })
    doc.pages.push(newPage('Pagina 1'))
    return doc
  }

  static fromJSON(obj) {
    if (!obj || typeof obj !== 'object') throw new Error('Ongeldig document')
    if (!SUPPORTED_VERSIONS.includes(obj.format_version)) {
      throw new Error(`Niet-ondersteunde documentversie: ${obj.format_version} (ondersteund: ${SUPPORTED_VERSIONS.join(', ')})`)
    }
    const v = obj.format_version
    const fields = {
      document_id: obj.document_id,
      document_name: obj.document_name,
      created_at: obj.created_at,
      modified_at: obj.modified_at,
      settings: {
        // v1: theme top-level, geen grid-setting
        theme: obj.settings?.theme ?? obj.theme,
        grid: obj.settings?.grid,
        gridSpacing: obj.settings?.gridSpacing,
        penColor: obj.settings?.penColor,
        penSize: obj.settings?.penSize,
        penDash: obj.settings?.penDash,
      },
      pages: obj.pages,
    }
    const doc = new WhiteboardDocument(fields)
    doc.pages = (Array.isArray(obj.pages) ? obj.pages : []).map((p, i) => Page.fromJSON(p, i))
    if (doc.pages.length === 0) doc.pages.push(newPage('Pagina 1'))
    return doc
  }

  toJSON() {
    return {
      format: FORMAT_NAME,
      format_version: FORMAT_VERSION,
      document_id: this.document_id,
      document_name: this.document_name,
      created_at: this.created_at,
      modified_at: this.modified_at,
      settings: { ...this.settings },
      pages: this.pages.map((p) => p.toJSON()),
    }
  }

  pageIndex(page) { return this.pages.indexOf(page) }
}

// Diepe kopie van een document (nieuwe ids voor document én pagina's,
// inhoud via snapshots — history begint schoon, zoals dupliceren hoort).
export function duplicateDocument(doc) {
  const copy = new WhiteboardDocument({
    document_name: `${doc.document_name} kopie`,
    created_at: nowIso(),
    settings: { ...doc.settings },
  })
  copy.pages = doc.pages.map((p, i) => {
    const pg = new Page({
      page_name: p.page_name,
      camera: { ...p.camera },
      background: { ...p.background },
      format: { ...p.format },
      extensions: JSON.parse(JSON.stringify(p.extensions || {})),
      store_snapshot: p.store.getSnapshot(),
    })
    // math-undo is runtime-only (page._mathHistory); mee kopiëren
    // zodat duplicaten de undo-stack behouden die voorheen via
    // extensions.math.history meekwam
    if (p._mathHistory) pg._mathHistory = JSON.parse(JSON.stringify(p._mathHistory))
    // unified history is runtime-only; mee kopiëren zodat de duplicaat
    // dezelfde undo-stappen behoudt
    if (p._uniHist) pg._uniHist = JSON.parse(JSON.stringify(p._uniHist))
    return pg
  })
  if (copy.pages.length === 0) copy.pages.push(newPage('Pagina 1'))
  return copy
}

// ---------- pure paginabewerkingen (getest zonder DOM) ------------------------

export function newPage(name) {
  return new Page({ page_name: name || `Pagina` })
}

export function defaultPageName(index) { return `Pagina ${index + 1}` }

export function addPage(doc, { name, afterIndex = -1 } = {}) {
  const page = new Page({ page_name: name || defaultPageName(doc.pages.length) })
  const at = afterIndex < 0 ? doc.pages.length : Math.min(afterIndex + 1, doc.pages.length)
  doc.pages.splice(at, 0, page)
  return page
}

export function duplicatePage(doc, page) {
  const copy = new Page({
    page_name: `${page.page_name} kopie`,
    camera: { ...page.camera },
    background: { ...page.background },
    format: { ...page.format },
    extensions: JSON.parse(JSON.stringify(page.extensions || {})),
    store_snapshot: page.store.getSnapshot(),
  })
  if (page._mathHistory) copy._mathHistory = JSON.parse(JSON.stringify(page._mathHistory))
  if (page._uniHist) copy._uniHist = JSON.parse(JSON.stringify(page._uniHist))
  const at = doc.pages.indexOf(page)
  doc.pages.splice(at < 0 ? doc.pages.length : at + 1, 0, copy)
  return copy
}

export function renamePage(page, name) {
  const clean = String(name || '').trim()
  if (clean) page.page_name = clean
  return page.page_name
}

export function removePage(doc, page) {
  const at = doc.pages.indexOf(page)
  if (at < 0) return null
  doc.pages.splice(at, 1)
  return page
}

export function movePage(doc, from, to) {
  if (from === to || from < 0 || to < 0 || from >= doc.pages.length || to >= doc.pages.length) return false
  const [p] = doc.pages.splice(from, 1)
  doc.pages.splice(to, 0, p)
  return true
}

// Geklemde paginanavigatie: geeft doelindex of null als er niet
//.genavigd kan worden (grenzen — nooit wrappen of aanmaken).
export function navTarget(index, delta, length) {
  if (length <= 0 || index < 0 || index >= length) return null
  const j = Math.min(length - 1, Math.max(0, index + delta))
  return j === index ? null : j
}
