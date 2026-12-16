import { t } from './i18n.js'

// Lessenbibliotheek (WP-Library) — organizerende laag bóven de
// bestaande documentbibliotheek. Boeken en hoofdstukken zijn pure
// metadata (volgorde + namen + document_id-referenties); een les ís
// een gewoon WhiteboardDocument in de bestaande DocumentStore.
//
// Opslag: één localStorage-key met een klein JSON-boom:
//   { version:1, books:[{id,name,chapters:[{id,name,lessons:[docId…]}]}],
//     loose:[docId…], recent:[docId…] }
// 'loose' is een expliciete volgorde voor ongebonden lessen; docs die
// nergens in.books referenced zijn maar ook niet in loose staan,
// verschijnen automatisch als losse les (view-side, niet-destructief).
// Verwijderen van een boek/hoofdstuk verplaatst de lessen naar 'losse
// lessen' — documenten zelf worden NOOIT verwijderd door organisatie-
// acties; alleen een expliciete "Verwijder les" verwijdert het doc.
//
// .mwbd blijft onaangeroerd: de boom leeft buiten het document.

export const LIBRARY_KEY = 'marwanaos.wb.library.v1'
export const LIBRARY_VERSION = 1
const RECENT_CAP = 12

const uid = () =>
  (typeof crypto !== 'undefined' && crypto.randomUUID)
    ? crypto.randomUUID()
    : 'id-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10)

const cleanName = (s, fallback) => {
  const t = String(s || '').trim()
  return t ? t.slice(0, 120) : fallback
}

// ---------- pure model (getest zonder DOM) ---------------------------------

export function emptyLibrary() {
  return { version: LIBRARY_VERSION, books: [], loose: [], recent: [] }
}

// Defensieve normalisatie van ongeldige/oudere payloads. Id's worden
// gededupliceerd; referenties naar docs blijven staan (docs leven in
// de documentstore — verkenning gebeurt view-side).
export function sanitizeLibrary(raw) {
  const out = emptyLibrary()
  if (!raw || typeof raw !== 'object') return out
  const seenBook = new Set(), seenChap = new Set()
  if (Array.isArray(raw.books)) {
    for (const b of raw.books) {
      if (!b || typeof b.id !== 'string' || seenBook.has(b.id)) continue
      seenBook.add(b.id)
      const book = { id: b.id, name: cleanName(b.name, 'Boek'), chapters: [] }
      if (Array.isArray(b.chapters)) {
        for (const c of b.chapters) {
          if (!c || typeof c.id !== 'string' || seenChap.has(c.id)) continue
          seenChap.add(c.id)
          const lessons = []
          const seenL = new Set()
          if (Array.isArray(c.lessons)) {
            for (const lid of c.lessons) {
              if (typeof lid === 'string' && !seenL.has(lid)) { seenL.add(lid); lessons.push(lid) }
            }
          }
          book.chapters.push({ id: c.id, name: cleanName(c.name, 'Hoofdstuk'), lessons })
        }
      }
      out.books.push(book)
    }
  }
  if (Array.isArray(raw.loose)) {
    const seen = new Set()
    for (const id of raw.loose) {
      if (typeof id === 'string' && !seen.has(id)) { seen.add(id); out.loose.push(id) }
    }
  }
  if (Array.isArray(raw.recent)) {
    const seen = new Set()
    for (const id of raw.recent) {
      if (typeof id === 'string' && !seen.has(id)) { seen.add(id); out.recent.push(id) }
    }
  }
  return out
}

export class LibraryStore {
  constructor(storage, key = LIBRARY_KEY) {
    this.key = key
    this._storage = storage !== undefined ? storage
      : (typeof localStorage !== 'undefined' ? localStorage : null)
    this.data = emptyLibrary()
    this._load()
  }

  _load() {
    try {
      const raw = this._storage?.getItem(this.key)
      this.data = sanitizeLibrary(raw ? JSON.parse(raw) : null)
    } catch { this.data = emptyLibrary() }
  }

  save() {
    try { this._storage?.setItem(this.key, JSON.stringify(this.data)) }
    catch (e) { console.warn('Bibliotheek opslaan mislukt:', e) }
  }

  // ---------- queries ----------
  bookById(id) { return this.data.books.find((b) => b.id === id) || null }
  chapterById(bookId, chId) {
    return this.bookById(bookId)?.chapters.find((c) => c.id === chId) || null
  }
  // structurale punt staat docId? null = losse les
  locate(docId) {
    for (const b of this.data.books) {
      for (const c of b.chapters) {
        const i = c.lessons.indexOf(docId)
        if (i >= 0) return { kind: 'chapter', book: b, chapter: c, index: i }
      }
    }
    return null
  }
  isOrganized(docId) { return this.locate(docId) !== null }
  organizedIds() {
    const s = new Set()
    for (const b of this.data.books) for (const c of b.chapters) for (const id of c.lessons) s.add(id)
    return s
  }
  recordOpen(docId) {
    if (!docId) return
    const r = this.data.recent
    const i = r.indexOf(docId)
    if (i >= 0) r.splice(i, 1)
    r.unshift(docId)
    if (r.length > RECENT_CAP) r.length = RECENT_CAP
    this.save()
  }

  // ---------- mutaties (allemaal save()) ----------
  addBook(name) {
    const b = { id: uid(), name: cleanName(name, 'Nieuw boek'), chapters: [] }
    this.data.books.push(b); this.save(); return b
  }
  renameBook(id, name) {
    const b = this.bookById(id); if (!b) return null
    b.name = cleanName(name, b.name); this.save(); return b
  }
  deleteBook(id) {
    const i = this.data.books.findIndex((b) => b.id === id)
    if (i < 0) return null
    const [b] = this.data.books.splice(i, 1)
    for (const c of b.chapters) this._toLoose(c.lessons)
    this.save(); return b
  }
  moveBook(id, dir) { // dir: -1 | +1
    const i = this.data.books.findIndex((b) => b.id === id)
    const j = i + dir
    if (i < 0 || j < 0 || j >= this.data.books.length) return false
    const [b] = this.data.books.splice(i, 1)
    this.data.books.splice(j, 0, b); this.save(); return true
  }
  addChapter(bookId, name) {
    const b = this.bookById(bookId); if (!b) return null
    const c = { id: uid(), name: cleanName(name, 'Nieuw hoofdstuk'), lessons: [] }
    b.chapters.push(c); this.save(); return c
  }
  renameChapter(bookId, chId, name) {
    const c = this.chapterById(bookId, chId); if (!c) return null
    c.name = cleanName(name, c.name); this.save(); return c
  }
  deleteChapter(bookId, chId) {
    const b = this.bookById(bookId); if (!b) return null
    const i = b.chapters.findIndex((c) => c.id === chId)
    if (i < 0) return null
    const [c] = b.chapters.splice(i, 1)
    this._toLoose(c.lessons); this.save(); return c
  }
  moveChapter(bookId, chId, dir) {
    const b = this.bookById(bookId); if (!b) return false
    const i = b.chapters.findIndex((c) => c.id === chId)
    const j = i + dir
    if (i < 0 || j < 0 || j >= b.chapters.length) return false
    const [c] = b.chapters.splice(i, 1)
    b.chapters.splice(j, 0, c); this.save(); return true
  }
  moveChapterToBook(fromBookId, chId, toBookId, index = -1) {
    if (fromBookId === toBookId) return false
    const from = this.bookById(fromBookId), to = this.bookById(toBookId)
    if (!from || !to) return false
    const i = from.chapters.findIndex((c) => c.id === chId)
    if (i < 0) return false
    const [c] = from.chapters.splice(i, 1)
    const at = index < 0 ? to.chapters.length : Math.min(index, to.chapters.length)
    to.chapters.splice(at, 0, c); this.save(); return true
  }

  // docId verplaatsen: target = {chapter:{book,chapter}} of null (losse les)
  moveLesson(docId, target, index = -1) {
    this._detach(docId)
    if (target?.chapter) {
      const at = index < 0 ? target.chapter.lessons.length : Math.min(index, target.chapter.lessons.length)
      target.chapter.lessons.splice(at, 0, docId)
      this._looseRemove(docId)
    } else {
      this._toLoose([docId])
    }
    this.save()
  }
  moveLessonInChapter(bookId, chId, docId, dir) {
    const c = this.chapterById(bookId, chId); if (!c) return false
    const i = c.lessons.indexOf(docId), j = i + dir
    if (i < 0 || j < 0 || j >= c.lessons.length) return false
    const [id] = c.lessons.splice(i, 1); c.lessons.splice(j, 0, id)
    this.save(); return true
  }
  // docId uit z'n hoofdstuk/boek halen → wordt losse les
  unorganize(docId) { this._detach(docId); this._toLoose([docId]); this.save() }

  setLooseOrder(ids) {
    // behouud alleen ids die truly los zijn; rest engineers aan het eind
    const org = this.organizedIds()
    const seen = new Set()
    this.data.loose = (Array.isArray(ids) ? ids : []).filter((id) =>
      typeof id === 'string' && !org.has(id) && !seen.has(id) && seen.add(id))
    this.save()
  }

  _detach(docId) {
    for (const b of this.data.books) for (const c of b.chapters) {
      const i = c.lessons.indexOf(docId)
      if (i >= 0) c.lessons.splice(i, 1)
    }
  }
  _looseRemove(docId) {
    const i = this.data.loose.indexOf(docId)
    if (i >= 0) this.data.loose.splice(i, 1)
  }
  _toLoose(ids) {
    const org = this.organizedIds()
    for (const id of ids) {
      if (typeof id !== 'string' || org.has(id)) continue
      if (!this.data.loose.includes(id)) this.data.loose.push(id)
    }
  }
}

// ---------- view-model voor de UI -------------------------------------------
// docs: Map<document_id, {document_name, modified_at}> uit backend.list()
// Geeft de drie secties + Boom-hiërarchie terug; ongewone referenties
// (doc bestaat niet meer) worden stil weggelaten.
export function libraryViewModel(store, docs) {
  const byId = docs instanceof Map ? docs : new Map(docs.map((d) => [d.document_id, d]))
  const name = (id) => byId.get(id)?.document_name || 'Naamloze les'
  const mod = (id) => byId.get(id)?.modified_at || ''
  const organized = store.organizedIds()

  // losse lessen: expliciete loose-volgorde, daarna ongeregistreerde
  // docs (nieuwe lessen van vóór de bibliotheek) op modified-aflopend
  const looseIds = []
  const seen = new Set()
  for (const id of store.data.loose) {
    if (byId.has(id) && !organized.has(id) && !seen.has(id)) { seen.add(id); looseIds.push(id) }
  }
  const rest = [...byId.keys()]
    .filter((id) => !organized.has(id) && !seen.has(id))
    .sort((a, b) => String(mod(b)).localeCompare(String(mod(a))))
  looseIds.push(...rest)

  const books = store.data.books.map((b) => ({
    ...b,
    chapters: b.chapters.map((c) => ({
      ...c,
      lessons: c.lessons.filter((id) => byId.has(id)).map((id) => ({ id, name: name(id), modified_at: mod(id) })),
    })),
  })) // lege boeken blijven zichtbaar (gebruiker bouwt ze op)

  const recent = store.data.recent
    .filter((id) => byId.has(id))
    .map((id) => ({ id, name: name(id), modified_at: mod(id), where: store.locate(id) }))

  return { books, loose: looseIds.map((id) => ({ id, name: name(id), modified_at: mod(id) })), recent }
}

export function librarySearch(store, docs, query) {
  const q = String(query || '').trim().toLowerCase()
  if (!q) return []
  const byId = docs instanceof Map ? docs : new Map(docs.map((d) => [d.document_id, d]))
  const vm = libraryViewModel(store, docs)
  const hits = []
  const docHit = (id) => {
    const d = byId.get(id)
    return d && String(d.document_name || '').toLowerCase().includes(q)
  }
  for (const b of vm.books) {
    if (String(b.name).toLowerCase().includes(q)) {
      // boek zelf matcht: alle lessen erin meetonen
      for (const c of b.chapters) for (const l of c.lessons) hits.push({ id: l.id, name: l.name, path: `${b.name} › ${c.name}`, bookId: b.id, chapterId: c.id })
      continue
    }
    for (const c of b.chapters) {
      const cMatch = String(c.name).toLowerCase().includes(q)
      for (const l of c.lessons) {
        if (cMatch || docHit(l.id)) hits.push({ id: l.id, name: l.name, path: `${b.name} › ${c.name}`, bookId: b.id, chapterId: c.id })
      }
    }
  }
  for (const l of vm.loose) {
    if (docHit(l.id)) hits.push({ id: l.id, name: l.name, path: 'Losse lessen', bookId: null, chapterId: null })
  }
  // dedupe op docId
  const seen = new Set()
  return hits.filter((h) => !seen.has(h.id) && seen.add(h.id))
}

// ---------- UI-laag -----------------------------------------------------------
// LibraryView: fullscreen glass-overlay boven het board. Eigen DOM,
// eigen state (level/query); de App levert data (backend.list()) en
// dialogen (openLesson/newLesson/...). Alle storage-mutaties lopen via
// LibraryStore; document-mutaties via de actions.

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))

export class LibraryView {
  constructor({ store, getDocs, actions = {}, root = document.body, templates = null }) {
    this.store = store
    this.getDocs = getDocs
    this.actions = actions
    this.templates = templates // TemplateStore | null
    this.root = root
    this.el = null
    this.level = null        // null=home | {bookId} | {bookId,chapterId}
    this.query = ''
    this.selected = new Set() // docIds — multi-select voor bulk-acties
    this._drag = null
    this._menu = null
    this._modal = null
    this._onKey = (e) => { if (e.key === 'Escape') this._escape() }
  }

  get visible() { return !!this.el }

  show() {
    if (this.el) { this.render(); return }
    this.el = document.createElement('div')
    this.el.id = 'library-view'
    this.el.className = 'library-view'
    this.root.appendChild(this.el)
    document.addEventListener('keydown', this._onKey)
    this.render()
  }

  hide() {
    this._closeMenu(); this._closeModal()
    this.selected.clear()
    if (this.el) { this.el.remove(); this.el = null }
    document.removeEventListener('keydown', this._onKey)
  }

  _escape() {
    if (this._modal) { this._closeModal(); return }
    if (this._menu) { this._closeMenu(); return }
    if (this.query) { this.query = ''; this.render(); return }
    if (this.selected.size) { this.selected.clear(); this.render(); return }
    if (this.level?.chapterId) { this.level = { bookId: this.level.bookId }; this.render(); return }
    if (this.level?.bookId) { this.level = null; this.render(); return }
    this.hide() // home → terug naar het bord
  }

  // ---------- modals ----------
  _prompt(title, def = '', placeholder = '') {
    return new Promise((resolve) => {
      const wrap = document.createElement('div')
      wrap.className = 'modal-backdrop lib-modal-wrap'
      const dlg = document.createElement('div')
      dlg.className = 'modal lib-modal'
      dlg.innerHTML =
        `<div class="modal-title">${esc(title)}</div>` +
        `<input class="lib-input" type="text" maxlength="120" value="${esc(def)}" placeholder="${esc(placeholder)}">` +
        `<div class="modal-actions">` +
        `<button class="btn lib-btn" data-a="cancel">Annuleren</button>` +
        `<button class="btn lib-btn primary" data-a="ok">OK</button></div>`
      wrap.appendChild(dlg)
      const done = (v) => { wrap.remove(); if (this._modal === wrap) this._modal = null; resolve(v) }
      dlg.querySelector('[data-a=cancel]').onclick = () => done(null)
      dlg.querySelector('[data-a=ok]').onclick = () => {
        const v = dlg.querySelector('input').value.trim()
        done(v || null)
      }
      dlg.querySelector('input').addEventListener('keydown', (e) => {
        if (e.key === 'Enter') dlg.querySelector('[data-a=ok]').click()
      })
      wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) done(null) })
      document.body.appendChild(wrap)
      this._modal = wrap
      setTimeout(() => dlg.querySelector('input')?.focus(), 30)
    })
  }

  _confirm(title, body, okLabel = t('whiteboard.lib.delete')) {
    return new Promise((resolve) => {
      const wrap = document.createElement('div')
      wrap.className = 'modal-backdrop lib-modal-wrap'
      const dlg = document.createElement('div')
      dlg.className = 'modal lib-modal'
      dlg.innerHTML =
        `<div class="modal-title">${esc(title)}</div>` +
        `<div class="modal-body">${esc(body)}</div>` +
        `<div class="modal-actions">` +
        `<button class="btn lib-btn" data-a="cancel">Annuleren</button>` +
        `<button class="btn lib-btn danger" data-a="ok">${esc(okLabel)}</button></div>`
      wrap.appendChild(dlg)
      const done = (v) => { wrap.remove(); if (this._modal === wrap) this._modal = null; resolve(v) }
      dlg.querySelector('[data-a=cancel]').onclick = () => done(false)
      dlg.querySelector('[data-a=ok]').onclick = () => done(true)
      wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) done(false) })
      document.body.appendChild(wrap)
      this._modal = wrap
    })
  }

  _closeModal() { if (this._modal) { this._modal.remove(); this._modal = null } }

  // ---------- context menu ----------
  _menuFor(x, y, items) {
    this._closeMenu()
    const m = document.createElement('div')
    m.className = 'lib-menu'
    for (const it of items) {
      if (it === '-') { const s = document.createElement('i'); s.className = 'lib-menu-sep'; m.appendChild(s); continue }
      if (it.disabled) {
        const d = document.createElement('div'); d.className = 'lib-menu-item disabled'; d.textContent = it.label; m.appendChild(d); continue
      }
      const b = document.createElement('button')
      b.className = 'lib-menu-item'
      b.textContent = it.label
      b.onclick = () => { this._closeMenu(); it.fn() }
      m.appendChild(b)
    }
    document.body.appendChild(m)
    const r = m.getBoundingClientRect()
    m.style.left = Math.min(x, window.innerWidth - r.width - 8) + 'px'
    m.style.top = Math.min(y, window.innerHeight - r.height - 8) + 'px'
    this._menu = m
    setTimeout(() => {
      const closer = (e) => { if (!m.contains(e.target)) this._closeMenu() }
      document.addEventListener('pointerdown', closer, { once: true })
      this._menuCloser = closer
    }, 0)
  }

  _closeMenu() {
    if (this._menu) this._menu.remove()
    this._menu = null
  }

  // ---------- kleine helpers ----------
  _docs() { return this.getDocs() }
  _vm() { return libraryViewModel(this.store, this._docs()) }
  _docName(id) {
    const d = this._docs().find((x) => x.document_id === id)
    return d?.document_name || 'Naamloze les'
  }
  _fmtDate(iso) { return iso ? String(iso).slice(0, 10) : '' }

  _el(tag, cls, text) {
    const e = document.createElement(tag)
    if (cls) e.className = cls
    if (text != null) e.textContent = text
    return e
  }

  // generieke kaart/rij met ⋯-menu
  _itemShell({ kind, id, title, sub, onOpen, menu, draggable = true, selectable = false }) {
    const it = this._el('div', 'lib-item')
    it.dataset.kind = kind; it.dataset.id = id
    if (selectable && this.selected.has(id)) it.classList.add('selected')
    if (draggable) {
      it.draggable = true
      it.addEventListener('dragstart', (e) => {
        this._drag = { kind, id }
        e.dataTransfer.setData('text/plain', JSON.stringify(this._drag))
        e.dataTransfer.effectAllowed = 'move'
        it.classList.add('dragging')
      })
      it.addEventListener('dragend', () => { this._drag = null; it.classList.remove('dragging'); this._clearDropMarks() })
    }
    if (selectable) {
      const sel = this._el('label', 'lib-sel')
      const cb = document.createElement('input')
      cb.type = 'checkbox'
      cb.checked = this.selected.has(id)
      cb.title = 'Les selecteren'
      cb.setAttribute('aria-label', 'Les selecteren')
      // checkbox is eigen control: geen open-trigger, geen drag-start
      cb.addEventListener('click', (e) => e.stopPropagation())
      cb.addEventListener('change', () => {
        if (cb.checked) this.selected.add(id); else this.selected.delete(id)
        // zelfde les kan op home twee keer staan (recent + losse les) —
        // houd álle instanties visueel en qua checkbox synchroon
        const on = this.selected.has(id)
        this.el?.querySelectorAll(`.lib-item[data-kind="lesson"][data-id="${id}"]`)
          .forEach((el) => {
            el.classList.toggle('selected', on)
            const c = el.querySelector('.lib-sel input')
            if (c) c.checked = on
          })
        this._syncSelBar()
      })
      sel.appendChild(cb)
      it.appendChild(sel)
    }
    const main = this._el('button', 'lib-item-main')
    main.type = 'button'
    const titleEl = this._el('span', 'lib-item-title', title)
    main.appendChild(titleEl)
    if (sub) main.appendChild(this._el('span', 'lib-item-sub', sub))
    main.addEventListener('click', onOpen)
    it.appendChild(main)
    const dots = this._el('button', 'lib-item-dots', '⋯')
    dots.type = 'button'; dots.title = t('whiteboard.lib.options')
    dots.addEventListener('click', (e) => { e.stopPropagation(); menu(e.clientX, e.clientY + 8) })
    it.addEventListener('contextmenu', (e) => { e.preventDefault(); menu(e.clientX, e.clientY) })
    it.appendChild(dots)
    return it
  }

  // drop-zone op een container: index = positie t.o.v. bestaande items
  _makeDroppable(el, accepts, onDrop) {
    el.addEventListener('dragover', (e) => {
      if (!this._drag || !accepts.includes(this._drag.kind)) return
      e.preventDefault()
      e.dataTransfer.dropEffect = 'move'
      this._clearDropMarks()
      const items = [...el.querySelectorAll('.lib-item[data-kind]')]
      let idx = items.length, before = null
      for (const it of items) {
        const r = it.getBoundingClientRect()
        const mid = r.top + r.height / 2
        if (e.clientY < mid) { idx = items.indexOf(it); before = it; break }
      }
      el.dataset.dropIndex = String(idx)
      if (before) before.classList.add('drop-before'); else el.classList.add('drop-end')
    })
    el.addEventListener('dragleave', (e) => {
      if (!el.contains(e.relatedTarget)) { this._clearDropMarks(); delete el.dataset.dropIndex }
    })
    el.addEventListener('drop', (e) => {
      e.preventDefault()
      const idx = el.dataset.dropIndex != null ? Number(el.dataset.dropIndex) : -1
      this._clearDropMarks(); delete el.dataset.dropIndex
      if (this._drag) onDrop(this._drag, idx)
      this._drag = null
    })
  }

  _clearDropMarks() {
    this.el?.querySelectorAll('.drop-before,.drop-end').forEach((x) => x.classList.remove('drop-before', 'drop-end'))
  }

  // ---------- render ----------
  render() {
    if (!this.el) return
    this.el.innerHTML = ''
    // selectie opschonen van docIds die niet meer bestaan
    if (this.selected.size) {
      const valid = new Set(this._docs().map((d) => d.document_id))
      for (const id of [...this.selected]) if (!valid.has(id)) this.selected.delete(id)
    }
    if (this.query.trim()) { this._renderSearch(); this._syncSelBar(); return }
    if (this.level?.chapterId) { this._renderChapter(); this._syncSelBar(); return }
    if (this.level?.bookId) { this._renderBook(); this._syncSelBar(); return }
    this._renderHome()
    this._syncSelBar()
  }

  // ---------- multi-select ----------
  _selBar() {
    const bar = this._el('div', 'lib-selbar')
    bar.appendChild(this._el('span', 'lib-selbar-count',
      `${this.selected.size} les${this.selected.size === 1 ? '' : 'sen'} geselecteerd`))
    const mk = (label, cls, fn) => {
      const b = this._el('button', `btn lib-btn ${cls}`, label)
      b.type = 'button'
      b.onclick = fn
      return b
    }
    bar.appendChild(mk('Verwijder…', 'danger', () => this._selDelete()))
    bar.appendChild(mk('Verplaats naar…', '', () => this._selMove()))
    bar.appendChild(mk('Wis selectie', '', () => { this.selected.clear(); this.render() }))
    return bar
  }

  _syncSelBar() {
    this.el?.querySelector('.lib-selbar')?.remove()
    if (this.selected.size && this.el) this.el.appendChild(this._selBar())
  }

  async _selDelete() {
    const ids = [...this.selected]
    if (!ids.length) return
    const ok = await this._confirm(
      `${ids.length} les${ids.length === 1 ? '' : 'sen'} verwijderen?`,
      'De documenten worden definitief uit de bibliotheek verwijderd. Deze actie kan niet ongedaan worden gemaakt.',
      'Verwijderen')
    if (!ok) return
    for (const id of ids) await this.actions.deleteLesson?.(id)
    this.selected.clear()
    this.render()
  }

  _selMove() {
    const ids = [...this.selected]
    if (ids.length) this._pickLessonTarget(ids)
  }

  _chrome() {
    const head = this._el('div', 'lib-head')
    const left = this._el('div', 'lib-head-left')
    if (this.level) {
      const back = this._el('button', 'lib-back', '‹ Terug')
      back.onclick = () => {
        this.level = this.level.chapterId ? { bookId: this.level.bookId } : null
        this.render()
      }
      left.appendChild(back)
    }
    const title = this._el('div', 'lib-title', this.level?.chapterId
      ? this.store.chapterById(this.level.bookId, this.level.chapterId)?.name || 'Hoofdstuk'
      : this.level?.bookId
        ? this.store.bookById(this.level.bookId)?.name || 'Boek'
        : 'Lessenbibliotheek')
    if (this.level) title.classList.add('lib-title-sub')
    left.appendChild(title)
    head.appendChild(left)

    const search = document.createElement('input')
    search.className = 'lib-search'
    search.type = 'search'
    search.placeholder = t('whiteboard.lib.search_placeholder')
    search.value = this.query
    search.addEventListener('input', () => {
      this.query = search.value
      this._refocusSearch = true // render() herbouwt de DOM; focus herstellen
      this.render()
    })
    head.appendChild(search)

    const wrap = this._el('div', 'lib-newwrap')
    const nb = this._el('button', 'btn lib-btn primary lib-new', '+ Nieuw')
    nb.onclick = (e) => { e.stopPropagation(); this._newMenu(nb) }
    wrap.appendChild(nb)
    head.appendChild(wrap)

    const close = this._el('button', 'lib-close', '✕')
    close.title = t('whiteboard.lib.back_to_board')
    close.onclick = () => this.hide()
    head.appendChild(close)
    this.el.appendChild(head)
    if (this._refocusSearch) {
      this._refocusSearch = false
      const s = this.el.querySelector('.lib-search')
      s?.focus()
      s?.setSelectionRange(s.value.length, s.value.length)
    }
  }

  async _newMenu(anchor) {
    this._closeMenu()
    const bookCtx = this.level?.bookId ? this.store.bookById(this.level.bookId) : null
    const items = [
      { label: t('whiteboard.lib.new_lesson'), fn: () => this.actions.newLesson?.() },
      { label: t('whiteboard.lib.new_book'), fn: async () => {
        const n = await this._prompt(t('whiteboard.lib.prompt_new_book'))
        if (n) { this.store.addBook(n); this.render() }
      }},
      { label: t('whiteboard.lib.new_chapter'), disabled: !bookCtx, fn: async () => {
        const n = await this._prompt(t('whiteboard.lib.prompt_new_chapter'))
        if (n) { this.store.addChapter(bookCtx.id, n); this.render() }
      }},
      ...(this.templates && this.actions.newFromTemplate
        ? [{ label: t('whiteboard.lib.from_template'), fn: () => this._templatePicker() }]
        : []),
    ]
    const r = anchor.getBoundingClientRect()
    this._menuFor(r.left, r.bottom + 6, items)
  }

  // ---------- home ----------
  _renderHome() {
    this._chrome()
    const vm = this._vm()
    const body = this._el('div', 'lib-body')
    this.el.appendChild(body)

    if (vm.recent.length) {
      const sec = this._el('section', 'lib-sec')
      sec.appendChild(this._el('h2', 'lib-sec-title', 'Verdergaan'))
      const row = this._el('div', 'lib-cards lib-recent')
      for (const r of vm.recent.slice(0, 4)) {
        const card = this._itemShell({
          kind: 'lesson', id: r.id, title: r.name,
          sub: r.where ? this._pathOf(r.where) : 'Recente les',
          onOpen: () => this._openLesson(r.id),
          menu: (x, y) => this._lessonMenu(x, y, r.id),
          selectable: true,
        })
        card.classList.add('lib-card')
        row.appendChild(card)
      }
      sec.appendChild(row); body.appendChild(sec)
    }

    const bs = this._el('section', 'lib-sec')
    bs.appendChild(this._el('h2', 'lib-sec-title', 'Mijn boeken'))
    if (!vm.books.length) {
      bs.appendChild(this._el('p', 'lib-empty', 'Nog geen boeken. Maak een boek met "+ Nieuw" of Sleep lessen in een boek.'))
    } else {
      const grid = this._el('div', 'lib-cards')
      vm.books.forEach((b) => {
        const lessons = b.chapters.reduce((n, c) => n + c.lessons.length, 0)
        const card = this._itemShell({
          kind: 'book', id: b.id,
          title: b.name,
          sub: `${b.chapters.length} hoofdstuk${b.chapters.length === 1 ? '' : 'ken'} · ${lessons} les${lessons === 1 ? '' : 'sen'}`,
          onOpen: () => { this.level = { bookId: b.id }; this.render() },
          menu: (x, y) => this._bookMenu(x, y, b.id),
        })
        card.classList.add('lib-card', 'lib-book')
        card.querySelector('.lib-item-title').insertAdjacentHTML('afterbegin',
          '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5" style="margin-right:6px;vertical-align:-2px"><path d="M2.5 3.5A1.5 1.5 0 0 1 4 2h8a1.5 1.5 0 0 1 1.5 1.5v9A1.5 1.5 0 0 1 12 14H4a1.5 1.5 0 0 1-1.5-1.5z"/><path d="M5.5 2v12"/></svg>')
        grid.appendChild(card)
      })
      this._makeDroppable(grid, ['book'], (d, idx) => {
        if (d.kind !== 'book') return
        const from = this.store.data.books.findIndex((b) => b.id === d.id)
        if (from < 0) return
        const [b] = this.store.data.books.splice(from, 1)
        this.store.data.books.splice(idx > from ? idx - 1 : idx, 0, b)
        this.store.save(); this.render()
      })
      bs.appendChild(grid)
    }
    body.appendChild(bs)

    const ls = this._el('section', 'lib-sec')
    ls.appendChild(this._el('h2', 'lib-sec-title', 'Mijn lessen'))
    const loose = vm.loose
    if (!loose.length) {
      ls.appendChild(this._el('p', 'lib-empty', 'Geen losse lessen.'))
    } else {
      const grid = this._el('div', 'lib-cards')
      for (const l of loose) {
        grid.appendChild(this._itemShell({
          kind: 'lesson', id: l.id, title: l.name, sub: this._fmtDate(l.modified_at),
          onOpen: () => this._openLesson(l.id),
          menu: (x, y) => this._lessonMenu(x, y, l.id),
          selectable: true,
        }))
      }
      this._makeDroppable(grid, ['lesson'], (d, idx) => {
        if (d.kind !== 'lesson') return
        const ids = loose.map((l) => l.id)
        const from = ids.indexOf(d.id)
        if (from < 0) return
        ids.splice(from, 1)
        ids.splice(idx > from ? idx - 1 : idx, 0, d.id)
        this.store.setLooseOrder(ids); this.render()
      })
      ls.appendChild(grid)
    }
    body.appendChild(ls)

    if (vm.recent.length > 4) {
      const rs = this._el('section', 'lib-sec')
      rs.appendChild(this._el('h2', 'lib-sec-title', 'Recent geopend'))
      const list = this._el('div', 'lib-list')
      for (const r of vm.recent.slice(4, 12)) {
        const row = this._itemShell({
          kind: 'lesson', id: r.id, title: r.name,
          sub: [r.where ? this._pathOf(r.where) : 'Losse les', this._fmtDate(r.modified_at)].filter(Boolean).join(' · '),
          onOpen: () => this._openLesson(r.id),
          menu: (x, y) => this._lessonMenu(x, y, r.id),
          selectable: true,
        })
        list.appendChild(row)
      }
      rs.appendChild(list); body.appendChild(rs)
    }
  }

  _pathOf(where) {
    if (!where) return ''
    const bn = this.store.bookById(where.book?.id)?.name || where.book?.name || ''
    const cn = where.chapter?.name || ''
    return [bn, cn].filter(Boolean).join(' › ')
  }

  _openLesson(id) {
    this.hide()
    this.actions.openLesson?.(id)
  }


  // ---------- book view ----------
  _renderBook() {
    this._chrome()
    const book = this.store.bookById(this.level.bookId)
    const body = this._el('div', 'lib-body')
    this.el.appendChild(body)
    if (!book) { this.level = null; this.render(); return }

    const head = this._el('div', 'lib-bookhead')
    head.appendChild(this._el('div', 'lib-book-desc',
      `${book.chapters.length} hoofdstuk${book.chapters.length === 1 ? '' : 'ken'}`))
    const add = this._el('button', 'btn lib-btn', '+ Hoofdstuk')
    add.onclick = async () => {
      const n = await this._prompt(t('whiteboard.lib.prompt_new_chapter'))
      if (n) { this.store.addChapter(book.id, n); this.render() }
    }
    head.appendChild(add)
    body.appendChild(head)

    if (!book.chapters.length) {
      body.appendChild(this._el('p', 'lib-empty', 'Dit boek heeft nog geen hoofdstukken.'))
    }
    const list = this._el('div', 'lib-list lib-chapters')
    const vm = this._vm()
    const vbook = vm.books.find((b) => b.id === book.id)
    book.chapters.forEach((c) => {
      const vc = vbook?.chapters.find((x) => x.id === c.id)
      const n = vc ? vc.lessons.length : c.lessons.length
      const row = this._itemShell({
        kind: 'chapter', id: c.id,
        title: c.name,
        sub: `${n} les${n === 1 ? '' : 'sen'}`,
        onOpen: () => { this.level = { bookId: book.id, chapterId: c.id }; this.render() },
        menu: (x, y) => this._chapterMenu(x, y, book.id, c.id),
      })
      row.classList.add('lib-chapter')
      row.querySelector('.lib-item-title').insertAdjacentHTML('afterbegin',
        '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" style="margin-right:6px;vertical-align:-2px"><path d="M2 4.5A1.5 1.5 0 0 1 3.5 3h3l1.5 2h4.5A1.5 1.5 0 0 1 14 6.5v5A1.5 1.5 0 0 1 12.5 13h-9A1.5 1.5 0 0 1 2 11.5z"/></svg>')
      list.appendChild(row)
    })
    this._makeDroppable(list, ['chapter'], (d, idx) => {
      if (d.kind !== 'chapter') return
      const i = book.chapters.findIndex((c) => c.id === d.id)
      if (i < 0) return
      const [c] = book.chapters.splice(i, 1)
      book.chapters.splice(idx > i ? idx - 1 : idx, 0, c)
      this.store.save(); this.render()
    })
    body.appendChild(list)
  }

  // ---------- chapter view ----------
  _renderChapter() {
    this._chrome()
    const book = this.store.bookById(this.level.bookId)
    const ch = book && this.store.chapterById(book.id, this.level.chapterId)
    const body = this._el('div', 'lib-body')
    this.el.appendChild(body)
    if (!ch) { this.level = { bookId: this.level.bookId }; this.render(); return }

    const head = this._el('div', 'lib-bookhead')
    head.appendChild(this._el('div', 'lib-book-desc',
      `${ch.lessons.length} les${ch.lessons.length === 1 ? '' : 'sen'} in ${book.name}`))
    const add = this._el('button', 'btn lib-btn', '+ Les')
    add.onclick = () => this.actions.newLesson?.({ chapter: { bookId: book.id, chapterId: ch.id } })
    head.appendChild(add)
    body.appendChild(head)

    const vm = this._vm()
    const vch = vm.books.find((b) => b.id === book.id)?.chapters.find((c) => c.id === ch.id)
    const lessons = vch ? vch.lessons : []
    if (!lessons.length) {
      body.appendChild(this._el('p', 'lib-empty', 'Dit hoofdstuk heeft nog geen lessen.'))
    }
    const list = this._el('div', 'lib-list')
    for (const l of lessons) {
      list.appendChild(this._itemShell({
        kind: 'lesson', id: l.id, title: l.name, sub: this._fmtDate(l.modified_at),
        onOpen: () => this._openLesson(l.id),
        menu: (x, y) => this._lessonMenu(x, y, l.id),
        selectable: true,
      }))
    }
    this._makeDroppable(list, ['lesson'], (d, idx) => {
      if (d.kind !== 'lesson') return
      const i = ch.lessons.indexOf(d.id)
      if (i < 0) {
        this.store.moveLesson(d.id, { chapter: ch }, idx)
      } else {
        const [id] = ch.lessons.splice(i, 1)
        ch.lessons.splice(idx > i ? idx - 1 : idx, 0, id)
        this._storeDedup(ch); this.store.save()
      }
      this.render()
    })
    body.appendChild(list)
  }

  _storeDedup(ch) {
    const seen = new Set()
    ch.lessons = ch.lessons.filter((id) => !seen.has(id) && seen.add(id))
  }

  // ---------- search ----------
  _renderSearch() {
    this._chrome()
    const body = this._el('div', 'lib-body')
    this.el.appendChild(body)
    const hits = librarySearch(this.store, this._docs(), this.query)
    if (!hits.length) {
      body.appendChild(this._el('p', 'lib-empty', 'Geen resultaten voor "' + this.query + '".'))
      return
    }
    const list = this._el('div', 'lib-list')
    for (const h of hits) {
      list.appendChild(this._itemShell({
        kind: 'lesson', id: h.id, title: h.name, sub: h.path,
        onOpen: () => this._openLesson(h.id),
        menu: (x, y) => this._lessonMenu(x, y, h.id),
        selectable: true,
      }))
    }
    body.appendChild(list)
  }

  // ---------- menus ----------
  _bookMenu(x, y, bookId) {
    const book = this.store.bookById(bookId); if (!book) return
    const i = this.store.data.books.indexOf(book)
    const nB = this.store.data.books.length
    this._menuFor(x, y, [
      { label: t('whiteboard.lib.open'), fn: () => { this.level = { bookId }; this.render() } },
      { label: t('whiteboard.lib.rename'), fn: async () => {
        const n = await this._prompt(t('whiteboard.lib.prompt_book_name'), book.name)
        if (n) { this.store.renameBook(bookId, n); this.render() }
      }},
      '-',
      { label: t('whiteboard.lib.move_up'), disabled: i <= 0, fn: () => { this.store.moveBook(bookId, -1); this.render() } },
      { label: t('whiteboard.lib.move_down'), disabled: i >= nB - 1, fn: () => { this.store.moveBook(bookId, 1); this.render() } },
      '-',
      { label: t('whiteboard.lib.add_chapter'), fn: async () => {
        const n = await this._prompt(t('whiteboard.lib.prompt_new_chapter'))
        if (n) { this.store.addChapter(bookId, n); this.render() }
      }},
      '-',
      { label: t('whiteboard.lib.delete'), fn: async () => {
        const ok = await this._confirm(
          `Boek "${book.name}" verwijderen?`,
          'De hoofdstukken en lessen blijven bewaard als losse lessen — de documenten zelf worden NIET verwijderd.')
        if (ok) { this.store.deleteBook(bookId); this.render() }
      }},
    ])
  }

  _chapterMenu(x, y, bookId, chId) {
    const book = this.store.bookById(bookId)
    const ch = this.store.chapterById(bookId, chId); if (!ch || !book) return
    const i = book.chapters.indexOf(ch)
    const others = this.store.data.books.filter((b) => b.id !== bookId)
    this._menuFor(x, y, [
      { label: t('whiteboard.lib.open'), fn: () => { this.level = { bookId, chapterId: chId }; this.render() } },
      { label: t('whiteboard.lib.rename'), fn: async () => {
        const n = await this._prompt(t('whiteboard.lib.prompt_chapter_name'), ch.name)
        if (n) { this.store.renameChapter(bookId, chId, n); this.render() }
      }},
      '-',
      { label: t('whiteboard.lib.move_up'), disabled: i <= 0, fn: () => { this.store.moveChapter(bookId, chId, -1); this.render() } },
      { label: t('whiteboard.lib.move_down'), disabled: i >= book.chapters.length - 1, fn: () => { this.store.moveChapter(bookId, chId, 1); this.render() } },
      ...(others.length ? [{ label: t('whiteboard.lib.move_to_book'), fn: () => this._pickBook(bookId, chId) }] : []),
      '-',
      { label: t('whiteboard.lib.delete'), fn: async () => {
        const ok = await this._confirm(
          `Hoofdstuk "${ch.name}" verwijderen?`,
          `${ch.lessons.length} les(s) blijven bewaard als losse lessen — de documenten zelf worden NIET verwijderd.`)
        if (ok) { this.store.deleteChapter(bookId, chId); this.render() }
      }},
    ])
  }

  async _pickBook(fromBookId, chId) {
    const books = this.store.data.books.filter((b) => b.id !== fromBookId)
    if (!books.length) return
    const wrap = document.createElement('div')
    wrap.className = 'modal-backdrop lib-modal-wrap'
    const dlg = document.createElement('div')
    dlg.className = 'modal lib-modal'
    const done = () => wrap.remove()
    dlg.innerHTML = `<div class="modal-title">Verplaats naar boek</div>` +
      `<div class="lib-picklist">${books.map((b) =>
        `<button class="lib-menu-item" data-b="${esc(b.id)}">${esc(b.name)}</button>`).join('')}</div>` +
      `<div class="modal-actions"><button class="btn lib-btn" data-a="cancel">Annuleren</button></div>`
    wrap.appendChild(dlg)
    dlg.querySelectorAll('[data-b]').forEach((b) => {
      b.onclick = () => {
        this.store.moveChapterToBook(fromBookId, chId, b.dataset.b)
        done(); this.render()
      }
    })
    dlg.querySelector('[data-a=cancel]').onclick = done
    document.body.appendChild(wrap)
  }

  // ---------- les-sjablonen (WP-tools) ----------
  // Picker voor '+ Nieuw → Vanaf sjabloon…': lijst met gebruiken /
  // hernoemen / verwijderen. Het eigenlijke document wordt door de
  // App-action newFromTemplate aangemaakt (documentstore + load).
  _templatePicker() {
    if (!this.templates) return
    const items = this.templates.list()
    const wrap = document.createElement('div')
    wrap.className = 'modal-backdrop lib-modal-wrap'
    const dlg = document.createElement('div')
    dlg.className = 'modal lib-modal lib-modal-wide'
    dlg.innerHTML = `<div class="modal-title">Les vanaf sjabloon</div>`
    const list = document.createElement('div')
    list.className = 'lib-tpl-list'
    dlg.appendChild(list)
    const foot = document.createElement('div')
    foot.className = 'modal-actions'
    const cancel = document.createElement('button')
    cancel.className = 'btn lib-btn'; cancel.textContent = t('whiteboard.lib.close')
    cancel.onclick = () => wrap.remove()
    foot.appendChild(cancel)
    dlg.appendChild(foot)
    wrap.appendChild(dlg)
    const done = () => { wrap.remove(); if (this._modal === wrap) this._modal = null }
    wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) done() })
    document.body.appendChild(wrap)
    this._modal = wrap

    const render = () => {
      list.innerHTML = ''
      const cur = this.templates.list()
      if (!cur.length) {
        const e = document.createElement('div')
        e.className = 'lib-tpl-empty'
        e.textContent = 'Nog geen sjablonen. Sla een les op als sjabloon via het documentmenu of het les-menu.'
        list.appendChild(e)
        return
      }
      for (const t of cur) {
        const row = document.createElement('div')
        row.className = 'lib-tpl-row'
        const meta = document.createElement('div')
        meta.className = 'lib-tpl-meta'
        const nm = document.createElement('div')
        nm.className = 'lib-tpl-name'; nm.textContent = t.name
        meta.appendChild(nm)
        const sub = document.createElement('div')
        sub.className = 'lib-tpl-sub'
        sub.textContent = [
          t.source_name ? `uit “${t.source_name}”` : '',
          `${t.page_count} pagina${t.page_count === 1 ? '' : "'s"}`,
        ].filter(Boolean).join(' · ')
        meta.appendChild(sub)
        row.appendChild(meta)
        const acts = document.createElement('div')
        acts.className = 'lib-tpl-acts'
        const use = document.createElement('button')
        use.className = 'btn lib-btn primary'; use.textContent = 'Gebruiken'
        use.onclick = async () => {
          const target = this.level?.chapterId
            ? { chapter: { bookId: this.level.bookId, chapterId: this.level.chapterId } }
            : null
          done()
          await this.actions.newFromTemplate?.(t.id, target)
          this.render()
        }
        acts.appendChild(use)
        const ren = document.createElement('button')
        ren.className = 'btn lib-btn'; ren.textContent = 'Hernoem'
        ren.onclick = async () => {
          const n = await this._prompt('Naam van het sjabloon', t.name)
          if (n) { this.templates.rename(t.id, n); render() }
        }
        acts.appendChild(ren)
        const del = document.createElement('button')
        del.className = 'btn lib-btn danger'; del.textContent = 'Verwijder'
        del.onclick = async () => {
          const ok = await this._confirm(
            `Sjabloon "${t.name}" verwijderen?`,
            'Het sjabloon verdwijnt uit de bibliotheek; lessen die ervan zijn gemaakt blijven onaangeroerd.',
            'Verwijderen')
          if (ok) { this.templates.remove(t.id); render() }
        }
        acts.appendChild(del)
        row.appendChild(acts)
        list.appendChild(row)
      }
    }
    render()
  }

  _lessonMenu(x, y, docId) {
    const loc = this.store.locate(docId)
    const items = [
      { label: t('whiteboard.lib.open'), fn: () => this._openLesson(docId) },
      { label: t('whiteboard.lib.rename'), fn: async () => {
        const n = await this._prompt('Naam van de les', this._docName(docId))
        if (n) { this.actions.renameLesson?.(docId, n); this.render() }
      }},
      ...(this.templates && this.actions.saveLessonAsTemplate
        ? [{ label: 'Opslaan als sjabloon', fn: () => this.actions.saveLessonAsTemplate?.(docId) }]
        : []),
    ]
    if (loc) {
      items.push({ label: 'Haal uit boek (wordt losse les)', fn: () => { this.store.unorganize(docId); this.render() } })
      items.push('-', { label: 'Verplaats naar…', fn: () => this._pickLessonTarget(docId) })
      const owner = loc.chapter
      const i = loc.index
      items.push(
        { label: t('whiteboard.lib.move_up'), disabled: i <= 0, fn: () => {
          this.store.moveLesson(docId, { chapter: owner }, i - 1); this.render()
        }},
        { label: t('whiteboard.lib.move_down'), disabled: i >= owner.lessons.length - 1, fn: () => {
          this.store.moveLesson(docId, { chapter: owner }, i + 1); this.render()
        }})
    } else {
      items.push('-', { label: 'Verplaats naar…', fn: () => this._pickLessonTarget(docId) })
      const loose = this._vm().loose
      const looseIdx = loose.findIndex((l) => l.id === docId)
      items.push(
        { label: t('whiteboard.lib.move_up'), disabled: looseIdx <= 0, fn: () => {
          const ids = loose.map((l) => l.id)
          ids.splice(looseIdx, 1); ids.splice(looseIdx - 1, 0, docId)
          this.store.setLooseOrder(ids); this.render()
        }},
        { label: t('whiteboard.lib.move_down'), disabled: looseIdx < 0 || looseIdx >= loose.length - 1, fn: () => {
          const ids = loose.map((l) => l.id)
          ids.splice(looseIdx, 1); ids.splice(looseIdx + 1, 0, docId)
          this.store.setLooseOrder(ids); this.render()
        }})
    }
    items.push('-', {
      label: 'Verwijder les…', fn: async () => {
        const ok = await this._confirm(
          `Les "${this._docName(docId)}" verwijderen?`,
          'Het document wordt definitief uit de bibliotheek verwijderd. Deze actie kan niet ongedaan worden gemaakt.',
          'Verwijderen')
        if (ok) { this._closeMenu(); this.actions.deleteLesson?.(docId) }
      }})
    this._menuFor(x, y, items)
  }

  async _pickLessonTarget(docIds) {
    if (!Array.isArray(docIds)) docIds = [docIds]
    const targets = []
    for (const b of this.store.data.books) {
      for (const c of b.chapters) targets.push({ label: `${b.name} › ${c.name}`, chapter: c })
    }
    targets.push({ label: 'Losse lessen', chapter: null })
    const wrap = document.createElement('div')
    wrap.className = 'modal-backdrop lib-modal-wrap'
    const dlg = document.createElement('div')
    dlg.className = 'modal lib-modal lib-modal-wide'
    const done = () => wrap.remove()
    dlg.innerHTML = `<div class="modal-title">${docIds.length > 1 ? `Verplaats ${docIds.length} lessen naar…` : 'Verplaats les naar…'}</div>` +
      `<div class="lib-picklist">${targets.map((t, i) =>
        `<button class="lib-menu-item" data-i="${i}">${esc(t.label)}</button>`).join('')}</div>` +
      `<div class="modal-actions"><button class="btn lib-btn" data-a="cancel">Annuleren</button></div>`
    wrap.appendChild(dlg)
    dlg.querySelectorAll('[data-i]').forEach((b) => {
      b.onclick = () => {
        const t = targets[Number(b.dataset.i)]
        for (const id of docIds) this.store.moveLesson(id, t.chapter ? { chapter: t.chapter } : null)
        done(); this.render()
      }
    })
    dlg.querySelector('[data-a=cancel]').onclick = done
    document.body.appendChild(wrap)
  }
}
