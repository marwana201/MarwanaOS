// MarwanaOS Share — read-only lesviewer (WP-SHARE-02B).
//
// Rendert een canoniek 'MarwanaOS Whiteboard' v5-document met exact de
//zelfde renderpipeline als de desktop-app: Quickdraw Editor (readonly)
// + installBackground-hook (grid/assen/nummerlijnen + math-laag +
// PDF-laag). Geen eigen vereenvoudigde renderer — alle objecttypen die
// de converter aanlevert worden getekend door de echte engine.
//
// Beveiliging: documentinhoud komt uitsluitend via canvas/tekst-render;
// er wordt geen HTML/scripts uit het document opgebouwd, geen externe
// requests gedaan (afbeeldingen zijn data-URL's in het document zelf),
// en de API is de anonieme public-share endpoint (token = credential).

import { Editor, buildUI } from './wb/quickdraw/packages/core/src/index.js'
import { installBackground } from './wb/app/src/backgrounds.js'
import {
  mathConfig, patternConflicts, mathObjects, mathPageBounds,
  mathViewportBounds, formulaLayerFor, ensureFormulaLayer,
  playAnimationObject, tickAnimationObjects,
  hasPlayingAnimationObjects, pruneAnimationSessions,
} from './wb/app/src/math/index.js'
import { conceptMaps, conceptPageBounds }
  from './wb/app/src/conceptmap/model.js'
import { pdfLayerFor, _resetImageStore, prefetchPdfImages }
  from './wb/app/src/pdf/images.js'
import { contentBounds, regionCamera }
  from './wb/app/src/export.js'
import {
  canonicalPageToPageJson, canonicalImages, documentToCanonical,
} from './wb/app/src/share/canonical.js'
import { withRetry, isTransientError } from './wb/app/src/share/fetchretry.js'
import { GuestCollab } from './wb/app/src/share/collabguest.js'
import { COLOR_IDS } from './wb/quickdraw/packages/core/src/palette.js'

const $ = (id) => document.getElementById(id)
const board = $('vboard')

// ---------- token + API -------------------------------------------------------

function tokenFromLocation() {
  if (window.__SHARE_TOKEN__) return String(window.__SHARE_TOKEN__)
  const q = new URLSearchParams(location.search).get('token')
  if (q) return q
  const m = location.pathname.match(/\/(?:s|les)\/([A-Za-z0-9_-]{8,128})/)
  return m ? m[1] : null
}

// WP-SHARE-03: op de website (/les/<token>) loopt de API via de
// same-origin Pages-Function /les-api → backend. Op de backend zelf
// (/shareapp of /s/) is het de normale /api/v1-route.
const API = (window.__SHARE_API__
  || (location.pathname.startsWith('/les/') ? '/les-api'
      : location.origin + '/api/v1'))
  .replace(/\/+$/, '')
const TOKEN = tokenFromLocation()

// ---------- state ---------------------------------------------------------------

let editor = null
let guestCollab = null // WP-COLLAB-D: anonieme live-samenwerking
let currentBg = { pattern: 'blank' } // mutable ref voor installBackground
let pages = []          // {rt, cpage, name, _wbBg}
let pageIdx = 0
let password = null
// WP-SHARE-26 (Community/bewerken): editor-permissie → live meebewerken.
// dirty = niet-opgeslagen store-wijzigingen; docVersion = server-version
// voor optimistic concurrency (PUT base_version → 409 bij conflict).
let editable = false
let docVersion = 0
let docTitle = ''
let dirty = false
let saving = false
let conflictOpen = false
// suppressDirty: loadSnapshot (paginawissel/herlaad)vuurt 'change'
// zonder dat het een gebruikersedit is.
let suppressDirty = false

const KNOWN_KINDS = new Set(['wb.shape', 'wb.asset', 'wb.math', 'wb.pdf', 'wb.image'])
const KNOWN_SHAPE_TYPES = new Set(
  ['draw', 'highlight', 'geo', 'line', 'arrow', 'text', 'note', 'image'])

// ---------- UI helpers -----------------------------------------------------------

function showError(msg, { retryable = false } = {}) {
  $('verror').hidden = false
  $('verror-msg').textContent = msg
  // Handmatige "Opnieuw" — vanuit de foutkaart, zonder herladen.
  let btn = $('verror-retry')
  if (!btn) {
    btn = document.createElement('button')
    btn.id = 'verror-retry'
    btn.type = 'button'
    btn.className = 'verror-retry'
    btn.textContent = 'Opnieuw proberen'
    btn.addEventListener('click', () => {
      btn.disabled = true
      boot().catch((e) => {
        console.error(e)
        showError('Er ging iets mis bij het laden van de les.',
          { retryable: true })
      }).finally(() => { btn.disabled = false })
    })
    $('verror-msg').after(btn)
  }
  btn.hidden = !retryable
  const l = $('vloading'); if (l) l.hidden = true
}
function hideError() { $('verror').hidden = true }

function showPassword() {
  $('vpass').hidden = false
  $('vpass-input').focus()
  const l = $('vloading'); if (l) l.hidden = true
}
$('vpass-form').addEventListener('submit', (e) => {
  e.preventDefault()
  const v = $('vpass-input').value
  if (!v) return
  password = v
  $('vpass-err').hidden = true
  boot().catch((err) => {
    console.error(err)
    if (err?.wrongPassword) $('vpass-err').hidden = false
    else showError('De les kon niet worden geladen.')
  })
})

function setStatus(text) {
  const el = $('vstatus')
  if (!text) { el.hidden = true; return }
  el.textContent = text
  el.hidden = false
}

// ---------- API -------------------------------------------------------------------

async function apiGet(path) {
  const headers = {}
  if (password) headers['X-Share-Password'] = password
  const r = await fetch(`${API}${path}`, { headers, cache: 'no-store' })
  if (r.status === 401) {
    const body = await r.json().catch(() => ({}))
    // backend-envelope: {"error":{"code":…}}; detail/code voor legacy
    const code = body?.error?.code || body?.detail?.code || body?.code
    if (code === 'share_password_required' || code === 'share_password_invalid') {
      const err = new Error('password')
      err.needsPassword = code === 'share_password_required'
      err.wrongPassword = code === 'share_password_invalid'
      throw err
    }
  }
  if (!r.ok) {
    const err = new Error(`http_${r.status}`)
    err.status = r.status
    throw err
  }
  return r.json()
}

// PUT/POST variant van apiGet — zelfde password-header en
// password-error mapping; body is JSON.
async function apiSend(method, path, body) {
  const headers = { 'Content-Type': 'application/json' }
  if (password) headers['X-Share-Password'] = password
  const r = await fetch(`${API}${path}`, {
    method, headers, body: JSON.stringify(body), cache: 'no-store',
  })
  if (r.status === 401) {
    const b = await r.json().catch(() => ({}))
    const code = b?.error?.code || b?.detail?.code || b?.code
    if (code === 'share_password_required' || code === 'share_password_invalid') {
      const err = new Error('password')
      err.needsPassword = code === 'share_password_required'
      err.wrongPassword = code === 'share_password_invalid'
      throw err
    }
  }
  if (r.status === 409) {
    const err = new Error('conflict')
    err.status = 409
    throw err
  }
  if (!r.ok) {
    const err = new Error(`http_${r.status}`)
    err.status = r.status
    throw err
  }
  return r.json()
}

function textToB64(text) {
  const bytes = new TextEncoder().encode(text)
  let bin = ''
  const CHUNK = 0x8000
  for (let i = 0; i < bytes.length; i += CHUNK) {
    bin += String.fromCharCode(...bytes.subarray(i, i + CHUNK))
  }
  return btoa(bin)
}

function b64ToText(b64) {
  const bin = atob(b64)
  const bytes = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
  return new TextDecoder('utf-8').decode(bytes)
}

// ---------- afbeeldingsarchief (pdf-laag + formule-caches) --------------------------

// data:URL's zonder fetch() decoderen — fetch(data:) valt onder
// connect-src en wordt door de CSP van de website-proxy (/les/…)
// geblokkeerd; directe decodering is CSP-onafhankelijk.
function dataUrlToBlob(src) {
  const comma = src.indexOf(',')
  if (comma < 0) return null
  const head = src.slice(0, comma)
  const mime = (head.match(/^data:([^;,]+)/) || [])[1] ||
    'application/octet-stream'
  const body = src.slice(comma + 1)
  let bytes
  if (/;base64/i.test(head)) {
    const bin = atob(body)
    bytes = new Uint8Array(bin.length)
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
  } else {
    bytes = new TextEncoder().encode(decodeURIComponent(body))
  }
  return new Blob([bytes], { type: mime })
}

class ShareImageArchive {
  constructor() { this.map = new Map() }
  async put(ref, blob) { this.map.set(ref, blob); return ref }
  async get(ref) {
    const v = this.map.get(ref)
    if (v instanceof Blob) return v
    const src = v?.src || v
    if (typeof src === 'string' && src.startsWith('data:')) {
      const blob = dataUrlToBlob(src)
      if (blob) {
        this.map.set(ref, blob)
        return blob
      }
    }
    return null
  }
  async has(ref) { return this.map.has(ref) }
  async keys() { return [...this.map.keys()] }
  async delete(ref) { this.map.delete(ref) }
}

async function installImages(canon) {
  const arch = new ShareImageArchive()
  for (const im of canonicalImages(canon)) {
    if (im.ref && im.src) arch.map.set(im.ref, { src: im.src })
  }
  _resetImageStore(arch)
}

// ---------- pagina-runtime -----------------------------------------------------------

function runtimePage(cpage) {
  const pj = canonicalPageToPageJson(cpage)
  const rt = {
    extensions: pj.extensions || {},
    background: pj.background || {},
    format: pj.format || { preset: 'infinite' },
  }
  // math-objecten laden + dependencies resolven (mathBag doet dit eenmalig)
  mathObjects(rt)
  return { rt, cpage, name: pj.page_name || cpage.name || '' }
}

// GeoGebra-overlay-items: extensions.geogebra.objects (shapeId → entry)
// aan live shape-records koppelen voor de titel/badge-laag. De preview
// zelf rendert als image-shape; interactie blijft uit (read-only).
function geoOverlayItems(rt) {
  const bag = rt?.extensions?.geogebra
  const objects = bag?.objects
  if (!objects || typeof objects !== 'object') return null
  const items = []
  for (const [shapeId, entry] of Object.entries(objects)) {
    const shape = editor?.store?.get?.(shapeId) || null
    if (shape && shape.typeName === 'shape') {
      items.push({ shapeId, entry, shape })
    }
  }
  return items.length ? items : null
}

function pageSnapshot(cpage) {
  return canonicalPageToPageJson(cpage).store_snapshot
}

function applyPage(i) {
  const pg = pages[i]
  if (!pg || !editor) return
  guestCollab?.beforePageSwitch?.()
  const prevIdx = pageIdx
  pageIdx = i
  // Bewaren: de live store van de vertrekkende pagina opslaan zodat
  // bewerkingen de paginawissel overleven (applyPage herlaadt de
  // store daarna uit cpage — zonder snapshot gingen edits verloren).
  if (editable && prevIdx >= 0 && pages[prevIdx] && editor) {
    pages[prevIdx]._liveSnap = editor.store.getSnapshot()
  }
  // Paginawissel moet altijd smelten — óók als uitgaande en inkomende
  // pagina dezelfde achtergrond hebben (de setTheme-crossfade vuurt dan
  // niet). De snapshot van het oude canvas dooft weg boven de nieuwe
  // pagina; reduced-motion short-circuited in _crossfadeTheme.
  if (i !== prevIdx) editor.crossfade?.()
  const rt = pg.rt

  // _liveSnap (= bewerkte state) wint van de canonieke baseline
  suppressDirty = true
  try {
    editor.store.loadSnapshot(pg._liveSnap || pageSnapshot(pg.cpage),
                              'remote')
  } finally { suppressDirty = false }
  // WP-COLLAB-D: remote-objecten die op deze pagina zaten terwijl 'ie
  // inactief was, nu op de verse store afspelen; daarna de sent-baseline
  // herbouwen zodat eigen echo's niet terugposten.
  guestCollab?.afterPageActivated?.(pg.cpage?.id)

  const bg = rt.background || {}
  const themeId = bg.theme || 'dark'
  if (editor.theme.id !== themeId) editor.setTheme(themeId)
  let patternId = bg.pattern || 'blank'
  const mc = mathConfig(rt)
  if (mc.enabled && patternConflicts(patternId, mc)) patternId = 'blank'
  pg._wbBg = {
    pattern: patternId,
    spacing: bg.spacing,
    theme: editor.theme,
    math: { cfg: mc, objects: mathObjects(rt) },
    conceptmaps: conceptMaps(rt),
    pdf: pdfLayerFor(rt) || undefined,
    // GeoGebra-overlay (DUT-04): titel/badge-laag boven de preview;
    // de preview zelf rendert als image-shape, interactie blijft uit.
    geogebra: geoOverlayItems(rt) || undefined,
  }
  currentBg = pg._wbBg

  const cam = pg.cpage?.viewport
  if (cam && Number.isFinite(cam.z) && cam.z > 0) {
    editor.setCamera({ x: cam.x || 0, y: cam.y || 0, z: cam.z })
  } else {
    fitPage()
  }
  // sessies van andere pagina's opruimen (ids leven per object)
  pruneAnimationSessions(mathObjects(rt))
  startPageAnimations()
  updatePageUI()
  updateZoomLabel()
}

function fitPage() {
  if (!editor || !pages[pageIdx]) return
  const rt = pages[pageIdx].rt
  const objs = mathObjects(rt)
  const mc = mathConfig(rt)
  const cam = editor.camera
  const { w: vw, h: vh } = editor.viewSize()
  const z = cam.z || 1
  // oneindige math-types begrenzen op de actuele viewport (zelfde
  // aanpak als de desktop content-fit in main.js)
  const mView = mathViewportBounds(
    -cam.x, -cam.y, vw / z - cam.x, vh / z - cam.y, mc)
  const mathB = objs.length ? mathPageBounds(objs, mc, mView) : null
  // conceptmap-nodes meetellen in de fit (WP-SHARE-24)
  const cmB = conceptPageBounds(conceptMaps(rt))
  let extraB = mathB
  if (cmB) {
    extraB = mathB
      ? { x: Math.min(mathB.x, cmB.x), y: Math.min(mathB.y, cmB.y),
          x2: Math.max(mathB.x2, cmB.x2), y2: Math.max(mathB.y2, cmB.y2) }
      : cmB
  }
  const b = contentBounds(editor.store, extraB)
  // PDF-laag meetelt als rect [0,0,w,h]
  const pdf = rt.extensions?.pdf
  let x0 = b?.x, y0 = b?.y, x2 = b?.x2, y2 = b?.y2
  if (pdf?.w > 0 && pdf?.h > 0) {
    x0 = x0 == null ? 0 : Math.min(x0, 0)
    y0 = y0 == null ? 0 : Math.min(y0, 0)
    x2 = x2 == null ? pdf.w : Math.max(x2, pdf.w)
    y2 = y2 == null ? pdf.h : Math.max(y2, pdf.h)
  }
  const region = (x0 != null)
    ? { x: x0 - 24, y: y0 - 24, w: x2 - x0 + 48, h: y2 - y0 + 48 }
    : { x: -200, y: -200, w: 400, h: 400 }
  editor.setCamera(regionCamera(region, vw, vh), { animate: 160 })
}

// ---------- animatie-laag (read-only: autoplay + tick) -------------------------
// De desktop-app tickt animaties alleen als de docent play indrukt; de
// publieke viewer heeft geen transport-controls — animaties starten
// daarom automatisch en lopen via dezelfde rAF-poll als op desktop.
let _animRAF = 0
let _animLast = 0

function ensureAnimationFrame() {
  if (_animRAF || !editor || !pages[pageIdx]) return
  const objs = mathObjects(pages[pageIdx].rt)
  if (!hasPlayingAnimationObjects(objs)) return
  const frame = (now) => {
    const elapsed = _animLast ? Math.min(100, now - _animLast) : 0
    _animLast = now
    const objects = mathObjects(pages[pageIdx]?.rt)
    tickAnimationObjects(objects, elapsed)
    editor?.requestRender?.()
    if (hasPlayingAnimationObjects(objects)) {
      _animRAF = requestAnimationFrame(frame)
    } else {
      _animRAF = 0
      _animLast = 0
    }
  }
  _animRAF = requestAnimationFrame(frame)
}

// Alle animatie-objecten op de actieve pagina autoplayen. Formules in
// animatie-specs renderen via de tekst-fallback tot de bitmap-cache
// warm is — de renderer hertekent vanzelf bij resolving.
function startPageAnimations() {
  const objs = mathObjects(pages[pageIdx]?.rt)
  for (const o of objs) {
    if (o?.type !== 'animation' || !o.props?.spec) continue
    try { playAnimationObject(o) }
    catch { /* kapotte spec → objectRender toont fallback */ }
  }
  ensureAnimationFrame()
}

function updatePageUI() {
  const sel = $('vpage-sel')
  sel.innerHTML = ''
  pages.forEach((p, i) => {
    const o = document.createElement('option')
    o.value = String(i)
    o.textContent = pages.length > 1
      ? `${i + 1}. ${p.name || `Pagina ${i + 1}`}`
      : (p.name || 'Les')
    sel.appendChild(o)
  })
  sel.value = String(pageIdx)
  $('vpages').hidden = pages.length <= 1
  $('vprev').disabled = pageIdx <= 0
  $('vnext').disabled = pageIdx >= pages.length - 1
}

function updateZoomLabel() {
  if (editor) $('vzoom').textContent = Math.round(editor.camera.z * 100) + '%'
}

// ---------- camera-input (readonly: editor's eigen handlers staan uit) -------------

function bindCameraInput() {
  const pointers = new Map()
  let pinchDist = 0
  // In bewerkmodus (@readonly:false) heeft de Editor zijn eigen
  // pointer/wheel-handlers ( tekenen, pinch, pan via Hand-tool ).
  // Deze camera-input is alleen voor de readonly-weergave —
  // zonder guard zou een sleepbeweging BOTH pan'en én een stroke
  // starten, en ctrl+wheel dubbel zoomen.
  const camActive = () => !(editor && editor.readonly === false)

  board.addEventListener('wheel', (e) => {
    if (!camActive()) return
    e.preventDefault()
    const r = board.getBoundingClientRect()
    const sx = e.clientX - r.left, sy = e.clientY - r.top
    if (e.ctrlKey || e.metaKey) {
      editor.zoomAt(sx, sy, Math.exp(-e.deltaY * 0.012))
    } else {
      editor.pan(-e.deltaX, -e.deltaY)
    }
    updateZoomLabel()
  }, { passive: false })

  board.addEventListener('pointerdown', (e) => {
    if (!camActive()) return
    board.setPointerCapture(e.pointerId)
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY })
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()]
      pinchDist = Math.hypot(a.x - b.x, a.y - b.y)
    }
  })
  board.addEventListener('pointermove', (e) => {
    if (!camActive() || !pointers.has(e.pointerId)) return
    const prev = pointers.get(e.pointerId)
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY })
    if (pointers.size === 1) {
      editor.pan(e.clientX - prev.x, e.clientY - prev.y)
      updateZoomLabel()
    } else if (pointers.size === 2) {
      const [a, b] = [...pointers.values()]
      const d = Math.hypot(a.x - b.x, a.y - b.y)
      if (pinchDist > 0 && d > 0) {
        const r = board.getBoundingClientRect()
        const mx = (a.x + b.x) / 2 - r.left
        const my = (a.y + b.y) / 2 - r.top
        editor.zoomAt(mx, my, d / pinchDist)
        updateZoomLabel()
      }
      pinchDist = d
    }
  })
  const up = (e) => {
    if (!camActive()) { pointers.clear(); pinchDist = 0; return }
    pointers.delete(e.pointerId); pinchDist = 0
  }
  board.addEventListener('pointerup', up)
  board.addEventListener('pointercancel', up)
}

// ---------- toolbar -------------------------------------------------------------------

function bindToolbar() {
  $('vzoom-in').onclick = () => {
    const { w, h } = editor.viewSize()
    editor.zoomAt(w / 2, h / 2, 1.25); updateZoomLabel()
  }
  $('vzoom-out').onclick = () => {
    const { w, h } = editor.viewSize()
    editor.zoomAt(w / 2, h / 2, 0.8); updateZoomLabel()
  }
  $('vfit').onclick = fitPage
  // WP-SHARE-25: deep-link marwanos://share?token=… — de desktop-app
  // registreert het protocol (HKCU) en levert het canonieke doc via
  // zijn whiteboard-host. Wachtwoord gaat mee als de bezoeker 'm
  // al invulde; anders vraagt de app erom.
  const openApp = $('vopenapp')
  if (openApp) openApp.onclick = () => {
    const u = new URL('marwanos://share')
    u.searchParams.set('token', TOKEN)
    if (password) u.searchParams.set('password', password)
    location.href = u.toString()
  }
  $('vfull').onclick = () => {
    if (document.fullscreenElement) document.exitFullscreen()
    else document.documentElement.requestFullscreen?.()
  }
  $('vprev').onclick = () => { if (pageIdx > 0) applyPage(pageIdx - 1) }
  $('vnext').onclick = () => {
    if (pageIdx < pages.length - 1) applyPage(pageIdx + 1)
  }
  $('vpage-sel').onchange = (e) => applyPage(Number(e.target.value))
  document.addEventListener('keydown', (e) => {
    const tag = document.activeElement?.tagName || ''
    if (/input|textarea|select/i.test(tag)) return
    if (e.key === 'ArrowLeft' && pageIdx > 0) applyPage(pageIdx - 1)
    if (e.key === 'ArrowRight' && pageIdx < pages.length - 1) {
      applyPage(pageIdx + 1)
    }
    if (e.key === '+' || e.key === '=') $('vzoom-in').click()
    if (e.key === '-') $('vzoom-out').click()
    if (e.key === '0') fitPage()
    if (e.key === 'f') $('vfit').click()
  })
}

// ---------- bewerken (editor-permissie) ---------------------------------------------
// Dezelfde Quickdraw-Editor als de desktop-app, alleen readonly:false.
// Opslaan loopt via PUT /public/share/{token}/content met base_version
// (optimistic concurrency); 409 → conflict-dialog, geen silent overschrijven.

function enableEditMode() {
  editable = true
  editor.setReadonly(false)
  const bar = $('veditbar')
  if (bar) bar.hidden = false
  // De échte Quickdraw-dock — identiek aan de MarwanaOS-app
  // (tools, styles-popover, more-flyout, undo/redo, menu).
  // De zelfgebouwde tool-knoppen hieronder zijn dan overbodig.
  // 앱과 identieke dock-opties: themeToggle staat aan in de app
  // (menu krijgt de Theme light/dark-keuze); gridControl uit —
  // de app heeft een eigen rasterselector, de viewer idem.
  buildUI(editor, { gridControl: false })
  bar?.classList.add('qd-dock-mode')
  // tool-knoppen
  bar?.querySelectorAll('[data-tool]')?.forEach((b) => {
    b.onclick = () => {
      editor.setTool(b.dataset.tool)
      bar.querySelectorAll('[data-tool]').forEach((x) =>
        x.classList.toggle('active', x === b))
    }
  })
  const undo = $('vundo'), redo = $('vredo')
  if (undo) undo.onclick = () => editor.store.undo()
  if (redo) redo.onclick = () => editor.store.redo()
  const save = $('vsave')
  if (save) save.onclick = () => saveDoc()
  // dirty-tracking: store-listener vuurt 'change' bij élke mutatie
  // (camera-wijzigingen tellen niet mee — die.emit('camera') is apart).
  // Remote-collab-toepassingen (source 'remote') markeren nooit dirty.
  editor.on('change', () => {
    if (editable && !guestCollab?.applyingRemote) markDirty()
  })
  editor.on('history', updateHistoryButtons)
  editor.on('tool', syncToolButtons)
  syncToolButtons()
  updateHistoryButtons()
  updateSaveState()
  buildMorePanel()
  // Ctrl/Cmd+S opslaan; beforeunload-waarschuwing bij dirty state
  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && (e.key === 's' || e.key === 'S')) {
      e.preventDefault()
      saveDoc()
    }
  })
  window.addEventListener('beforeunload', (e) => {
    if (dirty && !saving) { e.preventDefault(); e.returnValue = '' }
  })
  setStatus('Bewerkmodus — wijzigingen opslaan via Opslaan (Ctrl+S)')
  setTimeout(() => setStatus(''), 5000)
}

function syncToolButtons() {
  const bar = $('veditbar')
  // basisbalk = .active, ⋯-paneel = .current (app-menu conventie)
  document.querySelectorAll('#veditbar [data-tool]')
    .forEach((x) =>
      x.classList.toggle('active', x.dataset.tool === editor?.tool))
  document.querySelectorAll('#vmorepanel [data-tool]')
    .forEach((x) =>
      x.classList.toggle('current', x.dataset.tool === editor?.tool))
}

// ---------- ⋯-menu: exact de MarwanaOS-app-≡-menu-taal -------------------
// De basisbalk dekt alleen de veelgebruikte tools; hier komen laser,
// pijl, lijn, vormen, notitie + kleur/dikte/streep in exact dezelfde
// menu-stijl als de app-≡-menu's (.doc-menu-cap / .doc-menu-item /
// .doc-menu-key / <i>-separators / .current). Alles gaat door dezelfde
// store → collab-ops syncen mee.
const MORE_TOOLS = [
  ['laser', 'Laser'], ['arrow', 'Pijl'], ['line', 'Lijn'],
  ['geo', 'Vormen'], ['note', 'Notitie'],
]
const MORE_SIZES = [['s', 'S'], ['m', 'M'], ['l', 'L'], ['xl', 'XL']]
const MORE_DASHES = [
  ['draw', 'Doorgetrokken'], ['dashed', 'Gestreept'], ['dotted', 'Gestippeld'],
]

function buildMorePanel() {
  const btn = $('vmore')
  if (!btn || btn._wired) return
  btn._wired = true
  const panel = document.createElement('div')
  panel.id = 'vmorepanel'
  panel.hidden = true

  // app-menu structuren: cap = sectiekop, item = volle-breedte rij met
  // optionele right-hint, <i> = separator, .current = actieve keuze
  const cap = (text) => {
    const c = document.createElement('div')
    c.className = 'doc-menu-cap'
    c.textContent = text
    return c
  }
  const sep = () => document.createElement('i')
  const item = (label, keyHtml, onClick, dataset) => {
    const b = document.createElement('button')
    b.type = 'button'
    b.className = 'doc-menu-item'
    const s = document.createElement('span')
    s.className = 'doc-menu-name'
    s.textContent = label
    b.appendChild(s)
    if (keyHtml != null) {
      const k = document.createElement('span')
      k.className = 'doc-menu-key'
      k.innerHTML = keyHtml
      b.appendChild(k)
    }
    if (dataset) Object.assign(b.dataset, dataset)
    b.onclick = onClick
    return b
  }

  // Tools
  panel.appendChild(cap('Tools'))
  for (const [tool, label] of MORE_TOOLS) {
    panel.appendChild(item(label, null,
      () => { editor.setTool(tool); syncToolButtons() }, { tool }))
  }
  panel.appendChild(sep())

  // Kleur — swatch-grid (compact palette-equivalent)
  panel.appendChild(cap('Kleur'))
  const crow = document.createElement('div')
  crow.className = 'vmore-colors'
  for (const id of COLOR_IDS) {
    const b = document.createElement('button')
    b.type = 'button'
    b.className = 'vmore-swatch'
    b.dataset.color = id
    b.title = id
    b.style.background =
      editor.theme?.colors?.[id]?.stroke || '#888'
    b.onclick = () => {
      editor.setStyle('color', id)
      crow.querySelectorAll('.vmore-swatch').forEach((x) =>
        x.classList.toggle('active', x === b))
    }
    crow.appendChild(b)
  }
  panel.appendChild(crow)
  panel.appendChild(sep())

  // Dikte — stroke-voorbeeld in de hint-slot (rechts), zoals de
  // app-menu's hun shortcuts rechts tonen
  panel.appendChild(cap('Dikte'))
  for (const [id, label] of MORE_SIZES) {
    const px = { s: 2, m: 4, l: 7, xl: 11 }[id] || 4
    panel.appendChild(item(label,
      '<span class="vmore-bar" style="height:' + px + 'px"></span>',
      () => { editor.setStyle('size', id); reflect() }, { size: id }))
  }
  panel.appendChild(sep())

  // Streep — idem met streep-voorbeeld
  panel.appendChild(cap('Streep'))
  for (const [id, label] of MORE_DASHES) {
    panel.appendChild(item(label,
      '<span class="vmore-dash vmore-dash-' + id + '"></span>',
      () => { editor.setStyle('dash', id); reflect() }, { dash: id }))
  }

  // huidige stijl reflecteren bij openen
  const reflect = () => {
    const st = editor.styles || {}
    syncToolButtons()
    panel.querySelectorAll('.vmore-swatch').forEach((x) =>
      x.classList.toggle('active', x.dataset.color === st.color))
    panel.querySelectorAll('[data-size]').forEach((x) =>
      x.classList.toggle('current', x.dataset.size === st.size))
    panel.querySelectorAll('[data-dash]').forEach((x) =>
      x.classList.toggle('current', x.dataset.dash === st.dash))
  }

  btn.onclick = (e) => {
    e.stopPropagation()
    panel.hidden = !panel.hidden
    if (!panel.hidden) {
      reflect()
      // app-≡-menu positionering: dropdown verankerd aan de knop,
      // linkerrand uitgelijnd, in viewport geklemd — opent hier
      // omhoog omdat de toolbar onderin staat
      const r = btn.getBoundingClientRect()
      const mw = panel.offsetWidth, mh = panel.offsetHeight
      panel.style.left =
        Math.max(8, Math.min(r.right - mw,
          window.innerWidth - mw - 8)) + 'px'
      panel.style.top =
        Math.max(8, Math.min(r.bottom + 6,
          window.innerHeight - mh - 8)) + 'px'
    }
  }
  document.addEventListener('pointerdown', (e) => {
    if (panel.hidden) return
    if (!panel.contains(e.target) && e.target !== btn) panel.hidden = true
  })
  document.body.appendChild(panel)
}

function updateHistoryButtons() {
  const undo = $('vundo'), redo = $('vredo')
  if (undo) undo.disabled = !editor?.store?.canUndo
  if (redo) redo.disabled = !editor?.store?.canRedo
}

function markDirty() {
  if (!editable || saving || suppressDirty) return
  dirty = true
  updateSaveState()
}

function updateSaveState() {
  const el = $('veditsave-state')
  const save = $('vsave')
  if (!el || !save) return
  // WP-COLLAB-D: bij live-samenwerking is Opslaan overbodig én fout
  // (collab-docs weigeren whole-document saves — ops zijn het pad).
  if (guestCollab?.connected) {
    el.textContent = 'Live — wijzigingen syncen automatisch'
    el.classList.remove('dirty')
    save.disabled = true
    return
  }
  if (saving) { el.textContent = 'Opslaan…'; save.disabled = true; return }
  save.disabled = false
  el.textContent = dirty ? 'Niet-opgeslagen wijzigingen' : 'Opgeslagen'
  el.classList.toggle('dirty', dirty)
}

function showConflict() {
  conflictOpen = true
  const el = $('vconflict')
  if (el) el.hidden = false
}

function hideConflict() {
  conflictOpen = false
  const el = $('vconflict')
  if (el) el.hidden = true
}

$('vconflict-reload')?.addEventListener('click', () => location.reload())
$('vconflict-later')?.addEventListener('click', hideConflict)

// Bouwt het canonieke document terug uit de live editor-state.
// canonicalPageToPageJson(pg.cpage) geeft de niet-store velden
// (extensions, background, format, camera); de store_snapshot comes
// van de LIVE editor-store (snapshots per pagina bewaard bij het
// verlaten — zie applyPage).
async function buildCanonicalForSave() {
  const docJson = {
    format: 'MarwanaOSWhiteboardDocument',
    format_version: 2,
    document_name: docTitle || 'Gedeelde les',
    pages: pages.map((pg) => {
      const pj = canonicalPageToPageJson(pg.cpage)
      if (pg._liveSnap) pj.store_snapshot = pg._liveSnap
      return pj
    }),
  }
  return documentToCanonical(docJson)
}

async function saveDoc() {
  if (!editable || saving || conflictOpen) return
  saving = true
  updateSaveState()
  try {
    // snapshot van de ACTIVE pagina freshly pakken
    if (editor && pages[pageIdx]) {
      pages[pageIdx]._liveSnap = editor.store.getSnapshot()
    }
    // open collab-queue eerst flushen — pending ops horen in de save
    try { guestCollab?._flushQueue?.() } catch { /* negeren */ }
    const canon = await buildCanonicalForSave()
    // Collab-managed docs: élke geaccepteerde op bump't
    // current_revision — docVersion (load-time) is dan vrijwel
    // altijd stale en elke save zou 409-conflicteren. De verse
    // revision halen we via de operations-endpoint met een
    // onmogelijke after_seq: licht (geen state-payload), alleen
    // {revision, ops:[]} terug. unmanaged → collab_unavailable →
    // docVersion blijft de base.
    let base = Math.max(1, docVersion)
    try {
      const probe = await apiGet(
        `/public/share/${encodeURIComponent(TOKEN)}` +
        '/collab/operations?after_seq=2147483647')
      if (Number.isFinite(probe?.revision)) base = probe.revision
    } catch { /* unmanaged of offline → docVersion */ }
    const out = await apiSend(
      'PUT', `/public/share/${encodeURIComponent(TOKEN)}/content`,
      { content_base64: textToB64(JSON.stringify(canon)),
        base_version: base })
    if (Number.isFinite(out?.version)) docVersion = out.version
    dirty = false
    updateSaveState()
    setStatus('Opgeslagen')
    setTimeout(() => setStatus(''), 2500)
  } catch (e) {
    if (e?.status === 409 || e?.message === 'conflict') {
      showConflict()
    } else {
      // echte fout tonen — 'Opslaan mislukt' alleen was ontraceerbaar
      const msg = String(e?.message || e?.code || e || '')
        .replace(/\s+/g, ' ').slice(0, 80)
      setStatus('Opslaan mislukt' + (msg ? ' — ' + msg : ''))
      setTimeout(() => setStatus(''), 6000)
    }
  } finally {
    saving = false
    updateSaveState()
    updateHistoryButtons()
  }
}

// ---------- laden ----------------------------------------------------------------------

// WP-SHARE-03: niet-ondersteunde objecten worden geteld (per kind) en
// als zichtbare, sluitbare chip getoond — de canonieke data blijft
// onaangeroerd; de chip bevat alleen tekst (nooit HTML uit het doc).
let _unsupChip = null
function unsupportedReport(canon) {
  const kindCount = new Map()   // kind -> aantal
  const badShapes = new Map()   // shape-type -> aantal
  for (const p of canon.pages || []) {
    for (const o of p.objects || []) {
      if (!KNOWN_KINDS.has(o.kind)) {
        kindCount.set(o.kind, (kindCount.get(o.kind) || 0) + 1)
      }
      if (o.kind === 'wb.shape' && o.record &&
          !KNOWN_SHAPE_TYPES.has(o.record.type)) {
        badShapes.set(o.record.type, (badShapes.get(o.record.type) || 0) + 1)
      }
    }
  }
  const total = [...kindCount.values()].reduce((a, b) => a + b, 0) +
    [...badShapes.values()].reduce((a, b) => a + b, 0)
  if (!total) { hideUnsupported(); return }

  const names = [...kindCount.keys(), ...badShapes.keys()]
    .map(String).slice(0, 4).join(', ')
  const more = kindCount.size + badShapes.size > 4 ? '…' : ''
  console.warn('[share-viewer] niet-ondersteunde objecten:',
    total, 'stuks —', names + more)

  if (!_unsupChip) {
    _unsupChip = document.createElement('div')
    _unsupChip.className = 'vunsupported'
    _unsupChip.setAttribute('role', 'status')
    const txt = document.createElement('span')
    txt.className = 'vunsupported-text'
    const x = document.createElement('button')
    x.className = 'vunsupported-x'
    x.type = 'button'
    x.textContent = '✕'
    x.title = 'Verberg melding'
    x.addEventListener('click', hideUnsupported)
    _unsupChip.append(txt, x)
    document.getElementById('viewer').appendChild(_unsupChip)
  }
  _unsupChip.querySelector('.vunsupported-text').textContent =
    `${total} object${total === 1 ? '' : 'en'} in deze les ` +
    `${total === 1 ? 'wordt' : 'worden'} niet ondersteund ` +
    `(${names}${more}). De rest van de les wordt normaal getoond.`
  _unsupChip.hidden = false
}
function hideUnsupported() {
  if (_unsupChip) _unsupChip.hidden = true
}
// Runtime-tekenfouten (onbekende types, kapotte records) augmenteren de chip.
function noteDrawErrors() {
  const n = editor?._drawErrors?.size || 0
  if (!n || !_unsupChip || _unsupChip.hidden) return
  const txt = _unsupChip.querySelector('.vunsupported-text')
  if (txt && !txt.dataset.drawErrors) {
    txt.dataset.drawErrors = '1'
    txt.textContent += ` ${n} object${n === 1 ? '' : 'en'} kon` +
      `${n === 1 ? '' : 'nen'} niet correct worden getekend.`
  }
}

async function boot() {
  hideError()
  $('vpass').hidden = true
  const _loadEl = $('vloading')
  if (_loadEl) _loadEl.hidden = false
  if (!TOKEN) { showError('Geen les-token in deze link.'); return }

  // WP-SHARE-20: Render cold start — transiente fouten (netwerk,
  // 500/502/503/504) worden begrensd opnieuw geprobeerd terwijl de
  // backend wakker wordt. Permanente fouten (401/403/404/…) falen
  // direct en tonen de nette foutkaart.
  const wakeNote = () =>
    setStatus('De server wordt opgestart — even geduld…')
  const clearNote = () => setStatus('')
  const loadJson = (path) => withRetry(
    () => apiGet(path),
    { onRetry: wakeNote })

  let meta
  try {
    meta = await loadJson(`/public/share/${encodeURIComponent(TOKEN)}`)
  } catch (e) {
    if (e.needsPassword) { showPassword(); return }
    if (e.wrongPassword) { showPassword(); $('vpass-err').hidden = false; return }
    if (isTransientError(e)) {
      showError('De server is tijdelijk niet bereikbaar. De les is ' +
        'niet ongeldig — probeer het zo opnieuw.', { retryable: true })
    } else {
      showError('De link is ongeldig of de publicatie is introkken.')
    }
    return
  }
  document.title = `${meta.title || 'Les'} — MarwanaOS`
  $('vtitle').textContent = meta.title || 'Gedeelde les'
  docTitle = meta.title || 'Gedeelde les'

  let content
  try {
    content = await loadJson(
      `/public/share/${encodeURIComponent(TOKEN)}/content`)
  } catch (e) {
    if (e.needsPassword) { showPassword(); return }
    if (isTransientError(e)) {
      showError('De server is tijdelijk niet bereikbaar. De les is ' +
        'niet ongeldig — probeer het zo opnieuw.', { retryable: true })
    } else {
      showError('De les kon niet worden geladen.')
    }
    return
  }

  let canon
  try {
    canon = JSON.parse(b64ToText(content.content_base64))
  } catch {
    showError('Het document is niet leesbaar.')
    return
  }
  if (!canon || canon.format !== 'MarwanaOS Whiteboard' ||
      !Array.isArray(canon.pages)) {
    showError('Dit documentformaat wordt niet ondersteund.')
    return
  }
  // WP-SHARE-26: editor-permissie → live meebewerken + opslaan.
  // content.permission is de autoriteit (link-basis); meta.permission
  // de fallback voorältere backends.
  docVersion = Number.isFinite(content.version) ? content.version
    : (Number.isFinite(meta.version) ? meta.version : 0)
  editable = (content.permission === 'editor' ||
              meta.permission === 'editor') &&
             meta.publish_mode !== 'snapshot'
  if (!editable) { dirty = false }

  const sub = $('vsubtitle')
  if (sub) {
    // WP-SHARE-25: autoriteit is de server-meta (werkt voor alle
    // snapshots); canon.metadata.author is de fallback voor older
    // publicaties en zelfgehoste viewers zonder meta.author.
    const author = meta.author || canon?.metadata?.author
    sub.textContent = author ? `Gedeeld door ${author}` : 'Gedeelde les'
  }

  clearNote()
  unsupportedReport(canon)
  await installImages(canon)

  pages = canon.pages.map(runtimePage)
  try { await prefetchPdfImages(pages.map((p) => p.rt)) } catch { /* negeer */ }
  // WP-SHARE-24: formule-objecten zonder bruikbare render-cache
  // (ontbrekende of dangling imgRef) opnieuw rasteren uit hun
  // canonieke data (latex/mathjson = bron van waarheid). MathLive
  // wordt lazy-loaded; de viewer blijft read-only.
  const formulaFixes = []
  for (const p of pages) {
    const objs = p.rt?.extensions?.math?.objects
    if (!Array.isArray(objs)) continue
    for (const o of objs) {
      if (o?.type === 'formule' &&
          (o.props?.mathjson != null || o.props?.latex) &&
          !formulaLayerFor(o)) {
        formulaFixes.push(ensureFormulaLayer(o).catch(() => null))
      }
    }
  }
  if (formulaFixes.length) {
    Promise.allSettled(formulaFixes)
      .then(() => editor?.requestRender?.())
      .catch(() => {})
  }

  if (!editor) {
    editor = new Editor({
      container: board, theme: 'dark', grid: 'none', readonly: true,
    })
    installBackground(editor, () => currentBg)
    // dock-theme-toggle: grid/assen/math-kleuren leven in
    // currentBg.theme (object-ref van paginawissel) — mee verversen
    // zodat de Theme-keuze in het dock-menu direct zichtbaar is.
    // Paginawissel reset naar het documentthema (wordt niet weggesturd).
    editor.on('theme', () => { if (currentBg) currentBg.theme = editor.theme })
    editor.on('camera', updateZoomLabel)
    bindCameraInput()
    bindToolbar()
  }
  applyPage(0)
  if (editable) enableEditMode()
  // WP-COLLAB-D: anonieme live-samenwerking via de publieke link.
  // Collab bestaat alleen als de owner 'm enablede — probe() geeft
  // 404/collab_unavailable terug en dan is er  geen UI.
  try {
    guestCollab = new GuestCollab({
      apiGet, apiSend, token: TOKEN, board,
      // SSE-stream voor collab-events (ops/presence/cursor) —
      // fetch i.p.v. EventSource omdat het wwachtwoord-header
      // nodig is. Geen stream → client valt terug op pollen.
      apiStream: (path) => fetch(`${API}${path}`, {
        headers: password ? { 'X-Share-Password': password } : {},
        cache: 'no-store',
      }),
      getEditor: () => editor,
      getPages: () => pages,
      getPageIdx: () => pageIdx,
      canWrite: () => editable,
      setTitle: (t) => {
        docTitle = t
        const el = $('vtitle')
        if (el) el.textContent = t
      },
      refreshChrome: () => { if (pages[pageIdx]) applyPage(pageIdx) },
      goToPage: (pageId) => {
        const i = pages.findIndex((p) => p?.cpage?.id === pageId)
        if (i >= 0 && i !== pageIdx) applyPage(i)
      },
      onStructureChanged: (activePg) => {
        // Remote paginawijziging: pages[] is al gemuteerd; pageIdx
        // bijstellen naar de index van de voorheen actieve pagina
        // (of buren als 'ie verwijderd is) en selector verversen.
        const ni = activePg ? pages.indexOf(activePg) : -1
        if (ni >= 0) {
          pageIdx = ni
          updatePageUI()
        } else if (pages.length) {
          applyPage(Math.min(Math.max(0, pageIdx), pages.length - 1))
        } else {
          updatePageUI()
        }
      },
      onStatus: (s) => setStatus(s),
      onConnected: () => updateSaveState(),
    })
    guestCollab.probe().then((ok) => { if (ok) guestCollab.start() })
  } catch (e) {
    console.warn('collab guest init failed', e)
  }
  if (_loadEl) _loadEl.hidden = true
  // draw-fouten surface na de eerste render-frames
  setTimeout(noteDrawErrors, 600)
  setTimeout(noteDrawErrors, 2000)
  // debug/test-handle (read-only);
  window.__shareViewer = { get editor() { return editor }, pages, get pageIdx() { return pageIdx } }
}

boot().catch((e) => {
  console.error(e)
  showError('Er ging iets mis bij het laden van de les.')
})
