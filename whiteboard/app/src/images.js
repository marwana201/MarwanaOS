// Afbeeldingstools (WP-tools) — bewerken van 'image'-shapes:
// bijsnijden, roteren (90°), spiegelen (h/v) en vervangen.
//
// Architectuur:
//   - transformAsset() is pure canvas-logica (getest zonder app).
//   - ImageTools is een overlay-laag: een zwevende actiebalk die
//     verschijnt bij exact één geselecteerde afbeelding, plus een
//     crop-overlay met verplaats-/hoek-hanteren. Coördinaten lopen
//     via editor.pageToScreen/screenToPage — zoom/pan-correct.
//   - Elke mutatie is één store.transact → één undo-stap.
//   - Het origineel wordt een NIEUWE asset; shapes die dezelfde
//     assetId delen worden niet aangeraakt (per-shape asset is de
//     conventie van importImageBlobs).

const loadImage = (src) => new Promise((resolve, reject) => {
  const img = new Image()
  img.onload = () => resolve(img)
  img.onerror = () => reject(new Error('afbeelding kon niet laden'))
  img.src = src
})

/** Crop-rechthoek in BRON-pixels → genormaliseerde clamp. */
import { t } from './i18n.js'
import { isAssetRefSrc, ensureAssetObjectUrl } from './pdf/images.js'

// 'wb-asset:<hash>'-bronnen kunnen niet direct in een Image/canvas —
// eerst via het IDB-archief naar een blob-URL resolven.
async function resolveAssetSrc(src) {
  if (!isAssetRefSrc(src)) return src
  const url = await ensureAssetObjectUrl(src)
  if (!url) throw new Error('archief-afbeelding niet beschikbaar')
  return url
}

export function clampCrop(rect, w, h) {
  const x = Math.max(0, Math.min(w - 1, rect.x))
  const y = Math.max(0, Math.min(h - 1, rect.y))
  const cw = Math.max(1, Math.min(w - x, rect.w))
  const ch = Math.max(1, Math.min(h - y, rect.h))
  return { x, y, w: cw, h: ch }
}

/**
 * transformAsset(src, {crop, rotate, flipH, flipV})
 *   crop:   {x,y,w,h} in pixels van de BRON-afbeelding
 *   rotate: graden (veelvouden van 90)
 *   flipH/flipV: spiegeling
 * → {src: dataURL, w, h} van het resultaat in pixels.
 */
export async function transformAsset(src, { crop = null, rotate = 0, flipH = false, flipV = false } = {}) {
  const img = await loadImage(src)
  const iw = img.naturalWidth, ih = img.naturalHeight
  const r = crop ? clampCrop(crop, iw, ih) : { x: 0, y: 0, w: iw, h: ih }
  const deg = ((Math.round(rotate / 90) * 90) % 360 + 360) % 360
  const swap = deg === 90 || deg === 270
  const cw = swap ? r.h : r.w
  const ch = swap ? r.w : r.h
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(cw))
  canvas.height = Math.max(1, Math.round(ch))
  const ctx = canvas.getContext('2d')
  ctx.translate(canvas.width / 2, canvas.height / 2)
  ctx.rotate((deg * Math.PI) / 180)
  ctx.scale(flipH ? -1 : 1, flipV ? -1 : 1)
  // drawImage met bronrect; na rotatie/flip is de doelrect gecentreerd
  // met de ONGEROTEERDE afmetingen (canvas-rotatie doet de rest)
  ctx.drawImage(img, r.x, r.y, r.w, r.h, -r.w / 2, -r.h / 2, r.w, r.h)
  return { src: canvas.toDataURL('image/png'), w: canvas.width, h: canvas.height }
}

/** Bestand → dataURL (voor "vervang afbeelding"). */
export function fileToDataURL(file) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader()
    fr.onload = () => resolve(fr.result)
    fr.onerror = () => reject(new Error('lezen mislukt'))
    fr.readAsDataURL(file)
  })
}

/** Natuurlijke maat van een dataURL-afbeelding. */
export async function imageSize(src) {
  const img = await loadImage(src)
  return { w: img.naturalWidth, h: img.naturalHeight }
}

// ---------- ImageTools --------------------------------------------------------

export class ImageTools {
  /**
   * @param getEditor  () => QD-Editor van de actieve pagina (of null)
   * @param getBoard   () => board-element (position:relative) voor overlays
   */
  constructor({ getEditor, getBoard }) {
    this.getEditor = getEditor
    this.getBoard = getBoard
    this.bar = null
    this.cropOv = null
    this.shapeId = null
    this._crop = null // {rect(page units), drag}
  }

  _editor() { return this.getEditor?.() || null }
  _board() { return this.getBoard?.() || null }
  _shape() {
    const ed = this._editor()
    if (!ed || this.shapeId == null) return null
    const s = ed.store.get(this.shapeId)
    return s && s.type === 'image' ? s : null
  }

  /** Door App aangeroepen bij selection/camera-wijziging. */
  sync() {
    const ed = this._editor()
    if (!ed) { this._hideBar(); return }
    const sel = [...(ed.selection || [])]
    let img = null
    if (sel.length === 1) {
      const s = ed.store.get(sel[0])
      if (s && s.type === 'image' && s.props?.assetId) img = s
    }
    if (!img) { this.shapeId = null; this._hideBar(); return }
    this.shapeId = img.id
    this._showBar(img)
  }

  // ---------- actiebalk ----------
  _showBar(shape) {
    const board = this._board()
    const ed = this._editor()
    if (!board || !ed) return
    if (!this.bar) {
      this.bar = document.createElement('div')
      this.bar.className = 'img-bar'
      this.bar.innerHTML = `
        <button data-a="crop" title="${t('whiteboard.images.crop')}">⬚ ${t('whiteboard.images.crop')}</button>
        <button data-a="rot" title="${t('whiteboard.images.rotate_title')}">⟳ ${t('whiteboard.images.rotate')}</button>
        <button data-a="flipH" title="${t('whiteboard.images.flip_h')}">⇋</button>
        <button data-a="flipV" title="${t('whiteboard.images.flip_v')}">⇅</button>
        <button data-a="replace" title="${t('whiteboard.images.replace_title')}">⇄ ${t('whiteboard.images.replace')}</button>`
      this.bar.addEventListener('click', (e) => {
        const a = e.target.closest('button')?.dataset.a
        if (a) this._act(a)
      })
      board.appendChild(this.bar)
    }
    this.bar.style.display = 'flex'
    // positioneer net boven de shape (viewport-coords = board-lokaal)
    const p1 = ed.pageToScreen(shape.x, shape.y)
    const p2 = ed.pageToScreen(shape.x + shape.props.w, shape.y + shape.props.h)
    const bw = board.clientWidth, bh = board.clientHeight
    const bwid = this.bar.offsetWidth || 260
    let left = (p1.x + p2.x) / 2 - bwid / 2
    left = Math.max(8, Math.min(bw - bwid - 8, left))
    let top = p1.y - 44
    if (top < 8) top = p2.y + 12 // geen ruimte boven → onder
    // de generieke selectie-balk (uitlijnen/sluiten) zweeft óók boven
    // de selectie — zet deze balk er direct boven, of eronder als de
    // bovenkant geen ruimte biedt. Nooit eroverheen.
    const selBar = board.querySelector('.sel-bar')
    if (selBar && selBar.style.display !== 'none' && selBar.offsetHeight) {
      const imgH = this.bar.offsetHeight || 30
      let t2 = selBar.offsetTop - imgH - 4
      if (t2 < 8) t2 = selBar.offsetTop + selBar.offsetHeight + 4
      top = t2
    }
    this.bar.style.left = left + 'px'
    this.bar.style.top = Math.max(8, Math.min(bh - 50, top)) + 'px'
  }

  _hideBar() {
    if (this.bar) this.bar.style.display = 'none'
  }

  // ---------- acties ----------
  async _act(kind) {
    const ed = this._editor()
    const shape = this._shape()
    if (!ed || !shape) return
    if (kind === 'crop') return this._startCrop(shape)
    if (kind === 'rot' || kind === 'flipH' || kind === 'flipV') {
      const asset = ed.store.asset(shape.props.assetId)
      if (!asset) return
      const opts = kind === 'rot' ? { rotate: 90 }
        : kind === 'flipH' ? { flipH: true } : { flipV: true }
      try {
        const out = await transformAsset(await resolveAssetSrc(asset.src), opts)
        this._apply(ed, shape, out, (s, a) => {
          // roteer 90°: w/h omwisselen rond het middelpunt
          if (kind === 'rot') {
            const cx = s.x + s.props.w / 2, cy = s.y + s.props.h / 2
            const w = s.props.h, h = s.props.w
            return { ...s, x: cx - w / 2, y: cy - h / 2, props: { ...s.props, w, h, assetId: a.id } }
          }
          return { ...s, props: { ...s.props, assetId: a.id } }
        })
      } catch (e) { console.warn('transform mislukt', e) }
      return
    }
    if (kind === 'replace') {
      const input = document.createElement('input')
      input.type = 'file'; input.accept = 'image/*'
      input.onchange = async () => {
        const f = input.files?.[0]
        if (!f) return
        try {
          const src = await fileToDataURL(f)
          const size = await imageSize(src)
          const assetId = 'asset:' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8)
          this._apply(ed, shape, { src, w: size.w, h: size.h }, (s, a) => {
            // behoud het kader; pas w/h aan aan de nieuwe aspectratio
            const ar = a.w / a.h, boxW = s.props.w, boxH = s.props.h
            let w = boxW, h = w / ar
            if (h > boxH) { h = boxH; w = h * ar }
            const cx = s.x + boxW / 2, cy = s.y + boxH / 2
            return { ...s, x: cx - w / 2, y: cy - h / 2,
                     props: { ...s.props, w, h, assetId: a.id } }
          })
        } catch (e) { console.warn('replace mislukt', e) }
      }
      input.click()
    }
  }

  /** Eén transactie: nieuwe asset + bijgewerkte shape. */
  _apply(ed, shape, out, shapeFn) {
    ed.store.transact(() => {
      const assetId = 'asset:' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8)
      ed.store.put({ id: assetId, typeName: 'asset', src: out.src, w: out.w, h: out.h })
      const next = shapeFn(shape, { id: assetId, ...out })
      ed.store.put(next)
    })
    ed.requestRender()
  }

  // ---------- bijsnijden ----------
  _startCrop(shape) {
    const board = this._board()
    const ed = this._editor()
    if (!board || !ed) return
    this._endCrop()
    const asset = ed.store.asset(shape.props.assetId)
    if (!asset) return
    const ov = document.createElement('div')
    ov.className = 'img-crop-ov'
    // dim-laag + crop-rect + 4 hoek-handles
    const dim = document.createElement('div'); dim.className = 'img-crop-dim'
    const rect = document.createElement('div'); rect.className = 'img-crop-rect'
    for (const c of ['nw', 'ne', 'sw', 'se']) {
      const h = document.createElement('div')
      h.className = 'img-crop-h ' + c; h.dataset.c = c
      rect.appendChild(h)
    }
    ov.append(dim, rect)
    const bar = document.createElement('div')
    bar.className = 'img-crop-bar'
    bar.innerHTML = `<button data-a="ok" class="primary">Toepassen</button><button data-a="cancel">Annuleren</button>`
    ov.appendChild(bar)
    board.appendChild(ov)
    this.cropOv = ov

    // initiele rect = volledige shape in PAGE units
    const r = { x: shape.x, y: shape.y, w: shape.props.w, h: shape.props.h }
    this._crop = { rect: { ...r }, drag: null }
    this._paintCrop()

    const toLocal = (e) => {
      const br = board.getBoundingClientRect()
      return { x: e.clientX - br.left, y: e.clientY - br.top }
    }
    const toPage = (e) => {
      const l = toLocal(e)
      return ed.screenToPage(l.x, l.y)
    }
    const MIN = 8 / ed.camera.z // min 8 screen-px in page units

    const down = (e) => {
      if (e.button !== 0) return
      // de knoppenbalk (Toepassen/Annuleren) zit ín ov — een klik
      // daarop mag de crop-rect niet resetten
      if (e.target.closest?.('.img-crop-bar')) return
      const l = toLocal(e)
      const rr = this._crop.rect
      const [x1, y1] = [ed.pageToScreen(rr.x, rr.y).x, ed.pageToScreen(rr.x, rr.y).y]
      const [x2, y2] = [ed.pageToScreen(rr.x + rr.w, rr.y + rr.h).x, ed.pageToScreen(rr.x + rr.w, rr.y + rr.h).y]
      const inRect = l.x >= x1 - 4 && l.x <= x2 + 4 && l.y >= y1 - 4 && l.y <= y2 + 4
      const hEl = e.target.closest?.('.img-crop-h')
      e.preventDefault(); e.stopPropagation()
      if (hEl) {
        this._crop.drag = { mode: 'resize', c: hEl.dataset.c, start: toPage(e), orig: { ...rr } }
      } else if (inRect) {
        this._crop.drag = { mode: 'move', start: toPage(e), orig: { ...rr } }
      } else {
        // nieuwe rect vanaf punt (geclampt op shape-bounds)
        const p = toPage(e)
        const ix = Math.max(shape.x, Math.min(shape.x + shape.props.w, p.x))
        const iy = Math.max(shape.y, Math.min(shape.y + shape.props.h, p.y))
        this._crop.rect = { x: ix, y: iy, w: 0, h: 0 }
        this._crop.drag = { mode: 'new', start: { x: ix, y: iy } }
      }
      window.addEventListener('pointermove', move)
      window.addEventListener('pointerup', up, { once: true })
    }
    const move = (e) => {
      const d = this._crop?.drag
      if (!d) return
      const p = toPage(e)
      const c = this._crop.rect
      if (d.mode === 'new') {
        const x0 = Math.min(d.start.x, p.x), y0 = Math.min(d.start.y, p.y)
        const x1 = Math.max(d.start.x, p.x), y1 = Math.max(d.start.y, p.y)
        c.x = x0; c.y = y0; c.w = x1 - x0; c.h = y1 - y0
      } else if (d.mode === 'move') {
        c.x = d.orig.x + (p.x - d.start.x)
        c.y = d.orig.y + (p.y - d.start.y)
      } else {
        // resize via hoek
        const o = d.orig
        let { x, y, w, h } = o
        const dx = p.x - d.start.x, dy = p.y - d.start.y
        if (d.c.includes('e')) w = o.w + dx
        if (d.c.includes('w')) { w = o.w - dx; x = o.x + dx }
        if (d.c.includes('s')) h = o.h + dy
        if (d.c.includes('n')) { h = o.h - dy; y = o.y + dy }
        if (w < MIN) { if (d.c.includes('w')) x = o.x + o.w - MIN; w = MIN }
        if (h < MIN) { if (d.c.includes('n')) y = o.y + o.h - MIN; h = MIN }
        Object.assign(c, { x, y, w, h })
      }
      // clamp binnen shape-bounds
      const bx = shape.x, by = shape.y, bw = shape.props.w, bh = shape.props.h
      c.x = Math.max(bx, Math.min(bx + bw - Math.max(MIN, c.w), c.x))
      c.y = Math.max(by, Math.min(by + bh - Math.max(MIN, c.h), c.y))
      c.w = Math.min(c.w, bw); c.h = Math.min(c.h, bh)
      this._paintCrop()
    }
    const up = () => {
      window.removeEventListener('pointermove', move)
      this._crop.drag = null
    }
    ov.addEventListener('pointerdown', down)
    bar.querySelector('[data-a=ok]').onclick = () => this._applyCrop(shape, asset)
    bar.querySelector('[data-a=cancel]').onclick = () => this._endCrop()
    this._hideBar()
  }

  _paintCrop() {
    const ov = this.cropOv, c = this._crop?.rect
    if (!ov || !c) return
    const ed = this._editor()
    const p1 = ed.pageToScreen(c.x, c.y)
    const p2 = ed.pageToScreen(c.x + c.w, c.y + c.h)
    const rect = ov.querySelector('.img-crop-rect')
    rect.style.left = p1.x + 'px'; rect.style.top = p1.y + 'px'
    rect.style.width = Math.max(4, p2.x - p1.x) + 'px'
    rect.style.height = Math.max(4, p2.y - p1.y) + 'px'
  }

  async _applyCrop(shape, asset) {
    const c = this._crop?.rect
    this._endCrop()
    if (!c || c.w < 4 || c.h < 4) return
    const ed = this._editor()
    if (!ed) return
    // page-units → asset-pixels
    const sx = asset.w / shape.props.w, sy = asset.h / shape.props.h
    const cropPx = clampCrop({
      x: (c.x - shape.x) * sx, y: (c.y - shape.y) * sy,
      w: c.w * sx, h: c.h * sy,
    }, asset.w, asset.h)
    try {
      const out = await transformAsset(await resolveAssetSrc(asset.src), { crop: cropPx })
      // de gecropte regio wordt de nieuwe shape op dezelfde plek/maat
      ed.store.transact(() => {
        const assetId = 'asset:' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8)
        ed.store.put({ id: assetId, typeName: 'asset', src: out.src, w: out.w, h: out.h })
        ed.store.put({ ...shape, x: c.x, y: c.y,
          props: { ...shape.props, w: c.w, h: c.h, assetId } })
      })
      ed.requestRender()
    } catch (e) { console.warn('crop mislukt', e) }
  }

  _endCrop() {
    if (this.cropOv) { this.cropOv.remove(); this.cropOv = null }
    this._crop = null
  }

  destroy() { this._hideBar(); this._endCrop() }
}
