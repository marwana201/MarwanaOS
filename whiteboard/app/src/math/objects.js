import { t } from '../i18n.js'

// Wiskundig objectmodel — matemática coordinaten, los van Quickdraw-store.
// Elk object: {id, type, visible, locked, color, label, props, pts[]}
// pts = array van {x,y} in WISKUNDEcoördinaten (dus mee-bewegend met
// origin/schaal van het coördinatenstelsel — GeoGebra-gedrag).
// props = type-specifieke scalars (radius, expr, text, …).

import { newId } from '../../../quickdraw/packages/core/src/index.js'
import { parseExpr } from './expr.js'
import { createAnimationObject, animationBounds } from './animationObject.js'
import { mathToPage } from './transform.js'
import { resolveAnchors, topoOrder } from './deps.js'
import {
  midpointOf, perpendicularBisectorOf, parallelThrough, perpendicularThrough,
  lineIntersectionPoint, perpendicularFootPoint, angleBisectorOf,
  lineCircleIntersectionPoints, lineThroughOf, circumcircleOf,
  centroidOf, incenterOf, tangentFromPointLines,
  GEO_STATUS,
} from './solve.js'
import { FORMULA_VERSION } from './formula.js'

export const OBJECT_TYPES = {
  animation: { label: 'Math Animation', cat: 'animatie', clicks: 0, minPts: 1 },
  point: { get label() { return t('whiteboard.math_obj.point') },            cat: 'meetkunde', clicks: 1, minPts: 1 },
  coordinatenpunt: { get label() { return t('whiteboard.math_obj.coordinatenpunt') }, cat: 'coordinaten', clicks: 0, minPts: 1, dialog: 'xy' },
  segment: { get label() { return t('whiteboard.math_obj.segment') },        cat: 'meetkunde', clicks: 2, minPts: 2 },
  line: { get label() { return t('whiteboard.math_obj.line') },          cat: 'meetkunde', clicks: 2, minPts: 2 },
  ray: { get label() { return t('whiteboard.math_obj.ray') },    cat: 'meetkunde', clicks: 2, minPts: 2 },
  vector: { get label() { return t('whiteboard.math_obj.vector') },          cat: 'meetkunde', clicks: 2, minPts: 2 },
  vectorOrigin: { get label() { return t('whiteboard.math_obj.vectorOrigin') }, cat: 'coordinaten', clicks: 1, minPts: 2, fromOrigin: true },
  circle: { get label() { return t('whiteboard.math_obj.circle') },          cat: 'meetkunde', clicks: 2, minPts: 2 }, // middelpunt + randpunt
  triangle: { get label() { return t('whiteboard.math_obj.triangle') },        cat: 'meetkunde', clicks: 3, minPts: 3, closed: true },
  polygon: { get label() { return t('whiteboard.math_obj.polygon') },        cat: 'meetkunde', clicks: 0, minPts: 3, closed: true, freehand: true },
  angle: { get label() { return t('whiteboard.math_obj.angle') },            cat: 'meetkunde', clicks: 3, minPts: 3 },
  function: { get label() { return t('whiteboard.math_obj.function') },         cat: 'algebra',   clicks: 0, minPts: 0, dialog: 'expr' },
  expressie: { get label() { return t('whiteboard.math_obj.expressie') }, cat: 'algebra', clicks: 0, minPts: 1, dialog: 'exprtext' },
  formule: { get label() { return t('whiteboard.math_obj.formule') }, cat: 'algebra', clicks: 1, minPts: 1, dialog: 'formula' },
  numberline: { get label() { return t('whiteboard.math_obj.numberline') },    cat: 'coordinaten', clicks: 0, minPts: 0, dialog: 'numberline' },
  // G0-C constructiegeometrie: clicks:0 — invoer loopt via
  // armConstruct (anker-objecten aanklikken, geen vrije punten).
  // anchors = autoritatieve dependencies; pts = solver-cache.
  midpoint: { get label() { return t('whiteboard.math_obj.midpoint') },       cat: 'constructie', clicks: 0, minPts: 1, construct: true },
  perpBisector: { get label() { return t('whiteboard.math_obj.perpBisector') },   cat: 'constructie', clicks: 0, minPts: 2, construct: true },
  parLine: { get label() { return t('whiteboard.math_obj.parLine') }, cat: 'constructie', clicks: 0, minPts: 3, construct: true },
  perpLine: { get label() { return t('whiteboard.math_obj.perpLine') },  cat: 'constructie', clicks: 0, minPts: 3, construct: true },
  // G0-D2: snijpunt + loodrechte projectie — punt-output
  lineIntersection: { get label() { return t('whiteboard.math_obj.lineIntersection') },              cat: 'constructie', clicks: 0, minPts: 2, construct: true },
  perpFoot: { get label() { return t('whiteboard.math_obj.perpFoot') },  cat: 'constructie', clicks: 0, minPts: 2, construct: true },
  // G0-D3: hoekbissectrice — anchors [A,V,B], props.branch
  // 'internal'(default)/'external'; oneindige lijn through V
  angleBisector: { get label() { return t('whiteboard.math_obj.angleBisector') },           cat: 'constructie', clicks: 0, minPts: 3, construct: true },
  // G0-D4: snijpunt van een oneindige lijn met een cirkel —
  // anchors […lijndef, circleId]; props.branch 'first'|'second'
  // (parameterorde langs de lijndefinitie; default 'first')
  lineCircleIntersection: { get label() { return t('whiteboard.math_obj.lineCircleIntersection') }, cat: 'constructie', clicks: 0, minPts: 1, construct: true },
  // G0-D5: afhankelijke lijn door twee punten + afhankelijke
  // cirkel door drie punten (circumcircle). pts = solver-cache.
  lineThrough: { get label() { return t('whiteboard.math_obj.lineThrough') }, cat: 'constructie', clicks: 0, minPts: 2, construct: true },
  circle3pts: { get label() { return t('whiteboard.math_obj.circle3pts') }, cat: 'constructie', clicks: 0, minPts: 3, construct: true },
  // G0-D6: raaklijnen — tangentAt: 1 circle-anker (randpunt=pts[1]);
  // tangentFromPoint: [puntId, circleId] + props.branch
  // 'first'|'second' (links/rechts van de georiënteerde c→p-richting)
  tangentAt: { get label() { return t('whiteboard.math_obj.tangentAt') }, cat: 'constructie', clicks: 0, minPts: 1, construct: true },
  tangentFromPoint: { get label() { return t('whiteboard.math_obj.tangentFromPoint') },  cat: 'constructie', clicks: 0, minPts: 2, construct: true },
  // G0-D7: driehoekcentra — anchors exact [A,B,C] (punt-kinds),
  // output = één afhankelijk punt. Collineair → DEGENERATE
  // (productkeuze: driehoekcentrum vereist echte driehoek).
  centroid: { get label() { return t('whiteboard.math_obj.centroid') }, cat: 'constructie', clicks: 0, minPts: 3, construct: true },
  incenter: { get label() { return t('whiteboard.math_obj.incenter') },    cat: 'constructie', clicks: 0, minPts: 3, construct: true },
  circumcenter: { get label() { return t('whiteboard.math_obj.circumcenter') },    cat: 'constructie', clicks: 0, minPts: 3, construct: true },
}

export const INSERT_LIBRARY = [
  { cat: 'Meetkunde', items: ['point', 'segment', 'line', 'ray', 'vector', 'circle', 'triangle', 'polygon', 'angle'] },
  { cat: 'Algebra', items: ['formule', 'function', 'expressie'] },
  { cat: 'Coördinaten', items: ['coordinatenpunt', 'vectorOrigin', 'numberline'] },
  { cat: 'Constructiegeometrie', items: ['midpoint', 'perpBisector', 'parLine', 'perpLine', 'lineThrough', 'lineIntersection', 'perpFoot', 'angleBisector', 'lineCircleIntersection', 'circle3pts', 'tangentAt', 'tangentFromPoint', 'centroid', 'incenter', 'circumcenter'] },
]

const isNum = (v) => Number.isFinite(v)

export function createObject(type, pts = [], extra = {}) {
  if (type === 'animation') return createAnimationObject(extra.spec, extra)
  const def = OBJECT_TYPES[type]
  if (!def) throw new Error(`Onbekend objecttype: ${type}`)
  // constructietypes vereisen anchors — ze ontstaan alleen via
  // createConstructObject + de solver (pts zijn nooit vrij invoer)
  if (def.construct) throw new Error(`${type} is een constructietype — gebruik createConstructObject`)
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
      v: FORMULA_VERSION,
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
    case 'circle3pts': // G0-D5: zelfde pts-conventie [centrum, randpunt]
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
// met zijn staart op de oorsprong (alleen de punt beweegt mee).
// Afhankelijke constructies worden NOOIT direct vertaald — hun pts
// zijn solver-output; een translate zou stale geometrie opleveren
// tot de eerstvolgende propagatie.
export function translateObject(o, dx, dy) {
  if (!o || !Array.isArray(o.pts)) return o
  if (isDerivedObject(o)) return o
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
    case 'animation': {
      const b = animationBounds(o)
      return !!b && m.x >= b.x0 - t && m.x <= b.x1 + t && m.y >= b.y0 - t && m.y <= b.y1 + t
    }
    case 'point':
    case 'coordinatenpunt':
    case 'midpoint':
    case 'lineIntersection':
    case 'perpFoot':
    case 'lineCircleIntersection':
    case 'centroid':     // G0-D7: zelfde punt-hit-test
    case 'incenter':
    case 'circumcenter': {
      const a = pt(0)
      return !!a && dist(a, m) <= t
    }
    case 'segment':
    case 'line':
    case 'ray':
    case 'vector':
    case 'vectorOrigin':
    case 'perpBisector': // constructielijn: oneindig, unclamped
    case 'parLine':
    case 'perpLine':
    case 'angleBisector':
    case 'lineThrough': // G0-D5: zelfde oneindige-lijnsemantiek
    case 'tangentAt':    // G0-D6: idem
    case 'tangentFromPoint': {
      const a = pt(0), b = pt(1)
      return !!a && !!b &&
        distToSegment(m, a, b, t, o.type === 'segment' || o.type === 'vector' || o.type === 'vectorOrigin')
    }
    case 'circle':
    case 'circle3pts': { // G0-D5: identieke hit-test als cirkel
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
  if (o?.type === 'animation') return animationBounds(o)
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

// ---------- constructiegeometrie (G0-C) ----------
// Dynamische constructies: `anchors` = autoritatieve parent-
// referenties (object-id's), `pts` = door de solver berekende
// cache. props.derived markeert afhankelijke objecten;
// props.geoStatus de G0-B-status (valid/degenerate/missing-parent/
// invalid-dependency/cyclic/blocked). De graph is afgeleid —
// nooit opgeslagen.

export const CONSTRUCT_TYPES = new Set(['midpoint', 'perpBisector', 'parLine', 'perpLine', 'lineIntersection', 'perpFoot', 'angleBisector', 'lineCircleIntersection', 'lineThrough', 'circle3pts', 'tangentAt', 'tangentFromPoint', 'centroid', 'incenter', 'circumcenter'])

// typen die als PUNT-anker mogen dienen (eigen punt of
// geconstrueerd punt — ketens zijn toegestaan)
const POINT_ANCHOR_TYPES = new Set(['point', 'coordinatenpunt', 'midpoint', 'lineIntersection', 'perpFoot', 'lineCircleIntersection', 'centroid', 'incenter', 'circumcenter'])
// typen die als LIJN-definitie (richting) mogen dienen — inclusief
// oneindige constructielijnen (hun richting is geometrie)
const LINE_ANCHOR_TYPES = new Set(['segment', 'line', 'ray', 'perpBisector', 'parLine', 'perpLine', 'angleBisector', 'lineThrough', 'tangentAt', 'tangentFromPoint'])
// typen die als CIRKEL-anker mogen dienen (G0-D4): centrum +
// randpunt als pts — straal wordt in de solver uit pts-distance
// herleid, nooit uit de props.r-cache
const CIRCLE_ANCHOR_TYPES = new Set(['circle', 'circle3pts'])

export function isDerivedObject(o) {
  return !!o && (o.props?.derived === true || (Array.isArray(o.anchors) && o.anchors.length > 0))
}

// UI-labels voor props.geoStatus
export const GEO_STATUS_LABEL = {
  valid: 'Actief',
  degenerate: 'Gedegenereerd',
  'missing-parent': 'Ontbrekende ouder',
  'invalid-dependency': 'Ongeldige verwijzing',
  cyclic: 'Cyclische afhankelijkheid',
  blocked: 'Geblokkeerd',
}

// geometrie die `o` als anker levert: {kind:'point'|'line', pts:[…]}
// of null als het type geen bruikbaar anker is. Zichtbaarheid doet
// er niet toe — anchors zijn geometrie, geen weergave.
export function anchorGeomOf(o) {
  if (!o) return null
  if (POINT_ANCHOR_TYPES.has(o.type)) {
    const p = o.pts?.[0]
    return okPt(p) ? { kind: 'point', pts: [p] } : null
  }
  if (LINE_ANCHOR_TYPES.has(o.type)) {
    const a = o.pts?.[0], b = o.pts?.[1]
    return okPt(a) && okPt(b) ? { kind: 'line', pts: [a, b] } : null
  }
  if (CIRCLE_ANCHOR_TYPES.has(o.type)) {
    // G0-D4: cirkel als dependency-parent — levert centrum +
    // randpunt; de straal volgt in de solver uit hun afstand
    const c = o.pts?.[0], e = o.pts?.[1]
    return okPt(c) && okPt(e) ? { kind: 'circle', pts: [c, e] } : null
  }
  return null
}

// Lijn-definitie uit anchor-id's: ofwel één lijn-anker-object, ofwel
// twee punt-ankers. Retourneert {a,b} of {status:GEO_STATUS}.
function lineDefFromAnchors(byId, ids) {
  const miss = (id) => !byId.has(id)
  if (ids.length === 1) {
    const id = ids[0]
    if (miss(id)) return { status: GEO_STATUS.MISSING_PARENT }
    const g = anchorGeomOf(byId.get(id))
    if (!g) return { status: GEO_STATUS.INVALID_DEPENDENCY }
    if (g.kind !== 'line') return { status: GEO_STATUS.INVALID_DEPENDENCY }
    return { a: g.pts[0], b: g.pts[1] }
  }
  if (ids.length === 2) {
    const g1 = miss(ids[0]) ? null : anchorGeomOf(byId.get(ids[0]))
    const g2 = miss(ids[1]) ? null : anchorGeomOf(byId.get(ids[1]))
    if (miss(ids[0]) || miss(ids[1])) return { status: GEO_STATUS.MISSING_PARENT }
    if (!g1 || !g2 || g1.kind !== 'point' || g2.kind !== 'point') {
      return { status: GEO_STATUS.INVALID_DEPENDENCY }
    }
    return { a: g1.pts[0], b: g2.pts[0] }
  }
  return { status: GEO_STATUS.INVALID_DEPENDENCY }
}

// Splits anchor-id's in twee lijndefinities voor constructies
// met twee lijn-parents (G0-D2 lineIntersection): elk blok is
// ofwel één lijn-anker ofwel twee punt-ankers, contigu.
// Deterministisch: kleinste geldige splits wint; de anchorGeomOf-
// regels maken mengvormen ([lijn,punt] e.d.) per definitie ongeldig.
// Ontbrekende id's → MISSING_PARENT; geen geldige split →
// INVALID_DEPENDENCY.
function splitLineDefs(byId, ids) {
  const miss = (id) => !byId.has(id)
  if (ids.length < 2) return { status: GEO_STATUS.INVALID_DEPENDENCY }
  if (ids.some(miss)) return { status: GEO_STATUS.MISSING_PARENT }
  for (let k = 1; k < ids.length; k++) {
    const d1 = lineDefFromAnchors(byId, ids.slice(0, k))
    if (d1.status) continue
    const d2 = lineDefFromAnchors(byId, ids.slice(k))
    if (d2.status) continue
    return [d1, d2]
  }
  return { status: GEO_STATUS.INVALID_DEPENDENCY }
}

// Pure solver-dispatch voor één construct-object. `byId` = Map
// id→object (uit buildGraph/resolveAnchors). Retourneert
// {ok:true, pts:[…]} of {ok:false, status:GEO_STATUS}. Nooit
// muteren; pts zijn verse {x,y}-objecten.
export function solveConstructObject(o, byId) {
  const A = Array.isArray(o?.anchors) ? o.anchors.filter((x) => typeof x === 'string' && x) : []
  const miss = (id) => !byId.has(id)
  switch (o?.type) {
    case 'midpoint': {
      // anchors: willekeurige mix die ≥2 punten levert
      // ([ptA,ptB] of [segmentId] e.d.)
      const pts = []
      for (const id of A) {
        if (miss(id)) return { ok: false, status: GEO_STATUS.MISSING_PARENT }
        const g = anchorGeomOf(byId.get(id))
        if (!g) return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
        pts.push(...g.pts)
      }
      if (pts.length < 2) return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const m = midpointOf(pts[0], pts[1])
      return m ? { ok: true, pts: [{ x: m.x, y: m.y }] }
        : { ok: false, status: GEO_STATUS.DEGENERATE }
    }
    case 'perpBisector': {
      const d = lineDefFromAnchors(byId, A)
      if (d.status) return { ok: false, status: d.status }
      const r = perpendicularBisectorOf(d.a, d.b)
      return r ? { ok: true, pts: [r.a, r.b] }
        : { ok: false, status: GEO_STATUS.DEGENERATE }
    }
    case 'parLine':
    case 'perpLine': {
      // laatste anker = door-punt; de rest = lijn-definitie
      // ([lijnId, puntId] of [ptA, ptB, puntId])
      if (A.length < 2) return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const throughId = A[A.length - 1]
      if (miss(throughId)) return { ok: false, status: GEO_STATUS.MISSING_PARENT }
      const g = anchorGeomOf(byId.get(throughId))
      if (!g || g.kind !== 'point') return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const d = lineDefFromAnchors(byId, A.slice(0, -1))
      if (d.status) return { ok: false, status: d.status }
      const p = g.pts[0]
      const r = o.type === 'parLine'
        ? parallelThrough(d.a, d.b, p)
        : perpendicularThrough(d.a, d.b, p)
      return r ? { ok: true, pts: [r.a, r.b] }
        : { ok: false, status: GEO_STATUS.DEGENERATE }
    }
    case 'lineIntersection': {
      // twee lijndefinities, elk 1 lijn-object of 2 punten —
      // anchors zijn contigu: [lijn1…, lijn2…]. Parallel,
      // samenvallend of gedegenereerd → DEGENERATE (geen punt).
      const defs = splitLineDefs(byId, A)
      if (defs.status) return { ok: false, status: defs.status }
      const p = lineIntersectionPoint(defs[0].a, defs[0].b, defs[1].a, defs[1].b)
      return p ? { ok: true, pts: [p] }
        : { ok: false, status: GEO_STATUS.DEGENERATE }
    }
    case 'perpFoot': {
      // anchors: [puntId, …lijndef] — punt EERST (spec-volgorde),
      // daarna één lijn-object of twee punten
      if (A.length < 2) return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const pid = A[0]
      if (miss(pid)) return { ok: false, status: GEO_STATUS.MISSING_PARENT }
      const g = anchorGeomOf(byId.get(pid))
      if (!g || g.kind !== 'point') return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const d = lineDefFromAnchors(byId, A.slice(1))
      if (d.status) return { ok: false, status: d.status }
      const f = perpendicularFootPoint(g.pts[0], d.a, d.b)
      return f ? { ok: true, pts: [f] }
        : { ok: false, status: GEO_STATUS.DEGENERATE }
    }
    case 'angleBisector': {
      // anchors: [A, V, B] — exact drie punten; V = hoekpunt.
      // props.branch 'external' → externe tak; al het andere
      // (ontbrekend/oude docs) → 'internal'. Collineaire armen
      // → DEGENERATE voor beide takken (G0-D3 productbesluit).
      if (A.length !== 3) return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const pts = []
      for (const id of A) {
        if (miss(id)) return { ok: false, status: GEO_STATUS.MISSING_PARENT }
        const g = anchorGeomOf(byId.get(id))
        if (!g || g.kind !== 'point') return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
        pts.push(g.pts[0])
      }
      const branch = o.props?.branch === 'external' ? 'external' : 'internal'
      const r = angleBisectorOf(pts[0], pts[1], pts[2], branch)
      return r ? { ok: true, pts: [r.a, r.b] }
        : { ok: false, status: GEO_STATUS.DEGENERATE }
    }
    case 'lineCircleIntersection': {
      // anchors: […lijndef, circleId] — cirkel strikt als LAATSTE
      // anker; de prefix is een lijndefinitie (1 lijn-object of
      // 2 punten, oneindige-lijnsemantiek). props.branch
      // 'first'|'second' = parameterorde langs a→b; ontbrekend
      // of ongeldig → 'first'. Geen reële snijpunten, ongeldige
      // lijn of cirkel (r≈0) → DEGENERATE; tangentie → beide
      // branches VALID en samenvallend.
      if (A.length < 2) return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const cId = A[A.length - 1]
      if (miss(cId)) return { ok: false, status: GEO_STATUS.MISSING_PARENT }
      const cg = anchorGeomOf(byId.get(cId))
      if (!cg || cg.kind !== 'circle') return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const d = lineDefFromAnchors(byId, A.slice(0, -1))
      if (d.status) return { ok: false, status: d.status }
      const c0 = cg.pts[0]
      const r = dist(c0, cg.pts[1]) // canoniek uit pts — nooit props.r
      const hit = lineCircleIntersectionPoints(d.a, d.b, c0, r)
      if (!hit) return { ok: false, status: GEO_STATUS.DEGENERATE }
      const branch = o.props?.branch === 'second' ? 'second' : 'first'
      return { ok: true, pts: [branch === 'second' ? hit.p2 : hit.p1] }
    }
    case 'lineThrough': {
      // G0-D5: anchors: exact [puntA, puntB] — beide kind 'point'.
      // Samenvallende of ongeldige punten → DEGENERATE; herstel
      // automatisch zodra de punten weer uit elkaar liggen.
      if (A.length !== 2) return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const pts = []
      for (const id of A) {
        if (miss(id)) return { ok: false, status: GEO_STATUS.MISSING_PARENT }
        const g = anchorGeomOf(byId.get(id))
        if (!g || g.kind !== 'point') return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
        pts.push(g.pts[0])
      }
      const r = lineThroughOf(pts[0], pts[1])
      return r ? { ok: true, pts: [r.a, r.b] }
        : { ok: false, status: GEO_STATUS.DEGENERATE }
    }
    case 'circle3pts': {
      // G0-D5: anchors: exact [A, B, C] — alle drie kind 'point'.
      // Output = circumcircle in canonieke cirkelrepresentatie
      // pts=[centrum, randpunt=A]; straal = dist(pts) via
      // anchorGeomOf/recomputeDerived, nooit props.r als bron.
      // Collineair/(bijna-)collineair, samenvallende punten of
      // onoplosbare middelloodlijnen → DEGENERATE.
      if (A.length !== 3) return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const pts = []
      for (const id of A) {
        if (miss(id)) return { ok: false, status: GEO_STATUS.MISSING_PARENT }
        const g = anchorGeomOf(byId.get(id))
        if (!g || g.kind !== 'point') return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
        pts.push(g.pts[0])
      }
      const cc = circumcircleOf(pts[0], pts[1], pts[2])
      return cc ? { ok: true, pts: [cc.center, cc.edge] }
        : { ok: false, status: GEO_STATUS.DEGENERATE }
    }
    case 'tangentAt': {
      // G0-D6: anchors: exact [circleId] — kind 'circle'.
      // Raaklijn door het randpunt (pts[1]) ⊥ straal c→e;
      // werkt voor basis-cirkel én circle3pts. r≈0 → directionOf
      // faalt → DEGENERATE; herstel automatisch.
      if (A.length !== 1) return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      if (miss(A[0])) return { ok: false, status: GEO_STATUS.MISSING_PARENT }
      const g = anchorGeomOf(byId.get(A[0]))
      if (!g || g.kind !== 'circle') return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const ln = perpendicularThrough(g.pts[0], g.pts[1], g.pts[1])
      return ln ? { ok: true, pts: [ln.a, ln.b] }
        : { ok: false, status: GEO_STATUS.DEGENERATE }
    }
    case 'tangentFromPoint': {
      // G0-D6: anchors: exact [puntId, circleId] — punt EERST,
      // cirkel STRICT als laatste anker (consistant met
      // lineCircleIntersection/perpFoot-volgorde). Output =
      // oneindige raaklijn; props.branch 'first'|'second' =
      // s=±1 t.o.v. georiënteerde c→p (zie solve.js);
      // ontbrekend/ongeldig → 'first'. p binnen cirkel of
      // r≈0 → DEGENERATE; tangentie → beide branches VALID
      // en geometrisch coincident.
      if (A.length !== 2) return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      if (miss(A[0])) return { ok: false, status: GEO_STATUS.MISSING_PARENT }
      const gp = anchorGeomOf(byId.get(A[0]))
      if (!gp || gp.kind !== 'point') return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      if (miss(A[1])) return { ok: false, status: GEO_STATUS.MISSING_PARENT }
      const gc = anchorGeomOf(byId.get(A[1]))
      if (!gc || gc.kind !== 'circle') return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const p = gp.pts[0]
      const c = gc.pts[0]
      const r = dist(c, gc.pts[1]) // canoniek uit pts — nooit props.r
      const tl = tangentFromPointLines(p, c, r)
      if (!tl) return { ok: false, status: GEO_STATUS.DEGENERATE }
      const branch = o.props?.branch === 'second' ? 'second' : 'first'
      const ln = branch === 'second' ? tl.l2 : tl.l1
      return ln ? { ok: true, pts: [ln.a, ln.b] }
        : { ok: false, status: GEO_STATUS.DEGENERATE }
    }
    case 'centroid':
    case 'incenter':
    case 'circumcenter': {
      // G0-D7: anchors exact [A,B,C] — drie punt-ankers in
      // driehoekvolgorde; output = één afhankelijk punt
      // (POINT_ANCHOR_TYPES-lid → bruikbaar als parent in elke
      // punt-consumer). Collineair/(bijna-)collineair of
      // samenvallende punten → DEGENERATE (productkeuze:
      // driehoekcentrum vereist een echte driehoek); herstel
      // automatisch zodra de configuratie weer geldig is.
      // circumcenter hergebruikt circumcircleOf — geen tweede
      // circumcenterformule.
      if (A.length !== 3) return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
      const pts = []
      for (const id of A) {
        if (miss(id)) return { ok: false, status: GEO_STATUS.MISSING_PARENT }
        const g = anchorGeomOf(byId.get(id))
        if (!g || g.kind !== 'point') return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
        pts.push(g.pts[0])
      }
      const [a, b, c] = pts
      const r = o.type === 'centroid' ? centroidOf(a, b, c)
        : o.type === 'incenter' ? incenterOf(a, b, c)
        : circumcircleOf(a, b, c)?.center || null
      return r ? { ok: true, pts: [r] }
        : { ok: false, status: GEO_STATUS.DEGENERATE }
    }
    default:
      return { ok: false, status: GEO_STATUS.INVALID_DEPENDENCY }
  }
}

// Maakt een nieuw construct-object (nog zonder pts — de solver
// vult die via resolveDependencies/propgateMath). `extraProps`
// voegt additieve props toe (bv. {branch:'external'} bij
// angleBisector).
export function createConstructObject(type, anchors = [], extraProps = null) {
  if (!CONSTRUCT_TYPES.has(type)) throw new Error(`Geen constructietype: ${type}`)
  const clean = (anchors || []).filter((a) => typeof a === 'string' && a)
  return {
    id: 'm' + newId().slice(1),
    type,
    visible: true,
    locked: false,
    color: null,
    label: '',
    pts: [],
    props: { derived: true, ...(extraProps && typeof extraProps === 'object' ? extraProps : {}) },
    anchors: clean,
  }
}

// Schrijft geoStatus + eventualmente nieuwe pts op de objecten
// uit een topoOrder-resultaat. Gedeelde kern voor
// resolveDependencies (volledig) en propagateMath (subtree).
function applySolve(g, rep, t) {
  const missingChild = new Set()
  for (const m of rep?.missing || []) missingChild.add(m.id)
  const cyc = new Set(t?.cyclic || [])
  const blk = new Set(t?.blocked || [])
  const mark = (id, status, pts) => {
    const o = g.byId.get(id)
    if (!o) return
    // G0-D5: recomputeDerived mee — circle3pts levert props.r die
    // de renderer nodig heeft; anders blijft r stale (pts=[] bij
    // creatie) omdat mutateMath pas vóór de solve afleidt.
    if (pts) { o.pts = pts; recomputeDerived(o) }
    o.props = o.props || {}
    o.props.geoStatus = status
  }
  // B1 (G0-D1): ongeldige afhankelijke parents deliveren hun stale
  // pts NOOIT als invoer — het kind wordt BLOCKED. Alleen objecten
  // mét anchors hebben een geoStatus; gewone basisobjecten (geen
  // anchors) zijn altijd geldige invoer zolang hun eigen geometrie
  // de anchorGeomOf/solver-regels haalt. parents komen vóór children
  // in topoOrder, dus de geoStatus die hier wordt gelezen is vers
  // (binnen deze pass) of de opgeslagen status (buiten de subtree).
  const invalidParent = (oid) => {
    const p = g.byId.get(oid)
    if (!p || !Array.isArray(p.anchors) || !p.anchors.length) return false
    return p.props?.geoStatus !== GEO_STATUS.VALID
  }
  for (const id of t?.order || []) {
    if (cyc.has(id)) { mark(id, GEO_STATUS.CYCLIC); continue }
    if (blk.has(id)) { mark(id, GEO_STATUS.BLOCKED); continue }
    if (missingChild.has(id)) { mark(id, GEO_STATUS.MISSING_PARENT); continue }
    const o = g.byId.get(id)
    if ((o?.anchors || []).some(invalidParent)) {
      mark(id, GEO_STATUS.BLOCKED) // pts blijven als visuele referentie
      continue
    }
    const r = solveConstructObject(o, g.byId)
    if (r.ok) mark(id, GEO_STATUS.VALID, r.pts)
    else mark(id, r.status || GEO_STATUS.DEGENERATE)
  }
  // cyclus-/blocked-leden die de Kahn-prefix niet haalde
  for (const id of cyc) mark(id, GEO_STATUS.CYCLIC)
  for (const id of blk) mark(id, GEO_STATUS.BLOCKED)
}

// Volledige dependency-resolutie over alle objecten — voor
// mutateMath/restore/load. Bouwt de graph vers (object-set kan
//structureel gewijzigd zijn) en herschrijft pts+geoStatus van
// alle anker-objecten. Ongeldige parents deliveren hun status;
// het laatst geldige pts-blijft behouden (renderer crasht niet).
export function resolveDependencies(objects) {
  const rep = resolveAnchors(objects)
  const g = rep.graph
  for (const o of objects) {
    if (!o || typeof o !== 'object') continue
    const anchored = Array.isArray(o.anchors) && o.anchors.length > 0
    if (!anchored) {
      if (o.props && 'geoStatus' in o.props) delete o.props.geoStatus
      continue
    }
    o.props = o.props || {}
    if (!rep.ok) {
      // structureel ongeldige graph: hard block, geen evaluatie
      o.props.geoStatus = GEO_STATUS.INVALID_DEPENDENCY
    }
  }
  if (!rep.ok) return
  applySolve(g, rep, topoOrder(g))
}

// Gerichte herberekening van de dependency-subtree van
// changedIds — voor live pointer-drags. `rep` is een eerder
// gevalideerde resolveAnchors-resultaat (graph+bv Id's); pts van
// de gewijzigde objecten zijn dan al up-to-date. Mutert alleen
// afhankelijke objecten; niet-aangeraakte constructies blijven
// ongemoeid.
export function propagateMath(rep, changedIds) {
  const g = rep?.graph
  if (!g || g.ok === false) return
  applySolve(g, rep, topoOrder(g, changedIds))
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
  // G0-C.1: statusherstel bij document-load. Page-instanties worden
  // bij .mwbd-open, clone, duplicate en lesmodus vers aangemaakt;
  // anchors zijn autoritatief en een opgeslagen geoStatus/pts kan
  // verouderd zijn. De eerste math-toegang resolvet eenmalig — een
  // directe mutatie (géén mutateMath) dus zonder history-entry.
  // mutateMath/restoreMathObjects resolven zelf en hebben voorrang.
  if (m.objects.length && !page._geoResolved) {
    page._geoResolved = true
    try { resolveDependencies(m.objects) }
    catch (e) { console.warn('geo-statusherstel bij load mislukt:', e) }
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
  // constructie-afhankelijkheden meeherstellen (undo/redo/load/
  // documentclone) — pts zijn cache, anchors zijn autoritatief
  resolveDependencies(m.objects)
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
    resolveDependencies(m.objects)
    throw e
  }
  // afgeleiden zijn nooit historisch vastgelegd: na élke mutatie
  // opnieuw uit pts[] herleiden (billijk voor panel-edits, deletes,
  // vertex-drags die via mutateMath lopen en legacy-objecten)
  for (const o of m.objects) recomputeDerived(o)
  // G0-C: constructie-afhankelijkheden propageren — anchors zijn
  // autoritatief, pts van afhankelijke objecten worden herberekend.
  // Dit dekt insert/delete/duplicate/panel-edits in één mutuatie.
  resolveDependencies(m.objects)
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
