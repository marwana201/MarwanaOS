// MathDa CalcES — externe wetenschappelijke rekenmachine (mathda.com)
// als zwevend iframe-venster. De ORIGINELE website wordt geladen;
// MarwanaOS bouwt geen eigen calculator en past de site niet aan.
//
// Integratie-keuzes:
// - iframe met sandbox: script/storage van mathda.com werkt, maar de
//   site kan de whiteboard-DOM of host-API's niet reached (cross-origin
//   + sandbox zonder allow-top-navigation).
// - geen bridge tussen de site en MarwanaOS; de enige koppeling is de
//   "open in browser"-knop via /__wb_open_url (host gevalideerd).
// - HET venster is verplaatsbaar (kop), schaalbaar (CSS resize), en
//   minimaliseer-/maximaliseerbaar. Bronvermelding blijft zichtbaar.

import { t } from './i18n.js'

const MATHDA_URL = 'https://mathda.com/calculator/nl'

export class MathDaCalc {
  constructor({ root = document.body } = {}) {
    this.root = root
    this.el = null
    this._drag = null
    this._pos = null
    this._min = false
    this._max = false
  }

  get visible() { return !!this.el }
  toggle() { this.visible ? this.hide() : this.show() }

  show() {
    if (this.el) { this.el.style.display = 'flex'; return }
    this.el = document.createElement('div')
    this.el.id = 'mathda-calc'
    this.el.className = 'mathda-calc'
    this.el.innerHTML = `
      <div class="md-head" data-drag>
        <span class="md-title">${t('whiteboard.mathda.title')}</span>
        <span class="md-actions">
          <button class="md-mini" data-ext title="${t('whiteboard.mathda.open_title')}">↗</button>
          <button class="md-mini" data-min title="${t('whiteboard.mathda.min_title')}">–</button>
          <button class="md-mini" data-max title="${t('whiteboard.mathda.max_title')}">⛶</button>
          <button class="md-mini" data-close title="${t('whiteboard.mathda.close_title')}">✕</button>
        </span>
      </div>
      <iframe class="md-frame" src="${MATHDA_URL}" title="${t('whiteboard.mathda.frame_title')}"
        sandbox="allow-scripts allow-same-origin allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox allow-downloads"
        referrerpolicy="strict-origin-when-cross-origin"></iframe>
      <div class="md-foot"><a href="${MATHDA_URL}" target="_blank" rel="noopener noreferrer">${t('whiteboard.mathda.source')}</a></div>`
    this.el.querySelector('[data-close]').onclick = () => this.hide()
    this.el.querySelector('[data-ext]').onclick = () => this._openExternal()
    this.el.querySelector('[data-min]').onclick = () => this._toggleMin()
    this.el.querySelector('[data-max]').onclick = () => this._toggleMax()
    this.el.querySelector('[data-drag]').addEventListener('pointerdown', (e) => this._dragStart(e))
    this.root.appendChild(this.el)
    if (this._pos && !this._max) {
      this.el.style.left = this._pos.x + 'px'; this.el.style.top = this._pos.y + 'px'
      this.el.style.right = 'auto'; this.el.style.bottom = 'auto'
    }
  }

  hide() {
    this._min = false; this._max = false
    if (this.el) { this.el.remove(); this.el = null }
  }

  destroy() { this.hide() }

  _toggleMin() {
    this._min = !this._min
    this.el?.classList.toggle('md-min', this._min)
    this.el?.querySelector('[data-min]')?.setAttribute('title',
      t(this._min ? 'whiteboard.mathda.restore_title' : 'whiteboard.mathda.min_title'))
  }

  _toggleMax() {
    this._max = !this._max
    if (this._max) this._min = false
    this.el?.classList.toggle('md-max', this._max)
    this.el?.classList.toggle('md-min', this._min)
  }

  async _openExternal() {
    // Voorkeur: host-endpoint (pywebview) → echte externe browser.
    // In een gewone browser/testomgeving: window.open-fallback.
    try {
      const r = await fetch('/__wb_open_url?url=' + encodeURIComponent(MATHDA_URL))
      if (r.ok) return
    } catch { /* geen host — fallback hieronder */ }
    window.open(MATHDA_URL, '_blank', 'noopener')
  }

  // ---------- slepen ----------
  _dragStart(e) {
    if (e.button !== 0 || e.target.closest('button') || this._max) return
    const r = this.el.getBoundingClientRect()
    this._drag = { dx: e.clientX - r.left, dy: e.clientY - r.top }
    const move = (ev) => {
      if (!this._drag) return
      const x = Math.min(Math.max(0, ev.clientX - this._drag.dx), window.innerWidth - 80)
      const y = Math.min(Math.max(0, ev.clientY - this._drag.dy), window.innerHeight - 40)
      this._pos = { x, y }
      this.el.style.left = x + 'px'; this.el.style.top = y + 'px'
      this.el.style.right = 'auto'; this.el.style.bottom = 'auto'
    }
    const up = () => {
      this._drag = null
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
  }
}
