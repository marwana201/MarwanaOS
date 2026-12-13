// PDF-export voor het oneindige canvas — ZONDER dependencies.
//
// Techniek: browser-native print. Elke whiteboard-pagina wordt via een
// verborgen Editor + renderScene() naar een scherp PNG-canvas gerenderd
// (vector-scherp,achtergrond behouden), en de pagina's worden in een
// print-document gezetwhose @page-formaat de gekozen exportinstelling is.
// De browser print-dialog ("Opslaan als PDF") doet de rest — punt.
//
// Exportgebieden (pagina-coördinaten, oneindig canvas blijft oneindig):
//   'content'   — automatische uitsnede rondom de inhoud van die pagina
//   'viewport'  — exact wat de gebruiker op dat moment ziet
//   'custom'    — door de gebruiker gesleepte rechthoek
// Paginaformaat is een EXPORT-instelling (A4/A3, staand/liggend of auto),
// nooit een canvas-begrenzing.

import { Editor, pageBounds } from '../../quickdraw/packages/core/src/index.js'
import { installBackground } from './backgrounds.js'
import { mathConfig, patternConflicts, mathObjects } from './math/index.js'
import { conceptMaps } from './conceptmap/model.js'
import { pdfLayerFor } from './pdf/images.js'

// ---------- regio-berekeningen (pure, getest) ---------------------------------

// extra = optionele extra bounds {x,y,x2,y2} in paginacoördinaten
// (bv. math-objecten via mathPageBounds) die in de union meetellen.
export function contentBounds(store, extra = null) {
  let b = null
  const eat = (x, y, x2, y2) => {
    if (!b) { b = { x, y, x2, y2 }; return }
    b.x = Math.min(b.x, x); b.y = Math.min(b.y, y)
    b.x2 = Math.max(b.x2, x2); b.y2 = Math.max(b.y2, y2)
  }
  for (const s of store.shapes()) {
    const pb = pageBounds(s)
    if (pb) eat(pb.x, pb.y, pb.x + pb.w, pb.y + pb.h)
  }
  if (extra) eat(extra.x, extra.y, extra.x2, extra.y2)
  return b
}

// viewport in paginacoördinaten: camera + venstermaat in CSS-px
export function viewportRegion(cam, viewW, viewH) {
  return { x: -cam.x, y: -cam.y, w: viewW / cam.z, h: viewH / cam.z }
}

// Pas een camera zittend op zodat regio R exact in een canvas van
// pxW×pxH past (contain-fit, gecentreerd). returned {x,y,z}.
export function regionCamera(R, pxW, pxH, margin = 0.94) {
  const bw = Math.max(1e-6, R.w), bh = Math.max(1e-6, R.h)
  const z = Math.min((pxW * margin) / bw, (pxH * margin) / bh)
  const cx = R.x + R.w / 2, cy = R.y + R.h / 2
  return { x: pxW / 2 / z - cx, y: pxH / 2 / z - cy, z }
}

// pixel-afmetingen voor een exportformaat; 'auto' volgt de regio
export function exportPixels(R, format) {
  // A4/A3 @ ~200dpi; 'auto' rendert op ~2x paginagrootte (scherp, beheersbaar)
  const presets = {
    'a4-portrait':  [794, 1123], 'a4-landscape': [1123, 794],
    'a3-portrait':  [1123, 1587], 'a3-landscape': [1587, 1123],
  }
  if (format === 'auto') {
    const w = Math.min(4096, Math.max(600, Math.round(R.w * 2)))
    const h = Math.min(4096, Math.max(600, Math.round(R.h * 2)))
    return [w, h]
  }
  const [pw, ph] = presets[format] || presets['a4-portrait']
  const scale = 2200 / Math.max(pw, ph) // lange kant ≈2200px (~200dpi A4)
  return [Math.round(pw * scale), Math.round(ph * scale)]
}

// ---------- renderer -----------------------------------------------------------

export class ExportRenderer {
  constructor() {
    this.host = document.createElement('div')
    this.host.style.cssText =
      'position:fixed;left:-10000px;top:0;width:64px;height:64px;pointer-events:none;visibility:hidden;'
    document.body.appendChild(this.host)
    this.editor = new Editor({ container: this.host, theme: 'dark', grid: 'none' })
    this._wbBg = { pattern: 'blank' }
    installBackground(this.editor, () => this._wbBg)
  }

  // Rendert één regio van een pagina naar een canvas (background:true ⇒
  // papier + raster + tekeningen, allemaal vector-scherp).
  // docTheme = documentdefault; een eigen page.background.theme wint.
  async renderRegion(page, region, pxW, pxH, { docTheme = 'dark', docPattern = 'blank' } = {}) {
    const themeId = page.background?.theme || docTheme || 'dark'
    if (this.editor.theme.id !== themeId) this.editor.setTheme(themeId)
    let patternId = page.background?.pattern || docPattern || 'blank'
    const mc = mathConfig(page)
    if (mc.enabled && patternConflicts(patternId, mc)) patternId = 'blank'
    this._wbBg = {
      pattern: patternId,
      spacing: page.background?.spacing,
      theme: this.editor.theme,
      math: { cfg: mc, objects: mathObjects(page) },
      conceptmaps: conceptMaps(page),
      pdf: pdfLayerFor(page) || undefined,
    }
    this.editor.store.loadSnapshot(page.store.getSnapshot(), 'remote')
    const cam = regionCamera(region, pxW, pxH)
    const canvas = document.createElement('canvas')
    canvas.width = pxW; canvas.height = pxH
    const ctx = canvas.getContext('2d')
    this.editor.renderScene(ctx, cam, pxW, pxH, { dpr: 1, background: true })
    return canvas
  }

  destroy() {
    this.editor.destroy()
    this.host.remove()
  }
}

// ---------- print-document ------------------------------------------------------

// Bouwt een print-HTML voor de gerenderde pagina-afbeeldingen en opent de
// browser-printdialog. format: 'a4-portrait' e.d. of 'auto'.
export async function printPages(images, format, docName) {
  // images: [{dataUrl, pxW, pxH}]
  const isAuto = format === 'auto'
  // exacte bladmaat in mm voor @page én de img-container
  const SHEET_MM = {
    'a4-portrait':  [210, 297], 'a4-landscape': [297, 210],
    'a3-portrait':  [297, 420], 'a3-landscape': [420, 297],
  }
  const [sw, sh] = isAuto ? [0, 0] : (SHEET_MM[format] || SHEET_MM['a4-portrait'])
  const pageCss = isAuto
    ? '@page { size: auto; margin: 8mm; }'
    : `@page { size: ${sw}mm ${sh}mm; margin: 0; }`
  const sheetCss = isAuto
    ? '.sheet { page-break-after: always; } .sheet img { max-width: 100%; }'
    : `.sheet { width: ${sw}mm; height: ${sh}mm; page-break-after: always; display: flex; align-items: center; justify-content: center; overflow: hidden; } .sheet img { width: 100%; height: 100%; object-fit: contain; }`
  const imgs = images.map((im) =>
    `<div class="sheet"><img src="${im.dataUrl}" /></div>`
  ).join('\n')
  const html = `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${escapeHtml(docName)}</title>
<style>
  ${pageCss}
  html, body { margin: 0; padding: 0; background: #fff; }
  ${sheetCss}
  .sheet:last-child { page-break-after: auto; }
</style></head><body>${imgs}
<script>
  window.addEventListener('load', () => { setTimeout(() => window.print(), 60) })
<\/script></body></html>`
  const iframe = document.createElement('iframe')
  iframe.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden;'
  document.body.appendChild(iframe)
  const doc = iframe.contentWindow.document
  doc.open(); doc.write(html); doc.close()
  // opruimen na print/popup-close
  iframe.contentWindow.addEventListener('afterprint', () => iframe.remove())
  setTimeout(() => iframe.remove(), 120000)
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
}
