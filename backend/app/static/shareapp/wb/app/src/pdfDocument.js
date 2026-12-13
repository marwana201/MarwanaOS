// Minimale PDF-generator zonder dependencies.
//
// Elke whiteboard-pagina is één JPEG-afbeelding (DCTDecode) op een
// eigen PDF-pagina. Geen printdialoog, geen externe libs — de bytes
// worden hier direct opgebouwd en als .pdf gedownload.
//
// pdfPageSize(pxW, pxH)   → {w,h} in pt voor de MediaBox
// buildPdf(pages)         → Uint8Array (pages: [{jpeg: Uint8Array, pxW, pxH}])

const PT = 72 / 96 // px @96dpi → pt

/** MediaBox in pt: breedte max 595pt, hoogte max 842pt, aspect behouden. */
export function pdfPageSize(pxW, pxH) {
  const aw = Math.max(1, pxW * PT), ah = Math.max(1, pxH * PT)
  const s = Math.min(539 / aw, 786 / ah, 1)
  return { w: Math.round(aw * s * 100) / 100, h: Math.round(ah * s * 100) / 100 }
}

/** dataURL (jpeg) of bytes → Uint8Array. */
export function dataUrlBytes(dataUrl) {
  const b64 = String(dataUrl).split(',')[1] || ''
  const bin = atob(b64)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out
}

const enc = new TextEncoder()

const SHEET_PT = {
  'a4-portrait':  { w: 595.28, h: 841.89 }, 'a4-landscape': { w: 841.89, h: 595.28 },
  'a3-portrait':  { w: 841.89, h: 1190.55 }, 'a3-landscape': { w: 1190.55, h: 841.89 },
}

/** Bouwt een complete PDF (versie 1.4) met één afbeelding per pagina.
 *  sheetFormat: A4/A3-code → alle pagina's op die MediaBox;
 *  'auto'/null → MediaBox volgt de beeldverhouding (max A4-grootte). */
export function buildPdf(pages, sheetFormat = null) {
  const sheet = SHEET_PT[sheetFormat] || null
  // objecten: [body(Uint8Array|string), genRef?] — we bouwen offsets later
  const chunks = [] // Uint8Array of string
  let len = 0
  const push = (c) => {
    const b = typeof c === 'string' ? enc.encode(c) : c
    chunks.push(b); len += b.length
  }

  // object-nummers: 1=catalog, 2=pages, per pagina: page, content, image
  const n = pages.length
  const pageObj = (i) => 3 + i * 3
  const contentObj = (i) => 4 + i * 3
  const imageObj = (i) => 5 + i * 3
  const kids = pages.map((_, i) => `${pageObj(i)} 0 R`).join(' ')

  const offsets = [] // byte-offset per objectnummer
  const objStart = (num) => { offsets[num] = len; push(`${num} 0 obj\n`) }
  const objEnd = () => push('endobj\n')

  push('%PDF-1.4\n%\xE2\xE3\xCF\xD3\n')

  objStart(1)
  push('<< /Type /Catalog /Pages 2 0 R >>\n'); objEnd()
  objStart(2)
  push(`<< /Type /Pages /Kids [${kids}] /Count ${n} >>\n`); objEnd()

  pages.forEach((p, i) => {
    const { w, h } = sheet || pdfPageSize(p.pxW, p.pxH)
    // margin 28pt, contain-fit gecentreerd
    const m = 28
    const aw = w - 2 * m, ah = h - 2 * m
    const s = Math.min(aw / p.pxW, ah / p.pxH) // pt per px-schaal
    const dw = p.pxW * s, dh = p.pxH * s
    const dx = m + (aw - dw) / 2, dy = m + (ah - dh) / 2

    objStart(pageObj(i))
    push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${w} ${h}] ` +
         `/Resources << /XObject << /Im${i} ${imageObj(i)} 0 R >> >> ` +
         `/Contents ${contentObj(i)} 0 R >>\n`); objEnd()

    objStart(contentObj(i))
    const stream = `q ${dw} 0 0 ${dh} ${dx} ${dy} cm /Im${i} Do Q\n`
    push(`<< /Length ${enc.encode(stream).length} >>\nstream\n${stream}endstream\n`); objEnd()

    objStart(imageObj(i))
    push(`<< /Type /XObject /Subtype /Image /Width ${p.pxW} /Height ${p.pxH} ` +
         `/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode ` +
         `/Length ${p.jpeg.length} >>\nstream\n`)
    push(p.jpeg)
    push('\nendstream\n'); objEnd()
  })

  const xrefPos = len
  const total = 2 + n * 3 + 1 // objectnummers 0..(2+3n)
  push(`xref\n0 ${total}\n`)
  push('0000000000 65535 f \n')
  for (let num = 1; num <= 2 + n * 3; num++) {
    const off = offsets[num] || 0
    push(`${String(off).padStart(10, '0')} 00000 n \n`)
  }
  push(`trailer\n<< /Size ${total} /Root 1 0 R >>\nstartxref\n${xrefPos}\n%%EOF`)

  const out = new Uint8Array(len)
  let o = 0
  for (const c of chunks) { out.set(c, o); o += c.length }
  return out
}

/** Uint8Array → Blob voor download. */
export function pdfBlob(bytes) {
  return new Blob([bytes], { type: 'application/pdf' })
}
