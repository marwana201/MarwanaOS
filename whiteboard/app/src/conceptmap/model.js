// Conceptmap-model — GeoGebra-Notes-achtige begrippenkaarten als
// pagina-object in page.extensions.conceptmap.
//
// Data-model (gestructureerd, zoals het documentformaat het toelaat):
//   extensions.conceptmap = {
//     version: 1,
//     maps: [{
//       id, nodes: [{id, text, x, y, w, h, color}],
//       connections: [{id, from, to}],   // node-id's binnen dezelfde map
//       settings: {},
//     }],
//   }
//
// Node-coördinaten leven in PAGINA-eenheden (zelfde ruimte als
// Quickdraw-shapes en math-objecten) — camera/zoom/pan werken gratis
// en de renderer kan ze meetrekken in exports/thumbnails.
//
// Net als de math-laag: de bag serializeert via Page.toJSON()
// (extensions wordt.deep gekopieerd); undo/redo loopt via de unified
// action history met een eigen entry-type {t:'c', before, after}.
// History is runtime-only (page._uniHist) — snapshots komen nooit in
// het documentbestand.

import { newId } from '../../../quickdraw/packages/core/src/index.js'

export const CM_VERSION = 1

// Rustig pastelpalet (ontwerpstartpunten uit WP-WHITEBOARD-CONCEPTMAP-01).
// border/ink zijn afgeleide, rustige varianten — geen felle kleuren.
export const CM_COLORS = [
  { id: 'lavender', bg: '#E7E5F4', border: '#A99BE8', ink: '#3B3561' },
  { id: 'blue',     bg: '#E4EFFB', border: '#9CC3E8', ink: '#2C4A6B' },
  { id: 'green',    bg: '#E3F1E9', border: '#9FD3B8', ink: '#2C5A44' },
  { id: 'rose',     bg: '#F9E9E8', border: '#EBB4B0', ink: '#6B3232' },
  { id: 'yellow',   bg: '#F8F0DE', border: '#E3CE9C', ink: '#6B5426' },
  { id: 'purple',   bg: '#F0E7F7', border: '#C4AEE8', ink: '#4A3670' },
]
export const CM_DEFAULT_COLOR = 'lavender'
export const CM_SELECTED = '#6952C8'   // selectierand
export const CM_LINE = '#D9D9D9'       // verbindingslijnen
export const CM_GRIP = '#8A80B8'       // verbindingsgreep
export const CM_PLUS_BG = '#FFFFFF'
export const CM_PLUS_BORDER = '#C9C2E8'

// Node-metrics in pagina-eenheden (schalen mee met zoom).
export const NODE_PAD_X = 18
export const NODE_PAD_Y = 11
export const NODE_FONT = 13
export const NODE_LINE_H = 17
export const NODE_MIN_W = 96
export const NODE_MIN_H = 36
export const NODE_RADIUS = 10
export const NODE_GAP = 64      // ruimte bij +-plaatsing
export const OVERLAP_PAD = 14   //ademruimte bij overlap-checks
export const NODE_MAX_W = 560   // resize-grenzen (pagina-eenheden)
export const NODE_MAX_H = 420
export const NODE_FONT_MIN = 9
export const NODE_FONT_MAX = 40

const cmId = (p) => p + newId().slice(1)

export function colorOf(id) {
  return CM_COLORS.find((c) => c.id === id) || CM_COLORS[0]
}

export function nodeFont(node) {
  const f = typeof node?.font === 'number' && node.font > 0 ? node.font : NODE_FONT
  return Math.max(NODE_FONT_MIN, Math.min(NODE_FONT_MAX, f))
}

// ---------- paginadata ----------------------------------------------------

function cmBag(page) {
  const ext = page.extensions || (page.extensions = {})
  if (!ext.conceptmap || typeof ext.conceptmap !== 'object') {
    ext.conceptmap = { version: CM_VERSION, maps: [], _clean: true }
    return ext.conceptmap
  }
  // Eenmalige sanitizing bij eerste toegang (handbewerkte of verouderde
  // documents); daarna is de bag trustworthy — mutaties muteren de
  // objecten in-place zodat drag-prestaties geen copies kosten.
  // `_clean` overleeft de JSON-roundtrip niet (sanitize dropt hem) —
  // na elke load wordt dus exact een× gesanitizeerd.
  if (!ext.conceptmap._clean) {
    ext.conceptmap = sanitizeConceptMaps(ext.conceptmap)
    ext.conceptmap._clean = true
  }
  return ext.conceptmap
}

export function conceptMaps(page) { return cmBag(page).maps }

export function findConceptMap(maps, mapId) {
  return (maps || []).find((m) => m && m.id === mapId) || null
}

export function findConceptNode(map, nodeId) {
  return (map?.nodes || []).find((n) => n && n.id === nodeId) || null
}

export function conceptNodeById(maps, nodeId) {
  for (const m of maps || []) {
    const n = findConceptNode(m, nodeId)
    if (n) return { map: m, node: n }
  }
  return null
}

// ---------- tekstmeting & groottes ----------------------------------------

let _measureCtx = null
function measureCtx() {
  if (!_measureCtx && typeof document !== 'undefined') {
    _measureCtx = document.createElement('canvas').getContext('2d')
  }
  return _measureCtx
}

export function nodeTextSize(text, font = NODE_FONT) {
  const lines = String(text ?? '').split('\n')
  const c = measureCtx()
  let w = 0
  if (c) {
    c.font = `${font}px system-ui, sans-serif`
    for (const ln of lines) w = Math.max(w, c.measureText(ln).width)
  } else {
    // fallback zonder DOM (tests/headless): ruwe schatting
    for (const ln of lines) w = Math.max(w, ln.length * font * 0.58)
  }
  const lineH = font * 1.3  // NODE_LINE_H is NODE_FONT*1.3, scale with font
  return {
    w: Math.max(NODE_MIN_W, Math.ceil(w + NODE_PAD_X * 2)),
    h: Math.max(NODE_MIN_H, Math.ceil(lines.length * lineH + NODE_PAD_Y * 2)),
    lines: lines.length,
  }
}

// ---------- tekst-wrap & resize (WP-WHITEBOARD-CONCEPTMAP-03) -----------------

// Woord-wrap op pagina-breedte. Lange woorden zonder spatie worden
// karaktergewijs gebroken zodat tekst nooit buiten de rand valt.
export function wrapNodeText(text, maxW, font = NODE_FONT) {
  const c = measureCtx()
  if (c) c.font = `${font}px system-ui, sans-serif`
  const width = (s) => (c ? c.measureText(s).width : s.length * font * 0.58)
  const lim = Math.max(20, maxW)
  const lines = []
  for (const para of String(text ?? '').split('\n')) {
    const words = para.split(/\s+/).filter(Boolean)
    if (!words.length) { lines.push(''); continue }
    let cur = ''
    const flush = () => { if (cur) { lines.push(cur); cur = '' } }
    for (const w of words) {
      const cand = cur ? cur + ' ' + w : w
      if (width(cand) <= lim) { cur = cand; continue }
      flush()
      let rest = w
      while (width(rest) > lim && rest.length > 1) {
        let cut = rest.length
        while (cut > 1 && width(rest.slice(0, cut)) > lim) cut--
        lines.push(rest.slice(0, cut))
        rest = rest.slice(cut)
      }
      cur = rest
    }
    flush()
  }
  return lines.length ? lines : ['']
}

export const nodeInnerW = (node) => Math.max(24, (node.w || NODE_MIN_W) - NODE_PAD_X * 2)

// Wrap-cache per node-object (WeakMap → niet serialiseerbaar, geen
// JSON-ruis in documents). Key = w|text|font bepaalt de regels.
const _wrapCache = new WeakMap()
export function nodeWrappedLines(node) {
  const font = nodeFont(node)
  const key = `${node.w}|${node.text}|${font}`
  let e = _wrapCache.get(node)
  if (!e || e.key !== key) {
    e = { key, lines: wrapNodeText(node.text, nodeInnerW(node), font) }
    _wrapCache.set(node, e)
  }
  return e.lines
}

// Minimale h zodat alle gewrapte regels passen (nooit kleiner).
export function nodeNeededHeight(node) {
  const font = nodeFont(node)
  const lineH = font * 1.3
  return Math.max(NODE_MIN_H,
    Math.ceil(nodeWrappedLines(node).length * lineH + NODE_PAD_Y * 2))
}

// h automatisch conform de tekst; breedte blijft eigendom van de
// gebruiker (resize). Bij tekst-wijziging → fitConceptNodeText.
export function relayoutConceptNode(node) {
  node.h = Math.min(NODE_MAX_H, Math.max(node.h || 0, nodeNeededHeight(node)))
  return node
}

// Exacte auto-fit (tekst-edit / aanmaken): w uit ongewrapte langste
// regel, h exact voor de wrap op die breedte.
export function fitConceptNodeText(node) {
  const font = nodeFont(node)
  const s = nodeTextSize(node.text, font)
  const cx = nodeCX(node), cy = nodeCY(node)
  node.w = Math.min(NODE_MAX_W, s.w)
  node.h = NODE_MIN_H
  relayoutConceptNode(node)
  node.x = cx - node.w / 2
  node.y = cy - node.h / 2
  return node
}

// De acht resize-richtingen (CSS-achtig: n=noord=top).
export const CM_RESIZE_DIRS = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w']

// Pure resize-berekening: gewrapte delta (pagina-eenheden) + direction.
// `base` = optioneel start-rect {x,y,w,h} zodat live-drags cumulatief
// van dezelfde snapshot werken zonder drift. Het tegenoverliggende
// ankerpunt blijft exact stabiel; h groeit automatisch mee als de
// tekst op de nieuwe breedte meer regels nodig heeft.
export function applyConceptResize(node, dir, dx, dy, base = null) {
  const r = base || { x: node.x, y: node.y, w: node.w, h: node.h }
  // font-basis: de font op drag-start (base.font), niet de reeds
  // geschaalde node.font — anders componeert de vermenigvuldiging
  // elke pointermove (exponentiële drift naar FONT_MIN/MAX).
  const fontBase = Number.isFinite(base?.font) && base.font > 0
    ? base.font : nodeFont(node)
  const ml = dir.includes('w'), mr = dir.includes('e')
  const mt = dir.includes('n'), mb = dir.includes('s')
  const w = Math.min(NODE_MAX_W, Math.max(NODE_MIN_W,
    r.w + (mr ? dx : 0) - (ml ? dx : 0)))
  let h = Math.min(NODE_MAX_H, Math.max(NODE_MIN_H,
    r.h + (mb ? dy : 0) - (mt ? dy : 0)))
  // anker-fracties: sx/sy = relatieve positie van het vaste punt
  const fx = ml ? 1 : mr ? 0 : 0.5
  const fy = mt ? 1 : mb ? 0 : 0.5
  const ax = r.x + r.w * fx, ay = r.y + r.h * fy
  // font schaalt met de grootte van het blok (oppervlakte-verhouding
  // t.o.v. de drag-start-snapshot) én de wrap-hoogte moet de tekst op
  // díe font bevatten — font en h zijn van elkaar afhankelijk, dus twee
  // iteraties convergeren beide tegelijk.
  let font = fontBase
  for (let i = 0; i < 2; i++) {
    const needH = Math.max(NODE_MIN_H, Math.ceil(
      wrapNodeText(node.text, Math.max(24, w - NODE_PAD_X * 2), font).length *
      (font * 1.3) + NODE_PAD_Y * 2))
    h = Math.min(NODE_MAX_H, Math.max(h, needH))
    const areaRatio = (w * h) / (r.w * r.h || 1)
    font = Math.max(NODE_FONT_MIN, Math.min(NODE_FONT_MAX,
      fontBase * Math.sqrt(areaRatio)))
  }
  // eindslag: h moet de gewrapte tekst op de EINDfont bevatten
  // (nodeNeededHeight na de drag rekent met node.font = font)
  const needHFinal = Math.max(NODE_MIN_H, Math.ceil(
    wrapNodeText(node.text, Math.max(24, w - NODE_PAD_X * 2), font).length *
    (font * 1.3) + NODE_PAD_Y * 2))
  h = Math.min(NODE_MAX_H, Math.max(h, needHFinal))
  node.x = ax - fx * w
  node.y = ay - fy * h
  node.w = w
  node.h = h
  node.font = font
  _wrapCache.delete(node) // w en font veranderden → cache invalid
  return node
}

function normNode(raw) {
  const n = {
    id: typeof raw?.id === 'string' && raw.id ? raw.id : cmId('cn'),
    text: typeof raw?.text === 'string' ? raw.text : '',
    x: Number.isFinite(raw?.x) ? raw.x : 0,
    y: Number.isFinite(raw?.y) ? raw.y : 0,
    w: Number.isFinite(raw?.w) && raw.w > 0 ? raw.w : NODE_MIN_W,
    h: Number.isFinite(raw?.h) && raw.h > 0 ? raw.h : NODE_MIN_H,
    color: typeof raw?.color === 'string' ? raw.color : CM_DEFAULT_COLOR,
    font: typeof raw?.font === 'number' && raw.font > 0 ? raw.font : NODE_FONT,
  }
  // verouderde/gemaskeerde formats: ontbrekende size opnieuw meten
  if (!Number.isFinite(raw?.w) || !Number.isFinite(raw?.h)) {
    const s = nodeTextSize(n.text, n.font)
    n.w = s.w; n.h = s.h
  }
  return n
}

function normMap(raw) {
  const ids = new Set()
  const nodes = (Array.isArray(raw?.nodes) ? raw.nodes : [])
    .map(normNode)
    .filter((n) => { if (ids.has(n.id)) return false; ids.add(n.id); return true })
  const conns = []
  const seen = new Set()
  for (const c of Array.isArray(raw?.connections) ? raw.connections : []) {
    const from = typeof c?.from === 'string' ? c.from : null
    const to = typeof c?.to === 'string' ? c.to : null
    if (!from || !to || from === to || !ids.has(from) || !ids.has(to)) continue
    const key = from < to ? from + '|' + to : to + '|' + from
    if (seen.has(key)) continue
    seen.add(key)
    conns.push({
      id: typeof c?.id === 'string' && c.id ? c.id : cmId('cc'),
      from, to,
    })
  }
  return {
    id: typeof raw?.id === 'string' && raw.id ? raw.id : cmId('cm'),
    nodes, connections: conns,
    settings: raw?.settings && typeof raw.settings === 'object' ? raw.settings : {},
  }
}

// Sanitiseert de hele bag — gebruikt bij laden én als migrate-pad voor
// handbewerkte/oudere documents. Nooit gooien: ongeldige items droppen.
export function sanitizeConceptMaps(raw) {
  const maps = (Array.isArray(raw?.maps) ? raw.maps : [])
    .map(normMap)
    .filter((m) => m.nodes.length > 0)
  return { version: CM_VERSION, maps }
}

// ---------- geometrie -------------------------------------------------------

export const nodeRect = (n) => ({ x: n.x, y: n.y, x2: n.x + n.w, y2: n.y + n.h })
export const nodeCX = (n) => n.x + n.w / 2
export const nodeCY = (n) => n.y + n.h / 2

export function rectsOverlap(a, b, pad = 0) {
  return a.x - pad < b.x2 && a.x2 + pad > b.x && a.y - pad < b.y2 && a.y2 + pad > b.y
}

// Punt op de rand van een node in de richting van `toward` ({x,y}).
export function borderPoint(n, toward) {
  const cx = nodeCX(n), cy = nodeCY(n)
  const dx = toward.x - cx, dy = toward.y - cy
  if (!dx && !dy) return { x: cx, y: n.y }
  const hw = n.w / 2, hh = n.h / 2
  const tx = dx !== 0 ? hw / Math.abs(dx) : Infinity
  const ty = dy !== 0 ? hh / Math.abs(dy) : Infinity
  const t = Math.min(tx, ty)
  return { x: cx + dx * t, y: cy + dy * t }
}

// Punt-rondingspad voor de canvas-renderer (pagina-eenheden).
export function roundedRectPath(ctx, x, y, w, h, r) {
  r = Math.min(r, w / 2, h / 2)
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
}

// Verschuift een rect uit de overlap met bestaande nodes: schuif omlaag
// tot er ruimte is (bounded — valt terug op de candidate als het echt
// niet lukt).
export function placeWithoutOverlap(map, rect, { ignoreIds = null } = {}) {
  const others = (map.nodes || []).filter((n) => !ignoreIds?.has(n.id))
  let r = { ...rect }
  for (let i = 0; i < 60; i++) {
    const hit = others.find((n) => rectsOverlap(r, nodeRect(n), OVERLAP_PAD))
    if (!hit) return r
    // omlaag langs de overlappingsrand + kleine x-jitter-deteminisme
    r = { ...r, y: hit.y + hit.h + OVERLAP_PAD }
  }
  return r
}

// ---------- mutaties (pure — opereren op maps[] ) ---------------------------

export function createConceptNode(map, at, { text = '', color = CM_DEFAULT_COLOR } = {}) {
  const s = nodeTextSize(text)
  const node = {
    id: cmId('cn'), text: String(text ?? ''),
    x: at.x - s.w / 2, y: at.y - s.h / 2, w: s.w, h: s.h,
    color: colorOf(color).id,
  }
  map.nodes.push(node)
  return node
}

// Nieuwe map met één beginsel-node gecentreerd op `at` ({x,y} pagina).
export function insertConceptMap(maps, at) {
  const map = { id: cmId('cm'), nodes: [], connections: [], settings: {} }
  createConceptNode(map, at || { x: 0, y: 0 })
  maps.push(map)
  return map
}

// Plus-richting: 'top' | 'bottom' | 'left' | 'right'. Plaatst het nieuwe
// blok op NODE_GAP van de bron af,Overlap-vrij, zelfde kleur als bron.
export function addConceptNodeDir(map, src, dir) {
  const s = nodeTextSize('')
  const rect = { w: s.w, h: s.h }
  const c = { x: nodeCX(src), y: nodeCY(src) }
  if (dir === 'top')    Object.assign(rect, { x: c.x - s.w / 2, y: src.y - NODE_GAP - s.h })
  else if (dir === 'bottom') Object.assign(rect, { x: c.x - s.w / 2, y: src.y + src.h + NODE_GAP })
  else if (dir === 'left')  Object.assign(rect, { x: src.x - NODE_GAP - s.w, y: c.y - s.h / 2 })
  else                  Object.assign(rect, { x: src.x + src.w + NODE_GAP, y: c.y - s.h / 2 })
  const free = placeWithoutOverlap(map, rect)
  const node = {
    id: cmId('cn'), text: '',
    x: free.x, y: free.y, w: free.w, h: free.h,
    color: src.color || CM_DEFAULT_COLOR,
  }
  map.nodes.push(node)
  connectConceptNodes(map, src.id, node.id)
  return node
}

// Voegt een verbinding toe; dupes/self/missing → null.
export function connectConceptNodes(map, fromId, toId) {
  if (!fromId || !toId || fromId === toId) return null
  if (!findConceptNode(map, fromId) || !findConceptNode(map, toId)) return null
  for (const c of map.connections) {
    if ((c.from === fromId && c.to === toId) ||
        (c.from === toId && c.to === fromId)) return null
  }
  const conn = { id: cmId('cc'), from: fromId, to: toId }
  map.connections.push(conn)
  return conn
}

export function disconnectConceptNodes(map, connId) {
  const i = (map.connections || []).findIndex((c) => c.id === connId)
  if (i < 0) return null
  return map.connections.splice(i, 1)[0]
}

// Verwijdert een node + álle conexiones die eraan hangen.
export function removeConceptNode(map, nodeId) {
  const i = (map.nodes || []).findIndex((n) => n.id === nodeId)
  if (i < 0) return null
  const [node] = map.nodes.splice(i, 1)
  map.connections = (map.connections || []).filter(
    (c) => c.from !== nodeId && c.to !== nodeId)
  return node
}

// Duplikeert nodes (met evt. interne verbindingen) met offset.
// Retourneert {nodes, connections} van de kopieën.
export function duplicateConceptNodes(map, nodeIds, dx = 24, dy = 24) {
  const ids = new Set(nodeIds)
  const src = (map.nodes || []).filter((n) => ids.has(n.id))
  if (!src.length) return { nodes: [], connections: [] }
  const remap = new Map()
  const out = []
  for (const n of src) {
    const c = {
      ...n,
      id: cmId('cn'),
      x: n.x + dx, y: n.y + dy,
      text: n.text, w: n.w, h: n.h, color: n.color,
    }
    remap.set(n.id, c.id)
    map.nodes.push(c)
    out.push(c)
  }
  const conns = []
  for (const c of map.connections || []) {
    if (ids.has(c.from) && ids.has(c.to)) {
      const nc = { id: cmId('cc'), from: remap.get(c.from), to: remap.get(c.to) }
      map.connections.push(nc)
      conns.push(nc)
    }
  }
  return { nodes: out, connections: conns }
}

export function setConceptNodeText(node, text) {
  node.text = String(text ?? '')
  // auto-fit: w naar langste regel, h naar de wrap op die breedte;
  // centrum behouden zodat de edit visueel niet verspringt
  return fitConceptNodeText(node)
}

export function setConceptNodeColor(node, colorId) {
  node.color = colorOf(colorId).id
}

// Verplaatsing van een selectie: delta in pagina-eenheden.
export function translateConceptNodes(maps, moves) {
  // moves: [{map, ids:Set, dx, dy}] of [{map, node, dx, dy}]
  for (const mv of moves || []) {
    const idset = mv.ids || new Set([mv.node?.id])
    for (const n of mv.map?.nodes || []) {
      if (idset.has(n.id)) { n.x += mv.dx; n.y += mv.dy }
    }
  }
}

// ---------- automatische ordening (alleen op expliciete vraag) -----------------
// Laagjes-indeling (BFS vanuit de best verbonden node); deterministisch
// t.o.v. de bestaande posities. Wordt NOOIT automatisch aangeroepen —
// alleen via contextmenu/commando, zodat de handlayout nooit verrast.
export function arrangeConceptMap(map, { gapX = 36, gapY = 76 } = {}) {
  const nodes = map?.nodes || []
  if (!map || nodes.length < 2) return map
  const adj = new Map()
  for (const n of nodes) adj.set(n.id, [])
  for (const c of map.connections || []) {
    if (c.from !== c.to && adj.has(c.from) && adj.has(c.to)) {
      adj.get(c.from).push(c.to)
      adj.get(c.to).push(c.from)
    }
  }
  let start = nodes[0], best = -1
  for (const n of nodes) {
    const d = adj.get(n.id).length
    if (d > best) { best = d; start = n }
  }
  const layer = new Map([[start.id, 0]])
  const q = [start.id]
  while (q.length) {
    const id = q.shift()
    for (const nb of adj.get(id) || []) {
      if (!layer.has(nb)) { layer.set(nb, layer.get(id) + 1); q.push(nb) }
    }
  }
  // onbereikbare nodes (losse eilanden) onderaan, 3 per laag
  const loose = nodes.filter((n) => !layer.has(n.id))
  const base = Math.max(0, ...layer.values()) + 1
  loose.forEach((n, i) => layer.set(n.id, base + Math.floor(i / 3)))
  const layers = new Map()
  for (const n of nodes) {
    const l = layer.get(n.id)
    if (!layers.has(l)) layers.set(l, [])
    layers.get(l).push(n)
  }
  // horizontaal middelpunt = gemiddelde node-middelpunt (an unacceptable
  // sprong bij ordenen); rijen blijven compact met gapX tussen blokken
  let cx0 = 0
  for (const n of nodes) cx0 += nodeCX(n)
  cx0 /= nodes.length
  let y = Math.min(...nodes.map((n) => n.y))
  for (const l of [...layers.keys()].sort((a, b) => a - b)) {
    const row = layers.get(l).slice().sort((a, b) => nodeCX(a) - nodeCX(b) || a.y - b.y)
    const totalW = row.reduce((s, n) => s + n.w, 0) + gapX * Math.max(0, row.length - 1)
    let x = cx0 - totalW / 2
    let rowH = 0
    for (const n of row) {
      // cx behouden-centered: n.x = cursor + (n.w - eigen breedte)/2
      //.simple: blok op cursor, volgende cursor += w + gap
      n.x = x
      n.y = y + (Math.max(...row.map((r) => r.h)) - n.h) / 2 // rij-verticaal centreren
      x += n.w + gapX
      rowH = Math.max(rowH, n.h)
    }
    y += rowH + gapY
  }
  return map
}

// ---------- bounds (export/thumbnails) --------------------------------------

// Union van alle node-rects over alle maps → {x,y,x2,y2} of null.
// Verbindingen tellen niet mee: ze lopen per definitie tussen nodes.
export function conceptPageBounds(maps) {
  let b = null
  for (const m of maps || []) {
    for (const n of m.nodes || []) {
      const r = nodeRect(n)
      if (!b) b = { x: r.x, y: r.y, x2: r.x2, y2: r.y2 }
      else {
        b.x = Math.min(b.x, r.x); b.y = Math.min(b.y, r.y)
        b.x2 = Math.max(b.x2, r.x2); b.y2 = Math.max(b.y2, r.y2)
      }
    }
  }
  return b
}

// ---------- history (unified action history, type 'c') ----------------------

const MAX_HIST = 60
const snapMaps = (maps) => JSON.stringify(maps || [])

function cmHistory(page) {
  if (!page._cmHistory || typeof page._cmHistory !== 'object') {
    page._cmHistory = { undo: [], redo: [] }
  }
  return page._cmHistory
}

function pushCmEntry(page, before, after) {
  if (typeof page._uniPush === 'function') {
    return page._uniPush({ t: 'c', before, after })
  }
  const h = cmHistory(page)
  h.undo.push(before)
  if (h.undo.length > MAX_HIST) h.undo.shift()
  h.redo = []
  return true
}

// Herstelt de maps vanuit een JSON-snapshot (undo/redo). Ontbrekende
// nodes/conns in de snapshot worden gesanitiseerd.
export function restoreConceptMaps(page, snapJson) {
  const bag = cmBag(page)
  try {
    const parsed = JSON.parse(snapJson)
    bag.maps = sanitizeConceptMaps({ maps: parsed }).maps
  } catch {
    bag.maps = []
  }
}

// mutateConceptMaps(page, fn(maps)): zelfde contract als mutateMath —
// entry pas ná een effective mutatie; bij throw halfway terugdraaien.
export function mutateConceptMaps(page, fn) {
  const maps = cmBag(page).maps
  const before = snapMaps(maps)
  let res
  try {
    res = fn(maps)
  } catch (e) {
    cmBag(page).maps = sanitizeConceptMaps({ maps: JSON.parse(before) }).maps
    throw e
  }
  const after = snapMaps(maps)
  if (after !== before) pushCmEntry(page, before, after)
  return res
}

// Deferred gesture voor live-drags (posities muteren direct tijdens
// pointermove; de undo-entry ontstaat pas bij commit — pure klik = geen
// phantom-entry).
export function beginConceptGesture(page) {
  return { before: snapMaps(cmBag(page).maps) }
}

export function commitConceptGesture(page, token, moved) {
  if (!token || !moved) return false
  const after = snapMaps(cmBag(page).maps)
  if (after === token.before) return false
  return pushCmEntry(page, token.before, after)
}

export function abortConceptGesture(page, token) {
  if (!token) return false
  const maps = cmBag(page).maps
  if (snapMaps(maps) === token.before) return false
  restoreConceptMaps(page, token.before)
  return true
}
