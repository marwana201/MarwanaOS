// Thumbnail-renderer: één verborgen Quickdraw-Editor die per pagina de
// store-inhoud overneemt en via renderScene() in een klein canvas tekent.
// De editor's eigen Store is wegwerp; loadSnapshot('remote') reset zijn
// history, wat hier geen betekenis heeft.
//
// De renderer honours pagina-eigen achtergrondinstellingen ({theme, pattern})
// en documentdefaults — thumbnails lezen dus dezelfdeATRIBUTEN als de editor.

import { Editor, pageBounds, themeOf } from '../../quickdraw/packages/core/src/index.js'
import { installBackground } from './backgrounds.js'
import { mathConfig, patternConflicts, mathObjects } from './math/index.js'
import { pdfLayerFor } from './pdf/images.js'

function boundsOf(store) {
  let b = null
  for (const s of store.shapes()) {
    const pb = pageBounds(s)
    if (!pb) continue
    if (!b) { b = { x: pb.x, y: pb.y, x2: pb.x + pb.w, y2: pb.y + pb.h }; continue }
    b.x = Math.min(b.x, pb.x); b.y = Math.min(b.y, pb.y)
    b.x2 = Math.max(b.x2, pb.x + pb.w); b.y2 = Math.max(b.y2, pb.y + pb.h)
  }
  return b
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
export function fitCamera(store, w, h, margin = 0.86) {
  const b = boundsOf(store)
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
      pdf: pdfLayerFor(page) || undefined,
    }
    this.editor.store.loadSnapshot(page.store.getSnapshot(), 'remote')
    const ctx = canvas.getContext('2d')
    // PDF-pagina's hebben een lege store; de.fit moet dan over de
    // PDF-rect [0,0,w,h] (in pt = pagina-eenheden), niet over de ink.
    const pdf = page.extensions?.pdf
    const cam = pdf?.w > 0 && pdf?.h > 0
      ? fitCameraBounds({ x: 0, y: 0, x2: pdf.w, y2: pdf.h }, w, h)
      : fitCamera(page.store, w, h)
    this.editor.renderScene(ctx, cam, w, h, { dpr, background: true })
  }

  destroy() {
    this.editor.destroy()
    this.host.remove()
  }
}
