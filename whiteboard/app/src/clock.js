// Wandklok (WP-tools) — luxe analoge + digitale klok als zwevende
// overlay. Geen documentdata; verbergen verliest niets (de tijd
// loopt sowieso). Analoge wijzerplaat is canvas-getekend met een
// rAF-loop voor vloeiende secondenwijzer; digitaal blok eronder
// toont HH:MM:SS (of HH:MM in 12u-stand) plus de datum.

import { t } from './i18n.js'

const TWO_PI = Math.PI * 2

export class WallClock {
  constructor({ root = document.body } = {}) {
    this.root = root
    this.el = null
    this.canvas = null
    this.ctx = null
    this._drag = null
    this._pos = null
    this._raf = 0
    this._h24 = true
    this._dateEl = null
    this._digEl = null
    this._secEl = null
  }

  get visible() { return !!this.el }
  toggle() { this.visible ? this.hide() : this.show() }

  show() {
    if (this.el) { this.el.style.display = 'flex'; this._syncDigital(); return }
    this.el = document.createElement('div')
    this.el.id = 'wall-clock'
    this.el.className = 'wall-clock'
    this.el.innerHTML = `
      <div class="wc-head" data-drag>
        <span class="wc-title">${t('whiteboard.clock.title')}</span>
        <span class="wc-actions">
          <button class="wc-mini" data-fmt title="${t('whiteboard.clock.format_title')}">12/24</button>
          <button class="wc-mini" data-close title="${t('whiteboard.clock.hide_title')}">✕</button>
        </span>
      </div>
      <canvas class="wc-face" width="220" height="220"></canvas>
      <div class="wc-digital">
        <span class="wc-time" data-dig>--:--</span><span class="wc-sec" data-sec></span>
      </div>
      <div class="wc-date" data-date></div>`
    this.canvas = this.el.querySelector('.wc-face')
    this.ctx = this.canvas.getContext('2d')
    this._digEl = this.el.querySelector('[data-dig]')
    this._secEl = this.el.querySelector('[data-sec]')
    this._dateEl = this.el.querySelector('[data-date]')
    this.el.querySelector('[data-close]').onclick = () => this.hide()
    this.el.querySelector('[data-fmt]').onclick = () => { this._h24 = !this._h24; this._syncDigital() }
    this.el.querySelector('[data-drag]').addEventListener('pointerdown', (e) => this._dragStart(e))
    this.root.appendChild(this.el)
    if (this._pos) {
      this.el.style.left = this._pos.x + 'px'; this.el.style.top = this._pos.y + 'px'
      this.el.style.right = 'auto'; this.el.style.bottom = 'auto'
    }
    this._loop()
  }

  hide() {
    cancelAnimationFrame(this._raf); this._raf = 0
    if (this.el) { this.el.remove(); this.el = null }
  }

  destroy() { this.hide() }

  // ---------- render ----------
  _loop() {
    if (!this.el) return
    const now = new Date()
    this._drawFace(now)
    this._syncDigital(now)
    this._raf = requestAnimationFrame(() => this._loop())
  }

  _syncDigital(now = new Date()) {
    if (!this._digEl) return
    let h = now.getHours(), m = now.getMinutes(), s = now.getSeconds()
    const ap = !this._h24 && h >= 12 ? 'pm' : 'am'
    if (!this._h24) h = h % 12 || 12
    const hh = String(h).padStart(2, '0')
    const mm = String(m).padStart(2, '0')
    this._digEl.textContent = `${hh}:${mm}`
    this._secEl.textContent = (this._h24 ? '' : ap + ' ') + ':' + String(s).padStart(2, '0')
    if (this._dateEl) {
      this._dateEl.textContent = now.toLocaleDateString('nl-NL',
        { weekday: 'long', day: 'numeric', month: 'long' })
    }
  }

  _drawFace(d) {
    const ctx = this.ctx
    if (!ctx) return
    const w = this.canvas.width, h = this.canvas.height
    const cx = w / 2, cy = h / 2, R = w / 2 - 8
    ctx.clearRect(0, 0, w, h)

    // buitenrand: gouden bezel met dieptere
    let g = ctx.createRadialGradient(cx, cy, R * 0.82, cx, cy, R)
    g.addColorStop(0, '#3a2f14')
    g.addColorStop(0.55, '#8a6d2f')
    g.addColorStop(0.8, '#e8c96a')
    g.addColorStop(1, '#6b541f')
    ctx.beginPath(); ctx.arc(cx, cy, R, 0, TWO_PI)
    ctx.fillStyle = g; ctx.fill()

    // wijzerplaat
    const faceR = R * 0.86
    g = ctx.createRadialGradient(cx - faceR * 0.3, cy - faceR * 0.35, faceR * 0.1, cx, cy, faceR)
    g.addColorStop(0, '#232a3a')
    g.addColorStop(0.7, '#141a26')
    g.addColorStop(1, '#0b0e15')
    ctx.beginPath(); ctx.arc(cx, cy, faceR, 0, TWO_PI)
    ctx.fillStyle = g; ctx.fill()

    // guilloché-achtig: subtiele concentrische ringen
    ctx.strokeStyle = 'rgba(232,201,106,0.07)'
    ctx.lineWidth = 1
    for (let r = faceR * 0.55; r < faceR * 0.98; r += 7) {
      ctx.beginPath(); ctx.arc(cx, cy, r, 0, TWO_PI); ctx.stroke()
    }

    // minutestreepjes
    for (let i = 0; i < 60; i++) {
      const a = (i / 60) * TWO_PI - Math.PI / 2
      const big = i % 5 === 0
      const r1 = faceR * (big ? 0.78 : 0.83)
      const r2 = faceR * 0.9
      ctx.beginPath()
      ctx.moveTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1)
      ctx.lineTo(cx + Math.cos(a) * r2, cy + Math.sin(a) * r2)
      ctx.strokeStyle = big ? 'rgba(232,201,106,0.9)' : 'rgba(200,210,230,0.35)'
      ctx.lineWidth = big ? 2 : 1
      ctx.stroke()
    }

    // uur-markeringen (Romeinse tik)
    ctx.fillStyle = 'rgba(232,201,106,0.95)'
    ctx.font = `600 ${Math.round(faceR * 0.13)}px Georgia, serif`
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle'
    const ROMAN = ['XII', 'I', 'II', 'III', 'IIII', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI']
    for (let i = 0; i < 12; i++) {
      const a = (i / 12) * TWO_PI - Math.PI / 2
      const r = faceR * 0.68
      ctx.fillText(ROMAN[i], cx + Math.cos(a) * r, cy + Math.sin(a) * r + 1)
    }

    // wijzers — soepele seconden
    const ms = d.getMilliseconds()
    const sec = d.getSeconds() + ms / 1000
    const min = d.getMinutes() + sec / 60
    const hr = (d.getHours() % 12) + min / 60
    const hand = (angle, len, wdt, color, tail = 0) => {
      const a = angle * TWO_PI - Math.PI / 2
      ctx.beginPath()
      ctx.moveTo(cx - Math.cos(a) * tail, cy - Math.sin(a) * tail)
      ctx.lineTo(cx + Math.cos(a) * len, cy + Math.sin(a) * len)
      ctx.strokeStyle = color
      ctx.lineWidth = wdt
      ctx.lineCap = 'round'
      ctx.stroke()
    }
    hand(hr / 12, faceR * 0.5, 5, '#e8c96a', faceR * 0.12)
    hand(min / 60, faceR * 0.72, 3.5, '#f4e3b2', faceR * 0.12)
    // secondenwijzer: dun, rood-goud, met counterweight
    hand(sec / 60, faceR * 0.8, 1.4, '#d96a5a', faceR * 0.22)

    // middencap
    g = ctx.createRadialGradient(cx - 2, cy - 2, 1, cx, cy, 7)
    g.addColorStop(0, '#f4e3b2'); g.addColorStop(1, '#8a6d2f')
    ctx.beginPath(); ctx.arc(cx, cy, 6.5, 0, TWO_PI)
    ctx.fillStyle = g; ctx.fill()
    ctx.beginPath(); ctx.arc(cx, cy, 2.4, 0, TWO_PI)
    ctx.fillStyle = '#14100a'; ctx.fill()
  }

  // ---------- slepen ----------
  _dragStart(e) {
    if (e.button !== 0 || e.target.closest('button')) return
    const r = this.el.getBoundingClientRect()
    this._drag = { dx: e.clientX - r.left, dy: e.clientY - r.top }
    const move = (ev) => {
      if (!this._drag) return
      const x = Math.min(Math.max(0, ev.clientX - this._drag.dx), window.innerWidth - 60)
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
