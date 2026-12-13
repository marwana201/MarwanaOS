// Lesklok (WP-tools) — zwevende timer/stopwatch voor de les. Overlay,
// geen documentdata: verbergen verliest de stand (bewust — de klok is
// lesmoment-gereedschap, geen lesinhoud).
//
// Twee standen:
//   up   — stopwatch (optelt)
//   down — countdown met instelbare tijd (mm:ss of uu:mm:ss)
// Einde countdown: visuele flash + korte beep (WebAudio, fail-safe).

const pad = (n) => String(n).padStart(2, '0')

/** ms → 'H:MM:SS' of 'MM:SS' (zonder leading nul bij uren=0). */
export function fmtDuration(ms) {
  const s = Math.max(0, Math.floor(ms / 1000))
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60
  return h > 0 ? `${h}:${pad(m)}:${pad(sec)}` : `${pad(m)}:${pad(sec)}`
}

/** 'mm:ss' of 'h:mm:ss' → ms; null bij ongeldige invoer. */
export function parseDuration(text) {
  const t = String(text || '').trim()
  if (!/^\d{1,3}(:\d{1,2}){1,2}$/.test(t)) return null
  const parts = t.split(':').map(Number)
  if (parts.some((n) => !Number.isFinite(n))) return null
  let ms
  if (parts.length === 2) ms = (parts[0] * 60 + parts[1]) * 1000
  else if (parts.length === 3) ms = (parts[0] * 3600 + parts[1] * 60 + parts[2]) * 1000
  else return null
  return ms > 0 ? ms : null
}

import { t } from './i18n.js'

export class LessonTimer {
  constructor({ root = document.body, boardEl = null } = {}) {
    this.root = root
    this.boardEl = boardEl // optioneel: countdown-chip op het canvas
    this.boardChip = null
    this.boardOn = false
    this.el = null
    this.mode = 'up' // 'up' | 'down'
    this.running = false
    this._base = 0        //elapsed bij laatste start/pauze
    this._startedAt = 0   //epoch ms van lopende meting
    this._duration = 5 * 60 * 1000 // countdown-doel
    this._ended = false
    this._timer = null
    this._drag = null
    this._pos = null      // {x,y} css px; null = default rechtsonder
    this._chipPos = null  // {x,y} css px binnen boardEl; null = default
  }

  get elapsed() {
    return this._base + (this.running ? Date.now() - this._startedAt : 0)
  }

  get remaining() {
    return Math.max(0, this._duration - this.elapsed)
  }

  get visible() { return !!this.el }

  toggle() { this.visible ? this.hide() : this.show() }

  show() {
    if (this.el) { this.el.style.display = 'flex'; return }
    this.el = document.createElement('div')
    this.el.id = 'lesson-timer'
    this.el.className = 'lesson-timer'
    this.el.innerHTML = `
      <div class="lt-head" data-drag>
        <span class="lt-title">${t('whiteboard.timer.title')}</span>
        <button class="lt-x" title="${t('whiteboard.timer.hide')}">✕</button>
      </div>
      <div class="lt-display" data-disp>00:00</div>
      <div class="lt-sub" data-sub></div>
      <div class="lt-controls">
        <button class="lt-btn lt-mode" data-mode title="${t('whiteboard.timer.mode_title')}">⇅</button>
        <button class="lt-btn lt-time" data-time title="${t('whiteboard.timer.set_time_title')}">🕒</button>
        <button class="lt-btn lt-reset" data-reset title="${t('whiteboard.timer.reset_title')}">↺</button>
        <button class="lt-btn lt-board" data-board title="${t('whiteboard.timer.board_title')}">▣</button>
        <button class="lt-btn lt-start primary" data-start>Start</button>
      </div>`
    this.root.appendChild(this.el)
    if (this._pos) { this.el.style.left = this._pos.x + 'px'; this.el.style.top = this._pos.y + 'px'; this.el.style.right = 'auto'; this.el.style.bottom = 'auto' }

    this.el.querySelector('[data-drag]').addEventListener('pointerdown', (e) => this._dragStart(e))
    this.el.querySelector('.lt-x').onclick = () => this.hide()
    this.el.querySelector('[data-mode]').onclick = () => this._toggleMode()
    this.el.querySelector('[data-time]').onclick = () => this._editDuration()
    this.el.querySelector('[data-reset]').onclick = () => this.reset()
    this.el.querySelector('[data-board]').onclick = () => this.toggleBoard()
    this.el.querySelector('[data-start]').onclick = () => this.toggleRun()
    this.el.tabIndex = 0
    this.el.addEventListener('keydown', (e) => this._onKey(e))
    this._tick()
    this._arm()
    if (this.boardOn) this._showBoardChip()
  }

  hide() {
    // Met de bord-chip aan blijft de klok doorlopen: de chip ís dan
    // de zichtbare timer ("nog 5 min"-signaal voor de klas). Alleen
    // zonder chip pauzeert/verbergt dit paneel de meting.
    if (!this.boardOn) this.pause()
    if (this.el) { this.el.remove(); this.el = null }
    if (!this.boardOn) this._hideBoardChip()
    clearInterval(this._timer); this._timer = null
    this._arm() // chip moet blijven tikken zonder paneel
  }

  // ---------- bord-chip: countdown direct op het canvas ----------
  // Losse overlay (geen documentdata) — voor het klassikaal "nog 5 min"-
  // signaal: pulseert onder 5:00, flits bij einde. Verbergen van de
  // timer verbergt de chip ook.
  toggleBoard() {
    this.boardOn = !this.boardOn
    if (this.boardOn) this._showBoardChip(); else this._hideBoardChip()
    this._sync()
  }

  _showBoardChip() {
    if (this.boardChip || !this.boardEl) return
    const c = document.createElement('div')
    c.className = 'lt-board-chip'
    c.textContent = '–:––'
    if (this._chipPos) {
      c.style.left = this._chipPos.x + 'px'
      c.style.top = this._chipPos.y + 'px'
      c.style.bottom = 'auto'
      c.style.transform = 'none'
    }
    this.boardEl.appendChild(c)
    this.boardChip = c
    this._bindChip(c)
  }

  _hideBoardChip() {
    if (this.boardChip) { this.boardChip.remove(); this.boardChip = null }
  }

  destroy() { this.boardOn = false; this.hide(); this._hideBoardChip() }

  // ---------- bord-chip: slepen + klik=pauze ----------
  // De chip is versleepbaar binnen het bordvlak; een klik zonder
  // Sleep start/pauzeert de meting. Positie blijft bewaard zolang
  // de app draait (chip overleeft het verbergen van het paneel).
  _bindChip(c) {
    let sx = 0, sy = 0, ox = 0, oy = 0, moved = false
    const down = (e) => {
      if (e.button !== 0) return
      const r = c.getBoundingClientRect()
      const br = this.boardEl.getBoundingClientRect()
      sx = e.clientX; sy = e.clientY
      ox = r.left - br.left; oy = r.top - br.top
      moved = false
      const move = (ev) => {
        const dx = ev.clientX - sx, dy = ev.clientY - sy
        if (!moved && Math.hypot(dx, dy) < 4) return
        moved = true
        const cw = c.offsetWidth, ch = c.offsetHeight
        const bw = br.width, bh = br.height
        const x = Math.min(Math.max(0, ox + dx), Math.max(0, bw - cw))
        const y = Math.min(Math.max(0, oy + dy), Math.max(0, bh - ch))
        this._chipPos = { x, y }
        c.style.left = x + 'px'; c.style.top = y + 'px'
        c.style.bottom = 'auto'; c.style.transform = 'none'
      }
      const up = () => {
        window.removeEventListener('pointermove', move)
        window.removeEventListener('pointerup', up)
        if (!moved) this.toggleRun() // tik = start/pauze
      }
      window.addEventListener('pointermove', move)
      window.addEventListener('pointerup', up)
      e.preventDefault()
    }
    c.addEventListener('pointerdown', down)
  }

  // -----------besturing ----------
  toggleRun() {
    if (this.running) { this.pause(); return }
    if (this._ended) this.reset()
    this.running = true
    this._startedAt = Date.now()
    this._ended = false
    this.el?.classList.remove('lt-ended')
    this._sync()
  }

  pause() {
    if (!this.running) return
    this._base = this.elapsed
    this.running = false
    this._sync()
  }

  reset() {
    this.pause()
    this._base = 0
    this._ended = false
    this.el?.classList.remove('lt-ended')
    this._sync()
  }

  setDuration(ms) {
    this._duration = Math.max(1000, Math.floor(ms))
    if (this.mode === 'down' && this.elapsed >= this._duration) { this._base = 0; this._ended = false }
    this._sync()
  }

  _toggleMode() {
    this.pause()
    this.mode = this.mode === 'up' ? 'down' : 'up'
    this.reset()
    this._sync()
  }

  _editDuration() {
    if (this.mode !== 'down') return
    const cur = Math.ceil(this.remaining / 1000)
    const h = Math.floor(cur / 3600), m = Math.floor((cur % 3600) / 60), s = cur % 60
    const def = h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`
    const v = window.prompt('Countdown-tijd (mm:ss of uu:mm:ss):', def)
    if (v == null) return
    const ms = parseDuration(v)
    if (ms == null) { window.alert('Ongeldig formaat — gebruik bijv. 5:00 of 1:30:00'); return }
    this.setDuration(ms)
  }

  // ---------- intern ----------
  _arm() {
    clearInterval(this._timer)
    this._timer = setInterval(() => this._tick(), 250)
  }

  _tick() {
    if (!this.el && !this.boardChip) {
      clearInterval(this._timer); this._timer = null
      return
    }
    if (this.mode === 'down' && !this._ended && this.remaining <= 0 && (this.running || this.elapsed >= this._duration)) {
      this._ended = true
      this.running = false
      this._base = this._duration
      this.el?.classList.add('lt-ended')
      this._beep()
    }
    if (this.el) this._sync()
    else this._syncBoardChip()
  }

  _sync() {
    if (!this.el) return
    const disp = this.el.querySelector('[data-disp]')
    const sub = this.el.querySelector('[data-sub]')
    const startBtn = this.el.querySelector('[data-start]')
    const timeBtn = this.el.querySelector('[data-time]')
    if (this.mode === 'up') {
      disp.textContent = fmtDuration(this.elapsed)
      sub.textContent = t('whiteboard.timer.stopwatch')
      timeBtn.disabled = true
    } else {
      disp.textContent = fmtDuration(this.remaining)
      sub.textContent = this._ended ? t('whiteboard.timer.times_up') : t('whiteboard.timer.countdown_label', { duration: fmtDuration(this._duration) })
      timeBtn.disabled = false
    }
    startBtn.textContent = this.running ? t('whiteboard.timer.pause') : (this._ended || this.elapsed > 0 ? t('whiteboard.timer.resume') : t('whiteboard.timer.start'))
    startBtn.classList.toggle('lt-paused', !this.running && (this.elapsed > 0 || this._ended))
    this.el.querySelector('[data-mode]').textContent = this.mode === 'up' ? '⇅' : '⇅'
    this.el.querySelector('[data-board]').classList.toggle('lt-on', this.boardOn)
    this._syncBoardChip()
  }

  _syncBoardChip() {
    const c = this.boardChip
    if (!c) return
    const ms = this.mode === 'up' ? this.elapsed : this.remaining
    c.textContent = this.mode === 'up' ? fmtDuration(ms) : t('whiteboard.timer.remaining', { duration: fmtDuration(ms) })
    const warn = this.mode === 'down' && !this._ended && this.remaining <= 5 * 60 * 1000
    c.classList.toggle('lt-warn', warn)
    c.classList.toggle('lt-end', this._ended)
  }

  _beep() {
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext
      if (!Ctx) return
      const ctx = this._actx || (this._actx = new Ctx())
      const o = ctx.createOscillator(), g = ctx.createGain()
      o.frequency.value = 880; o.type = 'sine'
      g.gain.setValueAtTime(0.15, ctx.currentTime)
      g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.6)
      o.connect(g); g.connect(ctx.destination)
      o.start(); o.stop(ctx.currentTime + 0.6)
    } catch { /* audio niet beschikbaar — visuele flash volstaat */ }
  }

  _onKey(e) {
    if (e.target !== this.el && e.target.closest?.('button')) return
    if (e.code === 'Space') { e.preventDefault(); this.toggleRun() }
    else if (e.key === 'r' || e.key === 'R') this.reset()
    else if (e.key === 'Escape') this.hide()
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
