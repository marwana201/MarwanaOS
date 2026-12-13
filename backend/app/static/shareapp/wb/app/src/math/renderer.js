// Renderer voor de wiskundelaag: cartesiëkai-raster, assen met pijltjes
// en getallenlabels. Tekenaar in device-px net als backgrounds.js
// (_drawGrid-hook): schermpositie = (pagina + camera) * zoom * dpr.
// Labels houden constante schermgrootte; rasterlijnen blijven scherp
// omdat ze per frame vector-herberekend worden.

import { FONTS, themeOf } from '../../../quickdraw/packages/core/src/index.js'
import { mathToPage, mathViewportBounds, niceStep } from './transform.js'

const MIN_GRID_PX = 6   // rasterlijn-dichtheidplafond in device-px
const LABEL_PX = 46     // minimale schermafstand tussen getallenlabels

export function renderMathLayer(ctx, cam, W, H, dpr, cfg, themeObj) {
  if (!cfg?.enabled || !(cam.z > 0)) return
  const theme = themeObj || themeOf('dark')
  const z = cam.z * dpr
  const ink = theme.grid?.line || { minor: 'rgba(128,128,128,.25)', major: 'rgba(128,128,128,.45)' }
  const axisInk = theme.colors?.black?.stroke || '#999'
  const { origin: o, scale: s, gridStep } = cfg

  // zichtbare paginavenster → math-bounds
  const pMinX = -cam.x, pMaxX = W / z - cam.x
  const pMinY = -cam.y, pMaxY = H / z - cam.y
  const mb = mathViewportBounds(pMinX, pMinY, pMaxX, pMaxY, cfg)
  const devX = (p) => (p + cam.x) * z
  const devY = (p) => (p + cam.y) * z

  ctx.save()
  ctx.lineWidth = 1

  // ---------- raster ----------
  if (cfg.showGrid) {
    // zoom-niveau aanpassen: linesCdense → elke n-de math-stap
    const stepXPx = gridStep * s.x * z
    const stepYPx = gridStep * s.y * z
    const nx = Math.max(1, Math.ceil(MIN_GRID_PX / Math.max(stepXPx, 1e-9)))
    const ny = Math.max(1, Math.ceil(MIN_GRID_PX / Math.max(stepYPx, 1e-9)))
    const i0 = Math.floor(mb.minX / (gridStep * nx)), i1 = Math.ceil(mb.maxX / (gridStep * nx))
    const j0 = Math.floor(mb.minY / (gridStep * ny)), j1 = Math.ceil(mb.maxY / (gridStep * ny))

    ctx.strokeStyle = ink.minor
    ctx.globalAlpha = 0.6
    ctx.beginPath()
    for (let i = i0; i <= i1; i++) {
      const mx = i * gridStep * nx
      const px = mathToPage(mx, 0, cfg).x
      const x = Math.round(devX(px)) + 0.5
      ctx.moveTo(x, 0); ctx.lineTo(x, H)
    }
    for (let j = j0; j <= j1; j++) {
      const my = j * gridStep * ny
      const py = mathToPage(0, my, cfg).y
      const y = Math.round(devY(py)) + 0.5
      ctx.moveTo(0, y); ctx.lineTo(W, y)
    }
    ctx.stroke()
  }

  // ---------- assen + labels ----------
  const drawAxis = (isYAxis) => {
    // as op math=0: y-as → pagina-x = origin.x ; x-as → pagina-y = origin.y
    const pageCoord = isYAxis ? o.x : o.y
    const pos = isYAxis ? devX(pageCoord) : devY(pageCoord)
    const lim = isYAxis ? W : H
    if (pos < -8 || pos > lim + 8) return

    const posOnly = !!cfg.positiveOnly
    const extent = isYAxis ? cfg.axisExtentY : cfg.axisExtentX
    const originAlong = isYAxis ? devY(o.y) : devX(o.x)
    const visLo = 0, visHi = isYAxis ? H : W

    // segStart/segEnd = as-segment langs de as-richting (scherm-px);
    // tip = pijlpunt aan de +wiskundige kant
    let segStart, segEnd, tip
    if (extent > 0) {
      // handmatige lengte: -E..+E wiskundige eenheden (0..+E bij posOnly)
      const mA = isYAxis ? mathToPage(0, posOnly ? 0 : -extent, cfg)
                         : mathToPage(posOnly ? 0 : -extent, 0, cfg)
      const mB = isYAxis ? mathToPage(0, extent, cfg) : mathToPage(extent, 0, cfg)
      const sA = isYAxis ? devY(mA.y) : devX(mA.x)
      const sB = isYAxis ? devY(mB.y) : devX(mB.x)
      segStart = Math.min(sA, sB); segEnd = Math.max(sA, sB)
      tip = sB
    } else if (posOnly) {
      // automatisch + alleen positief: van de origin tot het scherm-einde
      if (isYAxis) {
        // +y = omhoog = kleiner scherm-y; zichtbaar deel = [0, originAlong]
        segStart = visLo
        segEnd = Math.min(visHi, originAlong)
        tip = visLo
        if (segEnd <= visLo) return // origine ligt boven het scherm
      } else {
        // +x = rechts; zichtbaar deel = [originAlong, W]
        segStart = Math.max(visLo, originAlong)
        segEnd = visHi
        tip = visHi
        if (segStart >= visHi) return // origine ligt rechts van het scherm
      }
    } else {
      segStart = visLo; segEnd = visHi
      tip = isYAxis ? visLo : visHi
    }
    if (segEnd - segStart < 2) return

    ctx.strokeStyle = axisInk
    ctx.lineWidth = 1.4 * dpr
    ctx.beginPath()
    if (isYAxis) { ctx.moveTo(pos, segStart); ctx.lineTo(pos, segEnd) }
    else { ctx.moveTo(segStart, pos); ctx.lineTo(segEnd, pos) }
    // pijlpunt in positieve math-richting: +x → rechts, +y → boven
    const hl = 7 * dpr
    const dirX = isYAxis ? 0 : 1, dirY = isYAxis ? -1 : 0
    const tipX = isYAxis ? pos : tip
    const tipY = isYAxis ? tip : pos
    const bx = tipX - dirX * hl, by = tipY - dirY * hl
    const px = -dirY * hl * 0.7, py = dirX * hl * 0.7
    ctx.moveTo(tipX, tipY); ctx.lineTo(bx + px, by + py)
    ctx.moveTo(tipX, tipY); ctx.lineTo(bx - px, by - py)
    ctx.stroke()

    // labelstap: handmatig (cfg) of smallest nice getal dat LABEL_PX
    // schermruimte respecteert
    const scaleAlong = isYAxis ? s.y : s.x
    const needed = LABEL_PX / Math.max(scaleAlong * z, 1e-9)
    const autoStep = niceStep(Math.max(needed, gridStep * 0.5))
    const manualStep = isYAxis ? cfg.axisStepY : cfg.axisStepX
    const step = manualStep > 0 ? manualStep : autoStep
    let lo, hi
    if (extent > 0) {
      lo = posOnly ? 0 : -extent
      hi = extent
    } else {
      lo = isYAxis ? mb.minY : mb.minX
      hi = isYAxis ? mb.maxY : mb.maxX
    }
    const k0 = Math.ceil(lo / step - 1e-9), k1 = Math.floor(hi / step + 1e-9)
    ctx.fillStyle = axisInk
    ctx.font = `${11 * dpr}px ${FONTS.sans}`
    ctx.textBaseline = 'middle'
    const tickLen = 4 * dpr
    const labelOff = 14 * dpr
    for (let k = k0; k <= k1; k++) {
      const v = k * step
      if (Math.abs(v) < 1e-9) continue
      if (posOnly && v < 0) continue // negatieve labels meeklikken mee
      const mp = isYAxis ? mathToPage(0, v, cfg) : mathToPage(v, 0, cfg)
      const dpos = isYAxis ? devY(mp.y) : devX(mp.x)
      if (isYAxis) {
        if (dpos < 6 || dpos > H - 6) continue
        ctx.strokeStyle = axisInk
        ctx.beginPath(); ctx.moveTo(pos - tickLen, dpos); ctx.lineTo(pos + tickLen, dpos); ctx.stroke()
        ctx.textAlign = 'right'
        ctx.fillText(fmtNum(v), pos - labelOff, dpos)
      } else {
        if (dpos < 6 || dpos > W - 6) continue
        ctx.strokeStyle = axisInk
        ctx.beginPath(); ctx.moveTo(dpos, pos - tickLen); ctx.lineTo(dpos, pos + tickLen); ctx.stroke()
        ctx.textAlign = 'center'
        ctx.fillText(fmtNum(v), dpos, pos + labelOff)
      }
    }
    ctx.textAlign = 'center'
  }

  if (cfg.showAxesX) drawAxis(false)
  if (cfg.showAxesY) drawAxis(true)

  ctx.restore()
}

function fmtNum(v) {
  const r = Math.round(v * 1000) / 1000
  return Number.isInteger(r) ? String(r) : String(r)
}
