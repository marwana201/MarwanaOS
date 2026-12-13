// .mwbd archiefformaat (3C.6.5) — standalone documentcontainer.
//
// Een geëxporteerd .mwbd is een ZIP-archief (store-only, géén compressie:
// JPEG/PNG-blobs zijn al gecomprimeerd) met drie soorten entries:
//
//   manifest.json    archief-versie, metadata, bestandsindex met sha256
//   document.json    ONGEWIJJZIGD WhiteboardDocument.toJSON()
//   images/<sha256>  content-addressed blobs uit het IDB-archief
//
// De sha256-referenties in document.json (extensions.pdf.ref en
// math.objects[].props.imgRef) worden NIET herschreven: de archief-entry
// heet images/<hash> en komt bij import als IDB-key terug — dedupe en
// cache-herstel (€ensureFormulaCaches, prefetch) werken ongewijzigd.
//
// Export is strikt: élke ref moet een intacte blob met matchende hash
// hebben, anders wordt er géén download gestart. Import valideert het
// volledige archief (ZIP-structuur, CRC32, sha256, manifest-dekking,
// pad-traversal, limieten) voordat er ook maar één byte naar IndexedDB
// of de documentstore gaat — een mislukte import kan het huidige
// document nooit wijzigen. Behalve legacy-JSON (.mwbd v1): dat wordt
// via de bestaande fromJSON-pipeline gelezen; PDF-afbeeldingen ontbraken
// dan per definitie (oude exports bevatten ze nooit) en worden als
// waarschuwing gerapporteerd, formules zelfhelen via hun LaTeX-bron.

import { WhiteboardDocument } from './document.js'
import { imageRefsInPages, imageArchive, sha256Hex } from './pdf/images.js'

export const ARCHIVE_FORMAT = 'MarwanaOSWhiteboardArchive'
// v2 (WP-GEOGEBRA-03): optionele geogebra/<fileId>.ggb-entries +
// manifest.geogebra {fileId: naam}. v1-archieven (zonder geo) blijven
// volledig leesbaar — ze bevatten simpelweg geen geo-entries.
export const ARCHIVE_VERSION = 2
export const ARCHIVE_READ_VERSIONS = new Set([1, 2])
export const ARCHIVE_MIME = 'application/vnd.marwanaos.mwbd+zip'

// fileId's komen van de GeoGebra-host (_ID_RE: ^[a-z0-9][a-z0-9-]{0,60}$)
// en worden in archiefnamen ge-embed — zelfde strikte regex hier.
export const GEO_FILE_ID_RE = /^[a-z0-9][a-z0-9-]{0,60}$/
const GEO_ENTRY_RE = /^geogebra\/([a-z0-9][a-z0-9-]{0,60})\.ggb$/

export const LIMITS = {
  maxEntries: 2048,
  maxEntryBytes: 256 * 1024 * 1024,   // per entry, ongecomprimeerd
  maxTotalBytes: 768 * 1024 * 1024,   // som van alle entry-groottes
  maxZipBytes: 1024 * 1024 * 1024,    // input-bestand
}

export class MwbdError extends Error {
  constructor(message, code = 'MWBD') {
    super(message)
    this.name = 'MwbdError'
    this.code = code
  }
}

const enc = new TextEncoder()
const dec = new TextDecoder()

// ---------- CRC32 -------------------------------------------------------------

const CRC_TABLE = (() => {
  const t = new Uint32Array(256)
  for (let n = 0; n < 256; n++) {
    let c = n
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1
    t[n] = c >>> 0
  }
  return t
})()

export function crc32(buf) {
  let c = 0xFFFFFFFF
  for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xFF] ^ (c >>> 8)
  return (c ^ 0xFFFFFFFF) >>> 0
}

// ---------- ZIP writer (store-only) --------------------------------------------
// entries: [{name, data:Uint8Array}] — write-only, geen validatie van
// namen: de reader is de strikte poortwachter (tests maken er bewust
// ongeldige archieven mee).

export function zipStore(entries) {
  const now = new Date()
  const dosTime = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1)
  const dosDate = (((now.getFullYear() - 1980) & 0x7F) << 9) | ((now.getMonth() + 1) << 5) | now.getDate()

  const nameBytes = entries.map((e) => enc.encode(e.name))
  const localSize = entries.reduce((s, e, i) => s + 30 + nameBytes[i].length + e.data.length, 0)
  const cdSize = entries.reduce((s, e, i) => s + 46 + nameBytes[i].length, 0)
  const total = localSize + cdSize + 22

  const out = new Uint8Array(total)
  const dv = new DataView(out.buffer)
  let p = 0
  const offsets = []

  entries.forEach((e, i) => {
    const name = nameBytes[i]
    const crc = crc32(e.data)
    const size = e.data.length
    offsets.push(p)
    dv.setUint32(p, 0x04034B50, true); p += 4
    dv.setUint16(p, 20, true); p += 2        // version needed
    dv.setUint16(p, 0, true); p += 2         // flags
    dv.setUint16(p, 0, true); p += 2         // method: store
    dv.setUint16(p, dosTime, true); p += 2
    dv.setUint16(p, dosDate, true); p += 2
    dv.setUint32(p, crc, true); p += 4
    dv.setUint32(p, size, true); p += 4      // compressed size
    dv.setUint32(p, size, true); p += 4      // uncompressed size
    dv.setUint16(p, name.length, true); p += 2
    dv.setUint16(p, 0, true); p += 2         // extra len
    out.set(name, p); p += name.length
    out.set(e.data, p); p += size
  })

  const cdStart = p
  entries.forEach((e, i) => {
    const name = nameBytes[i]
    const crc = crc32(e.data)
    const size = e.data.length
    dv.setUint32(p, 0x02014B50, true); p += 4
    dv.setUint16(p, 20, true); p += 2        // version made by
    dv.setUint16(p, 20, true); p += 2        // version needed
    dv.setUint16(p, 0, true); p += 2         // flags
    dv.setUint16(p, 0, true); p += 2         // method: store
    dv.setUint16(p, dosTime, true); p += 2
    dv.setUint16(p, dosDate, true); p += 2
    dv.setUint32(p, crc, true); p += 4
    dv.setUint32(p, size, true); p += 4
    dv.setUint32(p, size, true); p += 4
    dv.setUint16(p, name.length, true); p += 2
    dv.setUint16(p, 0, true); p += 2         // extra len
    dv.setUint16(p, 0, true); p += 2         // comment len
    dv.setUint16(p, 0, true); p += 2         // disk start
    dv.setUint16(p, 0, true); p += 2         // internal attrs
    dv.setUint32(p, 0, true); p += 4         // external attrs
    dv.setUint32(p, offsets[i], true); p += 4
    out.set(name, p); p += name.length
  })
  const cdLen = p - cdStart

  dv.setUint32(p, 0x06054B50, true); p += 4
  dv.setUint16(p, 0, true); p += 2
  dv.setUint16(p, 0, true); p += 2
  dv.setUint16(p, entries.length, true); p += 2
  dv.setUint16(p, entries.length, true); p += 2
  dv.setUint32(p, cdLen, true); p += 4
  dv.setUint32(p, cdStart, true); p += 4
  dv.setUint16(p, 0, true); p += 2          // comment len
  return out
}

// ---------- ZIP reader ---------------------------------------------------------

// Generieke pad-controle: geen absolute paden, geen drive-letters, geen
// backslashes, geen '.'/'..'/lege segmenten, geen control-tekens.
function validateEntryName(name) {
  if (typeof name !== 'string' || !name || name.length > 240) {
    throw new MwbdError('Ongeldige of ontbrekende bestandsnaam in ZIP', 'ZIP_NAME')
  }
  if (/[\x00-\x1F\\]/.test(name) || name.startsWith('/') || /^[A-Za-z]:/.test(name)) {
    throw new MwbdError(`Onveilige bestandsnaam in archief: ${JSON.stringify(name)}`, 'ZIP_NAME')
  }
  for (const seg of name.split('/')) {
    if (!seg || seg === '.' || seg === '..') {
      throw new MwbdError(`Onveilige padsegment in archief: ${name}`, 'ZIP_NAME')
    }
  }
}

async function inflateRaw(data) {
  if (typeof DecompressionStream === 'undefined') {
    throw new MwbdError('ZIP-entry gebruikt deflate-compressie die deze browser niet ondersteunt', 'ZIP_METHOD')
  }
  try {
    const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw'))
    return new Uint8Array(await new Response(stream).arrayBuffer())
  } catch (e) {
    throw new MwbdError(`Deflate-decompressie mislukt: ${e?.message || e}`, 'ZIP_METHOD')
  }
}

// Leest een ZIP naar [{name, data:Uint8Array}]. Valideert EOCD,
// catalogus, lokale headers, duplicaten, overlappende data, CRC32,
// groottes en limieten. Method 0 (store) en 8 (deflate-raw) worden
// geaccepteerd; data-descriptors en versleuteling worden geweigerd.
export async function unzipStore(input) {
  const buf = input instanceof Uint8Array ? input : new Uint8Array(input)
  if (buf.length < 22) throw new MwbdError('Bestand is te klein voor een ZIP-archief', 'ZIP')
  const v = new DataView(buf.buffer, buf.byteOffset, buf.byteLength)
  const u16 = (o) => v.getUint16(o, true)
  const u32 = (o) => v.getUint32(o, true)

  // EOCD-record: scan de staart (max 64KB comment)
  const minPos = Math.max(0, buf.length - 22 - 65535)
  let eocd = -1
  for (let i = buf.length - 22; i >= minPos; i--) {
    if (u32(i) === 0x06054B50) { eocd = i; break }
  }
  if (eocd < 0) throw new MwbdError('Geen geldige ZIP-eindmarkering (EOCD) gevonden', 'ZIP')
  if (eocd + 22 + u16(eocd + 20) !== buf.length) {
    throw new MwbdError('Ongeldige ZIP-eindmarkering (afwijkende commentlengte)', 'ZIP')
  }
  const count = u16(eocd + 10)
  const cdSize = u32(eocd + 12)
  const cdOff = u32(eocd + 16)
  if (count > LIMITS.maxEntries) throw new MwbdError(`Te veel bestanden in archief (>${LIMITS.maxEntries})`, 'LIMIT')
  if (cdOff + cdSize > eocd) throw new MwbdError('Ongeldige ZIP-catalogus: directory buiten bestand', 'ZIP')

  const metas = []
  const names = new Set()
  const ranges = []
  let p = cdOff
  for (let i = 0; i < count; i++) {
    if (p + 46 > buf.length || u32(p) !== 0x02014B50) {
      throw new MwbdError(`Ongeldige ZIP-catalogus bij entry ${i + 1}`, 'ZIP')
    }
    const flags = u16(p + 8)
    const method = u16(p + 10)
    const crc = u32(p + 16)
    const csize = u32(p + 20)
    const usize = u32(p + 24)
    const nameLen = u16(p + 28)
    const extraLen = u16(p + 30)
    const comLen = u16(p + 32)
    const lho = u32(p + 42)
    const name = dec.decode(buf.subarray(p + 46, p + 46 + nameLen))
    p += 46 + nameLen + extraLen + comLen

    validateEntryName(name)
    if (names.has(name)) throw new MwbdError(`Dubbele bestandsnaam in archief: ${name}`, 'ZIP_DUP')
    names.add(name)
    if (flags & 0x0001) throw new MwbdError(`Versleutelde ZIP-entry niet toegestaan: ${name}`, 'ZIP_CRYPT')
    if (flags & 0x0008) throw new MwbdError(`Data-descriptor ZIP-entry niet ondersteund: ${name}`, 'ZIP')
    if (method !== 0 && method !== 8) {
      throw new MwbdError(`Onbekende ZIP-methode ${method} voor ${name}`, 'ZIP_METHOD')
    }
    if (csize > LIMITS.maxEntryBytes || usize > LIMITS.maxEntryBytes) {
      throw new MwbdError(`Entry te groot in archief: ${name}`, 'LIMIT')
    }
    // lokale header moet consistent zijn met de catalogus
    if (lho + 30 > buf.length || u32(lho) !== 0x04034B50) {
      throw new MwbdError(`Ontbrekende of ongeldig lokale ZIP-header voor ${name}`, 'ZIP')
    }
    const lNameLen = u16(lho + 26)
    const lExtraLen = u16(lho + 28)
    const lName = dec.decode(buf.subarray(lho + 30, lho + 30 + lNameLen))
    if (lName !== name) {
      throw new MwbdError(`Header-mismatch voor ${name}: catalogus vs lokaal`, 'ZIP')
    }
    if (u16(lho + 8) !== method || u32(lho + 14) !== crc || u32(lho + 18) !== csize || u32(lho + 22) !== usize) {
      throw new MwbdError(`Inconsistente ZIP-headers voor ${name}`, 'ZIP')
    }
    const dataStart = lho + 30 + lNameLen + lExtraLen
    if (dataStart + csize > buf.length) {
      throw new MwbdError(`Beschadigde ZIP-data voor ${name} (buiten bestand)`, 'ZIP')
    }
    ranges.push([dataStart, dataStart + csize])
    metas.push({ name, method, crc, csize, usize, dataStart })
  }

  // overlappende itemdata detecteren (gesorteerd → burenvergelijiking volstaat)
  ranges.sort((a, b) => a[0] - b[0])
  for (let i = 1; i < ranges.length; i++) {
    if (ranges[i][0] < ranges[i - 1][1]) {
      throw new MwbdError('Overlappende itemdata in ZIP-archief', 'ZIP')
    }
  }

  const total = metas.reduce((s, e) => s + e.usize, 0)
  if (total > LIMITS.maxTotalBytes) {
    throw new MwbdError(`Archief inhoud te groot (>${Math.round(LIMITS.maxTotalBytes / 1048576)}MB)`, 'LIMIT')
  }

  const out = []
  for (const e of metas) {
    let data = buf.subarray(e.dataStart, e.dataStart + e.csize)
    if (e.method === 8) data = await inflateRaw(data.slice())
    if (data.length !== e.usize) {
      throw new MwbdError(`Grootte-mismatch bij ${e.name} (header ${e.usize},  ${data.length})`, 'ZIP')
    }
    if (crc32(data) !== e.crc) {
      throw new MwbdError(`CRC32-fout in ${e.name} — archief is beschadigd`, 'ZIP_CRC')
    }
    out.push({ name: e.name, data })
  }
  return out
}

// ---------- manifest ------------------------------------------------------------

function parseManifest(raw) {
  let m
  try { m = JSON.parse(dec.decode(raw)) } catch {
    throw new MwbdError('manifest.json is geen geldige JSON', 'MANIFEST')
  }
  if (!m || typeof m !== 'object' || Array.isArray(m)) {
    throw new MwbdError('manifest.json heeft ongeldige vorm', 'MANIFEST')
  }
  if (m.format !== ARCHIVE_FORMAT) {
    throw new MwbdError(`Onbekend archiefformaat: ${JSON.stringify(m.format)}`, 'MANIFEST')
  }
  if (typeof m.archive_version !== 'number'
      || !ARCHIVE_READ_VERSIONS.has(m.archive_version)) {
    throw new MwbdError(`Niet-ondersteunde archiefversie: ${m.archive_version} (ondersteund: ${[...ARCHIVE_READ_VERSIONS].join(', ')})`, 'MANIFEST')
  }
  if (!Array.isArray(m.files)) {
    throw new MwbdError('manifest.json mist bestandslijst (files)', 'MANIFEST')
  }
  return m
}

const sha256Bytes = async (data) => sha256Hex(new Blob([data]))

// ---------- GeoGebra (WP-GEOGEBRA-03) -----------------------------------------
// Alle fileId's die een document daadwerkelijk refereert:
// extensions.geogebra.objects én .stash (stash-items kunnen via
// undo/redo opnieuw live worden — hun .ggb mag dus niet ontbreken).
export function geoReferencedIds(doc) {
  const ids = new Set()
  for (const p of doc?.pages || []) {
    const g = p?.extensions?.geogebra
    if (!g || typeof g !== 'object') continue
    for (const bag of [g.objects, g.stash]) {
      if (!bag || typeof bag !== 'object') continue
      for (const e of Object.values(bag)) {
        if (e && typeof e.fileId === 'string' && GEO_FILE_ID_RE.test(e.fileId)) {
          ids.add(e.fileId)
        }
      }
    }
  }
  return ids
}

// .ggb-bestanden zijn zelf ZIP's — billijke integriteitscontrole bij
// export/import: PK\x03\x04-magic vereist.
const GGB_MAGIC = [0x50, 0x4B, 0x03, 0x04]
export function isGgbPayload(data) {
  return data instanceof Uint8Array && data.length > 4
    && GGB_MAGIC.every((b, i) => data[i] === b)
}

// ---------- export ----------------------------------------------------------------

// Bouwt het volledige archief; gooit MwbdError als een verplichte
// afbeelding ontbreekt of corrupt is. `geogebra` is optioneel:
//   [{fileId, name, data:Uint8Array}] — alleen 파일en waarvan de
// fileId daadwerkelijk in het document voorkomt worden opgenomen
// (onreferenced files en dubbele fileId's worden overgeslagen).
// Retourneert een Blob die de caller pas daarna mag downloaden.
export async function buildMwbdArchive(doc, { onProgress, geogebra = null } = {}) {
  if (!doc) throw new MwbdError('Geen document om te exporteren', 'EXPORT')
  const docBytes = enc.encode(JSON.stringify(doc.toJSON()))
  const docSha = await sha256Bytes(docBytes)

  const arch = await imageArchive()
  const refs = [...imageRefsInPages(doc.pages)]
  const images = []
  const fileEntries = []
  let done = 0
  for (const ref of refs) {
    const blob = await arch.get(ref)
    if (!blob) {
      throw new MwbdError(
        `Vereiste archiefafbeelding ontbreekt in lokale opslag: ${ref} — export afgebroken`,
        'MISSING_IMAGE')
    }
    const bytes = new Uint8Array(await blob.arrayBuffer())
    const h = await sha256Bytes(bytes)
    if (h !== ref) {
      throw new MwbdError(
        `Archiefafbeelding is beschadigd (hash-mismatch): ${ref} — export afgebroken`,
        'HASH')
    }
    images.push({ hash: ref, data: bytes })
    fileEntries.push({ path: `images/${ref}`, sha256: ref, size: bytes.length })
    done++
    onProgress?.(done, refs.length)
  }

  // GeoGebra-constructies (WP-GEOGEBRA-03): alleen USED fileId's,
  // dedupe per fileId, strikt id-formaat, .ggb-magic vereist.
  const geoFiles = []
  const geoSeen = new Set()
  const geoNames = {}
  if (Array.isArray(geogebra)) {
    const referenced = geoReferencedIds(doc)
    for (const g of geogebra) {
      const fid = g && typeof g.fileId === 'string' ? g.fileId : ''
      if (!GEO_FILE_ID_RE.test(fid) || geoSeen.has(fid)) continue
      if (!referenced.has(fid)) continue   // niet gebruikt → niet mee
      const data = g.data instanceof Uint8Array ? g.data : null
      if (!data || data.length > LIMITS.maxEntryBytes) {
        throw new MwbdError(`GeoGebra-bestand ongeldig of te groot: ${fid}`, 'GEO')
      }
      if (!isGgbPayload(data)) {
        throw new MwbdError(`GeoGebra-bestand is geen geldige .ggb (zip): ${fid}`, 'GEO')
      }
      geoSeen.add(fid)
      geoFiles.push({ fileId: fid, data })
      const nm = typeof g.name === 'string' ? g.name.slice(0, 200) : ''
      if (nm) geoNames[fid] = nm
    }
  }
  for (const gf of geoFiles) {
    const h = await sha256Bytes(gf.data)
    fileEntries.push({ path: `geogebra/${gf.fileId}.ggb`, sha256: h, size: gf.data.length })
  }

  const manifest = {
    format: ARCHIVE_FORMAT,
    archive_version: ARCHIVE_VERSION,
    app: 'MarwanaOS Whiteboard',
    created_at: new Date().toISOString(),
    document: {
      document_id: doc.document_id,
      document_name: doc.document_name,
      modified_at: doc.modified_at,
      format_version: doc.format_version,
    },
    files: [
      { path: 'document.json', sha256: docSha, size: docBytes.length },
      ...fileEntries,
    ].sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0)),
    // v2: weergavenamen van meegeleverde constructies (optioneel;
    // older readers negeren onbekende manifest-velden)
    ...(Object.keys(geoNames).length ? { geogebra: geoNames } : {}),
  }
  const manBytes = enc.encode(JSON.stringify(manifest))

  const entries = [
    { name: 'document.json', data: docBytes },
    { name: 'manifest.json', data: manBytes },
    ...images.map((i) => ({ name: `images/${i.hash}`, data: i.data })),
    ...geoFiles.map((g) => ({ name: `geogebra/${g.fileId}.ggb`, data: g.data })),
  ].sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0))

  return new Blob([zipStore(entries)], { type: ARCHIVE_MIME })
}

// ---------- import -----------------------------------------------------------------

// Leest en valideert een .mwbd-bestand. Returnt:
//   { doc: WhiteboardDocument, images: [{hash, blob}], warnings: [], legacy: bool }
// Gooit MwbdError bij elk probleem — nog vóór er data naar IndexedDB
// of de documentstore gaat.
export async function readMwbdArchive(file) {
  const buf = await file.arrayBuffer()
  if (buf.byteLength > LIMITS.maxZipBytes) {
    throw new MwbdError('Bestand is te groot voor import', 'LIMIT')
  }
  // head-lezing moet bestanden <4 bytes tolereren: Uint8Array(buf,0,4)
  // zou daar een RangeError op geven i.p.v. een begrijpelijke fout.
  const head = buf.byteLength >= 4 ? new Uint8Array(buf, 0, 4) : new Uint8Array(0)
  const isZip = head.length === 4 && head[0] === 0x50 && head[1] === 0x4B && (head[2] === 3 || head[2] === 5 || head[2] === 7) && head[3] === 4

  if (!isZip) {
    // legacy JSON-.mwbd (vóór 3C.6.5): geen archief, geen afbeeldingen.
    let obj
    try { obj = JSON.parse(await file.text()) } catch (e) {
      throw new MwbdError(`Bestand is geen .mwbd-archief of JSON-document: ${e?.message || e}`, 'FORMAT')
    }
    const doc = WhiteboardDocument.fromJSON(obj)
    const warnings = []
    let pdfCount = 0
    for (const p of doc.pages) {
      if (p?.extensions?.pdf?.ref) pdfCount++
    }
    if (pdfCount > 0) {
      warnings.push(`${pdfCount} PDF-achtergrond(en) worden niet getoond — dit is een oud .mwbd-bestand zonder archiefafbeeldingen`)
    }
    return { doc, images: [], geogebra: [], warnings, legacy: true }
  }

  const entries = await unzipStore(new Uint8Array(buf))
  const byName = new Map(entries.map((e) => [e.name, e.data]))

  const manRaw = byName.get('manifest.json')
  if (!manRaw) throw new MwbdError('manifest.json ontbreekt in archief', 'MANIFEST')
  const manifest = parseManifest(manRaw)

  const docRaw = byName.get('document.json')
  if (!docRaw) throw new MwbdError('document.json ontbreekt in archief', 'MANIFEST')

  // manifest.bestandslijst moet exact de zip-entries dekken
  // (manifest.json zelf kan zichzelf niet hashen → uitgezonderd)
  const listed = new Map()
  for (const f of manifest.files) {
    if (!f || typeof f.path !== 'string' || typeof f.sha256 !== 'string' || !Number.isFinite(f.size)) {
      throw new MwbdError('Ongeldige bestandsentry in manifest', 'MANIFEST')
    }
    if (listed.has(f.path)) throw new MwbdError(`Dubbele manifest-vermelding: ${f.path}`, 'MANIFEST')
    listed.set(f.path, f)
  }
  for (const name of byName.keys()) {
    if (name === 'manifest.json') continue
    if (!listed.has(name)) throw new MwbdError(`Archief-entry ontbreekt in manifest: ${name}`, 'MANIFEST')
  }
  for (const path of listed.keys()) {
    if (!byName.has(path)) throw new MwbdError(`Manifest vermeldt ontbrekend bestand: ${path}`, 'MANIFEST')
  }

  // sha256 + size verifiëren over de échte bytes van élke entry
  for (const [name, data] of byName) {
    const f = listed.get(name)
    if (!f) continue // manifest.json — geen zelfverwijzing mogelijk
    const h = await sha256Bytes(data)
    if (h !== f.sha256) {
      throw new MwbdError(`Hash-mismatch voor ${name} — archief is beschadigd of onbetrouwbaar`, 'HASH')
    }
    if (data.length !== f.size) {
      throw new MwbdError(`Grootte-mismatch voor ${name} — archief is beschadigd`, 'HASH')
    }
  }

  let docObj
  try { docObj = JSON.parse(dec.decode(docRaw)) } catch {
    throw new MwbdError('document.json is geen geldige JSON', 'DOC')
  }
  const doc = WhiteboardDocument.fromJSON(docObj)
  if (manifest.document && typeof manifest.document === 'object'
      && manifest.document.document_id && manifest.document.document_id !== doc.document_id) {
    throw new MwbdError('Document-ID in manifest komt niet overeen met document.json', 'MANIFEST')
  }

  // image-entries: alleen images/<64-hex>; de bestandsnaam-hash moet
  // gelijk zijn aan de geverifieerde manifest-sha256.
  const images = []
  const imageHashes = new Set()
  const geogebra = []
  const geoIdsInArchive = new Set()
  const geoNames = (manifest.geogebra && typeof manifest.geogebra === 'object'
    && !Array.isArray(manifest.geogebra)) ? manifest.geogebra : {}
  for (const [name, data] of byName) {
    if (name === 'manifest.json' || name === 'document.json') continue
    const gm = GEO_ENTRY_RE.exec(name)
    if (gm) {
      // .ggb is een ZIP-container — magic-check als corruptie-poort
      // (sha256 dekt transport, niet payload-validiteit)
      if (!isGgbPayload(data)) {
        throw new MwbdError(`GeoGebra-bestand is geen geldige .ggb in archief: ${name}`, 'GEO')
      }
      const fid = gm[1]
      const nm = typeof geoNames[fid] === 'string' ? geoNames[fid].slice(0, 200) : ''
      geogebra.push({ fileId: fid, name: nm || fid, data })
      geoIdsInArchive.add(fid)
      continue
    }
    const m = /^images\/([0-9a-f]{64})$/.exec(name)
    if (!m) throw new MwbdError(`Onbekend bestand in archief: ${name}`, 'MANIFEST')
    const hash = m[1]
    if (listed.get(name).sha256 !== hash) {
      throw new MwbdError(`Bestandsnaam-hash komt niet overeen met manifest voor ${name}`, 'HASH')
    }
    images.push({ hash, blob: new Blob([data]) })
    imageHashes.add(hash)
  }

  // élke ref in het document moet een gevalideerde archiefafbeelding hebben
  const refs = imageRefsInPages(doc.pages)
  const missing = [...refs].filter((r) => !imageHashes.has(r))
  if (missing.length) {
    throw new MwbdError(
      `${missing.length} vereiste afbeelding(en) ontbreken in archief: ${missing.slice(0, 3).join(', ')}${missing.length > 3 ? '…' : ''}`,
      'MISSING_IMAGE')
  }

  // GeoGebra: het document refereert fileId's; elke entry zonder
  // meegeleverd .ggb wordt als waarschuwing gerapporteerd
  // (objecten tonen dan de missing-badge tot de file lokalt gevonden
  // wordt — bv. een v1-archief of een bestand dat later verwijderd is).
  const warnings = []
  const geoReferenced = geoReferencedIds(doc)
  const geoMissing = [...geoReferenced].filter((id) => !geoIdsInArchive.has(id))
  if (geoMissing.length) {
    warnings.push(
      `${geoMissing.length} GeoGebra-concept(en) zonder meegeleverd .ggb-bestand ` +
      `(${geoMissing.slice(0, 3).join(', ')}${geoMissing.length > 3 ? '…' : ''}) — ` +
      `constructies heropenen als het bestand nog in de lokale GeoGebra-opslag staat`)
  }

  return { doc, images, geogebra, warnings, legacy: false }
}
