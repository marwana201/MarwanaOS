// GeoGebra-objecten in Whiteboard (WP-MARWANAOS-GEOGEBRA-02).
//
// Model: een GeoGebra-object is een gewoon Quickdraw 'image'-shape
// (preview-PNG als asset) + metadata in page.extensions.geogebra:
//
//   extensions.geogebra = { version: 1, objects: {
//     <shapeId>: { v:1, fileId, name, title, missing, created } } }
//
// De canonieke constructie blijft het .ggb-bestand in de GeoGebra-
// opslag (%LOCALAPPDATA%/MarwanaOS/geogebra/files/<fileId>.ggb);
// de whiteboard bewaart ALLEEN de fileId-verwijzing + preview.
// Selectie/verplaatsen/resizen/undo komen gratis van Quickdraw;
// deze module levert koppeling, sync, badges en invoeg-flow.
//
// Hostbrug: de whiteboard-host (apps.whiteboard_window) proxyt
// /__wb_geogebra/* door naar de GeoGebra-host (apps.geogebra_window,
// poort 47833) en spawnt die lazily — zelfde patroon als /__wb_pending.

import { t } from './i18n.js'
import { isAssetRefSrc } from './pdf/images.js'

const GEO_VERSION = 1
const API = '/__wb_geogebra'
const PENDING_MS = 10 * 60 * 1000

const uid = () =>
  (typeof crypto !== 'undefined' && crypto.randomUUID)
    ? crypto.randomUUID()
    : 'geo-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10)

// ---------- model ------------------------------------------------------------

export function geoBag(page) {
  const ext = page.extensions || (page.extensions = {})
  let g = ext.geogebra
  if (!g || typeof g !== 'object' || g.version !== GEO_VERSION) {
    g = ext.geogebra = { version: GEO_VERSION, objects: {}, stash: {} }
  }
  if (!g.objects || typeof g.objects !== 'object') g.objects = {}
  if (!g.stash || typeof g.stash !== 'object') g.stash = {}
  return g
}

export function geoEntry(page, shapeId) {
  const o = geoBag(page).objects
  return o[shapeId] || null
}

export function geoRegister(page, shapeId, meta) {
  const bag = geoBag(page)
  const o = bag.objects
  o[shapeId] = {
    v: 1,
    fileId: String(meta.fileId || ''),
    name: String(meta.name || ''),
    title: String(meta.title || meta.name || ''),
    missing: !!meta.missing,
    created: meta.created || new Date().toISOString(),
  }
  delete bag.stash[shapeId]   // heroestelde of nieuwe koppeling
  page._contentV = (page._contentV || 0) + 1
  return o[shapeId]
}

export function geoUnregister(page, shapeId) {
  const o = geoBag(page).objects
  if (o[shapeId]) { delete o[shapeId]; page._contentV = (page._contentV || 0) + 1 }
}

// Alle geo-objecten van de pagina mét live shape. Shapes die (even
// tijdelijk) ontbreken — undo van een invoeg, verwijdering — worden
// naar bag.stash verplaatst i.p.v. definitief gewist: een redo of
// undo→redo van dezelfde shapeId herstelt dan de koppeling. De .ggb
// zelf wordt nooit aangeraakt (bestands- en documentlevenscyclus
// zijn gescheiden).
export function geoList(page, store = null) {
  const bag = geoBag(page)
  const out = []
  const dead = []
  for (const [shapeId, entry] of Object.entries(bag.objects)) {
    const shape = store ? store.get(shapeId) : null
    if (store && (!shape || shape.typeName !== 'shape')) { dead.push(shapeId); continue }
    out.push({ shapeId, entry, shape })
  }
  for (const id of dead) {
    const e = bag.objects[id]
    delete bag.objects[id]
    const keys = Object.keys(bag.stash)
    if (keys.length >= 50) delete bag.stash[keys[0]]
    bag.stash[id] = e
    page._contentV = (page._contentV || 0) + 1
  }
  return out
}

export function geoFindByFile(page, fileId, store = null) {
  return geoList(page, store).find((g) => g.entry.fileId === fileId) || null
}

// WP-04: meerdere objecten mogen dezelfde fileId delen (dedupe is
// per-pagina, niet per-fileId). Sync moet dan álle matches updaten.
export function geoFindAllByFile(page, fileId, store = null) {
  return geoList(page, store).filter((g) => g.entry.fileId === fileId)
}

// ---------- host-brug ----------------------------------------------------------

async function geoFetch(path, opts = {}) {
  const r = await fetch(API + path, opts)
  if (!r.ok) throw new Error(`geo ${path} → HTTP ${r.status}`)
  return r
}

export async function geoStatus() {
  try {
    const r = await geoFetch('/status')
    return await r.json()
  } catch { return { running: false, reachable: false } }
}

export async function geoFiles() {
  const r = await geoFetch('/files')
  const d = await r.json()
  return d.files || []
}

// thumbnail als dataURL (asset.src-conventie)
export async function geoThumbDataUrl(fileId) {
  try {
    const r = await geoFetch(`/thumb?id=${encodeURIComponent(fileId)}`)
    if (!r.ok) return null
    const blob = await r.blob()
    return await new Promise((res) => {
      const fr = new FileReader()
      fr.onload = () => res(fr.result)
      fr.onerror = () => res(null)
      fr.readAsDataURL(blob)
    })
  } catch { return null }
}

// ............ Object aanmaken ................................................

const GEO_W = 380, GEO_H = 285   // default kader; aspect uit thumb
const GEO_MIN = 120

function thumbSize(dataUrl) {
  return new Promise((resolve) => {
    const img = new Image()
    img.onload = () => resolve({ w: img.naturalWidth, h: img.naturalHeight })
    img.onerror = () => resolve({ w: GEO_W * 2, h: GEO_H * 2 })
    img.src = dataUrl
  })
}

/**
 * Plaats een GeoGebra-object: QD image-shape + extensions.koppeling.
 * Eén store.transact = één undo-stap; de extension-registratie is
 * metadata (geen undo — undo verwijdert de shape zelf).
 */
export async function geoInsert(page, ed, { fileId, name = '', title = '', thumbSrc = null, at = null } = {}) {
  if (!ed || !fileId) return null
  const size = thumbSrc ? await thumbSize(thumbSrc) : { w: GEO_W * 2, h: GEO_H * 2 }
  const scale = Math.min(1, GEO_W / size.w, GEO_H / size.h)
  const w = Math.max(GEO_MIN, Math.round(size.w * scale))
  const h = Math.max(GEO_MIN, Math.round(size.h * scale))
  const vp = ed.viewportPageBounds?.() || { x: 0, y: 0, w: 1200, h: 800 }
  const cx = at?.x ?? vp.x + vp.w / 2
  const cy = at?.y ?? vp.y + vp.h / 2
  const shapeId = 'geo-' + uid()
  const assetId = 'asset:' + uid()
  // guarding: de store-listener (geoBindPage) mag deze shape niet als
  // duplicaat.koppelen — die registreren we hier zelf.
  _selfIds.add(shapeId)
  ed.store.transact(() => {
    ed.store.put({ id: assetId, typeName: 'asset', src: thumbSrc || '', w: size.w, h: size.h })
    ed.store.put({
      id: shapeId, typeName: 'shape', type: 'image',
      x: cx - w / 2, y: cy - h / 2, rot: 0, z: ed.store.maxZ() + 1,
      props: { w, h, assetId },
    })
  })
  _selfIds.delete(shapeId)
  geoRegister(page, shapeId, { fileId, name, title })
  ed.setSelection?.([shapeId])
  ed.requestRender?.()
  return shapeId
}

const _selfIds = new Set()   // shapeIds die wij zelf neerzetten

// Vervang de preview-afbeelding van een geo-shape. BELANGRIJK: de
// quickdraw-imagecache is keyed op assetId — muteren van a.src zou de
// gecachte HTMLImageElement NIET herladen. Daarom: nieuwe asset +
// shape.props.assetId-wijziging in een 'remote'-transact (sync-cache,
// geen undo-stap). Oude asset-record wordt opgeruimd.
export function geoSwapThumb(ed, shapeId, dataUrl) {
  if (!ed?.store || !shapeId || !dataUrl) return false
  const s = ed.store.get(shapeId)
  const aid = s?.props?.assetId
  if (!aid) return false
  const old = ed.store.asset(aid)
  const nid = 'asset:' + uid()
  // gedeelde assetId (legacy dup's / .mwbd-shared): de oude asset
  // mag alleen weg als géén andere shape hem nog refereert —
  // anders breekt de swap de preview van het andere object.
  const shared = ed.store.all().some((r) =>
    r.typeName === 'shape' && r.id !== shapeId && r.props?.assetId === aid)
  ed.store.transact(() => {
    ed.store.put({ id: nid, typeName: 'asset', src: dataUrl,
                   w: old?.w || 0, h: old?.h || 0 }, 'remote')
    const cur = ed.store.get(shapeId)
    if (cur) ed.store.update(shapeId,
      { props: { assetId: nid } }, 'remote')
    if (!shared) ed.store.remove([aid], 'remote')
  }, 'remote')
  return true
}

// ............ duplicaat/paste-afhandeling ....................................

// Map assetId→geo-entry én assetSrc→entry voor detectie van kopieën.
function geoAssetIndex(page, store) {
  const byAsset = new Map(), bySrc = new Map()
  for (const g of geoList(page, store)) {
    const aid = g.shape?.props?.assetId
    if (!aid) continue
    const a = store.asset(aid)
    byAsset.set(aid, g.entry)
    if (a?.src) bySrc.set(a.src, g.entry)
  }
  return { byAsset, bySrc }
}

async function geoCloneShapeBinding(app, page, ed, newShape) {
  // vind bron-entry via assetId of identieke thumb-src
  const idx = geoAssetIndex(page, ed.store)
  const aid = newShape.props?.assetId
  const asset = aid ? ed.store.asset(aid) : null
  const srcEntry = asset?.src ? idx.bySrc.get(asset.src) : null
  const entry = (aid && idx.byAsset.get(aid)) || srcEntry
  if (!entry?.fileId) return
  // onafhankelijke kopie van het .ggb-bestand
  let newFileId = null
  try {
    const r = await geoFetch('/clone', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fileId: entry.fileId }),
    })
    const d = await r.json()
    if (d.ok) newFileId = d.id
  } catch { /* host offline — onderstaand fallback-pad */ }
  if (!newFileId) {
    // offline: zelfde fileId zou stille overschrijvingen geven —
    // dan liever GEEN geo-koppeling dan een gedeeld bestand.
    app._geoStatus?.(t('whiteboard.geo.clone_failed'))
    return
  }
  // eigen asset: duplicateSelection deelt het props-object
  const sharers = geoList(page, ed.store).filter((g) => g.shape?.props?.assetId === aid)
  if (sharers.length > 1 || newShape.props === sharers[0]?.shape?.props) {
    const src = asset?.src || ''
    const nid = 'asset:' + uid()
    ed.store.transact(() => {
      ed.store.put({ id: nid, typeName: 'asset', src, w: asset?.w || 0, h: asset?.h || 0 }, 'remote')
      const s = ed.store.get(newShape.id)
      if (s) ed.store.put({ ...s, props: { ...s.props, assetId: nid } }, 'remote')
    }, 'remote')
  }
  geoRegister(page, newShape.id, {
    fileId: newFileId,
    name: entry.name, title: entry.title,
  })
  app._geoChanged?.()
}

function _onStoreDiff(app, page, ed, diff) {
  // diff.added is een {id: rec}-map, geen array
  const added = Object.keys(diff?.added || {})
  if (!added.length) return
  for (const id of added) {
    if (_selfIds.has(id)) continue
    const s = ed.store.get(id)
    if (!s || s.typeName !== 'shape' || s.type !== 'image' || !s.props?.assetId) continue
    if (geoEntry(page, id)) continue
    // undo→redo van een verwijderde/ ingevoegde geo-shape: zelfde
    // shapeId keert terug → stash-koppeling heroestellen
    const bag = geoBag(page)
    const stashed = bag.stash?.[id]
    if (stashed) {
      geoRegister(page, id, stashed)
      continue
    }
    // mogelijk een duplicaat/plak van een geo-object
    geoCloneShapeBinding(app, page, ed, s).catch(() => {})
  }
}

// ............ pagina-bind (per geactiveerde pagina) ----------------------------

let _bound = null   // {page, unlisten, onDbl}
export function geoBindPage(app, page) {
  geoUnbind()
  const ed = app.qd?.editor
  if (!page || !ed?.store) return
  const unlisten = ed.store.listen((diff) => _onStoreDiff(app, page, ed, diff))
  // dubbelklik → constructie openen in GeoGebra Studio
  const onDbl = (e) => {
    const entry = geoHitAt(app, e)
    if (entry?.entry?.fileId) {
      e.stopPropagation?.()
      geoOpenStudio(entry.entry.fileId).catch(() => {})
    }
  }
  ed.container?.addEventListener?.('dblclick', onDbl)
  _bound = { page, unlisten, onDbl, container: ed.container }
  // lazy checks: ontbrekende files + stale thumbnails (debounced)
  geoRefreshPage(app, page)
}

export function geoUnbind() {
  if (!_bound) return
  try { _bound.unlisten?.() } catch {}
  try { _bound.container?.removeEventListener?.('dblclick', _bound.onDbl) } catch {}
  _bound = null
}

function geoHitAt(app, e) {
  const ed = app.qd?.editor
  if (!ed?.hitTest) return null
  const r = ed.container?.getBoundingClientRect?.()
  if (!r) return null
  const p = ed.screenToPage(e.clientX - r.left, e.clientY - r.top)
  const shape = ed.hitTest(p.x, p.y)
  if (!shape || shape.type !== 'image') return null
  const entry = geoEntry(app.active, shape.id)
  return entry ? { shape, entry } : null
}

// ............ sync: thumbs + missing-check ------------------------------------

let _refreshTimer = null
export function geoRefreshPage(app, page, { thumbs = true, missing = true } = {}) {
  if (!page) return
  clearTimeout(_refreshTimer)
  _refreshTimer = setTimeout(async () => {
    const ed = app.qd?.editor
    if (!ed?.store || app.active !== page) return
    const items = geoList(page, ed.store)
    if (!items.length) return
    // freshest-state: file-lijst dekt missing-check én thumb-staleness
    // (mtime-verandering = Studio heeft opgeslagen)
    let files = null
    try {
      files = await geoFiles()
    } catch { /* host offline */ }
    if (files) {
      const byId = new Map(files.map((f) => [f.id, f]))
      let dirty = false
      for (const g of items) {
        const f = byId.get(g.entry.fileId)
        const m = !f
        if (!!g.entry.missing !== m) { g.entry.missing = m; dirty = true }
        if (f && f.mtime !== g.entry._mtime) { g.entry._mtime = f.mtime; g._stale = true }
        if (!f) g._stale = false
      }
      if (dirty) { page._contentV++; app._geoChanged?.({ save: true }) }
    }
    // thumbnails verversen — alleen stale/missende (asset.src direct
    // muteren = geen undo-stap, want dit is sync-cache niet een edit)
    for (const g of items) {
      const aid = g.shape?.props?.assetId
      const a = aid && ed.store.asset(aid)
      if (!a) continue
      // gearchiveerde assets ('wb-asset:<hash>') tellen óók als
      // "heeft afbeelding" — anders zou elke refresh een nieuwe
      // thumb-dataURL neerleggen die direct weer geoffload wordt
      const hasImg = typeof a.src === 'string' &&
        (a.src.startsWith('data:image') || isAssetRefSrc(a.src))
      if (hasImg && !g._stale) continue
      const dataUrl = await geoThumbDataUrl(g.entry.fileId)
      if (!dataUrl) continue
      geoSwapThumb(ed, g.shapeId, dataUrl)
      g._stale = false
      ed.requestRender?.()
    }
    app.docStore?.scheduleSave?.()
  }, 350)
}

// venster-focus → thumbs/missing verversen (Studio kan net opgeslagen hebben)
export function geoOnWindowFocus(app) {
  if (app?.active) geoRefreshPage(app, app.active)
}

// ............ Studio-flow -------------------------------------------------------

// pending-insert: "Nieuwe GeoGebra-concept…"-setting. Zolang actief
// Placeren Opslaan-meldingen uit Studio het object (of updaten ze het).
let _pending = null   // {until, shapeId}

export function geoPendingActive() {
  return !!(_pending && _pending.until > Date.now())
}

export async function geoNewInStudio(app) {
  _pending = { until: Date.now() + PENDING_MS, shapeId: null }
  app._geoStatus?.(t('whiteboard.geo.studio_opening'))
  try {
    await geoFetch('/open', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
  } catch {
    _pending = null
    app._geoStatus?.(t('whiteboard.geo.studio_unreachable'), 6000)
  }
}

export async function geoOpenStudio(fileId) {
  try {
    await geoFetch('/open', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fileId: fileId || null }),
    })
    return true
  } catch {
    return false
  }
}

// WP-GEOGEBRA-03 live-modus: open de constructie in GeoGebra Studio
// en dock het venster naast het whiteboard-venster. De preview-sync
// loopt via dezelfde notify-brug als regulier Studio-gebruik —
// opslaan in Studio werkt de whiteboard-preview automatisch bij.
export async function geoOpenLive(app, fileId) {
  let dock = null
  try {
    const r = await fetch('/__wb_window_rect')
    const rect = await r.json()
    if (rect?.ok && rect.w > 100 && rect.h > 100) {
      const dw = Math.min(1200, Math.round(rect.h * 1.25))
      const dh = rect.h
      // availLeft/Top = work-area origin van het scherm waarop de
      // webview staat (virtuele desktop-coördinaten). availWidth is
      // per-scherm — voor multi-monitor geldt: rechtermarge =
      // availLeft + availWidth.
      const scr = window.screen || {}
      const left = scr.availLeft || 0
      const top = scr.availTop || 0
      const right = left + (scr.availWidth || 3840)
      const bottom = top + (scr.availHeight || 2160)
      let dx = rect.x + rect.w + 8
      if (dx + dw > right) dx = Math.max(left, rect.x - dw - 8)
      if (dx < left) dx = left
      const dy = Math.max(top, Math.min(rect.y, bottom - dh))
      dock = { x: dx, y: dy, w: dw, h: dh }
    }
  } catch { /* geen host of rect-onbekend → Studio opent normaalk */ }
  try {
    await geoFetch('/open', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fileId: fileId || null, dock }),
    })
    app?._geoStatus?.(t('whiteboard.geo.live_opened'))
    return true
  } catch {
    return false
  }
}

// picker voor bestaande constructies
export async function geoPickExisting(app) {
  const files = await geoFiles()
  if (!files.length) { app._geoStatus?.(t('whiteboard.geo.no_files'), 5000); return }
  const ov = document.createElement('div')
  ov.className = 'geo-pick'
  const card = document.createElement('div')
  card.className = 'geo-pick-card'
  card.innerHTML = `<div class="geo-pick-head">${t('whiteboard.geo.pick_title')}</div>`
  const ul = document.createElement('ul')
  ul.className = 'geo-pick-list'
  for (const f of files) {
    const li = document.createElement('li')
    const d = f.mtime ? new Date(f.mtime * 1000).toLocaleString() : ''
    li.innerHTML = `<span class="f-name"></span><span class="f-meta"></span>`
    li.querySelector('.f-name').textContent = f.name
    li.querySelector('.f-meta').textContent = d
    li.onclick = async () => {
      ov.remove()
      await geoInsertFile(app, f)
    }
    ul.appendChild(li)
  }
  card.appendChild(ul)
  const cancel = document.createElement('button')
  cancel.className = 'geo-pick-cancel'
  cancel.textContent = t('whiteboard.geo.cancel')
  cancel.onclick = () => ov.remove()
  card.appendChild(cancel)
  ov.appendChild(card)
  ov.addEventListener('pointerdown', (e) => { if (e.target === ov) ov.remove() })
  document.body.appendChild(ov)
}

export async function geoInsertFile(app, f) {
  const page = app.active, ed = app.qd?.editor
  if (!page || !ed) return
  // dubbele objecten voorkomen: bestaat fileId al → selecteer die
  const existing = geoFindByFile(page, f.id, ed.store)
  if (existing) {
    ed.setSelection?.([existing.shapeId])
    app._geoStatus?.(t('whiteboard.geo.already_on_page'))
    return
  }
  const thumb = await geoThumbDataUrl(f.id)
  const sid = await geoInsert(page, ed, {
    fileId: f.id, name: f.name, title: f.name, thumbSrc: thumb,
  })
  if (sid) app._geoChanged?.()
}

// notify vanuit GeoGebra Studio (via host-queue → drainQueue)
export async function geoPendingInsert(app, item) {
  const page = app.active, ed = app.qd?.editor
  if (!page || !ed || !item?.fileId) return { ok: false, error: 'bad_item' }
  const dataUrl = item.thumb_b64
    ? 'data:image/png;base64,' + item.thumb_b64
    : await geoThumbDataUrl(item.fileId)
  if (geoPendingActive()) {
    if (_pending.shapeId) {
      // latere saves in dezelfde sessie: object volgt het nieuwste
      // fileId + thumb (OPSlaan-als-keten blijft consistent)
      const g = geoList(page, ed.store).find((x) => x.shapeId === _pending.shapeId)
      if (g) {
        g.entry.fileId = item.fileId
        g.entry.name = item.name || g.entry.name
        g.entry.title = g.entry.title || item.name || ''
        if (dataUrl) geoSwapThumb(ed, g.shapeId, dataUrl)
        page._contentV++
        ed.requestRender?.()
        app._geoChanged?.({ save: true })
        return { ok: true, updated: true }
      }
      _pending.shapeId = null
    }
    // eerste save uit de pending-sessie → object plaatsen
    const existing = geoFindByFile(page, item.fileId, ed.store)
    if (existing) {
      ed.setSelection?.([existing.shapeId])
      _pending = null
      return { ok: true, existing: true }
    }
    const sid = await geoInsert(page, ed, {
      fileId: item.fileId, name: item.name || '', title: item.name || '',
      thumbSrc: dataUrl,
    })
    if (sid) {
      _pending.shapeId = sid
      app._geoChanged?.()
      app._geoStatus?.(t('whiteboard.geo.inserted'))
      return { ok: true, shapeId: sid }
    }
    return { ok: false, error: 'insert_failed' }
  }
  // geen pending: save betrof bestaande object(en). Drie gevallen:
  //  a) zelfde fileId → preview verversen van ÁLLE matches
  //  b) prevId-match → Opslaan-als: objecten herleiden naar het
  //     nieuwe bestand (de teacher-edit is de canonieke versie)
  //  c) anders → object van een andere pagina of een los bestand
  let matches = geoFindAllByFile(page, item.fileId, ed.store)
  if (!matches.length && item.prevId && item.prevId !== item.fileId) {
    matches = geoFindAllByFile(page, item.prevId, ed.store)
    for (const g of matches) {
      g.entry.fileId = item.fileId
      if (item.name) g.entry.name = item.name
      page._contentV++
    }
    if (matches.length) app._geoChanged?.({ save: true })
  }
  let touched = false
  for (const g of matches) {
    if (dataUrl) { geoSwapThumb(ed, g.shapeId, dataUrl); touched = true }
  }
  if (touched) {
    ed.requestRender?.()
    app._geoChanged?.({ save: true })
  }
  return { ok: true, updated: matches.length }
}

// ............ rendering (object-pass via _drawGrid-hook) ------------------------

// items: [{shapeId, entry, shape}] — page-geom in paginacoördinaten
export function renderGeoOverlay(ctx, cam, W, H, dpr, items) {
  if (!Array.isArray(items) || !items.length || !(cam.z > 0)) return
  const z = cam.z * dpr
  const devX = (p) => (p + cam.x) * z
  const devY = (p) => (p + cam.y) * z
  ctx.save()
  for (const { entry, shape } of items) {
    if (!shape) continue
    const x = devX(shape.x), y = devY(shape.y)
    const w = shape.props.w * z, h = shape.props.h * z
    if (x + w < 0 || y + h < 0 || x > W || y > H) continue
    // titel onder het object
    const label = entry.title || entry.name || ''
    if (label) {
      ctx.font = `${Math.max(10, 11 * dpr)}px "Segoe UI", sans-serif`
      const tw = ctx.measureText(label).width
      const lx = x, ly = y + h + 14 * dpr
      ctx.fillStyle = 'rgba(46,42,59,0.55)'
      ctx.fillText(label, lx, ly)
      void tw
    }
    // badge linksonder: ∠ GeoGebra / missing-waarschuwing
    const badge = entry.missing ? '∠ !' : '∠ GeoGebra'
    ctx.font = `600 ${Math.max(9, 10 * dpr)}px "Segoe UI", sans-serif`
    const bw = ctx.measureText(badge).width + 12 * dpr
    const bh = 16 * dpr
    const bx = x + 4 * dpr, by = y + h - bh - 4 * dpr
    ctx.fillStyle = entry.missing ? 'rgba(190,60,60,0.88)' : 'rgba(105,82,200,0.82)'
    ctx.beginPath()
    ctx.roundRect(bx, by, bw, bh, 4 * dpr)
    ctx.fill()
    ctx.fillStyle = '#fff'
    ctx.fillText(badge, bx + 6 * dpr, by + bh - 4 * dpr)
    if (entry.missing) {
      // damaged/missing: diagonal + waaslaag
      ctx.fillStyle = 'rgba(255,255,255,0.45)'
      ctx.fillRect(x, y, w, h)
      ctx.strokeStyle = 'rgba(190,60,60,0.7)'
      ctx.lineWidth = Math.max(1, 1.5 * dpr)
      ctx.setLineDash([5 * dpr, 4 * dpr])
      ctx.strokeRect(x + 1, y + 1, w - 2, h - 2)
      ctx.setLineDash([])
    }
  }
  ctx.restore()
}

// data voor de _drawGrid-hook: items mét live shape
export function geoOverlay(page, store) {
  if (!page?.extensions?.geogebra) return null
  const items = geoList(page, store)
  return items.length ? items : null
}

// ............ .mwbd-portabiliteit (WP-GEOGEBRA-03) ------------------------------

// Haal één .ggb op als bytes. 404 → null (bestand ontbreekt); netwerk-
// fout → gooit (host onbereikbaar — caller beslist).
export async function geoFetchGgb(fileId) {
  // raw fetch: 404 = file ontbreekt (→ null), andere fouten gooien
  const r = await fetch(API + `/download?id=${encodeURIComponent(fileId)}`)
  if (r.status === 404) return null
  if (!r.ok) throw new Error(`download ${fileId} → HTTP ${r.status}`)
  const buf = await r.arrayBuffer()
  return new Uint8Array(buf)
}

function _bytesToB64(bytes) {
  let s = ''
  const CH = 0x8000
  for (let i = 0; i < bytes.length; i += CH) {
    s += String.fromCharCode.apply(null, bytes.subarray(i, i + CH))
  }
  return btoa(s)
}

// Verzamelt alle gebruikte .ggb's voor .mwbd-export. Geoort:
//   files:   [{fileId, name, data:Uint8Array}] — alleen gevonden files
//   missing: [fileId] — op de host afwezig (document blijft exporteerbaar
//            met waarschuwing; objecten tonen missing-badge elders)
// Gooit alleen bij onbereikbare host (dan heeft export toch zinloos
// gepretendeerde compleetheid — caller toont fout).
export async function geoExportPayload(doc) {
  const { geoReferencedIds } = await import('./archive.js')
  const ids = [...geoReferencedIds(doc)]
  const files = []
  const missing = []
  const names = {}
  for (const p of doc?.pages || []) {
    for (const bag of [p?.extensions?.geogebra?.objects, p?.extensions?.geogebra?.stash]) {
      for (const e of Object.values(bag || {})) {
        if (e?.fileId && !names[e.fileId]) names[e.fileId] = e.name || ''
      }
    }
  }
  for (const fid of ids) {
    const data = await geoFetchGgb(fid)
    if (data) files.push({ fileId: fid, name: names[fid] || fid, data })
    else missing.push(fid)
  }
  return { files, missing }
}

// Herstelt .ggb-bestanden uit een .mwbd-archief in de lokale
// GeoGebra-opslag. Additief: bestaande files worden niet overschreven.
// Retourneert {ok, restored, failed:[{fileId,error}]}.
export async function geoImportFiles(files) {
  const out = { ok: true, restored: 0, failed: [] }
  if (!Array.isArray(files) || !files.length) return out
  for (const f of files) {
    try {
      const r = await geoFetch('/import', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          fileId: f.fileId, name: f.name || '',
          data_b64: _bytesToB64(f.data),
        }),
      })
      const d = await r.json().catch(() => ({}))
      if (d.ok) out.restored++
      else { out.ok = false; out.failed.push({ fileId: f.fileId, error: d.error || `HTTP ${r.status}` }) }
    } catch (e) {
      out.ok = false
      out.failed.push({ fileId: f.fileId, error: String(e?.message || e) })
    }
  }
  return out
}

// ............ contextmenu/item-hooks --------------------------------------------

export function geoContextExtra(app, shape) {
  const entry = shape && geoEntry(app.active, shape.id)
  if (!entry) return null
  return {
    label: t('whiteboard.geo.open_studio'),
    run: () => geoOpenStudio(entry.fileId).then((ok) => {
      if (!ok) app._geoStatus?.(t('whiteboard.geo.studio_unreachable'), 5000)
    }),
  }
}
