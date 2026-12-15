// Canvas adapter for AnimationRuntime states. Uses math coordinates when cfg exists.
import { mathToPage } from './transform.js'
import { renderAdvanced2D } from './advanced2dRenderer.js'

const color = (e) => e.style?.color || (e.highlighted ? '#60a5fa' : '#dbeafe')
const pos = (p, cfg) => cfg ? mathToPage(p.x, p.y, cfg) : p
const TEXT_TYPES = new Set(['label', 'formula'])
const isText = (e) => TEXT_TYPES.has(e.type) && (e.text || e.text_key || e.expression)
export class CanvasAnimationRenderer {
  render (ctx, state, { cam = { x: 0, y: 0, z: 1 }, dpr = 1, cfg = null } = {}) {
    const z = cam.z * dpr; const screen = (p) => { const q = pos(p, cfg); return { x: (q.x + cam.x) * z, y: (q.y + cam.y) * z } }
    ctx.save(); ctx.lineCap = 'round'; ctx.lineJoin = 'round'
    // WP-13/14: twee passes — eerst alle geometrie, dan tekst met
    // layout (canvas-bounds, overlap-vrij, geometrie-bewust,
    // deterministisch).
    const pendingText = []
    for (const e of state.entities.values()) {
      if (e.visible === false) continue
      const c = color(e); ctx.strokeStyle = c; ctx.fillStyle = c; ctx.lineWidth = (e.style?.lineWidth || 2) * dpr
      const pts = (e.points || (e.position ? [e.position] : [])).map((p) => screen(p))
      if (isText(e)) { pendingText.push({ e, pts, c }); continue }
      if (renderAdvanced2D(ctx, e, { dpr, screen })) continue
      if (e.type === 'point' && pts[0]) { ctx.beginPath(); ctx.arc(pts[0].x, pts[0].y, 4 * dpr, 0, Math.PI * 2); ctx.fill() }
      else if (['segment', 'line', 'vector', 'arrow'].includes(e.type) && pts.length >= 2) { ctx.beginPath(); ctx.moveTo(pts[0].x, pts[0].y); ctx.lineTo(pts[1].x, pts[1].y); ctx.stroke() }
      else if (e.type === 'circle' && pts[0] && finite(e.radius)) { ctx.beginPath(); ctx.arc(pts[0].x, pts[0].y, e.radius * z, 0, Math.PI * 2); ctx.stroke() }
      else if (['polygon', 'area', 'surface', 'plane'].includes(e.type) && pts.length >= 3) { ctx.beginPath(); ctx.moveTo(pts[0].x, pts[0].y); for (const p of pts.slice(1)) ctx.lineTo(p.x, p.y); ctx.closePath(); ctx.globalAlpha = .18; ctx.fill(); ctx.globalAlpha = 1; ctx.stroke() }
      else if (['curve', 'histogram', 'distribution', 'solid', 'axes'].includes(e.type)) { const p = pts[0] || { x: 12, y: 20 }; const px = Math.max(11, Math.min(30, 1.4 * z * 0.85)); drawLabel(ctx, e.expression || e.type, { ax: p.x, ay: p.y, align: 'left' }, px, dpr, c) }
    }
    this._drawTextBlock(ctx, pendingText, z, dpr)
    ctx.restore()
  }

  // --- WP-14: intelligent label layout -----------------------------
  // én geometrie-laag, dan tekst. Kandidaten: vorige frame-positie
  // (stabiliteit), lokale offset-varianten en een ring rond de
  // anker. Scores: binnen canvas > geen label-overlap > lage
  // geometrie-dekking (echte pixels via ink-bitmap) > kleine
  // verplaatsing > vorige-positie-bonus.
  _ensureInk (ctx, W, H) {
    const S = 4
    if (!this._ink || this._ink.w !== Math.ceil(W / S)
        || this._ink.h !== Math.ceil(H / S)) {
      const c = (typeof document !== 'undefined'
        ? document.createElement('canvas') : null)
      if (!c) { this._ink = null; return null }
      c.width = Math.ceil(W / S); c.height = Math.ceil(H / S)
      this._ink = { c, x: c.getContext('2d'), S,
        w: c.width, h: c.height }
    }
    return this._ink
  }

  // fraction 'ink' (alpha>100 — vullagen met alpha .18 tellen
  // niet mee als "te bedekken" geometrie) onder een scherm-box;
  // ink-bitmap is
  // éénmaal per frame uit de hoofdcanvas opgebouwd (na geometrie,
  // vóór tekst).
  _inkCoverage (box, ink) {
    if (!ink || !ink.data) return 0
    const { data, w: iw, h: ih, S } = ink
    const x0 = Math.max(0, Math.floor(box.x0 / S))
    const y0 = Math.max(0, Math.floor(box.y0 / S))
    const x1 = Math.min(iw, Math.ceil(box.x1 / S))
    const y1 = Math.min(ih, Math.ceil(box.y1 / S))
    if (x1 <= x0 || y1 <= y0) return 0
    let hit = 0, tot = 0
    for (let y = y0; y < y1; y += 1) {
      for (let x = x0; x < x1; x += 1) {
        tot++
        if (data[(y * iw + x) * 4 + 3] > 100) hit++
      }
    }
    return tot ? hit / tot : 0
  }

  _drawTextBlock (ctx, items, z, dpr) {
    const W = ctx.canvas ? ctx.canvas.width : 800 * dpr
    const H = ctx.canvas ? ctx.canvas.height : 480 * dpr
    const margin = 4 * dpr
    const placed = []
    const layout = []
    if (!this._prevLabels) this._prevLabels = new Map()
    const nextPrev = new Map()
    // ink-bitmap van de geometrie-laag (canvas → klein offscreen)
    let ink = this._ensureInk(ctx, W, H)
    if (ink && ink.x && ctx.canvas) {
      ink.x.clearRect(0, 0, ink.w, ink.h)
      try {
        ink.x.drawImage(ctx.canvas, 0, 0, ink.w, ink.h)
        ink.data = ink.x.getImageData(0, 0, ink.w, ink.h).data
      } catch { ink.data = null }
    } else ink = null

    for (const { e, pts, c } of items) {
      const anchor = pts[0] || { x: 12 * dpr, y: 20 * dpr }
      const text = e.text || e.text_key || e.expression
      const px = Math.max(11, Math.min(30, 1.4 * z))
      ctx.save()
      ctx.font = `${px}px ${LABEL_FONT}`
      const m = ctx.measureText ? ctx.measureText(text) : null
      const tw = m ? m.width : text.length * px * 0.55
      const th = px * 1.25
      ctx.restore()
      // bbox t.o.v. tekstAnchor (left,baseline):
      // x∈[ax, ax+tw], y∈[ay-th*0.8, ay+th*0.25]
      const box = (ax, ay, align) => {
        const x0 = align === 'right' ? ax - tw
          : align === 'center' ? ax - tw / 2 : ax
        return { x0, y0: ay - th * 0.8, x1: x0 + tw,
                 y1: ay + th * 0.25, ax, ay, align }
      }
      const inside = (b) => b.x0 >= margin && b.y0 >= margin
        && b.x1 <= W - margin && b.y1 <= H - margin
      const overlaps = (b) => placed.some((p) =>
        b.x0 < p.x1 + 2 * dpr && b.x1 > p.x0 - 2 * dpr
        && b.y0 < p.y1 + 2 * dpr && b.y1 > p.y0 - 2 * dpr)
      // clamp naar canvas — nosegraaf fouten tellen niet:
      // kandidaten worden op hun GECLAMPEDE box gescoord
      const clampAnchor = (ax, ay, align) => {
        const padL = align === 'right' ? tw
          : align === 'center' ? tw / 2 : 0
        const padR = align === 'left' ? tw
          : align === 'center' ? tw / 2 : 0
        const cx = Math.min(Math.max(ax, margin + padL),
          Math.max(margin + padL, W - margin - padR))
        const ayMin = margin + th * 0.8
        const ayMax = Math.max(ayMin, H - margin - th * 0.25)
        return { ax: cx, ay: Math.min(Math.max(ay, ayMin), ayMax) }
      }
      const fit = (ax, ay, align) => {
        const q = clampAnchor(ax, ay, align)
        return box(q.ax, q.ay, align)
      }

      // --- kandidaten -------------------------------------------
      // {dx,dy,align} t.o.v. anker. Vorige frame-offset eerst
      // (stabiliteit), dan lokale varianten, dan een ring.
      const cands = []
      const prev = this._prevLabels.get(e.id)
      if (prev) cands.push(prev)
      const LOCAL = [
        [0, 0, 'left'], [-tw, 0, 'right'],
        [0, -th - 4 * dpr, 'left'], [-tw / 2, -th - 4 * dpr, 'center'],
        [-tw / 2, 0, 'center'], [0, th + 5 * dpr, 'left'],
        [-tw, -th - 4 * dpr, 'right'], [-tw / 2, th + 5 * dpr, 'center'],
        [tw * 0.4, -th - 4 * dpr, 'left'],
      ]
      for (const l of LOCAL) cands.push({ dx: l[0], dy: l[1], align: l[2] })
      // ring rond de anker — dynamische straal obv. tekstmaat;
      // grote stralen bereiken de "stille zones" (onder-/bovenrand)
      // wanneer de directe omgeving vol is
      const gap = th + 9 * dpr
      for (const r of [gap, gap * 1.8, gap * 2.7, gap * 3.6,
                       gap * 5, gap * 6.5, gap * 8, gap * 10,
                       gap * 12]) {
        for (let i = 0; i < 12; i++) {
          const a = i * Math.PI / 6
          cands.push({ dx: Math.cos(a) * r, dy: Math.sin(a) * r,
                       align: 'left' })
        }
      }
      //rugsteun: idem op 'right'-uitlijning voor de dichstbijzijnde
      // ring — alleen voor de kleinste straal om het aantal
      // kandidaten beheersbaar te houden
      for (let i = 0; i < 12; i++) {
        const a = i * Math.PI / 6
        cands.push({ dx: Math.cos(a) * gap - tw, dy: Math.sin(a) * gap,
                     align: 'right' })
      }

      // pre-score: bounds + label-overlap + afstand (goedkoop)
      const pre = []
      for (const cd of cands) {
        const b = fit(anchor.x + cd.dx, anchor.y + cd.dy, cd.align)
        const inb = inside(b) ? 0 : 1
        const ov = overlaps(b) ? 1 : 0
        const dist = Math.abs(cd.dx) + Math.abs(cd.dy)
        pre.push({ cd, b, inb, ov, dist })
      }
      pre.sort((p, q) =>
        (p.inb * 1e6 + p.ov * 1e4 + p.dist)
        - (q.inb * 1e6 + q.ov * 1e4 + q.dist))
      // top-k Candidatescoverage-meting (echte pixels)
      const TOP = Math.min(20, pre.length)
      let best = null, bestScore = Infinity
      for (let i = 0; i < TOP; i++) {
        const { cd, b, inb, ov, dist } = pre[i]
        const cover = this._inkCoverage(b, ink)
        const isPrev = prev && cd.dx === prev.dx && cd.dy === prev.dy
          && cd.align === prev.align
        const score = inb * 1e6 + ov * 1e4 + cover * 4000 + dist
          - (isPrev ? 250 : 0)
        if (score < bestScore) {
          bestScore = score
          best = { b, cd, cover, dist }
        }
      }
      if (!best) best = { b: box(anchor.x, anchor.y, 'left'),
                         cd: { dx: 0, dy: 0, align: 'left' },
                         cover: 1, dist: 0 }
      // noodgeval: clamp in canvas, box hermeten
      const bb = best.b
      const padL = bb.align === 'right' ? tw
        : bb.align === 'center' ? tw / 2 : 0
      const padR = bb.align === 'left' ? tw
        : bb.align === 'center' ? tw / 2 : 0
      const cx = Math.min(Math.max(bb.ax, margin + padL),
                          Math.max(margin + padL, W - margin - padR))
      const ayMin = margin + th * 0.8
      const ayMax = Math.max(ayMin, H - margin - th * 0.25)
      const cy = Math.min(Math.max(bb.ay, ayMin), ayMax)
      const finalBox = box(cx, cy, bb.align)
      drawLabel(ctx, text, finalBox, px, dpr, c)
      placed.push(finalBox)
      nextPrev.set(e.id, { dx: cx - anchor.x, dy: cy - anchor.y,
                           align: bb.align })
      layout.push({ text: String(text).slice(0, 60),
        x0: finalBox.x0, y0: finalBox.y0, x1: finalBox.x1,
        y1: finalBox.y1, cover: Math.round(best.cover * 100) / 100,
        moved: (cx !== bb.ax || cy !== bb.ay) ? 1 : 0 })
    }
    this._prevLabels = nextPrev
    // QA/diagnostiek: de uiteindelijke label-layout van deze frame
    this.lastLayout = { w: W, h: H, boxes: layout }
  }
}
const finite = (n) => typeof n === 'number' && Number.isFinite(n)
// Tekst schaalt mee met de camera-zoom (was constant 14px -> te klein
// ten opzichte van de geometrie) en krijgt een subtiele halo zodat
// labels leesbaar blijven over lijnen en vlakken.
const LABEL_FONT = '"Segoe UI", system-ui, -apple-system, sans-serif'
function drawLabel (ctx, text, box, px, dpr, color) {
  ctx.save()
  ctx.font = `${px}px ${LABEL_FONT}`
  ctx.textAlign = box.align || 'left'
  ctx.textBaseline = 'alphabetic'
  // halo: darken door een breder stroke in de achtergrondkleur
  ctx.lineJoin = 'round'
  if (typeof ctx.strokeText === 'function') {
    ctx.strokeStyle = 'rgba(6, 12, 24, 0.85)'
    ctx.lineWidth = Math.max(2, px * 0.18)
    ctx.strokeText(text, box.ax, box.ay)
  }
  ctx.fillStyle = color
  ctx.fillText(text, box.ax, box.ay)
  ctx.restore()
}
