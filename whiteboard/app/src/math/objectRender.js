// Scene-renderer voor wiskundige objecten — zelfde device-px contract als
// renderMathLayer: schermpositie = (pagina + camera) * zoom * dpr.
// Objecten leven in wiskundecoördinaten → mathToPage → dev-px.
// Werkt voor hoofdcanvas, thumbnails én export (via _drawGrid-hook).

import { FONTS } from '../../../quickdraw/packages/core/src/index.js'
import { mathToPage, mathViewportBounds } from './transform.js'
import { angleDegrees } from './objects.js'
import { GEO_STATUS } from './solve.js'
import { compileFunc } from './func.js'
import { formulaLayerFor } from './formula.js'
import { renderAnimationObject } from './animationObject.js'

const INK = '#e8e6df'

export function renderMathObjects(ctx, cam, W, H, dpr, cfg, objects, theme) {
  if (!Array.isArray(objects) || !objects.length || !(cam.z > 0)) return
  const z = cam.z * dpr
  const devX = (p) => (p + cam.x) * z
  const devY = (p) => (p + cam.y) * z
  const m2d = (mx, my) => { const p = mathToPage(mx, my, cfg); return [devX(p.x), devY(p.y)] }
  const ink = INK
  const axisInk = theme?.colors?.black?.stroke || ink

  // zichtbare math-bounds (voor clipping van lines/rays/functions)
  const pMinX = -cam.x, pMaxX = W / z - cam.x
  const pMinY = -cam.y, pMaxY = H / z - cam.y
  const mb = mathViewportBounds(pMinX, pMinY, pMaxX, pMaxY, cfg)

  ctx.save()
  ctx.lineWidth = 1.6 * dpr
  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'
  const stroke = (color) => { ctx.strokeStyle = color || axisInk }
  const fill = (color) => { ctx.fillStyle = color || axisInk }

  for (const o of objects) {
    if (o.visible === false) continue
    // locked: blijft zichtbaar (selecteerbaar via overlay), maar met
    // eigen visuele markering — vergrendeld ≠ onzichtbaar
    const locked = !!o.locked
    // G0-D1: ongeldige constructies (missing-parent, degenerate,
    // cyclic, blocked, …) blijven op hun laatste positie zichtbaar
    // maar gedimd + gestippeld — geen stale geometrie als "echt".
    // geoStatus bestaat alleen op anchored objecten; valide
    // constructies en gewone objecten renderen ongewijzigd.
    const geoBad = !!o.props?.geoStatus && o.props.geoStatus !== GEO_STATUS.VALID
    if (locked || geoBad) {
      ctx.save()
      ctx.globalAlpha = geoBad ? 0.4 : 0.55
      ctx.setLineDash([4 * dpr, 3 * dpr])
    }
    const col = o.color || null
    try {
      switch (o.type) {
        case 'animation':
          renderAnimationObject(ctx, cam, dpr, cfg, o)
          break
        case 'point':
        case 'coordinatenpunt': {
          const [x, y] = m2d(o.pts[0].x, o.pts[0].y)
          fill(col); ctx.beginPath(); ctx.arc(x, y, 3.2 * dpr, 0, Math.PI * 2); ctx.fill()
          if (o.label) {
            ctx.font = `${11 * dpr}px ${FONTS.sans}`
            ctx.fillText(o.label, x + 7 * dpr, y - 7 * dpr)
          }
          break
        }
        case 'midpoint':
        case 'lineIntersection':
        case 'perpFoot':
        case 'lineCircleIntersection':
        case 'centroid':     // G0-D7: idem open-ring-punt
        case 'incenter':
        case 'circumcenter': {
          // afhankelijk punt (middelpunt, snijpunt, voetpunt):
          // open ring i.p.v. volle stip — direct onderscheidbaar
          // van vrije punten
          const [x, y] = m2d(o.pts[0].x, o.pts[0].y)
          stroke(col); ctx.lineWidth = 1.8 * dpr
          ctx.beginPath(); ctx.arc(x, y, 4.5 * dpr, 0, Math.PI * 2); ctx.stroke()
          fill(col); ctx.beginPath(); ctx.arc(x, y, 1.6 * dpr, 0, Math.PI * 2); ctx.fill()
          ctx.lineWidth = 1.6 * dpr
          if (o.label) {
            ctx.font = `${11 * dpr}px ${FONTS.sans}`
            ctx.fillText(o.label, x + 8 * dpr, y - 8 * dpr)
          }
          break
        }
        case 'perpBisector':
        case 'parLine':
        case 'perpLine':
        case 'angleBisector':
        case 'lineThrough': // G0-D5: zelfde oneindige-lijn-render
        case 'tangentAt':    // G0-D6: idem
        case 'tangentFromPoint': {
          // oneindige constructielijn: pts zijn representatief —
          // de renderer clipt op de viewport (zelfde als 'line')
          if (!o.pts[0] || !o.pts[1]) break
          const clip = clipInfinite(o.pts[0], o.pts[1], false, mb, cfg)
          if (!clip) break
          const [x1, y1] = m2d(clip[0].x, clip[0].y)
          const [x2, y2] = m2d(clip[1].x, clip[1].y)
          stroke(col); ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke()
          break
        }
        case 'segment':
        case 'vector':
        case 'vectorOrigin': {
          const [x1, y1] = m2d(o.pts[0].x, o.pts[0].y)
          const [x2, y2] = m2d(o.pts[1].x, o.pts[1].y)
          stroke(col); ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke()
          if (o.type !== 'segment') arrowHead(ctx, x1, y1, x2, y2, 8 * dpr)
          labelAt(ctx, o, (x1 + x2) / 2, (y1 + y2) / 2, dpr, FONTS)
          break
        }
        case 'line':
        case 'ray': {
          const clip = clipInfinite(o.pts[0], o.pts[1], o.type === 'ray', mb, cfg)
          if (!clip) break
          const [x1, y1] = m2d(clip[0].x, clip[0].y)
          const [x2, y2] = m2d(clip[1].x, clip[1].y)
          stroke(col); ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke()
          if (o.type === 'ray') arrowHead(ctx, x1, y1, x2, y2, 8 * dpr)
          break
        }
        case 'circle':
        case 'circle3pts': { // G0-D5: identieke cirkel-render
          // guard: bij DEGENERATE-bij-creatie kan pts=[] zijn
          if (!o.pts[0] || !o.pts[1]) break
          const [cx, cy] = m2d(o.pts[0].x, o.pts[0].y)
          // straal in math-eenheden → anisotrope ellipse in dev-px
          const rx = Math.abs(o.props.r * cfg.scale.x * z)
          const ry = Math.abs(o.props.r * cfg.scale.y * z)
          if (rx < 0.5 || ry < 0.5) break
          stroke(col); ctx.beginPath(); ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2); ctx.stroke()
          // middelpunt-markering
          fill(col); ctx.beginPath(); ctx.arc(cx, cy, 2.4 * dpr, 0, Math.PI * 2); ctx.fill()
          ctx.font = `${11 * dpr}px ${FONTS.sans}`
          ctx.fillText(`r=${fmt(o.props.r)}`, cx + rx * 0.7, cy - ry * 0.7)
          break
        }
        case 'triangle':
        case 'polygon': {
          if (o.pts.length < 3) break
          stroke(col); ctx.beginPath()
          o.pts.forEach((p, i) => {
            const [x, y] = m2d(p.x, p.y)
            i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)
          })
          ctx.closePath(); ctx.stroke()
          break
        }
        case 'angle': {
          const [vx, vy] = m2d(o.pts[0].x, o.pts[0].y)
          // twee halve lijnen vanaf vertex through p1/p2, geclipt
          for (const pi of [1, 2]) {
            const clip = clipInfinite(o.pts[0], o.pts[pi], true, mb, cfg)
            if (!clip) continue
            const [x1, y1] = m2d(clip[0].x, clip[0].y)
            const [x2, y2] = m2d(clip[1].x, clip[1].y)
            stroke(col); ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke()
          }
          // boog + label
          const a1 = Math.atan2(m2d(o.pts[1].x, o.pts[1].y)[1] - vy, m2d(o.pts[1].x, o.pts[1].y)[0] - vx)
          const a2 = Math.atan2(m2d(o.pts[2].x, o.pts[2].y)[1] - vy, m2d(o.pts[2].x, o.pts[2].y)[0] - vx)
          const r = 26 * dpr
          ctx.strokeStyle = col || axisInk
          ctx.beginPath(); ctx.arc(vx, vy, r, a1, a2, false); ctx.stroke()
          const mid = (a1 + a2) / 2
          ctx.font = `${11 * dpr}px ${FONTS.sans}`
          ctx.fillStyle = col || axisInk
          ctx.fillText(`${fmt(angleDegrees(o.pts[0], o.pts[1], o.pts[2]))}°`, vx + Math.cos(mid) * (r + 12 * dpr), vy + Math.sin(mid) * (r + 12 * dpr))
          break
        }
        case 'function': {
          // compileFunc is de enige bron: expr-parser + anker-offset
          // (pts[0]: y = fn(x - ox) + oy; legacy pts=[] → offset 0)
          const c = compileFunc(o)
          if (!c) break
          // sample over zichtbare math-x-range
          const n = Math.max(60, Math.floor(W / (3 * dpr)))
          const dx = (mb.maxX - mb.minX) / n
          ctx.strokeStyle = col || axisInk
          ctx.beginPath()
          let pen = false, prevY = null
          for (let i = 0; i <= n; i++) {
            const x = mb.minX + i * dx
            const y = c.y(x)
            if (!Number.isFinite(y) || Math.abs(y) > Math.abs(mb.maxY) * 4 + 100) { pen = false; continue }
            const [sx, sy] = m2d(x, y)
            // asymptoot-sprong detectie
            if (pen && prevY !== null && Math.abs(sy - prevY) > H * 0.6) pen = false
            if (pen) ctx.lineTo(sx, sy); else ctx.moveTo(sx, sy)
            pen = true; prevY = sy
          }
          ctx.stroke()
          break
        }
        case 'expressie': {
          if (!o.props.text || !o.pts[0]) break
          const [x, y] = m2d(o.pts[0].x, o.pts[0].y)
          ctx.font = `italic ${13 * dpr}px ${FONTS.serif || FONTS.sans}`
          ctx.fillStyle = col || axisInk
          ctx.textAlign = 'left'; ctx.textBaseline = 'middle'
          ctx.fillText(o.props.text, x, y)
          ctx.textAlign = 'left'
          break
        }
        case 'formule': {
          // rendercache uit IndexedDB; mist hij, dan placeholder.
          // Data (mathjson/latex) is de bron van waarheid — cache is
          // vervangbaar en wordt async hersteld via ensureFormulaImage.
          const lay = formulaLayerFor(o)
          if (lay?.img && o.pts[0]) {
            const c = mathToPage(o.pts[0].x, o.pts[0].y, cfg)
            const cx = devX(c.x), cy = devY(c.y)
            const wpx = Math.max(2, o.props.w * cfg.scale.x * z)
            const hpx = Math.max(2, o.props.h * cfg.scale.y * z)
            ctx.imageSmoothingEnabled = true
            ctx.imageSmoothingQuality = 'high'
            ctx.drawImage(lay.img, cx - wpx / 2, cy - hpx / 2, wpx, hpx)
            ctx.imageSmoothingQuality = 'low'
          } else if (o.pts[0]) {
            // cache nog niet geladen: subtiele placeholder
            const c = mathToPage(o.pts[0].x, o.pts[0].y, cfg)
            const cx = devX(c.x), cy = devY(c.y)
            const wpx = Math.max(2, o.props.w * cfg.scale.x * z)
            const hpx = Math.max(2, o.props.h * cfg.scale.y * z)
            ctx.save()
            ctx.setLineDash([4 * dpr, 3 * dpr])
            ctx.strokeStyle = 'rgba(160,170,190,.5)'
            ctx.lineWidth = 1 * dpr
            ctx.strokeRect(cx - wpx / 2, cy - hpx / 2, wpx, hpx)
            ctx.setLineDash([])
            ctx.font = `${11 * dpr}px ${FONTS.sans}`
            ctx.fillStyle = 'rgba(160,170,190,.6)'
            ctx.textAlign = 'center'; ctx.textBaseline = 'middle'
            ctx.fillText('fx', cx, cy)
            ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'
            ctx.restore()
          }
          break
        }
        case 'numberline': {
          const { min, max, step } = o.props
          const y = o.pts[0] ? o.pts[0].y : 0
          // horizontale lijn over viewport, ticks+labels
          const [x1] = m2d(mb.minX, y), [, y1] = m2d(0, y)
          const [x2] = m2d(mb.maxX, y)
          stroke(col); ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y1); ctx.stroke()
          arrowHead(ctx, x1, y1, x2, y1, 8 * dpr)
          const stepPx = step * cfg.scale.x * z
          if (stepPx >= 14 * dpr) {
            ctx.font = `${10 * dpr}px ${FONTS.sans}`
            ctx.fillStyle = col || axisInk
            ctx.textAlign = 'center'; ctx.textBaseline = 'top'
            const k0 = Math.ceil(min / step), k1 = Math.floor(max / step)
            for (let k = k0; k <= k1; k++) {
              const [tx] = m2d(k * step, y)
              if (tx < 0 || tx > W) continue
              ctx.beginPath(); ctx.moveTo(tx, y1 - 4 * dpr); ctx.lineTo(tx, y1 + 4 * dpr); ctx.stroke()
              if (k !== 0) ctx.fillText(String(k * step), tx, y1 + 7 * dpr)
            }
            ctx.textAlign = 'left'
          }
          break
        }
      }
    } catch (e) { /* kapot object → sla over, niet de hele laag */ }
    // optionele live meetwaarden (per object aan te zetten via
    // eigenschappenpaneel → "Meetwaarden tonen"); subtiel, ééndelig
    if (o.props?.showMeasures) {
      try { drawObjectMeasures(ctx, o, m2d, dpr, FONTS, col || axisInk) } catch (e) { /* label-fout negeren */ }
    }
    if (locked || geoBad) ctx.restore()
  }
  ctx.restore()
}

// Subtiele meetwaarde-labels: alleen objecten met props.showMeasures.
// Gepositioneerd op obviously-natuurlijke ankers (midden van segment,
// centroid van polygonen) — geen allocaties in het renderpad.
function drawObjectMeasures(ctx, o, m2d, dpr, FONTS, ink) {
  const p = o.props || {}
  const f = (v) => String(Math.round(v * 100) / 100)
  const label = (x, y, s) => {
    ctx.font = `${10 * dpr}px ${FONTS.sans}`
    ctx.fillStyle = ink
    ctx.textAlign = 'center'; ctx.textBaseline = 'bottom'
    ctx.fillText(s, x, y - 7 * dpr)
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'
  }
  const mid = (a, b) => {
    const A = m2d(a.x, a.y), B = m2d(b.x, b.y)
    return [(A[0] + B[0]) / 2, (A[1] + B[1]) / 2]
  }
  const centroid = (pts) => {
    let x = 0, y = 0
    for (const q of pts) { x += q.x; y += q.y }
    return { x: x / pts.length, y: y / pts.length }
  }
  switch (o.type) {
    case 'segment':
    case 'vector':
    case 'vectorOrigin': {
      const L = o.type === 'segment' ? p.length : p.len
      if (!o.pts[1] || !Number.isFinite(L)) break
      const [x, y] = mid(o.pts[0], o.pts[1])
      label(x, y, f(L))
      break
    }
    case 'triangle': {
      if (o.pts.length < 3 || !Number.isFinite(p.area)) break
      const c = centroid(o.pts)
      const [x, y] = m2d(c.x, c.y)
      label(x, y, `A=${f(p.area)} · P=${f(p.perimeter)}`)
      break
    }
    case 'polygon': {
      if (o.pts.length < 3 || !Number.isFinite(p.perimeter)) break
      const c = centroid(o.pts)
      const [x, y] = m2d(c.x, c.y)
      label(x, y, `P=${f(p.perimeter)}`)
      break
    }
    default:
      break // cirkel (r=) en hoek (∠°) tonen hun maat al standaard
  }
}

function arrowHead(ctx, x1, y1, x2, y2, s) {
  const a = Math.atan2(y2 - y1, x2 - x1)
  ctx.beginPath()
  ctx.moveTo(x2, y2)
  ctx.lineTo(x2 - s * Math.cos(a - 0.4), y2 - s * Math.sin(a - 0.4))
  ctx.moveTo(x2, y2)
  ctx.lineTo(x2 - s * Math.cos(a + 0.4), y2 - s * Math.sin(a + 0.4))
  ctx.stroke()
}

function labelAt(ctx, o, x, y, dpr, FONTS) {
  if (!o.label) return
  ctx.font = `${10 * dpr}px ${FONTS.sans}`
  ctx.fillStyle = ctx.strokeStyle
  ctx.textAlign = 'center'; ctx.textBaseline = 'bottom'
  ctx.fillText(o.label, x, y - 6 * dpr)
  ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'
}

function fmt(v) {
  const r = Math.round(v * 100) / 100
  return String(r)
}

// clip een oneindige lijn/halve-lijn op de zichtbare math-bounds
// returneert twee math-punten of null
// (G0-D6: ook gebruikt door interact.js voor de pickMode-preview
// van kandidaat-raaklijnen)
export function clipInfinite(a, b, isRay, mb, cfg) {
  const dx = b.x - a.x, dy = b.y - a.y
  if (dx === 0 && dy === 0) return null
  // parameter t: p = a + t*d ; math-bounds als venster
  let t0 = -Infinity, t1 = Infinity
  const clipAxis = (p, d, lo, hi) => {
    if (d === 0) return p >= lo && p <= hi
    let ta = (lo - p) / d, tb = (hi - p) / d
    if (ta > tb) [ta, tb] = [tb, ta]
    t0 = Math.max(t0, ta); t1 = Math.min(t1, tb)
    return true
  }
  if (!clipAxis(a.x, dx, mb.minX - 1, mb.maxX + 1)) return null
  if (!clipAxis(a.y, dy, mb.minY - 1, mb.maxY + 1)) return null
  if (isRay) { t0 = Math.max(t0, 0); if (t1 <= 0) return null }
  else { /* line: oneindig beide kanten */ }
  if (t1 <= t0) return null
  // middelpunt van het zichtbare segment nemen voor stabiliteit
  const tm = (t0 + t1) / 2
  const half = (t1 - t0) / 2
  const p1 = { x: a.x + (tm - half) * dx, y: a.y + (tm - half) * dy }
  const p2 = { x: a.x + (tm + half) * dx, y: a.y + (tm + half) * dy }
  return [p1, p2]
}
