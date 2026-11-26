// Wiskundig objectmodel — matemática coordinaten, los van Quickdraw-store.
// Elk object: {id, type, visible, locked, color, label, props, pts[]}
// pts = array van {x,y} in WISKUNDEcoördinaten (dus mee-bewegend met
// origin/schaal van het coördinatenstelsel — GeoGebra-gedrag).
// props = type-specifieke scalars (radius, expr, text, …).

import { newId } from '../../../quickdraw/packages/core/src/index.js'
import { parseExpr } from './expr.js'

export const OBJECT_TYPES = {
  point:     { label: 'Punt',            cat: 'meetkunde', clicks: 1, minPts: 1 },
  coordinatenpunt: { label: 'Coördinatenpunt', cat: 'coordinaten', clicks: 0, minPts: 1, dialog: 'xy' },
  segment:   { label: 'Lijnstuk',        cat: 'meetkunde', clicks: 2, minPts: 2 },
  line:      { label: 'Rechte',          cat: 'meetkunde', clicks: 2, minPts: 2 },
  ray:       { label: 'Halve rechte',    cat: 'meetkunde', clicks: 2, minPts: 2 },
  vector:    { label: 'Vector',          cat: 'meetkunde', clicks: 2, minPts: 2 },
  vectorOrigin: { label: 'Vector uit oorsprong', cat: 'coordinaten', clicks: 1, minPts: 2, fromOrigin: true },
  circle:    { label: 'Cirkel',          cat: 'meetkunde', clicks: 2, minPts: 2 }, // middelpunt + randpunt
  triangle:  { label: 'Driehoek',        cat: 'meetkunde', clicks: 3, minPts: 3, closed: true },
  polygon:   { label: 'Veelhoek',        cat: 'meetkunde', clicks: 0, minPts: 3, closed: true, freehand: true },
  angle:     { label: 'Hoek',            cat: 'meetkunde', clicks: 3, minPts: 3 },
  function:  { label: 'Functie',         cat: 'algebra',   clicks: 0, minPts: 0, dialog: 'expr' },
  expressie: { label: 'Wiskundige uitdrukking', cat: 'algebra', clicks: 0, minPts: 1, dialog: 'exprtext' },
  formule:   { label: 'Formule (WYSIWYG)', cat: 'algebra', clicks: 1, minPts: 1, dialog: 'formula' },
  numberline:{ label: 'Getallenlijn',    cat: 'coordinaten', clicks: 0, minPts: 0, dialog: 'numberline' },
}

export const INSERT_LIBRARY = [
  { cat: 'Meetkunde', items: ['point', 'segment', 'line', 'ray', 'vector', 'circle', 'triangle', 'polygon', 'angle'] },
  { cat: 'Algebra', items: ['formule', 'function', 'expressie'] },
  { cat: 'Coördinaten', items: ['coordinatenpunt', 'vectorOrigin', 'numberline'] },
]

const isNum = (v) => Number.isFinite(v)

export function createObject(type, pts = [], extra = {}) {
  const def = OBJECT_TYPES[type]
  if (!def) throw new Error(`Onbekend objecttype: ${type}`)
  const clean = (pts || []).map((p) => ({ x: Number(p.x), y: Number(p.y) }))
    .filter((p) => isNum(p.x) && isNum(p.y))
  if (clean.length < (def.minPts || 0) && def.clicks !== 0 && !def.dialog) {
    // dialog-objecten (function/numberline) hebben 0 pts nodig
  }
  if (def.clicks > 0 && clean.length < def.clicks) throw new Error(`Te weinig punten voor ${type}`)
  if (def.closed && clean.length < 3) throw new Error('Veelhoek/driehoek vereist ≥3 punten')
  const o = {
    id: 'm' + newId().slice(1),
    type,
    visible: true,
    locked: false,
    color: null,       // null = thema-standaard
    label: extra.label || '',
    pts: clean,
    props: {},
  }
  // type-specifieke props
  if (type === 'circle') {
    // straal = afstand center→pts[1]; sla ook numerieke r op voor props-bewerking
    const r = dist(clean[0], clean[1])
    o.props.r = r
  }
  if (type === 'vector' || type === 'vectorOrigin') {
    const [a, b] = type === 'vectorOrigin' ? [{ x: 0, y: 0 }, clean[0]] : clean
    o.pts = [{ x: a.x, y: a.y }, { x: b.x, y: b.y }]
    o.props = { x1: b.x - a.x, y1: b.y - a.y }
  }
  if (type === 'angle') {
    o.props.degrees = angleDegrees(clean[0], clean[1], clean[2])
  }
  if (type === 'function') {
    const p = parseExpr(extra.expr || 'x')
    o.props.expr = p.src
    o.props.parsed = true // marker; parser wordt bij render opnieuw gedraaid (cheap)
    // pts[0] = grafiek-anker (offset): y = fn(x - ox) + oy.
    // Zonder anker is de grafiek oneindig viewport-gebonden en niet
    // verplaatsbaar; het anker is de canonieke positie (B4).
    o.pts = clean.length ? [clean[0]] : [{ x: 0, y: 0 }]
  }
  if (type === 'expressie') {
    o.props.text = String(extra.text || '').slice(0, 300)
  }
  if (type === 'numberline') {
    o.props = { min: extra.min ?? -10, max: extra.max ?? 10, step: extra.step ?? 1 }
    if (!(o.props.step > 0)) o.props.step = 1
  }
  if (type === 'formule') {
    // canonieke data: LaTeX vereist (+MathJSON als voorkeursrepresentatie
    // wanneer beschikbaar). w/h in WISKUNDE-eenheden; imgRef is alleen
    // rendercache (IDB).
    const mj = extra.mathjson && typeof extra.mathjson === 'object' ? extra.mathjson : null
    const latex = typeof extra.latex === 'string' ? extra.latex : null
    if (!mj && !latex) throw new Error('formule vereist mathjson of latex')
    const aspect = Number.isFinite(extra.aspect) && extra.aspect > 0 ? extra.aspect : 3
    const h = Number.isFinite(extra.h) && extra.h > 0 ? extra.h : 0.9
    o.props = {
      v: 1,
      mathjson: mj,
      latex,
      w: h * aspect,
      h,
      imgRef: typeof extra.imgRef === 'string' ? extra.imgRef : null,
      pxW: Number.isFinite(extra.pxW) ? extra.pxW : null,
      pxH: Number.isFinite(extra.pxH) ? extra.pxH : null,
    }
  }
  // afgeleide waarden direct correct opslaan (pts[] is canoniek)
  recomputeDerived(o)
  return o
}

export function dist(a, b) { return Math.hypot(b.x - a.x, b.y - a.y) }

export function angleDegrees(vertex, p1, p2) {
  const v1 = { x: p1.x - vertex.x, y: p1.y - vertex.y }
  const v2 = { x: p2.x - vertex.x, y: p2.y - vertex.y }
  const d = v1.x * v2.x + v1.y * v2.y
  const n = Math.hypot(v1.x, v1.y) * Math.hypot(v2.x, v2.y)
  if (n === 0) return 0
  const c = Math.min(1, Math.max(-1, d / n))
  return Math.acos(c) * 180 / Math.PI
}

// Kleinste "nette" stap — her-export voor consistentie
const TAU = Math.PI * 2

// Afgeleide meetwaarden vanuit canonieke pts[]. angles in wiskundige
// graden (y-as omhoog); lengtes in wiskundige eenheden — bij anisotrope
// schaal (scale.x ≠ scale.y) is de VISUELE hoek anders; de math-waarde
// is de canonieke.
export function recomputeDerived(o) {
  if (!o || !Array.isArray(o.pts)) return o
  const P = o.pts
  const p = o.props || (o.props = {})
  const fin = (v) => (Number.isFinite(v) ? v : 0)
  switch (o.type) {
    case 'point':
    case 'coordinatenpunt':
      if (P[0]) p.distO = fin(Math.hypot(P[0].x, P[0].y))
      break
    case 'segment':
    case 'line':
    case 'ray':
      if (P[0] && P[1]) {
        const dx = P[1].x - P[0].x, dy = P[1].y - P[0].y
        p.length = fin(Math.hypot(dx, dy))
        p.dx = fin(dx); p.dy = fin(dy)
        p.angleDeg = fin(Math.atan2(dy, dx) * 180 / Math.PI)
      }
      break
    case 'vector':
    case 'vectorOrigin': {
      // vectorOrigin: pts[0] is impliciete oorsprong (0,0), pts[1] de punt
      const a = o.type === 'vectorOrigin' ? { x: 0, y: 0 } : P[0]
      const b = P[1]
      if (a && b) {
        p.x1 = fin(b.x - a.x)
        p.y1 = fin(b.y - a.y)
        p.len = fin(Math.hypot(p.x1, p.y1))
        p.angDeg = fin(Math.atan2(p.y1, p.x1) * 180 / Math.PI)
      }
      break
    }
    case 'circle':
      if (P[0] && P[1]) {
        p.r = fin(dist(P[0], P[1]))
        p.diameter = fin(2 * p.r)
        p.circumference = fin(TAU * p.r)
        p.area = fin(Math.PI * p.r * p.r)
      }
      break
    case 'triangle':
    case 'polygon': {
      if (P.length >= 3) {
        let per = 0, twice = 0
        for (let i = 0; i < P.length; i++) {
          const a = P[i], b = P[(i + 1) % P.length]
          per += dist(a, b)
          twice += a.x * b.y - b.x * a.y
        }
        p.perimeter = fin(per)
        p.area = fin(Math.abs(twice) / 2)
        if (o.type === 'polygon') p.vertices = P.length
      }
      if (o.type === 'triangle' && P.length >= 3) {
        // zijden + hoeken (cosinusregel via punt-scanner)
        const [A, B, C] = P
        p.ab = fin(dist(A, B)); p.bc = fin(dist(B, C)); p.ca = fin(dist(C, A))
        const ang = (u, v, w) => { // hoek bij v in driehoek u-v-w
          const a1 = { x: u.x - v.x, y: u.y - v.y }
          const a2 = { x: w.x - v.x, y: w.y - v.y }
          const d = a1.x * a2.x + a1.y * a2.y
          const n = Math.hypot(a1.x, a1.y) * Math.hypot(a2.x, a2.y)
          return n === 0 ? 0 : fin(Math.acos(Math.min(1, Math.max(-1, d / n))) * 180 / Math.PI)
        }
        p.angA = ang(B, A, C); p.angB = ang(A, B, C); p.angC = ang(A, C, B)
      }
      break
    }
    case 'angle':
      if (P[0] && P[1] && P[2]) p.degrees = fin(angleDegrees(P[0], P[1], P[2]))
      break
    default:
      break
  }
  return o
}

// Indexen van pts[] die een vertex-handle krijgen. Objecten met een
// impliciete anker (vectorOrigin: oorsprong) annoteren alleen de
// echt bewerkbare punten; oneindige/types zonder vertex-semantiek
// (line, ray, function, formule, …) retourneren [].
export function editablePtIndices(o) {
  if (!o || o.locked) return []
  const n = (o.pts || []).length
  switch (o.type) {
    case 'point':
    case 'coordinatenpunt':
      return n >= 1 ? [0] : []
    case 'segment':
    case 'triangle':
    case 'polygon':
    case 'angle':
    case 'vector':
      return Array.from({ length: n }, (_, i) => i)
    case 'circle':
      return n >= 2 ? [0, 1] : []
    case 'vectorOrigin':
      // alleen de punt wordt gesleept; de oorsprong is impliciet
      return n >= 2 ? [1] : []
    default:
      return []
  }
}

// vertaal alle bewerkbare punten van een object; vectorOrigin blijft
// met zijn staart op de oorsprong (alleen de punt beweegt mee)
export function translateObject(o, dx, dy) {
  // legacy-function zonder anker: eerst (0,0) aanmaken zodat de
  // offset correct verspringt (oude docs: pts=[] → offset was 0)
  if (o.type === 'function' && !o.pts.length) o.pts.push({ x: 0, y: 0 })
  for (let i = 0; i < o.pts.length; i++) {
    if (o.type === 'vectorOrigin' && i === 0) continue
    const p = o.pts[i]
    p.x += dx; p.y += dy
  }
  recomputeDerived(o)
}

// convex-ish hit-test in math-ruimte; tol = toleranties in math-eenheden
export function hitTestObject(o, m, tol) {
  // locked objecten blijven selecteerbaar (anders is ontgrendelen
  // via het eigenschappenpaneel onmogelijk); bewerken wordt geblokkeerd
  if (!o.visible) return false
  const t = tol || 0.15
  switch (o.type) {
    case 'point':
    case 'coordinatenpunt':
      return dist(o.pts[0], m) <= t
    case 'segment':
    case 'line':
    case 'ray':
    case 'vector':
    case 'vectorOrigin':
      return distToSegment(m, o.pts[0], o.pts[1], t, o.type === 'segment' || o.type === 'vector' || o.type === 'vectorOrigin')
    case 'circle':
      return Math.abs(dist(o.pts[0], m) - o.props.r) <= t || dist(o.pts[0], m) <= t * 0.8
    case 'triangle':
    case 'polygon':
      for (let i = 0; i < o.pts.length; i++) {
        const a = o.pts[i], b = o.pts[(i + 1) % o.pts.length]
        if (distToSegment(m, a, b, t, true)) return true
      }
      return false
    case 'angle':
      return dist(o.pts[0], m) <= t * 1.5
    case 'formule': {
      // rechthoek rond ankerpunt; w/h in wiskunde-eenheden
      const hw = (o.props.w || 1) / 2 + t, hh = (o.props.h || 1) / 2 + t
      return Math.abs(m.x - o.pts[0].x) <= hw && Math.abs(m.y - o.pts[0].y) <= hh
    }
    case 'function':
      // curve-hit-test gebeurt in de overlay (schermpx-tolerantie,
      // zoom/pan-bewust); hier alleen het ankerpunt
      return o.pts[0] ? dist(o.pts[0], m) <= t : false
    default:
      return false
  }
}

function distToSegment(p, a, b, tol, clamped) {
  const abx = b.x - a.x, aby = b.y - a.y
  const len2 = abx * abx + aby * aby
  if (len2 === 0) return dist(p, a) <= tol
  let u = ((p.x - a.x) * abx + (p.y - a.y) * aby) / len2
  if (clamped) u = Math.min(1, Math.max(0, u))
  const q = { x: a.x + u * abx, y: a.y + u * aby }
  return dist(p, q) <= tol
}

// bbox in math-ruimte (voor function/numberline/text zonder pts)
export function objectMathBounds(o) {
  // formule: bbox uit anker + w/h (pts is maar één ankerpunt)
  if (o.type === 'formule' && o.pts[0] && o.props.w > 0) {
    const cx = o.pts[0].x, cy = o.pts[0].y, hw = o.props.w / 2, hh = o.props.h / 2
    return { x0: cx - hw, y0: cy - hh, x1: cx + hw, y1: cy + hh }
  }
  if (o.pts.length) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
    for (const p of o.pts) {
      x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y)
      x1 = Math.max(x1, p.x); y1 = Math.max(y1, p.y)
    }
    return { x0, y0, x1, y1 }
  }
  if (o.type === 'function' || o.type === 'numberline') return null // oneindig/viewport-afhankelijk
  if (o.type === 'expressie' && o.props.text) return { x0: -2, y0: -2, x1: 2, y1: 2 }
  return null
}

// ---------- paginadata: objects + eigen history ----------

function mathBag(page) {
  const ext = page.extensions || (page.extensions = {})
  if (!ext.math || typeof ext.math !== 'object') ext.math = {}
  const m = ext.math
  if (!Array.isArray(m.objects)) m.objects = []
  if (!m.history || typeof m.history !== 'object') m.history = { undo: [], redo: [] }
  if (!Array.isArray(m.history.undo)) m.history.undo = []
  if (!Array.isArray(m.history.redo)) m.history.redo = []
  return m
}

export function mathObjects(page) { return mathBag(page).objects }

const snap = (objs) => JSON.stringify(objs)
const MAX_HIST = 60

// voer een mutatie uit mét eigen undo/redo (Quickdraw-history blijft intact)
export function mutateMath(page, fn) {
  const m = mathBag(page)
  m.history.undo.push(snap(m.objects))
  if (m.history.undo.length > MAX_HIST) m.history.undo.shift()
  m.history.redo = []
  const res = fn(m.objects)
  // afgeleiden zijn nooit historisch vastgelegd: na élke mutatie
  // opnieuw uit pts[] herleiden (billijk voor panel-edits, deletes,
  // vertex-drags die via mutateMath lopen en legacy-objecten)
  for (const o of m.objects) recomputeDerived(o)
  return res
}

export function mathUndo(page) {
  const m = mathBag(page)
  const prev = m.history.undo.pop()
  if (prev == null) return false
  m.history.redo.push(snap(m.objects))
  m.objects = JSON.parse(prev)
  for (const o of m.objects) recomputeDerived(o)
  return true
}

export function mathRedo(page) {
  const m = mathBag(page)
  const next = m.history.redo.pop()
  if (next == null) return false
  m.history.undo.push(snap(m.objects))
  m.objects = JSON.parse(next)
  for (const o of m.objects) recomputeDerived(o)
  return true
}

export function mathCanUndo(page) { return mathBag(page).history.undo.length > 0 }
export function mathCanRedo(page) { return mathBag(page).history.redo.length > 0 }
