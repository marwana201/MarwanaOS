// Conceptmap-interactie — runtime-laag bovenop model.js/render.js.
//
// Leeft als mode 'cmap' binnen de MathOverlay: de overlay delegeert
// pointer/key/dbl/context events hierheen. De map-data zelf blijft in
// page.extensions.conceptmap (model.js); deze module bezit alleen
// runtime-state (selectie, drag, marquee, connect, editor).
//
// Selectie-model: Map<mapId, Set<nodeId>> — ids zijn stabiel over
// maps/pagina's; node-id's zijn binnen een map uniek (sanitize garandeert
// het). Meerdere maps op één pagina worden unanim_supported.

import {
  findConceptMap, findConceptNode,
  mutateConceptMaps, beginConceptGesture, commitConceptGesture,
  abortConceptGesture, addConceptNodeDir, connectConceptNodes,
  removeConceptNode, duplicateConceptNodes, setConceptNodeText,
  setConceptNodeColor, insertConceptMap, applyConceptResize,
  nodeRect, arrangeConceptMap, nodeFont,
  CM_COLORS,
} from './model.js'
import {
  cmapChromePoints, cmapNodeAtPage, cmapScreenRect, cmapResizeCursor,
  CM_PLUS_DIRS, PLUS_R, GRIP_R,
} from './render.js'
import { uniUndo, uniRedo } from '../history.js'
import { t } from '../i18n.js'

// ---------- runtime-state ----------------------------------------------------

const freshState = () => ({
  sel: new Map(),        // mapId -> Set(nodeId)
  drag: null,            // {started,moved,tok,last,sx0,sy0,entries}
  marquee: null,         // {additive,active,x0,y0,sx,sy,rect,base}
  connect: null,         // {mapId,fromId,cursor,overId,overMapId}
  resize: null,          // {mapId,nodeId,dir,tok,base,p0,moved} (WP-03)
  hover: null,           // {kind:'plus'|'grip'|'node',...}
  editing: null,         // {mapId,nodeId,el,orig}
})

export const cmapState = (ov) => ov._cmap || (ov._cmap = freshState())

const pageOf = (ov) => ov.hooks.getPage?.() || null
const mapsOf = (ov) => pageOf(ov)?.extensions?.conceptmap?.maps || []

function evPos(ov, e) {
  return typeof ov._evPos === 'function' ? ov._evPos(e) : { sx: e.clientX, sy: e.clientY }
}
function pagePt(ov, sx, sy) {
  const ed = ov.hooks.getEditor?.()
  return ed?.screenToPage ? ed.screenToPage(sx, sy) : null
}

// scene-mutatie → render + thumb + autosave via de unified hook
// (page._onHistApplied → _pageHistoryApplied).Ook de overlay-chrome
// direct refreshen.
function sceneChanged(ov) {
  ov.hooks.onSceneChanged?.()
  ov.hooks.getEditor()?.requestRender?.()
  ov.queueRender?.()
}

// ---------- selectie ---------------------------------------------------------

function selGet(s, mapId) {
  let set = s.sel.get(mapId)
  if (!set) { set = new Set(); s.sel.set(mapId, set) }
  return set
}
const selHas = (s, mapId, nodeId) => !!s.sel.get(mapId)?.has(nodeId)
const selCount = (s) => { let n = 0; for (const ids of s.sel.values()) n += ids.size; return n }

// verwijdert stale ids (node verdween via undo/delete/paginawissel)
function selPrune(s, maps) {
  for (const [mapId, ids] of [...s.sel]) {
    const map = maps.find((m) => m.id === mapId)
    for (const id of [...ids]) {
      if (!map || !map.nodes?.some((n) => n.id === id)) ids.delete(id)
    }
    if (!ids.size) s.sel.delete(mapId)
  }
}

function snapshotSel(s) {
  const out = new Map()
  for (const [k, v] of s.sel) out.set(k, new Set(v))
  return out
}

// ---------- modus-enter/exit --------------------------------------------------

export function cmapModeEnter(ov) {
  const s = cmapState(ov)
  closeNodeEditor(ov, { commit: false })
  selPrune(s, mapsOf(ov))
}

export function cmapModeExit(ov) {
  const s = ov._cmap
  if (!s) return
  closeNodeEditor(ov, { commit: false })
  if (s.drag) {
    const page = pageOf(ov)
    if (page && s.drag.tok) abortConceptGesture(page, s.drag.tok)
  }
  if (s.resize) {
    const page = pageOf(ov)
    if (page && s.resize.tok) abortConceptGesture(page, s.resize.tok)
  }
  Object.assign(s, freshState())
}

// ---------- pointer -----------------------------------------------------------

export function cmapDown(ov, e) {
  const s = cmapState(ov)
  if (e.button !== 0) return false
  // een open editor eerst committen — de blur vuurt pas ná pointerdown
  if (s.editing) closeNodeEditor(ov, { commit: true })
  const { sx, sy } = evPos(ov, e)
  const p = pagePt(ov, sx, sy)
  if (!p) return true
  const maps = mapsOf(ov)

  // 1) chrome-hit: plusknop of verbindingsgreep (alleen op geselecteerde
  //    nodes — cmapChromeHit scant daartoe de selectie)
  const ch = cmapChromeHitLocal(ov, sx, sy)
  if (ch?.kind === 'plus') {
    const map = maps.find((m) => m.id === ch.mapId)
    const src = findConceptNode(map, ch.nodeId)
    if (map && src) {
      let node = null
      mutateConceptMaps(pageOf(ov), (ms) => {
        node = addConceptNodeDir(map, src, ch.dir)
      })
      s.sel.clear()
      selGet(s, map.id).add(node.id)
      s.hover = null
      sceneChanged(ov)
      ov.hooks.onSelectionChange?.()
      openNodeEditor(ov, map.id, node.id)
    }
    return true
  }
  if (ch?.kind === 'grip') {
    s.connect = { mapId: ch.mapId, fromId: ch.nodeId, cursor: { ...p }, overId: null, overMapId: null }
    ov.queueRender?.()
    return true
  }
  if (ch?.kind === 'resize') {
    const map = maps.find((m) => m.id === ch.mapId)
    const node = findConceptNode(map, ch.nodeId)
    if (map && node) {
      const page = pageOf(ov)
      s.resize = {
        mapId: map.id, nodeId: node.id, dir: ch.dir,
        tok: page ? beginConceptGesture(page) : null,
        base: { x: node.x, y: node.y, w: node.w, h: node.h, font: nodeFont(node) },
        p0: { x: p.x, y: p.y }, moved: false,
      }
    }
    return true
  }

  // 2) node-hit: selecteren + evt. drag-kandidaat
  const hit = cmapNodeAtPage(maps, p.x, p.y)
  if (hit) {
    const { map, node } = hit
    const had = selHas(s, map.id, node.id)
    if (e.shiftKey) {
      // Shift = additief togglen; geen drag
      const ids = selGet(s, map.id)
      ids.has(node.id) ? ids.delete(node.id) : ids.add(node.id)
      if (!ids.size) s.sel.delete(map.id)
      ov.queueRender?.()
      ov.hooks.onSelectionChange?.()
      return true
    }
    if (!had) {
      s.sel.clear()
      selGet(s, map.id).add(node.id)
    }
    // sleep de HELE huidige selectie (meerdere maps mogelijk)
    s.drag = {
      started: false, moved: false, tok: null, entries: null,
      last: { x: p.x, y: p.y }, sx0: sx, sy0: sy,
    }
    ov.hooks.onSelectionChange?.()
    ov.queueRender?.()
    return true
  }

  // 3) lege ruimte: marquee over alle cmap-nodes
  if (!e.shiftKey) s.sel.clear()
  s.marquee = {
    additive: !!e.shiftKey, active: false,
    x0: p.x, y0: p.y, sx, sy, rect: null,
    base: snapshotSel(s),
  }
  ov.hooks.onSelectionChange?.()
  return true
}

export function cmapMove(ov, e) {
  const s = ov._cmap
  if (!s) return
  const { sx, sy } = evPos(ov, e)
  const p = pagePt(ov, sx, sy)
  if (!p) return
  const maps = mapsOf(ov)

  // connect-modus: rubberlijn naar cursor + doel-highlight
  if (s.connect) {
    s.connect.cursor = { x: p.x, y: p.y }
    const hit = cmapNodeAtPage(maps, p.x, p.y)
    s.connect.overMapId = hit && hit.node.id !== s.connect.fromId ? hit.map.id : null
    s.connect.overId = s.connect.overMapId ? hit.node.id : null
    ov.queueRender?.()
    return
  }

  // resize (WP-03): cumulatieve delta t.o.v. drag-start + base-snapshot
  // → geen drift; applyConceptResize handhaaft anker, clamps en wrap-h
  if (s.resize) {
    const r = s.resize
    const map = maps.find((m) => m.id === r.mapId)
    const node = findConceptNode(map, r.nodeId)
    if (node) {
      applyConceptResize(node, r.dir, p.x - r.p0.x, p.y - r.p0.y, r.base)
      r.moved = true
      ov.hooks.getEditor()?.requestRender?.()
      ov.queueRender?.()
    }
    return
  }

  // node-drag (threshold uitgesteld: pure klik = geen gesture)
  if (s.drag) {
    const d = s.drag
    if (!d.started) {
      if (Math.hypot(sx - d.sx0, sy - d.sy0) < 4) { cmapHover(ov, e); return }
      const page = pageOf(ov)
      if (page) d.tok = beginConceptGesture(page)
      d.entries = []
      for (const [mapId, ids] of s.sel) {
        const map = maps.find((m) => m.id === mapId)
        if (!map) continue
        for (const n of map.nodes || []) if (ids.has(n.id)) d.entries.push({ map, node: n })
      }
      if (!d.entries.length) { s.drag = null; return }
      d.started = true
    }
    const dx = p.x - d.last.x, dy = p.y - d.last.y
    if (dx || dy) {
      d.moved = true
      d.last = { x: p.x, y: p.y }
      for (const en of d.entries) { en.node.x += dx; en.node.y += dy }
      ov.hooks.getEditor()?.requestRender?.()
      ov.queueRender?.()
    }
    return
  }

  // marquee
  if (s.marquee) {
    const m = s.marquee
    if (!m.active && Math.hypot(sx - m.sx, sy - m.sy) > 6) m.active = true
    if (m.active) {
      m.rect = {
        x: Math.min(m.x0, p.x), y: Math.min(m.y0, p.y),
        x2: Math.max(m.x0, p.x), y2: Math.max(m.y0, p.y),
      }
      cmapApplyMarquee(s, maps, m)
      ov.queueRender?.()
    }
    return
  }

  cmapHover(ov, e)
}

export function cmapUp(ov, e) {
  const s = ov._cmap
  if (!s) return
  const cancelled = e.type === 'pointercancel'

  if (s.connect) {
    const c = s.connect
    s.connect = null
    if (!cancelled && c.overId && c.overMapId === c.mapId) {
      const map = mapsOf(ov).find((m) => m.id === c.mapId)
      if (map) {
        mutateConceptMaps(pageOf(ov), () => connectConceptNodes(map, c.fromId, c.overId))
        sceneChanged(ov)
      }
    }
    ov.queueRender?.()
    return
  }

  if (s.resize) {
    const r = s.resize
    s.resize = null
    const page = pageOf(ov)
    if (r.moved && page && r.tok) {
      if (cancelled) abortConceptGesture(page, r.tok)
      else commitConceptGesture(page, r.tok, true)
      sceneChanged(ov)
    }
    ov.queueRender?.()
    ov.hooks.onSelectionChange?.()
    return
  }

  if (s.drag) {
    const d = s.drag
    s.drag = null
    const page = pageOf(ov)
    if (d.started && page && d.tok) {
      if (cancelled) abortConceptGesture(page, d.tok)
      else commitConceptGesture(page, d.tok, d.moved)
      if (d.moved || cancelled) sceneChanged(ov)
    }
    ov.queueRender?.()
    ov.hooks.onSelectionChange?.()
    return
  }

  if (s.marquee) {
    const wasActive = s.marquee.active
    s.marquee = null
    if (wasActive) ov.hooks.onSelectionChange?.()
    ov.queueRender?.()
  }
}

// hover-state voor chrome (plus/grip cursor + node cursor)
function cmapHover(ov, e) {
  const s = ov._cmap
  if (!s) return
  const { sx, sy } = evPos(ov, e)
  const ch = cmapChromeHitLocal(ov, sx, sy)
  if (ch) {
    s.hover = ch
    ov.canvas.style.cursor = ch.kind === 'plus' ? 'pointer'
      : ch.kind === 'grip' ? 'crosshair'
      : ch.kind === 'resize' ? cmapResizeCursor(ch.dir) : 'default'
    ov.queueRender?.()
    return
  }
  const p = pagePt(ov, sx, sy)
  const hit = p ? cmapNodeAtPage(mapsOf(ov), p.x, p.y) : null
  s.hover = hit ? { kind: 'node', mapId: hit.map.id, nodeId: hit.node.id } : null
  ov.canvas.style.cursor = hit ? 'move' : 'default'
  ov.queueRender?.()
}

// marquee-hit: nodes waarvan de rect de sleep-rect snijdt
function cmapApplyMarquee(s, maps, m) {
  const r = m.rect
  const next = new Map()
  for (const map of maps) {
    const ids = new Set()
    for (const n of map.nodes || []) {
      const nr = nodeRect(n)
      if (nr.x <= r.x2 && nr.x2 >= r.x && nr.y <= r.y2 && nr.y2 >= r.y) ids.add(n.id)
    }
    if (ids.size) next.set(map.id, ids)
  }
  if (m.additive) {
    for (const [mapId, ids] of m.base) {
      const cur = next.get(mapId) || new Set()
      for (const id of ids) cur.add(id)
      next.set(mapId, cur)
    }
  }
  s.sel = next
}

// ---------- toetsen ------------------------------------------------------------

export function cmapKey(ov, e) {
  const s = ov._cmap
  if (!s) return false
  const k = e.key.toLowerCase()
  const meta = e.ctrlKey || e.metaKey

  if (meta && !e.altKey && k === 'a') {
    s.sel.clear()
    for (const map of mapsOf(ov)) {
      if (!map.nodes?.length) continue
      const ids = selGet(s, map.id)
      for (const n of map.nodes) ids.add(n.id)
    }
    ov.queueRender?.(); ov.hooks.onSelectionChange?.()
    return true
  }
  if (meta && !e.altKey && (k === 'z' || k === 'y')) {
    const page = pageOf(ov)
    const redo = k === 'y' || e.shiftKey
    if (page && (redo ? uniRedo(page) : uniUndo(page))) {
      selPrune(s, mapsOf(ov))
      sceneChanged(ov)
      ov.hooks.onSelectionChange?.()
    }
    return true
  }
  if (meta && !e.altKey && k === 'd' && selCount(s)) {
    cmapDuplicateSel(ov)
    return true
  }
  if (e.key === 'Escape') {
    if (s.resize) {
      const page = pageOf(ov)
      if (page && s.resize.tok) abortConceptGesture(page, s.resize.tok)
      s.resize = null
      ov.queueRender?.()
      return true
    }
    if (s.drag) {
      const page = pageOf(ov)
      if (page && s.drag.tok) abortConceptGesture(page, s.drag.tok)
      s.drag = null
      ov.queueRender?.()
      return true
    }
    if (s.connect) { s.connect = null; ov.queueRender?.(); return true }
    if (s.marquee?.active) {
      // marquee annuleert als geheel: selectiestand van vóór de sleep
      // herstellen (rect was al live toegepast op s.sel)
      const m = s.marquee
      s.sel = new Map()
      for (const [k, v] of m.base) s.sel.set(k, new Set(v))
      s.marquee = null
      ov.queueRender?.()
      ov.hooks.onSelectionChange?.()
      return true
    }
    if (selCount(s)) {
      s.sel.clear()
      ov.queueRender?.(); ov.hooks.onSelectionChange?.()
      return true
    }
    // lege selectie → modus verlaten
    if (typeof ov.setMode === 'function') ov.setMode('none')
    return true
  }
  if ((e.key === 'Delete' || e.key === 'Backspace') && selCount(s)) {
    cmapDeleteSel(ov)
    return true
  }
  return false
}

export function cmapDbl(ov, e) {
  const s = ov._cmap
  if (!s || s.editing) return false
  const { sx, sy } = evPos(ov, e)
  const p = pagePt(ov, sx, sy)
  if (!p) return false
  const hit = cmapNodeAtPage(mapsOf(ov), p.x, p.y)
  if (!hit) return false
  openNodeEditor(ov, hit.map.id, hit.node.id)
  return true
}

// ---------- mutatie-helpers -----------------------------------------------------

function cmapDeleteSel(ov) {
  const s = ov._cmap
  const page = pageOf(ov)
  if (!page || !selCount(s)) return
  mutateConceptMaps(page, (maps) => {
    for (const m of maps) {
      const ids = s.sel.get(m.id)
      if (!ids?.size) continue
      for (const id of [...ids]) removeConceptNode(m, id)
    }
  })
  s.sel.clear()
  sceneChanged(ov)
  ov.hooks.onSelectionChange?.()
}

function cmapDuplicateSel(ov) {
  const s = ov._cmap
  const page = pageOf(ov)
  if (!page || !selCount(s)) return
  const copies = []
  mutateConceptMaps(page, (maps) => {
    for (const m of maps) {
      const ids = s.sel.get(m.id)
      if (!ids?.size) continue
      const r = duplicateConceptNodes(m, [...ids], 28, 28)
      for (const n of r.nodes) copies.push({ mapId: m.id, id: n.id })
    }
  })
  s.sel.clear()
  for (const c of copies) selGet(s, c.mapId).add(c.id)
  sceneChanged(ov)
  ov.hooks.onSelectionChange?.()
}

function cmapApplyColor(ov, colorId) {
  const s = ov._cmap
  const page = pageOf(ov)
  if (!page || !selCount(s)) return
  mutateConceptMaps(page, (maps) => {
    for (const m of maps) {
      const ids = s.sel.get(m.id)
      if (!ids?.size) continue
      for (const n of m.nodes || []) if (ids.has(n.id)) setConceptNodeColor(n, colorId)
    }
  })
  sceneChanged(ov)
}

function cmapArrange(ov) {
  const page = pageOf(ov)
  if (!page) return
  const touched = new Set()
  for (const [mapId] of ov._cmap?.sel || []) touched.add(mapId)
  mutateConceptMaps(page, (maps) => {
    for (const m of maps) {
      if (touched.size && !touched.has(m.id)) continue
      arrangeConceptMap(m)
    }
  })
  sceneChanged(ov)
}

//Conceptmap op een paginapunt plaatsen (toolbar of contextmenu)
export function insertConceptMapAt(ov, p) {
  const page = pageOf(ov)
  if (!page) return null
  let map = null
  mutateConceptMaps(page, (maps) => { map = insertConceptMap(maps, p) })
  const s = cmapState(ov)
  s.sel.clear()
  if (map?.nodes?.[0]) selGet(s, map.id).add(map.nodes[0].id)
  sceneChanged(ov)
  ov.hooks.onSelectionChange?.()
  return map
}

// toolbar-actie: map centreren in het zichtbare canvasvlak + direct
// tekst invoeren (GeoGebra-gevoel: één klik → kaart → typen)
export function insertConceptMapAtViewCenter(ov) {
  const ed = ov.hooks.getEditor?.()
  const w = ov.canvas?.clientWidth || ov.board?.clientWidth || 800
  const h = ov.canvas?.clientHeight || ov.board?.clientHeight || 600
  const sp = ed?.screenToPage ? ed.screenToPage(w / 2, h / 2) : { x: 0, y: 0 }
  if (typeof ov.setMode === 'function' && ov.mode !== 'cmap') ov.setMode('cmap')
  const map = insertConceptMapAt(ov, sp)
  if (map?.nodes?.[0]) openNodeEditor(ov, map.id, map.nodes[0].id)
  return map
}

// ---------- inline teksteditor --------------------------------------------------

function openNodeEditor(ov, mapId, nodeId) {
  closeNodeEditor(ov, { commit: false })
  const map = findConceptMap(mapsOf(ov), mapId)
  const node = findConceptNode(map, nodeId)
  if (!node) return
  const s = cmapState(ov)
  const r = cmapScreenRect(ov, node)
  if (!r) return
  const col = CM_COLORS.find((c) => c.id === node.color) || CM_COLORS[0]
  const el = document.createElement('textarea')
  el.className = 'cmap-editor'
  el.value = node.text
  el.spellcheck = false
  el.placeholder = t('whiteboard.cmap.text_ph')
  const pad = 4
  el.style.left = (r.x - pad) + 'px'
  el.style.top = (r.y - pad) + 'px'
  el.style.width = Math.max(48, r.x2 - r.x + pad * 2) + 'px'
  el.style.minHeight = Math.max(30, r.y2 - r.y + pad * 2) + 'px'
  el.style.background = col.bg
  el.style.color = col.ink
  el.style.borderColor = col.border
  s.editing = { mapId, nodeId, el, orig: node.text }
  ;(ov.board || ov.canvas.parentElement).appendChild(el)
  el.focus()
  el.select()
  el.addEventListener('keydown', (ev) => {
    ev.stopPropagation()
    if (ev.key === 'Enter' && !ev.shiftKey) { ev.preventDefault(); closeNodeEditor(ov, { commit: true }) }
    else if (ev.key === 'Escape') { ev.preventDefault(); closeNodeEditor(ov, { commit: false }) }
  }, true)
  el.addEventListener('blur', () => {
    if (s.editing?.el === el) closeNodeEditor(ov, { commit: true })
  })
  ov.queueRender?.()
}

function closeNodeEditor(ov, { commit }) {
  const s = ov._cmap
  const ed = s?.editing
  if (!ed) return
  s.editing = null
  const node = findConceptNode(findConceptMap(mapsOf(ov), ed.mapId), ed.nodeId)
  const text = commit ? ed.el.value : ed.orig
  ed.el.remove()
  if (commit && node && text !== node.text) {
    mutateConceptMaps(pageOf(ov), () => setConceptNodeText(node, text))
    sceneChanged(ov)
  } else {
    ov.queueRender?.()
  }
  ov.hooks.onSelectionChange?.()
}

// ---------- contextmenu ----------------------------------------------------------

const COLOR_LABEL_KEYS = {
  lavender: 'whiteboard.cmap.color_lavender',
  blue: 'whiteboard.cmap.color_blue',
  green: 'whiteboard.cmap.color_green',
  rose: 'whiteboard.cmap.color_rose',
  yellow: 'whiteboard.cmap.color_yellow',
  purple: 'whiteboard.cmap.color_purple',
}

// items voor de ContextMenu-laag ({cap}|{sep}|{label,key,swatch,run,...})
// of null als er geen cmap-context is (main.js valt dan terug op het
// board-menu — in de praktijk de 'hier invoegen'-variant).
export function cmapContextItems(ov, e) {
  const s = cmapState(ov)
  const { sx, sy } = evPos(ov, e)
  const p = pagePt(ov, sx, sy)
  if (!p) return null
  const maps = mapsOf(ov)
  const hit = cmapNodeAtPage(maps, p.x, p.y)
  const cap = { cap: t('whiteboard.cmap.group') }

  if (!hit) {
    // lege ruimte: alleen conceptmap-acties, geen QD-menu
    return [
      cap,
      {
        label: t('whiteboard.cmap.insert_here'), key: '',
        run: () => {
          const map = insertConceptMapAt(ov, p)
          if (map?.nodes?.[0]) {
            if (ov.mode !== 'cmap' && typeof ov.setMode === 'function') ov.setMode('cmap')
            openNodeEditor(ov, map.id, map.nodes[0].id)
          }
        },
      },
    ]
  }

  // rechtsklikken selecteert het node als het niet in de selectie zat
  if (!selHas(s, hit.map.id, hit.node.id)) {
    s.sel.clear()
    selGet(s, hit.map.id).add(hit.node.id)
    ov.queueRender?.()
    ov.hooks.onSelectionChange?.()
  }
  const nSel = selCount(s)
  return [
    cap,
    ...CM_COLORS.map((c) => ({
      label: t(COLOR_LABEL_KEYS[c.id] || c.id),
      swatch: c.bg,
      run: () => cmapApplyColor(ov, c.id),
    })),
    { sep: true },
    {
      label: t('whiteboard.cmap.duplicate'), key: 'Ctrl+D',
      run: () => cmapDuplicateSel(ov), disabled: !nSel,
    },
    {
      label: t('whiteboard.cmap.arrange'),
      run: () => cmapArrange(ov), disabled: !nSel,
    },
    { sep: true },
    {
      label: t('whiteboard.cmap.delete'), key: 'Del', danger: true,
      run: () => cmapDeleteSel(ov), disabled: !nSel,
    },
  ]
}

// chrome-hit in schermpx: plus/grip van GSELECTEERDE nodes.
// Dezelfde hit-volgorde als cmapCursorAt in render.js.
function cmapChromeHitLocal(ov, sx, sy) {
  const s = ov._cmap
  const maps = mapsOf(ov)
  if (!s || !maps.length) return null
  const HIT_PAD = 4
  for (const [mapId, ids] of s.sel) {
    const map = maps.find((m) => m.id === mapId)
    if (!map) continue
    for (const nodeId of ids) {
      const node = (map.nodes || []).find((n) => n.id === nodeId)
      if (!node) continue
      const cp = cmapChromePoints(ov, node)
      if (!cp) continue
      for (const dir of CM_PLUS_DIRS) {
        const bp = cp.plus[dir]
        if (Math.hypot(sx - bp.x, sy - bp.y) <= PLUS_R + HIT_PAD) {
          return { kind: 'plus', mapId, nodeId, dir }
        }
      }
      if (Math.hypot(sx - cp.grip.x, sy - cp.grip.y) <= GRIP_R + 5) {
        return { kind: 'grip', mapId, nodeId }
      }
      for (const [dir, hp] of Object.entries(cp.handles)) {
        if (Math.hypot(sx - hp.x, sy - hp.y) <= 6) {
          return { kind: 'resize', mapId, nodeId, dir }
        }
      }
    }
  }
  return null
}
