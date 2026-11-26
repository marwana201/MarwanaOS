// PDF-import: rendert PDF-pagina's met pdf.js (Apache-2.0, vendored in
// app/vendor/pdfjs/) naar scherpe rasterafbeeldingen en zet ze als
// whiteboard-pagina's met de afbeelding als ACHTERGRONDLAG
// (page.extensions.pdf). De origemenele PDF blijft ongemoeid — wij lezen
// hem alleen.
//
// Schaalkeuze: ~200dpi is scherp op digiborden zonder enorme blob's;
// bij grote documenten (>24 pagina's) zakken we naar ~140dpi om het
// IndexedDB-archief en geheugen beheersbaar te houden.

import { storePdfImage } from './images.js'

// pdf.js (~350KB) alleen laden als er daadwerkelijk een PDF wordt geopend.
let pdfjsLib = null
async function pdfjs() {
  if (!pdfjsLib) {
    pdfjsLib = await import('../../vendor/pdfjs/pdf.min.mjs')
    pdfjsLib.GlobalWorkerOptions.workerSrc =
      new URL('../../vendor/pdfjs/pdf.worker.min.mjs', import.meta.url).href
  }
  return pdfjsLib
}

const LONG_SIDE_TARGET = 2200 // px, max rasterdimensie
const MAX_PAGES_BIG = 24

export class PdfImportError extends Error {}

// Laadt pdf.js-document; gooien PdfImportError bij ongeldige PDF's.
export async function openPdf(fileOrData) {
  try {
    const lib = await pdfjs()
    const data = fileOrData instanceof ArrayBuffer || ArrayBuffer.isView(fileOrData)
      ? fileOrData
      : await fileOrData.arrayBuffer()
    const task = lib.getDocument({ data })
    return await task.promise
  } catch (e) {
    throw new PdfImportError(`PDF kon niet worden geopend: ${e?.message || e}`)
  }
}

// Rendert één PDF-pagina naar een JPEG-blob (witte basis voor transparantie).
// returned {blob, wPt, hPt}
async function renderPage(pdfPage, targetLongSide) {
  const viewport0 = pdfPage.getViewport({ scale: 1 })
  const wPt = viewport0.width, hPt = viewport0.height
  const longSide = Math.max(wPt, hPt)
  const scale = Math.min(targetLongSide / longSide, 4)
  const viewport = pdfPage.getViewport({ scale })
  const canvas = document.createElement('canvas')
  canvas.width = Math.ceil(viewport.width)
  canvas.height = Math.ceil(viewport.height)
  const ctx = canvas.getContext('2d', { alpha: false })
  ctx.fillStyle = '#ffffff'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  await pdfPage.render({ canvasContext: ctx, viewport, background: 'white' }).promise
  const blob = await new Promise((res, rej) =>
    canvas.toBlob((b) => (b ? res(b) : rej(new Error('canvas naar blob mislukt'))), 'image/jpeg', 0.92))
  return { blob, wPt, hPt }
}

// Importeert een hele PDF: returned array van
//   { ref, w, h, pageNumber, title }
//.ready voor Page-aanmaak. onProgress(done,total,label) optioneel.
export async function renderPdfPages(pdfDoc, { onProgress, signal } = {}) {
  const total = pdfDoc.numPages
  const longSide = total > MAX_PAGES_BIG ? 1400 : LONG_SIDE_TARGET
  const out = []
  for (let n = 1; n <= total; n++) {
    if (signal?.aborted) throw new PdfImportError('Import geannuleerd')
    const page = await pdfDoc.getPage(n)
    try {
      const { blob, wPt, hPt } = await renderPage(page, longSide)
      const ref = await storePdfImage(blob)
      out.push({
        ref,
        w: Math.round(wPt * 10) / 10,
        h: Math.round(hPt * 10) / 10,
        pageNumber: n,
      })
    } finally {
      page.cleanup?.()
    }
    onProgress?.(n, total)
  }
  return out
}

// Handige one-shot: file -> gerenderde pagina-definities.
export async function importPdfFile(file, opts = {}) {
  const doc = await openPdf(file)
  try {
    return await renderPdfPages(doc, opts)
  } finally {
    await doc.destroy().catch(() => {})
  }
}
