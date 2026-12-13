// Rekenmachine (WP-tools) — zwevende overlay voor de les. Geen
// documentdata; knipbare expressie met %,＋,-,×,÷,(,), decimalen.
// Evaluatie via eigen shunting-yard parser (géén eval/Function) —
// invoer is per definitie begrensd tot cijfers en operatoren.
//
// Semantiek: '%' is postfixPercentage → "15%" = 0.15, dus
// "80*15%" = 12 ("15% van 80"). Cosmetisch consistent en klassikaal.

import { t } from './i18n.js'

// ---------- pure parser (getest zonder DOM) -------------------------------

function tokenize(src) {
  const tokens = []
  let i = 0
  const isDigit = (c) => c >= '0' && c <= '9'
  while (i < src.length) {
    const c = src[i]
    if (c === ' ') { i++; continue }
    if (isDigit(c) || c === '.') {
      let j = i
      while (j < src.length && (isDigit(src[j]) || src[j] === '.')) j++
      const raw = src.slice(i, j)
      const n = Number(raw)
      if (!Number.isFinite(n) || !/^\d*\.?\d+$/.test(raw)) return null
      tokens.push({ t: 'num', v: n })
      i = j; continue
    }
    if ('+-*/'.includes(c)) {
      // unair detecteren: start, na operator of na '('
      const prev = tokens[tokens.length - 1]
      const unary = !prev || prev.t === 'op' || prev.t === 'lp'
      tokens.push({ t: 'op', v: unary && c === '-' ? 'u-' : unary && c === '+' ? 'u+' : c })
      i++; continue
    }
    if (c === '%') { tokens.push({ t: 'pct' }); i++; continue }
    if (c === '(') { tokens.push({ t: 'lp' }); i++; continue }
    if (c === ')') { tokens.push({ t: 'rp' }); i++; continue }
    return null // ongeldig teken
  }
  return tokens
}

const PREC = { '%': 5, 'u-': 4, 'u+': 4, '*': 3, '/': 3, '+': 2, '-': 2 }

/** src → getal of null bij syntaxfout/leeg. Accepteert .,(),+,-,*,/,%,
 *  en unair +/- voor getallen en haakjes. */
export function calcEval(src) {
  const tokens = tokenize(String(src ?? ''))
  if (!tokens || !tokens.length) return null
  // shunting-yard → postfix
  const out = [], ops = []
  for (const tk of tokens) {
    if (tk.t === 'num') { out.push(tk.v); continue }
    if (tk.t === 'pct') { ops.push('%'); continue } // postfix, hoogste prec
    if (tk.t === 'lp') { ops.push('('); continue }
    if (tk.t === 'rp') {
      while (ops.length && ops[ops.length - 1] !== '(') out.push(ops.pop())
      if (!ops.length) return null // ')' zonder '('
      ops.pop()
      continue
    }
    // binaire/unaire operator — binaire links-associatief
    // (>=), unaire rechts-associatief (>): "100/8/2" = 6.25,
    // "--5" = 5.
    const leftAssoc = tk.v !== 'u-' && tk.v !== 'u+'
    while (ops.length) {
      const top = ops[ops.length - 1]
      if (top === '(') break
      const tp = PREC[top] ?? 0, cp = PREC[tk.v] ?? 0
      if (tp > cp || (leftAssoc && tp === cp)) out.push(ops.pop())
      else break
    }
    ops.push(tk.v)
  }
  while (ops.length) {
    const top = ops.pop()
    if (top === '(') return null
    out.push(top)
  }
  // evaluate
  const st = []
  for (const x of out) {
    if (typeof x === 'number') { st.push(x); continue }
    if (x === '%') { if (st.length < 1) return null; st.push(st.pop() / 100); continue }
    if (x === 'u-' || x === 'u+') {
      if (st.length < 1) return null
      const a = st.pop()
      st.push(x === 'u-' ? -a : a)
      continue
    }
    if (st.length < 2) return null
    const b = st.pop(), a = st.pop()
    switch (x) {
      case '+': st.push(a + b); break
      case '-': st.push(a - b); break
      case '*': st.push(a * b); break
      case '/': if (b === 0) return null; st.push(a / b); break
      default: return null
    }
  }
  if (st.length !== 1) return null
  const v = st[0]
  return Number.isFinite(v) ? v : null
}

/** Plaat-weergave: max ~10 significante tekens, komma als decimaalteken. */
export function fmtCalc(v) {
  if (v == null || !Number.isFinite(v)) return 'Fout'
  if (Math.abs(v) >= 1e12 || (v !== 0 && Math.abs(v) < 1e-9)) {
    return v.toExponential(6).replace('.', ',').replace('e', 'e')
  }
  let s = String(parseFloat(v.toPrecision(12)))
  s = s.replace('.', ',')
  return s
}

// ---------- UI --------------------------------------------------------------

const KEYS = [
  ['C', '⌫', '%', '÷'],
  ['7', '8', '9', '×'],
  ['4', '5', '6', '−'],
  ['1', '2', '3', '+'],
  ['±', '0', ',', '='],
]
const KEYVAL = { '×': '*', '÷': '/', '−': '-', ',': '.' }

export class Calculator {
  constructor({ root = document.body } = {}) {
    this.root = root
    this.el = null
    this.expr = ''
    this._drag = null
    this._pos = null
  }

  get visible() { return !!this.el }
  toggle() { this.visible ? this.hide() : this.show() }

  show() {
    if (this.el) { this.el.style.display = 'flex'; return }
    this.el = document.createElement('div')
    this.el.id = 'calc-overlay'
    this.el.className = 'calc-overlay'
    this.el.innerHTML = `
      <div class="calc-head" data-drag>
        <span class="calc-title">${t('whiteboard.calc.title')}</span>
        <span class="calc-actions">
          <button class="calc-mini" data-copy title="${t('whiteboard.calc.copy_title')}">⧉</button>
          <button class="calc-mini" data-close title="${t('whiteboard.calc.hide_title')}">✕</button>
        </span>
      </div>
      <div class="calc-display"><div class="calc-expr" data-expr></div><div class="calc-res" data-res></div></div>
      <div class="calc-keys"></div>`
    const grid = this.el.querySelector('.calc-keys')
    for (const row of KEYS) {
      for (const k of row) {
        const b = document.createElement('button')
        b.className = 'calc-key' + (k === '=' ? ' eq' : '')
        b.textContent = k
        b.dataset.k = k
        b.addEventListener('click', () => this._press(k))
        grid.appendChild(b)
      }
    }
    this.el.querySelector('[data-close]').onclick = () => this.hide()
    this.el.querySelector('[data-copy]').onclick = () => this._copy()
    this.el.querySelector('[data-drag]').addEventListener('pointerdown', (e) => this._dragStart(e))
    this.el.tabIndex = 0
    this.el.addEventListener('keydown', (e) => this._onKey(e))
    this.root.appendChild(this.el)
    if (this._pos) { this.el.style.left = this._pos.x + 'px'; this.el.style.top = this._pos.y + 'px'; this.el.style.right = 'auto'; this.el.style.bottom = 'auto' }
    this._refresh()
    setTimeout(() => this.el?.focus(), 30)
  }

  hide() {
    if (this.el) { this.el.remove(); this.el = null }
  }

  destroy() { this.hide() }

  // ---------- invoer ----------
  _press(k) {
    if (k === 'C') { this.expr = ''; this._refresh(); return }
    if (k === '⌫') { this.expr = this.expr.slice(0, -1); this._refresh(); return }
    if (k === '=') { this._equals(); return }
    if (k === '±') { this._negate(); return }
    const v = KEYVAL[k] ?? k
    // operator direct na operator/vervanging (behalve '-','(' context)
    if ('*/+-'.includes(v)) {
      const last = this.expr.slice(-1)
      if (last === '(' && v === '-') { this.expr += v; this._refresh(); return }
      if ('*/+-'.includes(last) || last === '%') {
        if (v === '-') { this.expr += v } // "5*-3" toestaan
        else this.expr = this.expr.slice(0, -1) + v
        this._refresh(); return
      }
      this.expr += v
    } else if (k === '%') {
      this.expr += '%'
    } else {
      this.expr += v
    }
    this._refresh()
  }

  _equals() {
    const v = calcEval(this.expr)
    if (v == null) { this._flashErr(); return }
    // resultaat wordt nieuwe expr (verder rekenen mogelijk)
    this.expr = String(parseFloat(v.toPrecision(12))).replace('.', ',')
    this._refresh()
  }

  _negate() {
    const v = calcEval(this.expr)
    if (v == null) return
    this.expr = String(parseFloat((-v).toPrecision(12))).replace('.', ',')
    this._refresh()
  }

  _copy() {
    const v = calcEval(this.expr)
    if (v == null) return
    const txt = String(parseFloat(v.toPrecision(12))).replace('.', ',')
    try { navigator.clipboard?.writeText(txt) } catch { /* clipboard evt. unavailable */ }
    const btn = this.el?.querySelector('[data-copy]')
    if (btn) { btn.textContent = '✓'; setTimeout(() => { btn.textContent = '⧉' }, 800) }
  }

  _flashErr() {
    const r = this.el?.querySelector('[data-res]')
    if (!r) return
    r.textContent = t('whiteboard.calc.error')
    r.classList.add('calc-err')
    setTimeout(() => r.classList.remove('calc-err'), 600)
  }

  _refresh() {
    if (!this.el) return
    const expr = this.expr.replace(/,/g, '.')
    this.el.querySelector('[data-expr]').textContent = this.expr
    const v = calcEval(expr)
    const res = this.el.querySelector('[data-res]')
    res.textContent = v == null ? '' : fmtCalc(v)
    res.classList.toggle('calc-live', v != null && this.expr !== '')
  }

  _onKey(e) {
    if (e.target.closest?.('button') || e.target.tagName === 'INPUT') return
    const k = e.key
    if (/^[0-9]$/.test(k) || k === '.') { this._press(k === '.' ? ',' : k); e.preventDefault() }
    else if (k === '+' || k === '-') { this._press(k); e.preventDefault() }
    else if (k === '*' || k === 'x' || k === 'X') { this._press('×'); e.preventDefault() }
    else if (k === '/') { e.preventDefault(); this._press('÷') }
    else if (k === '%') { this._press('%'); e.preventDefault() }
    else if (k === 'Enter' || k === '=') { e.preventDefault(); this._press('=') }
    else if (k === 'Backspace') { e.preventDefault(); this._press('⌫') }
    else if (k === 'Escape' || k === 'c' || k === 'C') { e.preventDefault(); this._press('C') }
    else if (k === 'Delete') { e.preventDefault(); this._press('C') }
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
