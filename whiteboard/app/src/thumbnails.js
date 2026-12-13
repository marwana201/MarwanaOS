// Thumbnail-renderer: één verborgen Quickdraw-Editor die per pagina de
// store-inhoud overneemt en via renderScene() in een klein canvas tekent.
// De editor's eigen Store is wegwerp; loadSnapshot('remote') reset zijn
// history, wat hier geen betekenis heeft.
//
// De renderer honours pagina-eigen achtergrondinstellingen ({theme, pattern})
// en documentdefaults — thumbnails lezen dus dezelfdeATRIBUTEN als de editor.

import { Editor, pageBounds, themeOf } from '../../quickdraw/packages/core/src/index.js'
import { installBackground } from './backgrounds.js'
import { mathConfig, patternConflicts, mathObjects, mathPageBounds, mathViewportBounds } from './math/index.js'
import { conceptMaps, conceptPageBounds } from './conceptmap/model.js'
import { pdfLayerFor } from './pdf/images.js'

// extra = optionele extra bounds {x,y,x2,y2} in paginacoördinaten
// (bv. math-objecten via mathPageBounds).
function boundsOf(store, extra = null) {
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

// union van twee {x,y,x2,y2}-bounds; nullveilige variant
function unionBounds(a, b) {
  if (!a) return b || null
  if (!b) return a
  return {
    x: Math.min(a.x, b.x), y: Math.min(a.y, b.y),
    x2: Math.max(a.x2, b.x2), y2: Math.max(a.y2, b.y2),
  }
}

// variant van fitCamera voor een expliciete.bounds-rechthoek
export function fitCameraBounds(b, w, h, margin = 0.9) {
  const bw = Math.max(1e-6, b.x2 - b.x)
  const bh = Math.max(1e-6, b.y2 - b.y)
  const z = Math.min((w * margin) / bw, (h * margin) / bh, 3)
  const cx = (b.x + b.x2) / 2
  const cy = (b.y + b.y2) / 2
  return { x: w / 2 / z - cx, y: h / 2 / z - cy, z }
}

// Past de pagina-inhoud in het thumbnail-viewport; geeft {x,y,z} camera terug
// in Quickdraw-coördinaten: scherm = (pagina + camera) * zoom.
// extra = optionele extra bounds {x,y,x2,y2} (bv. math-objecten).
export function fitCamera(store, w, h, margin = 0.86, extra = null) {
  const b = boundsOf(store, extra)
  if (!b) return { x: w / 2, y: h / 2, z: 1 }
  const bw = Math.max(1e-6, b.x2 - b.x)
  const bh = Math.max(1e-6, b.y2 - b.y)
  const z = Math.min((w * margin) / bw, (h * margin) / bh, 3)
  const cx = (b.x + b.x2) / 2
  const cy = (b.y + b.y2) / 2
  return { x: w / 2 / z - cx, y: h / 2 / z - cy, z }
}

export class ThumbnailRenderer {
  constructor({ theme = 'dark', grid = 'grid-coarse' } = {}) {
    this.host = document.createElement('div')
    this.host.style.cssText =
      'position:fixed;left:-10000px;top:0;width:320px;height:200px;pointer-events:none;visibility:hidden;'
    document.body.appendChild(this.host)
    this.editor = new Editor({ container: this.host, theme, grid: 'none' })
    this.docTheme = theme
    this.docPattern = grid
    this._wbBg = { pattern: 'blank' }
    installBackground(this.editor, () => this._wbBg)
  }

  setDefaults({ theme, pattern } = {}) {
    if (theme && this.docTheme !== theme) { this.docTheme = theme }
    if (pattern && this.docPattern !== pattern) { this.docPattern = pattern }
  }

  _syncTheme(id) {
    this.editor.theme = themeOf(id)
    this.host.dataset.qdTheme = id
  }

  // Rendert de huidige inhoud van page in het grid van canvas.
  // page: Page-runtime; docTheme/docPattern = documentdefaults.
  render(page, canvas, { docTheme, docPattern } = {}) {
    const w = canvas.clientWidth || 248
    const h = canvas.clientHeight || 140
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    canvas.width = Math.round(w * dpr)
    canvas.height = Math.round(h * dpr)
    // achtergrond: pagina-eigen zetting wint van documentdefault
    const themeId = page.background?.theme || docTheme || this.docTheme
    let patternId = page.background?.pattern || docPattern || this.docPattern
    const mc = mathConfig(page)
    if (mc.enabled && patternConflicts(patternId, mc)) patternId = 'blank'
    if (this.editor.theme.id !== themeId) this._syncTheme(themeId)
    this._wbBg = {
      pattern: patternId || 'blank',
      spacing: page.background?.spacing,
      theme: this.editor.theme,
      math: { cfg: mc, objects: mathObjects(page) },
      conceptmaps: conceptMaps(page),
      pdf: pdfLayerFor(page) || undefined,
    }
    this.editor.store.loadSnapshot(page.store.getSnapshot(), 'remote')
    const ctx = canvas.getContext('2d')
    // math-objecten meetellen; oneindige types (function, numberline
    // zonder range) begrensd op de opgeslagen camera-viewport — de
    // relevante zichtbare regio van die pagina
    const cam = page.camera || { x: 0, y: 0, z: 1 }
    const z = cam.z || 1
    const mView = mathViewportBounds(-cam.x, -cam.y, w / z - cam.x, h / z - cam.y, mc)
    const mathB = mathPageBounds(mathObjects(page), mc, mView)
    const cmB = conceptPageBounds(conceptMaps(page))
    const fitExtra = unionBounds(mathB, cmB)
    // PDF-pagina's hebben een lege store; de.fit moet dan over de
    // PDF-rect [0,0,w,h] (in pt = pagina-eenheden), niet over de ink.
    const pdf = page.extensions?.pdf
    const fitCam = pdf?.w > 0 && pdf?.h > 0
      ? fitCameraBounds(unionBounds({ x: 0, y: 0, x2: pdf.w, y2: pdf.h }, fitExtra), w, h)
      : fitCamera(page.store, w, h, 0.86, fitExtra)
    this.editor.renderScene(ctx, fitCam, w, h, { dpr, background: true })
  }

  destroy() {
    this.editor.destroy()
    this.host.remove()
  }
}
