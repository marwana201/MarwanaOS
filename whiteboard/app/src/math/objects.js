// Wiskundig objectmodel — matemática coordinaten, los van Quickdraw-store.
// Elk object: {id, type, visible, locked, color, label, props, pts[]}
// pts = array van {x,y} in WISKUNDEcoördinaten (dus mee-bewegend met
// origin/schaal van het coördinatenstelsel — GeoGebra-gedrag).
// props = type-specifieke scalars (radius, expr, text, …).

import { newId } from '../../../quickdraw/packages/core/src/index.js'
import { parseExpr } from './expr.js'
import { mathToPage } from './transform.js'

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
    // pts[0] = anker voor verticale positie (renderer gebruikt .y;
    // de lijn zelf spant de viewport). Zonder anker is het object
    // niet verplaatsbaar.
    o.pts = clean.length ? [clean[0]] : [{ x: 0, y: 0 }]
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
  if (!o || !Array.isArray(o.pts)) return o
  if (!isNum(dx) || !isNum(dy)) return o
  // legacy-objecten zonder anker: eerst (0,0) aanmaken zodat de
  // offset correct verspringt (oude docs: pts=[] → offset was 0)
  if ((o.type === 'function' || o.type === 'numberline' || o.type === 'expressie') && !o.pts.length) {
    o.pts.push({ x: 0, y: 0 })
  }
  for (let i = 0; i < o.pts.length; i++) {
    if (o.type === 'vectorOrigin' && i === 0) continue
    const p = o.pts[i]
    if (!p || !isNum(p.x) || !isNum(p.y)) continue
    p.x += dx; p.y += dy
  }
  recomputeDerived(o)
}

const okPt = (p) => !!p && isNum(p.x) && isNum(p.y)

// convex-ish hit-test in math-ruimte; tol = toleranties in math-eenheden.
// env (optioneel) = {sx, sy, toScreen(m)->[x,y], tolPx, measure(text)->px}:
// mét env worden schermvaste objecten (expressie-tekst) exact in
// schermpixels getest i.p.v. via de tol-schaal-benadering.
export function hitTestObject(o, m, tol, env) {
  // locked objecten blijven selecteerbaar (anders is ontgrendelen
  // via het eigenschappenpaneel onmogelijk); bewerken wordt geblokkeerd
  if (!o || o.visible === false) return false
  if (!okPt(m)) return false
  const t = isNum(tol) && tol > 0 ? tol : 0.15
  const P = Array.isArray(o.pts) ? o.pts : []
  const pt = (i) => (okPt(P[i]) ? P[i] : null)
  const pr = o.props && typeof o.props === 'object' ? o.props : {}
  switch (o.type) {
    case 'point':
    case 'coordinatenpunt': {
      const a = pt(0)
      return !!a && dist(a, m) <= t
    }
    case 'segment':
    case 'line':
    case 'ray':
    case 'vector':
    case 'vectorOrigin': {
      const a = pt(0), b = pt(1)
      return !!a && !!b &&
        distToSegment(m, a, b, t, o.type === 'segment' || o.type === 'vector' || o.type === 'vectorOrigin')
    }
    case 'circle': {
      const c = pt(0), e = pt(1)
      if (!c) return false
      const r = isNum(pr.r) && pr.r > 0 ? pr.r : (e ? dist(c, e) : null)
      if (r == null) return false
      return Math.abs(dist(c, m) - r) <= t || dist(c, m) <= t * 0.8
    }
    case 'triangle':
    case 'polygon': {
      for (let i = 0; i < P.length; i++) {
        const a = pt(i), b = pt((i + 1) % P.length)
        if (!a || !b) continue
        if (distToSegment(m, a, b, t, true)) return true
      }
      return false
    }
    case 'angle': {
      const v = pt(0)
      return !!v && dist(v, m) <= t * 1.5
    }
    case 'formule': {
      // rechthoek rond ankerpunt; w/h in wiskunde-eenheden
      const a = pt(0)
      if (!a) return false
      const hw = ((isNum(pr.w) && pr.w > 0 ? pr.w : 1) / 2) + t
      const hh = ((isNum(pr.h) && pr.h > 0 ? pr.h : 1) / 2) + t
      return Math.abs(m.x - a.x) <= hw && Math.abs(m.y - a.y) <= hh
    }
    case 'function':
      // curve-hit-test gebeurt in de overlay (schermpx-tolerantie,
      // zoom/pan-bewust); hier alleen het ankerpunt
      return pt(0) ? dist(pt(0), m) <= t : false
    case 'numberline': {
      // oneindige horizontale lijn op math-y = pts[0].y (default 0),
      // gespannen over de viewport — voor een pointer (altijd in
      // beeld) volstaat de y-afstand. Band is asymmetrisch: op het
      // scherm zitten ticks/labels ONDER de lijn = negatiever in
      // math-y (renderer: 10px font op y1+7px, ~17px diep).
      const y = pt(0) ? pt(0).y : 0
      const d = m.y - y
      return d >= -t * 2.2 && d <= t * 1.2
    }
    case 'expressie': {
      // tekst linksboven-anker (textAlign left, baseline middle);
      // schermvaste grootte → met env exact in px, anders
      // tol-schaal-benadering (bleef zoom/onafhankelijk consistent)
      const a = pt(0)
      if (!a || !pr.text) return false
      const txt = String(pr.text)
      if (env && env.toScreen) {
        const [ax, ay] = env.toScreen(a)
        const w = env.measure ? env.measure(txt) : txt.length * 7
        const pad = isNum(env.tolPx) && env.tolPx > 0 ? env.tolPx : 10
        return env.sx >= ax - pad && env.sx <= ax + w + pad &&
          Math.abs(env.sy - ay) <= 10 + pad * 0.4
      }
      const wEst = txt.length * 0.75 * t // ~7px/teken t.o.v. ~10px-tol
      const hh = 0.7 * t                // ~13px tekthoogte t.o.v. ~10px-tol
      return m.x >= a.x - t && m.x <= a.x + wEst + t &&
        Math.abs(m.y - a.y) <= hh + t
    }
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

// bbox in math-ruimte (voor function/numberline/text zonder pts).
// opts.cfg  = mathConfig(page):.scale voor schermvaste-objecten
//             (expressie-tekst is ~13px vast → math-grootte ∝ 1/scale)
// opts.view = {minX,maxX,minY,maxY} math-viewport: voor oneindige
//             types (function, numberline zonder tick-range) is de
//             zichtbare regio de relevante begrenzing.
export function objectMathBounds(o, opts = {}) {
  const pr = o?.props && typeof o.props === 'object' ? o.props : {}
  const P = Array.isArray(o?.pts) ? o.pts.filter(okPt) : []
  const cfg = opts.cfg || null
  const view = opts.view || null
  const sx = cfg?.scale?.x > 0 ? cfg.scale.x : 48
  const sy = cfg?.scale?.y > 0 ? cfg.scale.y : 48
  // formule: bbox uit anker + w/h (pts is maar één ankerpunt)
  if (o.type === 'formule' && P[0] && pr.w > 0) {
    const cx = P[0].x, cy = P[0].y, hw = pr.w / 2, hh = pr.h / 2
    return { x0: cx - hw, y0: cy - hh, x1: cx + hw, y1: cy + hh }
  }
  // oneindige/viewport-gebonden types vóór de generieke pts-tak
  // (function heeft pts[0]=anker — zou anders een punt-bbox geven)
  if (o.type === 'function') {
    return view ? { x0: view.minX, y0: view.minY, x1: view.maxX, y1: view.maxY } : null
  }
  if (o.type === 'numberline') {
    const y = P[0] ? P[0].y : 0
    const min = isNum(pr.min) ? pr.min : null
    const max = isNum(pr.max) ? pr.max : null
    let x0, x1
    if (min != null && max != null && max > min) {
      const padX = (isNum(pr.step) && pr.step > 0 ? pr.step : 1) * 0.5
      x0 = min - padX; x1 = max + padX
    } else if (view) {
      x0 = view.minX; x1 = view.maxX
    } else {
      return null
    }
    // ticks ±4px + pijltje boven(~8px); labels ~17px ONDER de lijn
    // (scherm-omlaag = negatiever in math-y)
    return { x0, x1, y0: y - 22 / sy, y1: y + 12 / sy }
  }
  if (o.type === 'expressie') {
    const a = P[0]
    if (!a || !pr.text) return null
    // links/rechts op anker (textAlign left), verticaal gecentreerd
    // (baseline middle); ~7px/teken + padding, ~22px teksthoogte
    const txt = String(pr.text)
    const wMath = (txt.length * 7 + 10) / sx
    const hMath = 22 / sy
    return { x0: a.x - 2 / sx, y0: a.y - hMath / 2, x1: a.x + wMath, y1: a.y + hMath / 2 }
  }
  if (P.length) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
    for (const p of P) {
      x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y)
      x1 = Math.max(x1, p.x); y1 = Math.max(y1, p.y)
    }
    return { x0, y0, x1, y1 }
  }
  return null
}

// ---------- paginadata: objects + eigen history ----------
//
// objects leven in page.extensions.math.objects (wordt geserialiseerd).
// undo/redo-history is RUNTIME-ONLY: page._mathHistory (net als
// page._contentV) — extensions wordt ongewijzigd in .mwbd/localStorage
// weggeschreven, dus snapshots serem nooit het document of de
// localStorage-quota. Bij het laden van een document Migreert een
// eventueel legacy extensions.math.history eenmalig mee.

const MAX_HIST = 60

function mathBag(page) {
  const ext = page.extensions || (page.extensions = {})
  if (!ext.math || typeof ext.math !== 'object') ext.math = {}
  const m = ext.math
  if (!Array.isArray(m.objects)) m.objects = []
  // eenmalige migratie van legacy history (in extensions opgeslagen)
  // naar runtime-only; verwijder het veld zodat het niet meer
  // meegeserialiseerd wordt. Met unified history (U3-B) worden de
  // legacy before-snapshots naar {t:'m',before,after}-paren
  // gereconstrueerd; zonder hook blijft de _mathHistory fallback.
  if (m.history && typeof m.history === 'object') {
    const u = Array.isArray(m.history.undo) ? m.history.undo.slice(-MAX_HIST) : []
    const r = Array.isArray(m.history.redo) ? m.history.redo.slice(-MAX_HIST) : []
    if (page._uniHist && Array.isArray(page._uniHist.undo)) {
      const cur = snap(m.objects)
      // undo[] = pre-states; after van stap i is de pre-state van
      // stap i+1 (keten), de laatste after is de huidige staat
      u.forEach((before, i) => {
        page._uniHist.undo.push({ t: 'm', before, after: i + 1 < u.length ? u[i + 1] : cur })
      })
      // redo[] = te-herstellen states; de top (laatste elem) pop eerst.
      // before = staat vóór die redo (vorige redo-resultaat of cur).
      const redoEntries = []
      for (let k = r.length - 1; k >= 0; k--) {
        redoEntries.push({ t: 'm', before: k === r.length - 1 ? cur : r[k + 1], after: r[k] })
      }
      page._uniHist.redo.push(...redoEntries.reverse())
    } else {
      const h = pageHistory(page)
      h.undo.push(...u)
      h.redo.push(...r)
    }
    delete m.history
  }
  return m
}

function pageHistory(page) {
  if (!page._mathHistory || typeof page._mathHistory !== 'object') {
    page._mathHistory = { undo: [], redo: [] }
  }
  const h = page._mathHistory
  if (!Array.isArray(h.undo)) h.undo = []
  if (!Array.isArray(h.redo)) h.redo = []
  return h
}

export function mathObjects(page) { return mathBag(page).objects }

const snap = (objs) => JSON.stringify(objs)

// Herstelt de math-objecten vanuit een JSON-snapshot (used door
// mathUndo/mathRedo én de unified action history in history.js).
// recomputeDerived draait altijd mee zodat afgeleiden nooit stale zijn.
export function restoreMathObjects(page, snapJson) {
  const m = mathBag(page)
  m.objects = JSON.parse(snapJson)
  for (const o of m.objects) recomputeDerived(o)
}

// Registreert een math-wijziging in de unified action history
// ({t:'m',before,after}) via de page._uniPush-hook uit document.js.
// Stub-pagina's zonder die hook vallen terug op de legacy
// _mathHistory-stack zodat bestaande tests blijft werken.
function pushMathEntry(page, before, after) {
  if (typeof page._uniPush === 'function') {
    return page._uniPush({ t: 'm', before, after })
  }
  const h = pageHistory(page)
  h.undo.push(before)
  if (h.undo.length > MAX_HIST) h.undo.shift()
  h.redo = []
  return true
}

// Deferred gesture-registratie voor live-mutaties die BUITEN mutateMath
// omheen lopen (object-/vertex-drags muteren pts direct tijdens
// pointermove). Vervangt de oude pushMathUndo: de entry ontstaat pas bij
// commitMathGesture EN alleen als de sleep echt bewoog — een pure klik
// of geannuleerde drag levert GEEN phantom-undo-entry.
//
//   const tok = beginMathGesture(page)      // bij pointerdown
//   ... directe mutaties tijdens pointermove ...
//   commitMathGesture(page, tok, moved)     // bij pointerup
//   abortMathGesture(page, tok)             // bij Escape/pointercancel/setMode
export function beginMathGesture(page) {
  return { before: snap(mathBag(page).objects) }
}

export function commitMathGesture(page, token, moved) {
  if (!token || !moved) return false
  const after = snap(mathBag(page).objects)
  if (after === token.before) return false
  return pushMathEntry(page, token.before, after)
}

// Herstelt de pre-gesture staat en gooit de pending token weg.
// Retourneert true als er daadwerkelijk hersteld is.
export function abortMathGesture(page, token) {
  if (!token) return false
  const m = mathBag(page)
  if (snap(m.objects) === token.before) return false
  restoreMathObjects(page, token.before)
  return true
}

// voer een mutatie uit mét eigen undo/redo (Quickdraw-history blijft
// intact). De undo-entry wordt pas ná een ÉFFECTIEVE mutatie
// vastgelegd: bij een throw wordt de halve mutatie teruggedraaid en
// blijft de history schoon; een no-op laat undo/redo ongemoeid.
export function mutateMath(page, fn) {
  const m = mathBag(page)
  const before = snap(m.objects)
  let res
  try {
    res = fn(m.objects)
  } catch (e) {
    // halve mutatie terugdraaien naar de pre-state
    m.objects = JSON.parse(before)
    for (const o of m.objects) recomputeDerived(o)
    throw e
  }
  // afgeleiden zijn nooit historisch vastgelegd: na élke mutatie
  // opnieuw uit pts[] herleiden (billijk voor panel-edits, deletes,
  // vertex-drags die via mutateMath lopen en legacy-objecten)
  for (const o of m.objects) recomputeDerived(o)
  if (snap(m.objects) === before) return res // geen effective wijziging
  pushMathEntry(page, before, snap(m.objects))
  return res
}

export function mathUndo(page) {
  if (typeof page._uniUndo === 'function') return page._uniUndo()
  // legacy fallback voor stub-pagina's zonder unified history
  const h = pageHistory(page)
  const prev = h.undo.pop()
  if (prev == null) return false
  h.redo.push(snap(mathBag(page).objects))
  restoreMathObjects(page, prev)
  return true
}

export function mathRedo(page) {
  if (typeof page._uniRedo === 'function') return page._uniRedo()
  const h = pageHistory(page)
  const next = h.redo.pop()
  if (next == null) return false
  h.undo.push(snap(mathBag(page).objects))
  restoreMathObjects(page, next)
  return true
}

export function mathCanUndo(page) {
  return typeof page._uniCanUndo === 'function'
    ? page._uniCanUndo()
    : pageHistory(page).undo.length > 0
}
export function mathCanRedo(page) {
  return typeof page._uniCanRedo === 'function'
    ? page._uniCanRedo()
    : pageHistory(page).redo.length > 0
}

// ---------- page-space bounds voor export/thumbnails ----------

// Union van alle math-objectbounds van een pagina in PAGINA-eenheden
// ({x,y,x2,y2} — zelfde vorm als contentBounds/boundsOf). cfg =
// mathConfig(page); view = optionele math-viewport-bounds voor
// oneindige types (function). Retourneert null als er geen begrensde
// math-inhoud is.
export function mathPageBounds(objects, cfg, view = null) {
  // cfg mag ontbreken (bijv. tests zonder page): val terug op de
  // MATH_DEFAULTS-equivalent (origin 0,0 / scale 48)
  const c = cfg || { origin: { x: 0, y: 0 }, scale: { x: 48, y: 48 } }
  let b = null
  for (const o of objects || []) {
    if (!o || o.visible === false) continue // onzichtbaar telt niet mee
    const mb = objectMathBounds(o, { cfg: c, view })
    if (!mb) continue
    // math→page: anisotrope scale + y-flip; twee diagonaal-hoeken
    // volstaan omdat de mapping monoton is
    const c1 = mathToPage(mb.x0, mb.y0, c)
    const c2 = mathToPage(mb.x1, mb.y1, c)
    const x0 = Math.min(c1.x, c2.x), x1 = Math.max(c1.x, c2.x)
    const y0 = Math.min(c1.y, c2.y), y1 = Math.max(c1.y, c2.y)
    if (!Number.isFinite(x0 + y0 + x1 + y1)) continue
    if (!b) { b = { x: x0, y: y0, x2: x1, y2: y1 } }
    else {
      b.x = Math.min(b.x, x0); b.y = Math.min(b.y, y0)
      b.x2 = Math.max(b.x2, x1); b.y2 = Math.max(b.y2, y1)
    }
  }
  return b
}
