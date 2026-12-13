// Selectie-balk (WP-tools) —zweeft boven de QD-selectie op het bord.
// Contextuele netheid-gereedschappen voor docenten:
//   🔒 vergrendel/ontgrendel   — Prevents per ongeluk verplaatsen
//   ⇥ uitlijnen ▾               — links/midden/rechts, boven/midden/onder,
//                                 horizontaal/verticaal verdelen
//   🗑 verwijderen              — honoured locks (QD deleteSelection)
// De balk zelf is pure UI; mutaties lopen via editor.store met één
// undo-stap per actie (beginBatch/endBatch).

import { pageBounds } from '../../quickdraw/packages/core/src/index.js'
import { t } from './i18n.js'

const ALIGN = [
  ['left', '⬅', 'whiteboard.sel.align_left'],
  ['cx', '↔', 'whiteboard.sel.align_cx'],
  ['right', '➡', 'whiteboard.sel.align_right'],
  ['top', '⬆', 'whiteboard.sel.align_top'],
  ['cy', '↕', 'whiteboard.sel.align_cy'],
  ['bottom', '⬇', 'whiteboard.sel.align_bottom'],
]

export class SelectionBar {
  constructor({ getEditor, getBoard }) {
    this.getEditor = getEditor
    this.getBoard = getBoard
    this.bar = null
    this.menu = null
  }

  _editor() { return this.getEditor?.() || null }
  _board() { return this.getBoard?.() || null }

  /** Door App aangeroepen bij selection/camera-wijziging. */
  sync() {
    const ed = this._editor()
    if (!ed || !ed.selection?.size) { this._hide(); return }
    const board = this._board()
    if (!board) { this._hide(); return }
    const shapes = [...ed.selection]
      .map((id) => ed.store.get(id))
      .filter(Boolean)
    if (!shapes.length) { this._hide(); return }
    // union van alle pagina-bounds → balk net boven de selectie
    let u = null
    for (const s of shapes) u = union(u, pageBounds(s))
    if (!u) { this._hide(); return }
    this._show(shapes, u)
  }

  // ---------- balk ----------
  _show(shapes, u) {
    const board = this._board()
    const ed = this._editor()
    if (!this.bar) {
      this.bar = document.createElement('div')
      this.bar.className = 'sel-bar'
      this.bar.innerHTML = `
        <button data-a="lock" title=""></button>
        <button data-a="align" title="${t('whiteboard.sel.align_title')}">⇥ ${t('whiteboard.sel.align')}</button>
        <button data-a="del" title="${t('whiteboard.sel.delete_title')}">🗑</button>`
      this.bar.addEventListener('click', (e) => {
        const a = e.target.closest('button')?.dataset.a
        if (!a) return
        if (a === 'lock') this._toggleLock()
        else if (a === 'align') this._toggleAlignMenu()
        else if (a === 'del') this._editor()?.deleteSelection()
      })
      board.appendChild(this.bar)
    }
    // lock-icoon op basis van de actuele state
    const allLocked = shapes.every((s) => s.props?.locked)
    const lb = this.bar.querySelector('[data-a="lock"]')
    lb.textContent = allLocked ? '🔓' : '🔒'
    lb.title = t(allLocked ? 'whiteboard.sel.unlock_title' : 'whiteboard.sel.lock_title')
    this.bar.style.display = 'flex'
    // positioneer boven de selectie (viewport-coords = board-lokaal)
    const p1 = ed.pageToScreen(u.x, u.y)
    const bwid = this.bar.offsetWidth || 190
    const bw = board.clientWidth, bh = board.clientHeight
    let left = (p1.x + ed.pageToScreen(u.x + u.w, u.y).x) / 2 - bwid / 2
    left = Math.max(8, Math.min(bw - bwid - 8, left))
    let top = p1.y - 42
    if (top < 8) top = ed.pageToScreen(u.x, u.y + u.h).y + 10
    this.bar.style.left = left + 'px'
    this.bar.style.top = Math.max(8, Math.min(bh - 46, top)) + 'px'
  }

  _hide() {
    if (this.bar) this.bar.style.display = 'none'
    this._closeMenu()
  }

  // ---------- acties ----------
  _toggleLock() {
    const ed = this._editor()
    if (!ed) return
    const ids = [...ed.selection]
    const allLocked = ids.every((id) => ed.store.get(id)?.props?.locked)
    ed.store.beginBatch()
    for (const id of ids) {
      ed.store.update(id, { props: { locked: !allLocked } })
    }
    ed.store.endBatch()
    this.sync()
  }

  _toggleAlignMenu() {
    if (this.menu) { this._closeMenu(); return }
    const board = this._board()
    if (!board) return
    const m = document.createElement('div')
    m.className = 'sel-menu'
    const add = (label, fn, cls = '') => {
      const b = document.createElement('button')
      b.className = 'sel-menu-item' + (cls ? ' ' + cls : '')
      b.textContent = label
      b.addEventListener('click', () => { this._closeMenu(); fn() })
      m.appendChild(b)
    }
    for (const [mode, icon, key] of ALIGN) {
      add(`${icon} ${t(key)}`, () => this._align(mode))
    }
    m.appendChild(Object.assign(document.createElement('i'), { className: 'sel-menu-sep' }))
    add(`⇹ ${t('whiteboard.sel.distribute_h')}`, () => this._distribute('h'))
    add(`⇵ ${t('whiteboard.sel.distribute_v')}`, () => this._distribute('v'))
    board.appendChild(m)
    // onder de balk positioneren
    const r = this.bar.getBoundingClientRect()
    const br = board.getBoundingClientRect()
    m.style.left = Math.max(4, r.left - br.left) + 'px'
    m.style.top = (r.bottom - br.top + 4) + 'px'
    this.menu = m
    setTimeout(() => {
      this._menuCloser = (e) => {
        if (!m.contains(e.target) && !this.bar?.contains(e.target)) this._closeMenu()
      }
      document.addEventListener('pointerdown', this._menuCloser)
    }, 0)
  }

  _closeMenu() {
    if (this.menu) this.menu.remove()
    this.menu = null
    if (this._menuCloser) document.removeEventListener('pointerdown', this._menuCloser)
    this._menuCloser = null
  }

  // ---------- uitlijnen & verdelen ----------
  _selected() {
    const ed = this._editor()
    if (!ed) return []
    return [...ed.selection]
      .map((id) => ed.store.get(id))
      .filter((s) => s && !s.props?.locked)
  }

  _align(mode) {
    const ed = this._editor()
    const shapes = this._selected()
    if (!ed || shapes.length < 2) return
    const boxes = shapes.map((s) => ({ s, b: pageBounds(s) }))
    const u = boxes.reduce((a, c) => union(a, c.b), null)
    ed.store.beginBatch()
    for (const { s, b } of boxes) {
      let dx = 0, dy = 0
      if (mode === 'left') dx = u.x - b.x
      else if (mode === 'right') dx = (u.x + u.w) - (b.x + b.w)
      else if (mode === 'cx') dx = (u.x + u.w / 2) - (b.x + b.w / 2)
      else if (mode === 'top') dy = u.y - b.y
      else if (mode === 'bottom') dy = (u.y + u.h) - (b.y + b.h)
      else if (mode === 'cy') dy = (u.y + u.h / 2) - (b.y + b.h / 2)
      if (dx || dy) ed.store.update(s.id, { x: s.x + dx, y: s.y + dy })
    }
    ed.store.endBatch()
  }

  _distribute(axis) {
    const ed = this._editor()
    const shapes = this._selected()
    if (!ed || shapes.length < 3) return
    const boxes = shapes
      .map((s) => ({ s, b: pageBounds(s) }))
      .sort((a, c) => axis === 'h' ? a.b.x - c.b.x : a.b.y - c.b.y)
    const first = boxes[0].b, last = boxes[boxes.length - 1].b
    const uMin = axis === 'h' ? first.x : first.y
    const uMax = axis === 'h' ? last.x + last.w : last.y + last.h
    const total = boxes.reduce((n, c) => n + (axis === 'h' ? c.b.w : c.b.h), 0)
    const gap = (uMax - uMin - total) / (boxes.length - 1)
    if (!Number.isFinite(gap)) return
    ed.store.beginBatch()
    let cursor = uMin
    for (const { s, b } of boxes) {
      const size = axis === 'h' ? b.w : b.h
      const cur = axis === 'h' ? b.x : b.y
      const d = cursor - cur
      if (d) ed.store.update(s.id, axis === 'h' ? { x: s.x + d } : { y: s.y + d })
      cursor += size + gap
    }
    ed.store.endBatch()
  }
}

function union(a, b) {
  if (!a) return { ...b }
  const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y)
  return { x, y, w: Math.max(a.x + a.w, b.x + b.w) - x, h: Math.max(a.y + a.h, b.y + b.h) - y }
}
