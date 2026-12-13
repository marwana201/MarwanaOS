// Meetinstrumenten (G0-E2) — geodriehoek en passer als tijdelijk
// canvas-overlay boven het Whiteboard. Instrumenten zijn GEEN
// documentobjecten: ze leven in schermcoördinaten (px t.o.v. het
// board-element), bewegen niet mee met pan/zoom en worden nergens
// opgeslagen. Alles wat ermee getekend wordt, landt als gewoon
// Quickdraw-shape via deuninPush-overschreven store → unified history,
// opslaan, selecteren en undo/redo werken automatisch.
//
// Wiskundige helpers herleid uit MIT-bron:
//   ADIxxDEV/kopy-notes — src/lib/guide-geometry.ts
//   Copyright (c) 2026 Kopy Notes contributors — MIT License
//   (vollée vermelding: whiteboard/THIRD_PARTY.md)
//   sachinabs/geometry-editor (MIT) diende als referentie voor
//   kompas-/passer-interacties; geen code overgenomen.
//
// Coördinaten: de laag werkt in board-lokale scherm-px (y omlaag).
// Posities van instrumenten worden pas bij commit omgerekend naar
// paginacoördinaten via editor.screenToPage.

// ---------- pure helpers (getestbaar zonder DOM) ----------

/** Signed shortest rotation tussen twee hoeken — continu over ±π. */
export function angleDelta(from, to) {
  return Math.atan2(Math.sin(to - from), Math.cos(to - from))
}

/** Punten op een cirkelboog; seg per ~3° (max 240). */
export function arcPoints(center, radius, startRad, sweepRad, maxSeg = 240) {
  if (!Number.isFinite(radius) || radius <= 0 ||
      !Number.isFinite(startRad) || !Number.isFinite(sweepRad)) return []
  const count = Math.min(maxSeg, Math.max(1, Math.ceil(Math.abs(sweepRad) / (Math.PI / 60))))
  const out = []
  for (let i = 0; i <= count; i++) {
    const a = startRad + sweepRad * (i / count)
    out.push({ x: center.x + radius * Math.cos(a), y: center.y + radius * Math.sin(a) })
  }
  return out
}

/** Dichtstbijzijnde projectie van p op segment ab → {x,y,t,dist}. */
export function projectToSegment(p, a, b) {
  const dx = b.x - a.x, dy = b.y - a.y
  const len2 = dx * dx + dy * dy
  const t = len2 ? Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2)) : 0
  const x = a.x + t * dx, y = a.y + t * dy
  return { x, y, t, dist: Math.hypot(p.x - x, p.y - y) }
}

/** Afstand van p tot segment ab (borderline: tot oneindige lijn). */
export function distToSegment(p, a, b) {
  return projectToSegment(p, a, b).dist
}

// ---------- geodriehoek (isoceles rechthoekige set square) ----------
// Lokaal assenstelsel: A=(0,0) is de rechthoek, B=(size,0) rechtsonder,
// C=(0,-size) linksboven. De hypotenusa BC draagt een halve
// cirkel als protractor-schaal: middelpunt M = midden van BC
// ("Middelpunt"), middellijn = BC zelf, straal = |BC|/2.
// Punten op de boog ⇔ ingeschreven rechthoek (Thales); de schaal
// leest de hoek die uit M Viewed wordt: 0° bij B, 90° bij A,
// 180° bij C.

export const SQ_ASPECT = 1 // size = beenlengte; driehoek is 45-45-90
export const SQ_REF_PX = 300 // referentiegrootte = 30 cm
export const SQ_REF_MM = 300  // het instrument is altijd 30 cm breed

/** mm per scherm-px op de liniaalzijde. Het instrument is altijd
 * 30 cm = 300 mm; `size` px is alleen de weergavegrootte. */
export function sqMmPerPx(size) {
  return SQ_REF_MM / size
}

/** Driehoek-punten in lokale coördinaten. */
export function sqPoints(size) {
  const h = size * SQ_ASPECT
  return { a: { x: 0, y: 0 }, b: { x: size, y: 0 }, c: { x: 0, y: -h } }
}

/** Middelpunt van de protractor-boog (midden van hypotenusa). */
export function sqCenter(size) {
  const { b, c } = sqPoints(size)
  return { x: (b.x + c.x) / 2, y: (b.y + c.y) / 2 }
}

/** Straal van de protractor-boog. */
export function sqRadius(size) {
  const { b, c } = sqPoints(size)
  return Math.hypot(b.x - c.x, b.y - c.y) / 2
}

/** De drie zijkanten als segmenten in lokale coördinaten. */
export function sqEdges(size) {
  const { a, b, c } = sqPoints(size)
  return [
    { a, b },      // onderkant: liniaal
    { a, b: c },   // linkerkant
    { a: b, b: c },// hypotenusa
  ]
}

// De protractor-boog loopt taande B→C via A: parameter t∈[0,1] is
// graad/180. In schermhoek (y omlaag): B→M is +45°, doorschuiving
// +180° komt uit op C via A.
const SQ_ARC_START = Math.PI / 4 // 45°

/** Punt op de protractor-boog voor graad d∈[0,180] (lokaal). */
export function sqArcPoint(size, deg) {
  const m = sqCenter(size)
  const r = sqRadius(size)
  const a = SQ_ARC_START + (deg * Math.PI) / 180
  return { x: m.x + r * Math.cos(a), y: m.y + r * Math.sin(a) }
}

/**
 * Hoekmeting: lees de protractor-schaal voor een punt t.o.v. het
 * middelpunt M. Retourneert graden 0-180, of null als het punt
 * "achter" de middellijn ligt (buiten de boog-helft).
 * ref: 0° = richting M→B, lopend via A naar M→C.
 */
export function sqAngleAt(size, point) {
  const m = sqCenter(size)
  const { a, b, c } = sqPoints(size)
  const v = { x: point.x - m.x, y: point.y - m.y }
  const vB = { x: b.x - m.x, y: b.y - m.y }
  // gewentelde hoek van MB naar MP; 0° bij B, +180° bij C via A
  // (schermstelsel, y omlaag: de boog loopt van 45° naar 225°)
  let d = angleDelta(Math.atan2(vB.y, vB.x), Math.atan2(v.y, v.x))
  if (d < 0) d += 2 * Math.PI
  // alleen de A-zijde van de middellijn behoort tot de boog-helft
  const side = (b.x - c.x) * (a.y - c.y) - (b.y - c.y) * (a.x - c.x)
  const pside = (b.x - c.x) * (point.y - c.y) - (b.y - c.y) * (point.x - c.x)
  if (side * pside < 0) return null
  const deg = (d * 180) / Math.PI
  return deg <= 180 ? deg : null
}

/** Kompas-passertypen-configuratie (puur). */
export const COMPASS_MIN_R = 24
export const COMPASS_MAX_R = 600
export const FULL_CIRCLE_SWEEP = Math.PI * 2 - 0.35 // ~340° → cirkel

/** Snap een hoek naar 15° als die binnen tol ligt; Shift = dwing 15°. */
export function snapAngle15(deg, { tolDeg = 3, force = false } = {}) {
  const m = ((deg % 360) + 360) % 360
  if (force) return Math.round(m / 15) * 15 % 360
  const snapped = Math.round(m / 15) * 15 % 360
  const d = Math.min(Math.abs(m - snapped), 360 - Math.abs(m - snapped))
  return d <= tolDeg ? snapped : m
}

/** Liniaal-ticks voor de geodriehoek: elke 10 mm (1 cm) een streep,
 * elke 50 mm (5 cm) een lange streep mét cm-label. Retourneert
 * {xMm, kind} in mm-eenheden gemeten vanaf A→B. */
export function rulerTicks() {
  const out = []
  for (let mm = 0; mm <= 300; mm += 10) {
    out.push({ xMm: mm, kind: mm % 50 === 0 ? 'cm' : 'minor' })
  }
  return out
}

// ---------- DOM-laag ----------

const INK = '#4a7fb5'
const INK_SOFT = 'rgba(74,127,181,0.10)'
const INK_FILL = 'rgba(74,127,181,0.07)'
const GRIP_R = 11
const EDGE_TOL = 13

export class InstrumentLayer {
  /**
   * @param {HTMLElement} boardEl  container van de QD-editor
   * @param {object} hooks
   *   getEditor()  → actieve Quickdraw-Editor (of null)
   *   forward(e,t) → unsuccess doorgeleide pointer-event (QD-pad)
   *   onLine(a,b)  → commit van een lijnstuk (page-coördinaten)
   *   onStroke(pts)→ commit van een poly-lijn (page-coördinaten)
   *   onCircle(c,r)→ commit van een cirkel (page-coördinaten)
   *   onChange()   → optionele statusupdate voor de App
   */
  constructor(boardEl, hooks = {}) {
    this.boardEl = boardEl
    this.hooks = hooks
    this.canvas = document.createElement('canvas')
    this.canvas.className = 'instrument-layer'
    this.canvas.style.cssText =
      'position:absolute;inset:0;width:100%;height:100%;z-index:25;pointer-events:none;touch-action:none'
    boardEl.appendChild(this.canvas)
    this.ctx = this.canvas.getContext('2d')

    this.kind = null // 'setsquare' | 'compass' | null
    // set square (board-px): pos = punt A (rechthoek), angle = rotatie
    this.sq = { pos: { x: 0, y: 0 }, angle: 0, size: SQ_REF_PX }
    // passer (board-px): center = scharnier, radius, needle = pennenhoek
    this.cp = { center: { x: 0, y: 0 }, radius: 140, needle: -Math.PI / 2 }
    this._drag = null // {mode, ...}
    this._fwdId = null // pointerId die aan QD is doorgestuurd
    this._hover = null // {x,y} board-px voor readouts

    const local = (e) => {
      const r = boardEl.getBoundingClientRect()
      return { x: e.clientX - r.left, y: e.clientY - r.top }
    }
    this._local = local
    this.canvas.addEventListener('pointerdown', (e) => this._down(e))
    this.canvas.addEventListener('pointermove', (e) => this._move(e))
    window.addEventListener('pointerup', (e) => this._up(e))
    window.addEventListener('pointercancel', (e) => this._cancel(e))
    this.canvas.addEventListener('contextmenu', (e) => {
      if (this.active) this.hooks.forwardDom?.(e)
      else e.preventDefault()
    })
    // zoom/dubbelklik/contextmenu worden altijd doorgelaten — grepen
    // vangen alleen pointer-events, dus deze conflicteren nooit
    this.canvas.addEventListener('wheel', (e) => {
      if (this.active) { e.preventDefault(); this.hooks.forwardDom?.(e) }
    }, { passive: false })
    this.canvas.addEventListener('dblclick', (e) => {
      if (this.active) this.hooks.forwardDom?.(e)
    })
  }

  destroy() {
    this.canvas.remove()
  }

  get active() { return this.kind !== null }
  get isActive() { return this.active }

  /** Activeer (of her-activeer) een instrument; deactivateert het
   * andere. Plaaatst het instrument CENTRAAL op het board. */
  activate(kind) {
    if (kind !== 'setsquare' && kind !== 'compass') return
    this.kind = kind
    const w = this.boardEl.clientWidth || 1200
    const h = this.boardEl.clientHeight || 800
    if (kind === 'setsquare') {
      // platte kant (A→B, de liniaalrand) standaard horizontaal onder
      this.sq.angle = 0
      if (!this.sq.pos.x && !this.sq.pos.y) {
        this.sq.pos = { x: w * 0.32, y: h * 0.62 }
        this.sq.size = Math.min(SQ_REF_PX, Math.min(w, h) * 0.55)
      }
    } else {
      if (!this.cp.center.x && !this.cp.center.y) {
        this.cp.center = { x: w / 2, y: h / 2 }
        this.cp.radius = Math.min(140, Math.min(w, h) * 0.22)
        this.cp.needle = -Math.PI / 2
      }
    }
    this._show()
    this._render()
    this.hooks.onChange?.()
  }

  /** Wisselinstrument; zelfde soort = verbergen. */
  toggle(kind) {
    if (this.kind === kind) this.deactivate()
    else this.activate(kind)
  }

  deactivate() {
    this.kind = null
    this._drag = null
    this._fwdId = null
    this._hide()
    // _hide zet alleen pointer-events uit; zonder _render blijft de
    // laatste frame als "geest" op het canvas staan
    this._render()
    this.hooks.onChange?.()
  }

  /** Escape: annuleert een lopende handeling, anders verbergen. */
  escape() {
    if (this._drag) { this._drag = null; this._render(); return true }
    if (this.active) { this.deactivate(); return true }
    return false
  }

  _show() { this.canvas.style.pointerEvents = 'auto' }
  _hide() { this.canvas.style.pointerEvents = 'none'; this._hover = null }

  // ---------- coördinatentransformaties ----------

  /** lokaal (set square) → board-px */
  _sqLocal(lx, ly) {
    const { pos, angle } = this.sq
    const r = (angle * Math.PI) / 180
    const c = Math.cos(r), s = Math.sin(r)
    return { x: pos.x + lx * c - ly * s, y: pos.y + lx * s + ly * c }
  }
  /** board-px → lokaal (inverse) */
  _sqWorld(bx, by) {
    const { pos, angle } = this.sq
    const r = (-angle * Math.PI) / 180
    const c = Math.cos(r), s = Math.sin(r)
    const dx = bx - pos.x, dy = by - pos.y
    return { x: dx * c - dy * s, y: dx * s + dy * c }
  }

  // ---------- hit-testing ----------

  _gripAt(p) {
    if (!this.active) return null
    const grips = this._grips()
    for (const g of grips) {
      if (Math.hypot(p.x - g.x, p.y - g.y) <= GRIP_R + 4) return g
    }
    return null
  }

  _grips() {
    if (this.kind === 'setsquare') {
      const { size } = this.sq
      const { a, b, c } = sqPoints(size)
      const pts = { a: this._sqLocal(a.x, a.y), b: this._sqLocal(b.x, b.y), c: this._sqLocal(c.x, c.y) }
      const g = (lx, ly) => this._sqLocal(lx, ly)
      return [
        { id: 'move', x: g(size / 3, -size / 3).x, y: g(size / 3, -size / 3).y },
        { id: 'rotate', x: g(0, -size * 1.5).x, y: g(0, -size * 1.5).y },
        { id: 'resize', x: pts.b.x + (pts.b.x - pts.a.x) * 0.14, y: pts.b.y + (pts.b.y - pts.a.y) * 0.14 },
        { id: 'close', x: g(size * 0.16, -size * 0.86).x, y: g(size * 0.16, -size * 0.86).y },
      ]
    }
    // compass
    const { center, radius, needle } = this.cp
    const tip = { x: center.x + radius * Math.cos(needle), y: center.y + radius * Math.sin(needle) }
    const back = { x: center.x - radius * 0.55 * Math.cos(needle), y: center.y - radius * 0.55 * Math.sin(needle) }
    return [
      { id: 'move', x: center.x, y: center.y },
      { id: 'radius', x: tip.x, y: tip.y },
      { id: 'rotate', x: back.x, y: back.y },
      { id: 'close', x: center.x + radius * 0.3 * Math.cos(needle + 2.2), y: center.y + radius * 0.3 * Math.sin(needle + 2.2) },
    ]
  }

  /** Grijpe nabije een zijkant van de set square → {edge, t, proj}. */
  _edgeAt(p) {
    if (this.kind !== 'setsquare') return null
    const { size } = this.sq
    const edges = sqEdges(size).map(({ a, b }) => ({
      a: this._sqLocal(a.x, a.y), b: this._sqLocal(b.x, b.y),
    }))
    let best = null
    for (let i = 0; i < edges.length; i++) {
      const pr = projectToSegment(p, edges[i].a, edges[i].b)
      if (pr.dist <= EDGE_TOL && (!best || pr.dist < best.pr.dist)) best = { edge: i, pr, seg: edges[i] }
    }
    return best
  }

  /** Klik in het INTERIEUR → verplaats-greep (geen teken-actie). */
  _insideAt(p) {
    if (this.kind === 'setsquare') {
      const l = this._sqWorld(p.x, p.y)
      const s = this.sq.size
      // A(0,0) B(s,0) C(0,-s): binnen = x≥0, y≤0, x−y≤s (met marge)
      return l.x >= -3 && l.y <= 3 && l.x - l.y <= s + 3
    }
    if (this.kind === 'compass') {
      const d = Math.hypot(p.x - this.cp.center.x, p.y - this.cp.center.y)
      return d <= this.cp.radius + EDGE_TOL
    }
    return false
  }

  /** Nabij de passerboog (straalband) → sweep-start  mentioned. */
  _arcBandAt(p) {
    if (this.kind !== 'compass') return false
    const d = Math.hypot(p.x - this.cp.center.x, p.y - this.cp.center.y)
    return Math.abs(d - this.cp.radius) <= EDGE_TOL
  }

  // ---------- pointer-events ----------

  _down(e) {
    if (!this.active || e.button !== 0) return
    const p = this._local(e)
    const grip = this._gripAt(p)
    if (grip) {
      e.preventDefault(); e.stopPropagation()
      try { this.canvas.setPointerCapture(e.pointerId) } catch {}
      if (grip.id === 'close') { this.deactivate(); return }
      this._drag = {
        mode: grip.id, pointer: e.pointerId, start: p,
        pos0: { ...this.sq.pos }, angle0: this.sq.angle,
        c0: { ...this.cp.center },
      }
      if (grip.id === 'rotate' && this.kind === 'setsquare') {
        //draai-pivot = A (rechthoek); hoek t.o.v. pointer bij pointerdown
        const A = this._sqLocal(0, 0)
        this._drag.rot = {
          cx: A.x, cy: A.y,
          a0: Math.atan2(p.y - A.y, p.x - A.x),
        }
      }
      return
    }
    if (this.kind === 'setsquare') {
      const hit = this._edgeAt(p)
      if (hit) {
        e.preventDefault(); e.stopPropagation()
        try { this.canvas.setPointerCapture(e.pointerId) } catch {}
        this._drag = {
          mode: 'edge', pointer: e.pointerId, edge: hit.edge,
          a: { x: hit.pr.x, y: hit.pr.y }, b: { x: hit.pr.x, y: hit.pr.y },
        }
        return
      }
    } else if (this._arcBandAt(p)) {
      e.preventDefault(); e.stopPropagation()
      try { this.canvas.setPointerCapture(e.pointerId) } catch {}
      const c = this.cp.center
      const a0 = Math.atan2(p.y - c.y, p.x - c.x)
      this._drag = {
        mode: 'sweep', pointer: e.pointerId,
        start: a0, last: a0, amount: 0,
      }
      return
    }
    // binnen het instrumentlichaam → automatisch "selecteren" = verplaatsen
    if (this._insideAt(p)) {
      e.preventDefault(); e.stopPropagation()
      try { this.canvas.setPointerCapture(e.pointerId) } catch {}
      this._drag = {
        mode: 'move', pointer: e.pointerId, start: p,
        pos0: { ...this.sq.pos }, c0: { ...this.cp.center },
      }
      return
    }
    // geen instrument-hit →normally doorlaten naar de QD-laag
    // (instrument is transparant; potlood blijft bruikbaar)
    this._fwdId = e.pointerId
    this.hooks.forward?.(e, 'pointerdown')
  }

  _move(e) {
    const p = this._local(e)
    if (this._drag && this._drag.pointer === e.pointerId) {
      e.preventDefault()
      this._dragMove(p, e)
      this._render()
      return
    }
    if (this._fwdId === e.pointerId) { this.hooks.forward?.(e, 'pointermove'); return }
    this._hover = p
    this._render()
  }

  _dragMove(p, e) {
    const d = this._drag
    if (this.kind === 'setsquare') {
      if (d.mode === 'move') {
        this.sq.pos = { x: d.pos0.x + p.x - d.start.x, y: d.pos0.y + p.y - d.start.y }
      } else if (d.mode === 'rotate') {
        const aNow = Math.atan2(p.y - d.rot.cy, p.x - d.rot.cx)
        const raw = d.angle0 + (angleDelta(d.rot.a0, aNow) * 180) / Math.PI
        this.sq.angle = snapAngle15(raw, { force: !!e.shiftKey })
      } else if (d.mode === 'resize') {
        const l = this._sqWorld(p.x, p.y)
        const max = Math.min(this.boardEl.clientWidth || 1200, this.boardEl.clientHeight || 800) * 0.9
        this.sq.size = Math.max(140, Math.min(max, l.x))
      } else if (d.mode === 'edge') {
        const edges = sqEdges(this.sq.size).map(({ a, b }) => ({
          a: this._sqLocal(a.x, a.y), b: this._sqLocal(b.x, b.y),
        }))
        const seg = edges[d.edge]
        const pr = projectToSegment(p, seg.a, seg.b)
        d.b = { x: pr.x, y: pr.y }
      }
      return
    }
    // compass
    const c = this.cp.center
    if (d.mode === 'move') {
      this.cp.center = { x: d.c0.x + p.x - d.start.x, y: d.c0.y + p.y - d.start.y }
    } else if (d.mode === 'radius') {
      const r = Math.hypot(p.x - c.x, p.y - c.y)
      this.cp.radius = Math.max(COMPASS_MIN_R, Math.min(COMPASS_MAX_R, r))
      this.cp.needle = Math.atan2(p.y - c.y, p.x - c.x)
    } else if (d.mode === 'rotate') {
      this.cp.needle = Math.atan2(p.y - c.y, p.x - c.x)
    } else if (d.mode === 'sweep') {
      const a = Math.atan2(p.y - c.y, p.x - c.x)
      d.amount += angleDelta(d.last, a)
      d.last = a
      this.cp.needle = a
    }
  }

  _up(e) {
    if (this._fwdId === e.pointerId) {
      this._fwdId = null
      this.hooks.forward?.(e, 'pointerup')
      return
    }
    const d = this._drag
    if (!d || d.pointer !== e.pointerId) return
    this._drag = null
    try { if (this.canvas.hasPointerCapture(e.pointerId)) this.canvas.releasePointerCapture(e.pointerId) } catch {}
    this._finish(d)
    this._render()
  }

  _cancel(e) {
    if (this._fwdId === e.pointerId) { this._fwdId = null; this.hooks.forward?.(e, 'pointercancel'); return }
    if (this._drag && this._drag.pointer === e.pointerId) this._drag = null
    this._render()
  }

  _finish(d) {
    if (this.kind === 'setsquare' && d.mode === 'edge') {
      const len = Math.hypot(d.b.x - d.a.x, d.b.y - d.a.y)
      if (len > 6) {
        const ed = this.hooks.getEditor?.()
        if (ed?.screenToPage) {
          const a = ed.screenToPage(d.a.x, d.a.y)
          const b = ed.screenToPage(d.b.x, d.b.y)
          this.hooks.onLine?.(a, b)
        }
      }
      return
    }
    if (this.kind === 'compass' && d.mode === 'sweep' && Math.abs(d.amount) > 0.06) {
      const ed = this.hooks.getEditor?.()
      if (!ed?.screenToPage) return
      const cPage = ed.screenToPage(this.cp.center.x, this.cp.center.y)
      // radius in paginacoördinaten: camera-schaal is uniform
      const z = ed.camera?.z || 1
      const rPage = this.cp.radius / z
      if (Math.abs(d.amount) >= FULL_CIRCLE_SWEEP) {
        this.hooks.onCircle?.(cPage, rPage)
      } else {
        // boog start bij de pennenstand aan het begin van de sweep;
        // sweep loopt in schermrichting (y omlaag) — onScreen identiek
        const pts = arcPoints(
          { x: cPage.x, y: cPage.y }, rPage,
          d.start, d.amount,
        )
        this.hooks.onStroke?.(pts)
      }
    }
  }

  // ---------- rendering ----------

  _render() {
    const cv = this.canvas, ctx = this.ctx
    const w = cv.clientWidth || this.boardEl.clientWidth
    const h = cv.clientHeight || this.boardEl.clientHeight
    const dpr = window.devicePixelRatio || 1
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
      cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr)
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, w, h)
    if (!this.active) return
    if (this.kind === 'setsquare') this._drawSetSquare(ctx)
    else this._drawCompass(ctx)
  }

  _drawSetSquare(ctx) {
    const { pos, angle, size } = this.sq
    const { a, b, c } = sqPoints(size)
    const P = (l) => this._sqLocal(l.x, l.y)
    const A = P(a), B = P(b), C = P(c)
    // vignest
    ctx.beginPath()
    ctx.moveTo(A.x, A.y); ctx.lineTo(B.x, B.y); ctx.lineTo(C.x, C.y); ctx.closePath()
    ctx.fillStyle = INK_FILL; ctx.fill()
    ctx.strokeStyle = INK; ctx.lineWidth = 2; ctx.stroke()

    // liniaal-schaal op A→B (elke 10 mm minor, 50 mm mid, cm-labels)
    const mmPx = sqMmPerPx(size) // mm per px; px = mm / mmPx
    ctx.font = '10px system-ui, sans-serif'
    ctx.fillStyle = INK; ctx.strokeStyle = INK
    ctx.textAlign = 'center'; ctx.textBaseline = 'top'
    const ux = { x: (B.x - A.x) / size, y: (B.y - A.y) / size }
    for (const t of rulerTicks()) {
      const lx = t.xMm / mmPx
      const p0 = this._sqLocal(lx, 0)
      const len = t.kind === 'cm' ? 13 : 6
      const p1 = this._sqLocal(lx + ux.x * len, ux.y * len)
      ctx.beginPath(); ctx.moveTo(p0.x, p0.y); ctx.lineTo(p1.x, p1.y); ctx.lineWidth = t.kind === 'cm' ? 1.4 : 0.8; ctx.stroke()
      if (t.kind === 'cm' && t.xMm > 0) {
        const lp = this._sqLocal(lx, 17)
        ctx.fillText(String(t.xMm / 10), lp.x, lp.y)
      }
    }

    // protractor-boog + ticks + labels 0..180
    const mLocal = sqCenter(size), r = sqRadius(size)
    const M = this._sqLocal(mLocal.x, mLocal.y)
    ctx.beginPath()
    for (let d = 0; d <= 180; d += 2) {
      const pt = this._sqLocal(sqArcPoint(size, d).x, sqArcPoint(size, d).y)
      if (d === 0) ctx.moveTo(pt.x, pt.y); else ctx.lineTo(pt.x, pt.y)
    }
    ctx.strokeStyle = INK; ctx.globalAlpha = 0.55; ctx.lineWidth = 1; ctx.stroke(); ctx.globalAlpha = 1
    for (let d = 0; d <= 180; d += 5) {
      const major = d % 30 === 0
      const p0 = this._sqLocal(sqArcPoint(size, d).x, sqArcPoint(size, d).y)
      // tick naar binnen (richting M)
      const dx = M.x - p0.x, dy = M.y - p0.y
      const dd = Math.hypot(dx, dy) || 1
      const p1 = { x: p0.x + (dx / dd) * (major ? 12 : 7), y: p0.y + (dy / dd) * (major ? 12 : 7) }
      ctx.beginPath(); ctx.moveTo(p0.x, p0.y); ctx.lineTo(p1.x, p1.y)
      ctx.lineWidth = major ? 1.3 : 0.7; ctx.stroke()
      if (major) {
        const la = SQ_ARC_START + (d * Math.PI) / 180
        const lp = this._sqLocal(mLocal.x + (r - 26) * Math.cos(la), mLocal.y + (r - 26) * Math.sin(la))
        ctx.fillText(String(d), lp.x, lp.y)
      }
    }
    // middelpunt
    ctx.beginPath(); ctx.arc(M.x, M.y, 3, 0, Math.PI * 2); ctx.fillStyle = INK; ctx.fill()

    // live hoek-readout bij hover rond M
    if (this._hover) {
      const lw = this._sqWorld(this._hover.x, this._hover.y)
      const deg = sqAngleAt(size, lw)
      if (deg !== null) {
        ctx.font = '12px system-ui, sans-serif'
        ctx.fillStyle = INK
        ctx.fillText(`${deg.toFixed(1)}°`, this._hover.x + 12, this._hover.y - 8)
      }
    }

    // sleep-preview voor een edge-draw
    const d = this._drag
    if (d && d.mode === 'edge') {
      ctx.beginPath(); ctx.moveTo(d.a.x, d.a.y); ctx.lineTo(d.b.x, d.b.y)
      ctx.strokeStyle = '#d64545'; ctx.lineWidth = 2; ctx.setLineDash([6, 4]); ctx.stroke(); ctx.setLineDash([])
    }

    this._drawGrips(ctx, 'Geodriehoek')
  }

  /** Getaperde poot van p1 naar p2 (gevulde vierhoek). */
  /** Getaperde, licht gebogen poot: kwadratische Bézier p0→ctrl→p1
   *  met ``bow`` als ctrl-offset; dwarssectie loopt van w0 naar w1. */
  _bowLeg(ctx, p0, p1, bow, w0, w1, color, edgeColor) {
    const N = 14, left = [], right = []
    const cx = (p0.x + p1.x) / 2 + bow.x, cy = (p0.y + p1.y) / 2 + bow.y
    for (let i = 0; i <= N; i++) {
      const t = i / N, it = 1 - t
      const x = it * it * p0.x + 2 * it * t * cx + t * t * p1.x
      const y = it * it * p0.y + 2 * it * t * cy + t * t * p1.y
      const tx = 2 * it * (cx - p0.x) + 2 * t * (p1.x - cx)
      const ty = 2 * it * (cy - p0.y) + 2 * t * (p1.y - cy)
      const tl = Math.hypot(tx, ty) || 1
      const px = -ty / tl, py = tx / tl
      const w = (w0 + (w1 - w0) * t) / 2
      left.push([x + px * w, y + py * w])
      right.push([x - px * w, y - py * w])
    }
    ctx.beginPath()
    ctx.moveTo(left[0][0], left[0][1])
    for (const p of left) ctx.lineTo(p[0], p[1])
    for (let i = right.length - 1; i >= 0; i--) ctx.lineTo(right[i][0], right[i][1])
    ctx.closePath()
    if (edgeColor) { ctx.strokeStyle = edgeColor; ctx.lineWidth = 0.8; ctx.stroke() }
    ctx.fillStyle = color; ctx.fill()
  }

  _drawCompass(ctx) {
    const { center, radius, needle } = this.cp
    const dir = { x: Math.cos(needle), y: Math.sin(needle) }
    const tip = { x: center.x + radius * dir.x, y: center.y + radius * dir.y }
    // echte passer-geometrie: scharnier (pivot) zit aan de kant
    // van het naaldpunt, tegenover de potloodpunt; het naaldpunt is
    // het middelpunt van de cirkel, het potlood op straalafstand
    const legH = Math.max(34, radius * 0.42)
    // scharnier aan de KANT VAN DE NAALDPUNT (tegenover de potloodpunt),
    // zijwaarts verspringt zodat de poten een echte V vormen i.p.v.
    // twee overlappende staven op de naald-as
    const spread = legH * 0.42
    const pivot = {
      x: center.x - dir.x * legH + dir.y * spread,
      y: center.y - dir.y * legH - dir.x * spread,
    }
    const handleH = Math.max(26, legH * 0.55)

    // routecirkel (gestippeld)
    ctx.beginPath(); ctx.arc(center.x, center.y, radius, 0, Math.PI * 2)
    ctx.strokeStyle = INK; ctx.globalAlpha = 0.4; ctx.lineWidth = 1; ctx.setLineDash([5, 5]); ctx.stroke()
    ctx.setLineDash([]); ctx.globalAlpha = 1

    const STEEL = '#9aa7b4', STEEL_D = '#5d6b7a', STEEL_L = '#c3cdd8'
    const WOOD = '#e3c493', WOOD_D = '#caa06c', LEAD = '#3a3f45', DARK = '#2e3540'

    const na = Math.atan2(center.y - pivot.y, center.x - pivot.x)
    const pa = Math.atan2(tip.y - pivot.y, tip.x - pivot.x)

    // poten: naaldpoot (pivot → naaldpunt) en potloodpoot (pivot → klem)
    // beide licht naar buiten gebogen — echte passerpoten zijn geen
    // strakke staven. Bow = genormaliseerde offset × 9px, weg van
    // de andere poot.
    const bowFor = (p0, p1, other) => {
      const dx = p1.x - p0.x, dy = p1.y - p0.y, L = Math.hypot(dx, dy) || 1
      let nx = -dy / L, ny = dx / L
      const mx = (p0.x + p1.x) / 2, my = (p0.y + p1.y) / 2
      const s = (other.x - mx) * nx + (other.y - my) * ny
      if (s > 0) { nx = -nx; ny = -ny }   // normal wijst naar andere poot → omkeer
      return { x: nx * 9, y: ny * 9 }
    }
    this._bowLeg(ctx, pivot, center, bowFor(pivot, center, tip), 11, 4.5, STEEL, STEEL_D)
    this._bowLeg(ctx, pivot, tip, bowFor(pivot, tip, center), 11, 5.5, STEEL_D, DARK)

    // boog van de passer: cirkelboog om het scharnier tussen beide poten
    const arcR = Math.max(16, legH * 0.52)
    const a0 = Math.min(na, pa), a1 = Math.max(na, pa)
    ctx.beginPath(); ctx.arc(pivot.x, pivot.y, arcR, a0, a1)
    ctx.strokeStyle = DARK; ctx.lineWidth = 7; ctx.lineCap = 'round'; ctx.stroke()
    ctx.beginPath(); ctx.arc(pivot.x, pivot.y, arcR, a0, a1)
    ctx.strokeStyle = STEEL_L; ctx.lineWidth = 4.5; ctx.stroke()
    ctx.lineCap = 'butt'

    // scharnier: buitenring + binnenring + stip + schroefgleuf
    ctx.beginPath(); ctx.arc(pivot.x, pivot.y, 7.5, 0, Math.PI * 2)
    ctx.fillStyle = STEEL_D; ctx.fill()
    ctx.strokeStyle = DARK; ctx.lineWidth = 1; ctx.stroke()
    ctx.beginPath(); ctx.arc(pivot.x, pivot.y, 3.4, 0, Math.PI * 2)
    ctx.fillStyle = DARK; ctx.fill()
    ctx.beginPath(); ctx.arc(pivot.x - 1, pivot.y - 1, 1.1, 0, Math.PI * 2)
    ctx.fillStyle = 'rgba(255,255,255,0.55)'; ctx.fill()
    ctx.strokeStyle = 'rgba(0,0,0,0.35)'; ctx.lineWidth = 0.8
    ctx.beginPath(); ctx.moveTo(pivot.x - 2.4, pivot.y); ctx.lineTo(pivot.x + 2.4, pivot.y); ctx.stroke()

    // handgreep aan de andere kant van het scharnier (tegenover de
    // poten): steel capsule + knop, meegeroteerd met de passer
    const ha = Math.atan2(-dir.y, -dir.x)
    ctx.save()
    ctx.translate(pivot.x, pivot.y)
    ctx.rotate(ha)
    ctx.beginPath()
    ctx.roundRect ? ctx.roundRect(1, -6, handleH - 9, 12, 6) : ctx.rect(1, -6, handleH - 9, 12)
    ctx.fillStyle = STEEL; ctx.fill()
    ctx.strokeStyle = STEEL_D; ctx.lineWidth = 0.8; ctx.stroke()
    ctx.beginPath(); ctx.arc(handleH - 6, 0, 8.5, 0, Math.PI * 2)
    ctx.fillStyle = STEEL_D; ctx.fill()
    ctx.strokeStyle = DARK; ctx.lineWidth = 0.8; ctx.stroke()
    ctx.beginPath(); ctx.arc(handleH - 8.5, -2.5, 2.6, 0, Math.PI * 2)
    ctx.fillStyle = 'rgba(255,255,255,0.35)'; ctx.fill()
    ctx.restore()

    // naaldpunt op het cirkelmiddelpunt: stalen punt met kait
    const nl = 16
    ctx.beginPath()
    ctx.moveTo(center.x + Math.cos(na - 0.42) * nl, center.y + Math.sin(na - 0.42) * nl)
    ctx.lineTo(center.x, center.y)
    ctx.lineTo(center.x + Math.cos(na + 0.42) * nl, center.y + Math.sin(na + 0.42) * nl)
    ctx.closePath()
    ctx.fillStyle = STEEL_D; ctx.fill()
    ctx.beginPath()
    ctx.moveTo(center.x + Math.cos(na - 0.2) * 10, center.y + Math.sin(na - 0.2) * 10)
    ctx.lineTo(center.x, center.y)
    ctx.lineTo(center.x + Math.cos(na + 0.2) * 10, center.y + Math.sin(na + 0.2) * 10)
    ctx.closePath()
    ctx.fillStyle = LEAD; ctx.fill()

    // potlood: schacht + houten punt + loodaas, vastgeklemd in de poot
    const plen = 36, pw = 6.5
    const bx = tip.x - Math.cos(pa) * plen, by = tip.y - Math.sin(pa) * plen
    // klemband om de poot net vóór de potloodpunt
    const kx = tip.x - Math.cos(pa) * 7, ky = tip.y - Math.sin(pa) * 7
    ctx.save()
    ctx.translate(kx, ky); ctx.rotate(pa)
    ctx.fillStyle = STEEL_D
    ctx.fillRect(-4, -5.5, 8, 11)
    ctx.strokeStyle = DARK; ctx.lineWidth = 0.8; ctx.strokeRect(-4, -5.5, 8, 11)
    ctx.restore()
    ctx.save()
    ctx.translate(bx, by); ctx.rotate(pa)
    // schacht met subtiele shading
    ctx.fillStyle = WOOD_D
    ctx.fillRect(0, -pw / 2 - 0.8, plen - 10, pw + 1.6)
    ctx.fillStyle = WOOD
    ctx.fillRect(0, -pw / 2, plen - 10, pw)
    // houten punt
    ctx.beginPath()
    ctx.moveTo(plen - 10, -pw / 2); ctx.lineTo(plen - 3, 0); ctx.lineTo(plen - 10, pw / 2)
    ctx.closePath(); ctx.fillStyle = WOOD_D; ctx.fill()
    // loodaas
    ctx.beginPath()
    ctx.moveTo(plen - 3.4, -1.5); ctx.lineTo(plen, 0); ctx.lineTo(plen - 3.4, 1.5)
    ctx.closePath(); ctx.fillStyle = LEAD; ctx.fill()
    ctx.restore()
    // potlood-punt markeert het exacte tekenpunt
    ctx.beginPath(); ctx.arc(tip.x, tip.y, 2.4, 0, Math.PI * 2)
    ctx.fillStyle = LEAD; ctx.fill()

    // sweep-preview
    const d = this._drag
    if (d && d.mode === 'sweep') {
      const pts = arcPoints({ x: center.x, y: center.y }, radius, d.start, d.amount)
      if (pts.length > 1) {
        ctx.beginPath(); ctx.moveTo(pts[0].x, pts[0].y)
        for (const p of pts) ctx.lineTo(p.x, p.y)
        ctx.strokeStyle = '#d64545'; ctx.lineWidth = 2; ctx.stroke()
      }
    }
    // radius-label
    ctx.font = '11px system-ui, sans-serif'; ctx.fillStyle = INK; ctx.textAlign = 'center'
    const mid = { x: center.x + radius * 0.55 * dir.x, y: center.y + radius * 0.55 * dir.y }
    ctx.fillText(`r = ${Math.round(radius)} px`, mid.x, mid.y - 8)
    this._drawGrips(ctx, 'Passer')
  }

  _drawGrips(ctx, label) {
    const grips = this._grips()
    for (const g of grips) {
      ctx.beginPath(); ctx.arc(g.x, g.y, GRIP_R, 0, Math.PI * 2)
      ctx.fillStyle = 'rgba(255,255,255,0.85)'; ctx.fill()
      ctx.strokeStyle = g.id === 'close' ? '#b3402e' : INK; ctx.lineWidth = 1.4; ctx.stroke()
      ctx.fillStyle = g.id === 'close' ? '#b3402e' : INK
      ctx.font = '11px system-ui, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'
      const glyph = { move: '✥', rotate: '↻', resize: '⤡', radius: '◉', close: '✕' }[g.id] || '•'
      ctx.fillText(glyph, g.x, g.y + 0.5)
    }
    // badge met instrumentnaam + hoek/straal
    ctx.font = '11px system-ui, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic'
    ctx.fillStyle = INK
    if (this.kind === 'setsquare') {
      ctx.fillText(`${label} · ${Math.round(this.sq.angle)}°`, this.sq.pos.x + this.sq.size / 2, this.sq.pos.y + 18)
    } else {
      const deg = Math.round(((this.cp.needle * 180) / Math.PI % 360 + 360) % 360)
      ctx.fillText(`${label} · r ${Math.round(this.cp.radius)} · ${deg}°`, this.cp.center.x, this.cp.center.y + this.cp.radius + 20)
    }
  }
}
