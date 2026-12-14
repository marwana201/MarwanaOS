// Pagina-zijbalk: verticale lijst met thumbnails, paginanummers,
// hernoemen, dupliceren, verwijderen, slepen voor volgorde én een
// contextmenu per pagina (toetsenbordtoegankelijk alternatief voor drag&drop).
// De component is "domme" UI: alle mutaties lopen via handlers naar de App.

import { t } from './i18n.js'

const ICON_DUP = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2"/></svg>`
const ICON_DEL = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/></svg>`
const ICON_ADD = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5v14M5 12h14"/></svg>`
const ICON_MENU = `<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/></svg>`

export class Sidebar {
  // handlers: { select(page), add(), duplicate(page), remove(page),
  //             rename(page, name), reorder(fromIndex, toIndex),
  //             move(page, delta) }   // delta = -1 omhoog, +1 omlaag
  constructor(root, handlers, { onThumb } = {}) {
    this.root = root
    this.handlers = handlers
    this.onThumb = onThumb || (() => {})
    this.pages = []
    this.activeId = null
    this.dragIndex = null
    this._menu = null
    root.innerHTML = ''

    this.list = document.createElement('div')
    this.list.className = 'pg-list'
    root.appendChild(this.list)

    this.addBtn = document.createElement('button')
    this.addBtn.className = 'pg-add'
    this.addBtn.innerHTML = ICON_ADD + '<span>Pagina toevoegen</span>'
    this.addBtn.addEventListener('click', () => handlers.add())
    root.appendChild(this.addBtn)
  }

  // structurele render: rebuilding DOM (alleen bij add/remove/reorder/rename)
  render(pages, activeId) {
    this.pages = pages
    this.activeId = activeId
    const st = this.list.scrollTop
    this.list.innerHTML = ''
    pages.forEach((page, i) => this.list.appendChild(this._item(page, i)))
    this.list.scrollTop = st
    this._scheduleThumbs()
  }

  // alleen actieve markering bij paginawissel — geen DOM-rebuild, geen
  // thumbnail-hertekeningen
  setActive(activeId) {
    this.activeId = activeId
    for (const el of this.list.querySelectorAll('.pg-item')) {
      el.classList.toggle('active', el.dataset.id === activeId)
    }
  }

  _scheduleThumbs() {
    requestAnimationFrame(() => {
      for (const page of this.pages) {
        const c = this.thumbCanvas(page.page_id)
        if (c) this.onThumb(page, c)
      }
    })
  }

  // gerichte thumbnail-update (wordt door de App gedebounced en gecached)
  refreshThumb(page) {
    const c = this.thumbCanvas(page.page_id)
    if (c) this.onThumb(page, c)
  }

  thumbCanvas(pageId) {
    return this.list.querySelector(`.pg-item[data-id="${CSS.escape(pageId)}"] canvas`)
  }

  _item(page, index) {
    const item = document.createElement('div')
    item.className = 'pg-item' + (page.page_id === this.activeId ? ' active' : '')
    item.dataset.id = page.page_id
    item.draggable = true

    const thumb = document.createElement('div')
    thumb.className = 'pg-thumb'
    const canvas = document.createElement('canvas')
    canvas.width = 248; canvas.height = 140
    const num = document.createElement('span')
    num.className = 'pg-num'
    num.textContent = String(index + 1)
    thumb.appendChild(canvas)
    thumb.appendChild(num)

    const meta = document.createElement('div')
    meta.className = 'pg-meta'
    const name = document.createElement('span')
    name.className = 'pg-name'
    name.textContent = page.page_name || t('whiteboard.sidebar.page_n', { n: index + 1 })
    name.title = name.textContent
    const menuBtn = document.createElement('button')
    menuBtn.className = 'pg-act pg-menu-btn'
    menuBtn.innerHTML = ICON_MENU
    menuBtn.title = t('whiteboard.sidebar.page_options')
    const actions = document.createElement('span')
    actions.className = 'pg-actions'
    const bDup = document.createElement('button')
    bDup.className = 'pg-act'
    bDup.innerHTML = ICON_DUP
    bDup.title = t('whiteboard.sidebar.duplicate')
    const bDel = document.createElement('button')
    bDel.className = 'pg-act danger'
    bDel.innerHTML = ICON_DEL
    bDel.title = t('whiteboard.sidebar.delete')
    actions.appendChild(bDup)
    actions.appendChild(bDel)
    meta.appendChild(name)
    meta.appendChild(actions)
    meta.appendChild(menuBtn)

    item.appendChild(thumb)
    item.appendChild(meta)

    // --- events ---
    item.addEventListener('click', (e) => {
      if (e.target.closest('.pg-act') || name.isContentEditable) return
      this.handlers.select(page)
    })
    item.addEventListener('contextmenu', (e) => {
      e.preventDefault()
      this._openMenu(e.clientX, e.clientY, page, index)
    })
    menuBtn.addEventListener('click', (e) => {
      e.stopPropagation()
      const r = menuBtn.getBoundingClientRect()
      this._openMenu(r.left, r.bottom + 4, page, index)
    })
    name.addEventListener('dblclick', (e) => {
      e.stopPropagation()
      this._startRename(item, name, page)
    })
    bDup.addEventListener('click', (e) => { e.stopPropagation(); this.handlers.duplicate(page) })
    bDel.addEventListener('click', (e) => { e.stopPropagation(); this.handlers.remove(page) })

    // --- drag & drop ---
    item.addEventListener('dragstart', (e) => {
      // sleep nooit starten vanuit een actiekeuk of het menu — een tik
      // op dupliceren/verwijderen mag de pagina niet verslepen
      if (e.target.closest('.pg-act')) {
        this.dragIndex = null
        e.preventDefault()
        return
      }
      this.dragIndex = index
      item.classList.add('dragging')
      e.dataTransfer.effectAllowed = 'move'
      e.dataTransfer.setData('text/plain', String(index))
    })
    item.addEventListener('dragend', () => {
      this.dragIndex = null
      this.list.querySelectorAll('.drop-before, .drop-after, .dragging')
        .forEach((n) => n.classList.remove('drop-before', 'drop-after', 'dragging'))
    })
    item.addEventListener('dragover', (e) => {
      e.preventDefault()
      e.dataTransfer.dropEffect = 'move'
      const r = item.getBoundingClientRect()
      const before = e.clientY < r.top + r.height / 2
      this.list.querySelectorAll('.drop-before, .drop-after')
        .forEach((n) => n.classList.remove('drop-before', 'drop-after'))
      item.classList.add(before ? 'drop-before' : 'drop-after')
    })
    item.addEventListener('dragleave', () => {
      item.classList.remove('drop-before', 'drop-after')
    })
    item.addEventListener('drop', (e) => {
      e.preventDefault()
      if (this.dragIndex == null) return
      const r = item.getBoundingClientRect()
      const before = e.clientY < r.top + r.height / 2
      let to = index + (before ? 0 : 1)
      const from = this.dragIndex
      if (from < to) to -= 1
      this.handlers.reorder(from, to)
    })
    return item
  }

  // ---------- contextmenu ----------
  _openMenu(x, y, page, index) {
    this._closeMenu()
    const menu = document.createElement('div')
    menu.className = 'pg-menu'
    const canUp = index > 0
    const canDown = index < this.pages.length - 1
    const entries = [
      ['Hernoemen', () => this._startRename(this._itemEl(page), this._itemEl(page).querySelector('.pg-name'), page)],
      ['Dupliceren', () => this.handlers.duplicate(page)],
      ['Omhoog', canUp ? () => this.handlers.move(page, -1) : null],
      ['Omlaag', canDown ? () => this.handlers.move(page, +1) : null],
      null, // separator
      ['Verwijderen', () => this.handlers.remove(page), true],
    ]
    for (const ent of entries) {
      if (ent === null) { menu.appendChild(document.createElement('i')); continue }
      const [label, fn, danger] = ent
      const b = document.createElement('button')
      b.className = 'pg-menu-item' + (danger ? ' danger' : '')
      b.textContent = label
      b.disabled = !fn
      if (fn) b.addEventListener('click', () => { this._closeMenu(); fn() })
      menu.appendChild(b)
    }
    document.body.appendChild(menu)
    // houd binnen viewport
    const mw = menu.offsetWidth, mh = menu.offsetHeight
    menu.style.left = Math.min(x, window.innerWidth - mw - 8) + 'px'
    menu.style.top = Math.min(y, window.innerHeight - mh - 8) + 'px'
    this._menu = menu
    // sluit bij klik elders / Escape / scroll
    setTimeout(() => {
      document.addEventListener('pointerdown', this._menuCloser = (e) => {
        if (!menu.contains(e.target)) this._closeMenu()
      })
      document.addEventListener('keydown', this._menuKey = (e) => {
        if (e.key === 'Escape') { e.stopPropagation(); this._closeMenu() }
      }, true)
      window.addEventListener('blur', this._menuBlur = () => this._closeMenu())
    }, 0)
    menu.querySelector('button:not(:disabled)')?.focus()
  }

  _itemEl(page) {
    return this.list.querySelector(`.pg-item[data-id="${CSS.escape(page.page_id)}"]`)
  }

  _closeMenu() {
    if (!this._menu) return
    this._menu.remove()
    this._menu = null
    if (this._menuCloser) document.removeEventListener('pointerdown', this._menuCloser)
    if (this._menuKey) document.removeEventListener('keydown', this._menuKey, true)
    if (this._menuBlur) window.removeEventListener('blur', this._menuBlur)
    this._menuCloser = this._menuKey = this._menuBlur = null
  }

  _startRename(item, nameEl, page) {
    if (!item || !nameEl || nameEl.dataset.editing) return
    nameEl.dataset.editing = '1'
    const input = document.createElement('input')
    input.className = 'pg-rename'
    input.value = page.page_name
    nameEl.replaceWith(input)
    input.focus()
    input.select()
    let done = false
    const commit = (save) => {
      if (done) return
      done = true
      const v = input.value
      if (save) this.handlers.rename(page, v) // triggert sidebar.render()
      input.replaceWith(nameEl)
      nameEl.textContent = page.page_name
      delete nameEl.dataset.editing
    }
    input.addEventListener('keydown', (e) => {
      e.stopPropagation()
      if (e.key === 'Enter') commit(true)
      else if (e.key === 'Escape') commit(false)
    })
    input.addEventListener('blur', () => commit(true))
    input.addEventListener('click', (e) => e.stopPropagation())
    input.addEventListener('dblclick', (e) => e.stopPropagation())
  }
}
