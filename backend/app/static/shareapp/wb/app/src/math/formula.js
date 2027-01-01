// Formule-objecten — WYSIWYG-wiskunde op het canvas.
//
// Drie strikt gescheiden lagen:
//   1. MathLive  = visuele editor (alleen UI, lazy-loaded)
//   2. LaTeX/MathJSON = canonieke formuledata (props.latex vereist;
//      props.mathjson preferred maar kan null zijn — MathLive 0.111
//      removed getValue('math-json') zonder Compute Engine)
//   3. parseExpr =.ongewijzigd; alleen voor 'function'-objecten
//
// De formuledata is de BRON VAN WAARHEID. props.imgRef wijst naar een
// PNG in het IndexedDB-archief — dat is uitsluitend een vervangbare
// rendercache: bij missende cache kan hij opnieuw gerenderd worden.
//
// Renderpad: <math-field> (offscreen) → shadow-DOM serialiseren →
// SVG <foreignObject> met inline KaTeX-fonts (data-URI's, want SVG-
// images mogen geen externe resources laden) → canvas → PNG-blob.

import { storePdfImage, decodedImage, ensureImage } from '../pdf/images.js'

export const FORMULA_VERSION = 2 // v2: atom-render fix + leeg-raster guard
// ingestelde weergavehoogte in wiskundecoördinaten (scale default 48px)
export const FORMULA_H = 0.9
const RASTER_FONT_PX = 30   // interne rendergrootte
const SUPERSAMPLE = 3       // scherp bij inzoomen

let mlLib = null
async function mathlive() {
  if (!mlLib) mlLib = await import('../../vendor/mathlive/mathlive.min.mjs')
  return mlLib
}

// ---------- CSS + fonts voor de SVG-render -------------------------------------

let formulaCssPromise = null
function formulaCss() {
  if (formulaCssPromise) return formulaCssPromise
  formulaCssPromise = (async () => {
    const base = new URL('../../vendor/mathlive/', import.meta.url)
    const [staticCss, fontsCss] = await Promise.all([
      fetch(new URL('mathlive-static.css', base)).then((r) => r.text()),
      fetch(new URL('mathlive-fonts.css', base)).then((r) => r.text()),
    ])
    // font-face-blokken herschrijven met data-URI fonts (SVG-image
    // context blokkeert externe url()'s)
    const b64 = (buf) => {
      let s = ''
      const u8 = new Uint8Array(buf)
      for (let i = 0; i < u8.length; i += 0x8000)
        s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000))
      return btoa(s)
    }
    const blocks = fontsCss.match(/@font-face\{[^}]+\}/g) || []
    const fontCss = []
    for (const block of blocks) {
      const m = block.match(/url\((fonts\/[^)]+)\)/)
      if (!m) continue
      let buf
      try { buf = await (await fetch(new URL(m[1], base))).arrayBuffer() }
      catch { continue } // één ontbrekende font mag de hele render niet breken
      fontCss.push(block.replace(m[0], `url(data:font/woff2;base64,${b64(buf)})`))
    }
    return staticCss + '\n' + fontCss.join('\n')
  })()
  // een mislukte fetch/promise mag niet permanent gecachet worden
  formulaCssPromise.catch(() => { formulaCssPromise = null })
  return formulaCssPromise
}

// ---------- rasterizer -----------------------------------------------------------

// Rendert een formule naar PNG. Input: {latex} of {mathjson}.
// returned {blob, pxW, pxH} — px-afmetingen van de NATUURLIJKE render.
export async function rasterizeFormula({ latex = null, mathjson = null } = {}, { fontPx = RASTER_FONT_PX } = {}) {
  await mathlive() // registreert <math-field>
  const host = document.createElement('div')
  host.style.cssText = 'position:fixed;left:-10000px;top:0;visibility:hidden;pointer-events:none;'
  document.body.appendChild(host)
  try {
    const mf = document.createElement('math-field')
    mf.setAttribute('math-virtual-keyboard-policy', 'manual')
    mf.style.fontSize = fontPx + 'px'
    mf.style.color = '#000' // raster is-theme-onafhankelijk; tint via obj.color later
    host.appendChild(mf)
    // MathJSON is canoniek; LaTeX is de fallback-representatie.
    // BELANGRIJK: mf.value= / mf.setValue() vullen in MathLive 0.111 de
    // atom-DOM NIET (alleen het model) — de gerenderde ML__latex-spans
    // blijven leeg en de SVG-raster komt volledig transparant uit
    // ("formule verdwijnt na herstart"-bug). executeCommand('insert',
    // …) rendert wél direct; LaTeX is valide keystroke-input
    // (smartMode parseert \frac e.d. correct).
    let populated = false
    if (mathjson != null) {
      try { mf.setValue(mathjson, 'math-json'); populated = true } catch { /* val terug op latex */ }
    }
    if (!populated && latex != null) {
      try { mf.executeCommand('insert', latex); populated = true } catch { /* negeer */ }
    }
    if (!populated && latex != null) mf.value = latex // laatste redmiddel
    // wacht tot MathLive + fonts klaar zijn
    try { await mf.updateComplete } catch { /* niet-Lit-element → negeer */ }
    await document.fonts.ready
    // J3-G.5: poll i.p.v. vaste 40 ms-slaap — de atom-DOM is
    // meestal binnen ~10–20 ms gevuld; de guard blijft (bounded
    // 120 ms) dus een te trage render faalt nog steeds veilig.
    const probeDeadline = (typeof performance !== 'undefined' && performance.now)
      ? performance.now() + 120 : Date.now() + 120
    let probe = null
    while (true) {
      probe = mf.shadowRoot?.querySelector('.ML__latex')
      if (probe && probe.textContent.trim()) break
      const now = (typeof performance !== 'undefined' && performance.now)
        ? performance.now() : Date.now()
      if (now >= probeDeadline) break
      await new Promise((r) => setTimeout(r, 8))
    }
    // atoms pas gevuld als de ML__latex-content er staat;
    // zonder deze guard zou een leeg model als "succes" rasteren
    if (!probe || !probe.textContent.trim()) {
      throw new Error('formule-atomen niet gerenderd (MathLive-model leeg)')
    }
    const rect = mf.getBoundingClientRect()
    const w = Math.max(8, Math.ceil(rect.width))
    const h = Math.max(8, Math.ceil(rect.height))
    // shadow-DOM serialiseren (ML__-spans); fallback op light DOM
    const inner = mf.shadowRoot?.innerHTML || mf.innerHTML
    if (!inner || !inner.trim()) throw new Error('formule leverde geen markup op')
    const css = await formulaCss()
    const W = w * SUPERSAMPLE, H = h * SUPERSAMPLE
    const svg =
      `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">` +
      `<foreignObject width="${W}" height="${H}">` +
      `<div xmlns="http://www.w3.org/1999/xhtml" style="font-size:${fontPx * SUPERSAMPLE}px;line-height:1.2;">` +
      `<style>${css}</style>${inner}</div>` +
      `</foreignObject></svg>`
    const img = new Image()
    await new Promise((res, rej) => {
      img.onload = res
      img.onerror = () => rej(new Error('formule-SVG kon niet worden gerasterd'))
      img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg)
    })
    const canvas = document.createElement('canvas')
    canvas.width = W; canvas.height = H
    const ctx = canvas.getContext('2d')
    ctx.drawImage(img, 0, 0)
    // leeg-raster detecteren: een volledig transparante PNG mag nooit
    // als imgRef gecachet worden — die zou de formule permanent
    // onzichtbaar maken (de cache-hit-pad rendert hem één-op-één)
    const px = ctx.getImageData(0, 0, W, H).data
    let inked = false
    for (let i = 3; i < px.length; i += 4) {
      if (px[i] > 8) { inked = true; break }
    }
    if (!inked) throw new Error('formule-raster is volledig transparant')
    const blob = await new Promise((res, rej) =>
      canvas.toBlob((b) => (b ? res(b) : rej(new Error('PNG-conversie mislukt'))), 'image/png'))
    return { blob, pxW: w, pxH: h }
  } finally {
    host.remove()
  }
}

// ---------- object-koppeling -------------------------------------------------------

//lopende renders per object dedupen (WeakMap: geen geheugenlek;
// objecten die een retry nodig hebben na fout starten gewoon opnieuw)
const inflight = new WeakMap()

// Async: rasteriseer + archiveer + gave obj.props.imgRef terug.
// Werkt zowel voor nieuwe als bestaande objecten (cache-herstel).
export function ensureFormulaImage(o) {
  if (!o || typeof o !== 'object') return Promise.resolve(null)
  const running = inflight.get(o)
  if (running) return running
  const p = _ensureFormulaImage(o).finally(() => inflight.delete(o))
  inflight.set(o, p)
  return p
}

async function _ensureFormulaImage(o) {
  const p = o?.props
  if (!p?.mathjson && !p?.latex) return null
  // Cache-hit alleen voor de HUIDIGE rasterversie: v1 kon volledig
  // transparante PNG's opslaan (MathLive-atom bug) en die decoderen
  // gewoon — zonder versiebump bleef een "verdwenen" formule voor
  // altijd onzichtbaar.
  if (p.imgRef && (p.v ?? 1) === FORMULA_VERSION) {
    const img = await ensureImage(p.imgRef).catch(() => null)
    if (img) return p.imgRef
  }
  const firstRender = !p.pxW // eerste raster bepaalt de echte aspectratio
  const { blob, pxW, pxH } = await rasterizeFormula({ latex: p.latex, mathjson: p.mathjson })
  p.imgRef = await storePdfImage(blob)
  p.pxW = pxW; p.pxH = pxH
  p.v = FORMULA_VERSION
  // decode-pad warmen: formulaLayerFor is sync en ziet alleen de
  // gedecodeerde cache — zonder dit blijft de placeholder staan tot
  // de eerstvolgende prefetch
  await ensureImage(p.imgRef).catch(() => null)
  if (firstRender && pxH > 0 && p.h > 0) {
    // adopteer de werkelijke beeldverhouding in de math-eenheden;
    // latere renders/resize laten w bewust ongemoeid
    p.w = p.h * (pxW / pxH)
  }
  return p.imgRef
}

// Sync: gedecodeerde bitmap voor renderMathObjects (null = nog niet klaar)
export function formulaLayerFor(o) {
  const ref = o?.props?.imgRef
  if (!ref) return null
  const img = decodedImage(ref)
  return img ? { img, w: o.props.w, h: o.props.h } : null
}

// Async variant voor prefetch/routes die wél op de bitmap wachten
export async function ensureFormulaLayer(o) {
  await ensureFormulaImage(o)
  return formulaLayerFor(o)
}
