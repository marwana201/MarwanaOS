// Wiskunde-achtergronden voor het oneindige canvas.
//
// Quickdraw's eigen grid-systeem (editor.grid → _drawGrid) kent alleen
// lines/ruled/dots/crosses/iso. Wij PATCHEN editor._drawGrid per instantie
// (app-laag, core blijft ongemoeid): renderScene, thumbnails én
// exportImage/renderScene-export roepen allemaal dezelfde hook aan, zodat
// custom patronen overal consistent meekomen.
//
// Patronen zijn oneindig en vector-scherp: elke frame wordt het raster in
// device-pixels herberekend;]-labelen blijven constante schermgrootte.

import { themeOf, FONTS } from '../../quickdraw/packages/core/src/index.js'
import { renderMathLayer } from './math/index.js'
import { renderMathObjects } from './math/objectRender.js'
import { renderConceptMaps } from './conceptmap/render.js'
import { renderGeoOverlay } from './geogebra.js'
import { t } from './i18n.js'

// canonieke patronen; 'blank' = geen raster
export const BG_PATTERNS = [
  { id: 'blank',           get label() { return t('whiteboard.bg.blank') },                    spacing: null, kind: 'none' },
  { id: 'grid-fine',       get label() { return t('whiteboard.bg.grid_fine') },              spacing: 20,   kind: 'grid' },
  { id: 'grid-coarse',     get label() { return t('whiteboard.bg.grid_coarse') },              spacing: 80,   kind: 'grid' },
  { id: 'dots',            get label() { return t('whiteboard.bg.dots') },              spacing: 40,   kind: 'dots' },
  { id: 'axes',            get label() { return t('whiteboard.bg.axes') },        spacing: 80,   kind: 'axes' },
  { id: 'axes-numbered',   get label() { return t('whiteboard.bg.axes_numbered') },        spacing: 80,   kind: 'axes-num' },
  { id: 'iso',             get label() { return t('whiteboard.bg.iso') },        spacing: 40,   kind: 'iso' },
  { id: 'numberline',      get label() { return t('whiteboard.bg.numberline') },              spacing: null, kind: 'numline' },
]

// v2-documenten uit Fase 3A bevatte Quickdraw-GRID_IDS als pattern
const LEGACY = {
  none: 'blank', lines: 'grid-coarse', ruled: 'grid-fine',
  dots: 'dots', crosses: 'grid-fine', iso: 'iso',
}

export function normalizePattern(p) {
  if (p == null) return null
  if (LEGACY[p]) return LEGACY[p]
  return BG_PATTERNS.some((b) => b.id === p) ? p : null
}

export function patternInfo(id) {
  return BG_PATTERNS.find((b) => b.id === id) || BG_PATTERNS[0]
}

const MIN_SCREEN_STEP = 7 // device-px: fijner raster wordt overgeslagen

// ctx/cam/W/H/dpr exact zoals Editor._drawGrid ze aanroept:
// device-px ruimte, schermpositie = (pagina + camera) * zoom * dpr
export function drawMathBackground(ctx, cam, W, H, dpr, bg) {
  const info = patternInfo(bg?.pattern)
  // PDF-achtergrondlaag: ONAFHANKELIJK van rasterpatroon — tekent altijd
  // (zelfs bij 'blank'), want het is lesmateriaal, geen decoratie.
  if (bg.pdf?.img && cam.z > 0) {
    ctx.save()
    const z = cam.z * dpr
    ctx.imageSmoothingEnabled = true
    ctx.imageSmoothingQuality = 'high'
    ctx.drawImage(bg.pdf.img, (0 + cam.x) * z, (0 + cam.y) * z, bg.pdf.w * z, bg.pdf.h * z)
    ctx.restore()
  }
  if (info.kind === 'none' || !(cam.z > 0)) return
  const theme = bg.theme || themeOf('dark')
  const z = cam.z * dpr
  const ink = theme.grid?.line || { minor: 'rgba(128,128,128,.25)', major: 'rgba(128,128,128,.45)' }
  const axisInk = theme.colors?.black?.stroke || '#999'

  // zichtbare pagina-recANGE
  const pMinX = -cam.x, pMaxX = W / z - cam.x
  const pMinY = -cam.y, pMaxY = H / z - cam.y
  const devX = (p) => (p + cam.x) * z
  const devY = (p) => (p + cam.y) * z

  ctx.save()
  ctx.lineWidth = 1

  if (info.kind === 'grid' || info.kind === 'dots') {
    // universele vierkante raster; spacing is configureerbaar (pagina-px)
    const base = Number.isFinite(bg.spacing) && bg.spacing > 0 ? bg.spacing : info.spacing
    let step = base
    while (step * z < MIN_SCREEN_STEP) step *= 2
    const majorEvery = 5
    const x0 = Math.floor(pMinX / step), x1 = Math.ceil(pMaxX / step)
    const y0 = Math.floor(pMinY / step), y1 = Math.ceil(pMaxY / step)
    if (info.kind === 'grid') {
      // majors eerst (donkerder), minors erboven
      for (const [every, g] of [[majorEvery, ink.major], [1, ink.minor]]) {
        ctx.strokeStyle = g
        ctx.globalAlpha = every === 1 ? 0.55 : 1
        ctx.beginPath()
        for (let n = x0; n <= x1; n++) {
          if (every > 1 && n % every !== 0) continue
          const x = Math.round(devX(n * step)) + 0.5
          ctx.moveTo(x, 0); ctx.lineTo(x, H)
        }
        for (let m = y0; m <= y1; m++) {
          if (every > 1 && m % every !== 0) continue
          const y = Math.round(devY(m * step)) + 0.5
          ctx.moveTo(0, y); ctx.lineTo(W, y)
        }
        ctx.stroke()
      }
    } else {
      // stippen op de intersecties
      const rad = Math.max(1.1, 1.6 * dpr)
      ctx.fillStyle = ink.minor
      ctx.beginPath()
      for (let n = x0; n <= x1; n++) {
        const x = devX(n * step)
        for (let m = y0; m <= y1; m++) {
          const y = devY(m * step)
          ctx.moveTo(x + rad, y)
          ctx.arc(x, y, rad, 0, Math.PI * 2)
        }
      }
      ctx.fill()
    }
  } else if (info.kind === 'axes' || info.kind === 'axes-num' || info.kind === 'numline') {
    const numbered = info.kind === 'axes-num'
    const numline = info.kind === 'numline'
    // assen-voorkeuren uit Wiskunde → Instellingen → Assen. Voor een
    // achtergrondpatroon zijn de "eenheden" de patron-eigen paginawaarden;
    // 0 = automatisch (adaptieve labelafstand, hele viewport).
    const ax = bg.axes || {}
    const posOnly = !!ax.positiveOnly
    const extX = ax.axisExtentX > 0 ? ax.axisExtentX : 0
    const extY = ax.axisExtentY > 0 ? ax.axisExtentY : 0
    const customized = posOnly || extX > 0 || extY > 0
    // adaptieve labelafstand: 1-2-5-reeks zodat labels nooit overlappen
    // en bij normale zoom (~2 dev-px per unit) zichtbaar zijn
    const autoStep = (() => {
      for (let e = 0; e < 10; e++)
        for (const m of [1, 2, 5]) {
          const s = m * 10 ** e
          if (s * z >= 44) return s
        }
      return 5e9
    })()
    const lstepX = ax.axisStepX > 0 ? ax.axisStepX : autoStep
    const lstepY = ax.axisStepY > 0 ? ax.axisStepY : autoStep

    // assen door de origin met pijltjes
    const drawAxis = (x1d, y1d, x2d, y2d) => {
      ctx.strokeStyle = axisInk
      ctx.lineWidth = 1.4 * dpr
      ctx.beginPath()
      ctx.moveTo(x1d, y1d); ctx.lineTo(x2d, y2d)
      // pijl=head toward positive direction
      const ang = Math.atan2(y2d - y1d, x2d - x1d)
      const hl = 7 * dpr
      ctx.moveTo(x2d, y2d)
      ctx.lineTo(x2d - hl * Math.cos(ang - 0.42), y2d - hl * Math.sin(ang - 0.42))
      ctx.moveTo(x2d, y2d)
      ctx.lineTo(x2d - hl * Math.cos(ang + 0.42), y2d - hl * Math.sin(ang + 0.42))
      ctx.stroke()
    }
    const axY = devY(0), axX = devX(0)
    const clipSeg = (a, b, lim) => [Math.max(0, Math.min(a, b)), Math.min(lim, Math.max(a, b))]
    // x-as: + = rechts; y-as: + = omlaag (labelrichting). seg = het
    // getekende deel in device-px; bij custom-instellingen komt de
    // pijl aan het +einde.
    const xSeg = clipSeg(
      extX > 0 ? devX(posOnly ? 0 : -extX) : (posOnly ? axX : 0),
      extX > 0 ? devX(extX) : W, W)
    const ySeg = clipSeg(
      extY > 0 ? devY(posOnly ? 0 : -extY) : (posOnly ? axY : 0),
      extY > 0 ? devY(extY) : H, H)
    if (!numline) {
      const showX = pMinY <= 0 && pMaxY >= 0 // x-as in beeld
      const showY = pMinX <= 0 && pMaxX >= 0 // y-as in beeld
      // x-as en y-as (alleen de zichtbare segmenten)
      if (showX) {
        if (customized) { if (xSeg[1] - xSeg[0] > 2) drawAxis(xSeg[0], axY, xSeg[1], axY) }
        else drawAxis(0, axY, W, axY)
      }
      if (showY) {
        if (customized) { if (ySeg[1] - ySeg[0] > 2) drawAxis(axX, ySeg[0], axX, ySeg[1]) }
        else drawAxis(axX, H, axX, 0)
      }
      // genummerde assen: ticks + labels elke lstep eenheden
      if (numbered) {
        ctx.strokeStyle = axisInk
        ctx.fillStyle = axisInk
        ctx.font = `${11 * dpr}px ${FONTS.sans}`
        ctx.textAlign = 'center'
        ctx.textBaseline = 'middle'
        ctx.lineWidth = 1 * dpr
        const n0 = Math.floor((posOnly ? 0 : -extX || pMinX) / lstepX)
        const n1 = Math.ceil((extX || pMaxX) / lstepX)
        const m0 = Math.floor((posOnly ? 0 : -extY || pMinY) / lstepY)
        const m1 = Math.ceil((extY || pMaxY) / lstepY)
        if (showX) {
          for (let n = n0; n <= n1; n++) {
            const v = n * lstepX
            if (v === 0 || (posOnly && v < 0)) continue
            const x = devX(v)
            if (x < 8 || x > W - 8 || x < xSeg[0] - 1 || x > xSeg[1] + 1) continue
            ctx.beginPath()
            ctx.moveTo(x, axY - 4 * dpr); ctx.lineTo(x, axY + 4 * dpr)
            ctx.stroke()
            ctx.fillText(String(v), x, axY + 15 * dpr)
          }
        }
        if (showX && showY) ctx.fillText('0', axX + 10 * dpr, axY + 14 * dpr)
        if (showY) {
          ctx.textAlign = 'right'
          for (let m = m0; m <= m1; m++) {
            const v = m * lstepY
            if (v === 0 || (posOnly && v < 0)) continue
            const y = devY(v)
            if (y < 8 || y > H - 8 || axX - 9 * dpr < 4 || y < ySeg[0] - 1 || y > ySeg[1] + 1) continue
            ctx.beginPath()
            ctx.moveTo(axX - 4 * dpr, y); ctx.lineTo(axX + 4 * dpr, y)
            ctx.stroke()
            ctx.fillText(String(v), axX - 9 * dpr, y)
          }
          ctx.textAlign = 'center'
        }
      }
    } else {
      // getallenlijn: x-as door y=0 met ticks + labels
      if (axY >= -4 * dpr && axY <= H + 4 * dpr) {
        if (customized) { if (xSeg[1] - xSeg[0] > 2) drawAxis(xSeg[0], axY, xSeg[1], axY) }
        else drawAxis(0, axY, W, axY)
      }
      ctx.strokeStyle = axisInk
      ctx.fillStyle = axisInk
      ctx.font = `${11 * dpr}px ${FONTS.sans}`
      ctx.textAlign = 'center'
      ctx.textBaseline = 'middle'
      const n0 = Math.floor((posOnly ? 0 : -extX || pMinX) / lstepX)
      const n1 = Math.ceil((extX || pMaxX) / lstepX)
      for (let n = n0; n <= n1; n++) {
        const v = n * lstepX
        if (posOnly && v < 0) continue
        const x = devX(v)
        if (x < 0 || x > W || x < xSeg[0] - 1 || x > xSeg[1] + 1) continue
        ctx.beginPath()
        ctx.moveTo(x, axY - 5 * dpr); ctx.lineTo(x, axY + 5 * dpr)
        ctx.stroke()
        if (v !== 0 && x > 10 && x < W - 10) ctx.fillText(String(v), x, axY + 16 * dpr)
      }
    }
  } else if (info.kind === 'iso') {
    // iso-weefsel: twee diagonaalfamilies (±30°), zelfde invalshoek als Quickdraws iso
    const base = Number.isFinite(bg.spacing) && bg.spacing > 0 ? bg.spacing : info.spacing
    let step = base
    while (step * z < MIN_SCREEN_STEP) step *= 2
    const s = Math.tan(Math.PI / 6)
    ctx.strokeStyle = ink.minor
    ctx.globalAlpha = 0.8
    for (const sign of [1, -1]) {
      const slope = sign * s
      // pagina-vangnet: intercept b (pagina-eenheden) z.t. y = slope*x + b
      const bMin = pMinY - slope * pMaxX
      const bMax = pMaxY - slope * pMinX
      const k0 = Math.ceil(bMin / step), k1 = Math.floor(bMax / step)
      for (let k = k0; k <= k1; k++) {
        const b = k * step
        // snijpunten met viewport-randen
        const pts = []
        // x = pMinX → y
        let y = slope * pMinX + b; if (y >= pMinY && y <= pMaxY) pts.push([devX(pMinX), devY(y)])
        y = slope * pMaxX + b; if (y >= pMinY && y <= pMaxY) pts.push([devX(pMaxX), devY(y)])
        // y = pMinY → x
        let x = (pMinY - b) / slope; if (x >= pMinX && x <= pMaxX) pts.push([devX(x), devY(pMinY)])
        x = (pMaxY - b) / slope; if (x >= pMinX && x <= pMaxX) pts.push([devX(x), devY(pMaxY)])
        if (pts.length >= 2) {
          ctx.beginPath()
          ctx.moveTo(pts[0][0], pts[0][1])
          for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1])
          ctx.stroke()
        }
      }
    }
  }
  ctx.restore()
}

// Patch één Editor-instantie: herleid _drawGrid naar onze wiskunde-achtergrond.
// getBg() moet {pattern, spacing, theme} teruggeven voor díe editor.
export function installBackground(editor, getBg) {
  editor._drawGrid = function (ctx, cam, W, H, dpr) {
    const bg = getBg() || {}
    const theme = bg.theme || this.theme
    drawMathBackground(ctx, cam, W, H, dpr, {
      pattern: bg.pattern || 'blank',
      spacing: bg.spacing,
      theme,
      // assen-matvoering uit de coördinateninstellingen (Wiskunde →
      // Instellingen): geldt ook voor áls de assen uit een
      // achtergrondpatroon komen i.p.v. de math-laag
      axes: bg.math?.cfg || null,
    })
    // wiskundelaag in dezelfde device-px pass; objecten renderen
    // ongeacht of het coördinatenstelsel zichtbaar is
    const m = bg.math
    if (m) {
      if (m.cfg?.enabled) renderMathLayer(ctx, cam, W, H, dpr, m.cfg, theme)
      if (m.objects?.length) renderMathObjects(ctx, cam, W, H, dpr, m.cfg, m.objects, theme)
    }
    // conceptmap-laag (WP-WHITEBOARD-CONCEPTMAP-01): nodes + verbindings
    // in paginacoördinaten — mee in scherm, thumbnails én PDF-export
    if (bg.conceptmaps?.length) renderConceptMaps(ctx, cam, W, H, dpr, bg.conceptmaps)
    // GeoGebra-objecten (WP-GEOGEBRA-02): titel + GeoGebra-badge;
    // de preview zelf is een gewoon image-shape (Quickdraw rendert die)
    if (bg.geogebra?.length) renderGeoOverlay(ctx, cam, W, H, dpr, bg.geogebra)
  }
}
