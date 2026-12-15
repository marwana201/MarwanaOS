// WP-23 — pure geometrie-predicaten voor constructie-checks.
// Geen DOM, geen state — alleen declaratief Evaluateerbare
//eken op wereldcoördinaten. De spec-kant valideert de
//_constraint-soorten; hier gebeurt de betekenis.
const fin = (n) => typeof n === 'number' && Number.isFinite(n)

export function dist (a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y)
}
export function midpoint (a, b) {
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
}
// Afstand punt→segment (geprojecteerd, geklemd op [0,1]).
export function distToSegment (p, a, b) {
  const dx = b.x - a.x, dy = b.y - a.y
  const len2 = dx * dx + dy * dy
  if (len2 < 1e-12) return dist(p, a)
  let t = ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2
  t = Math.max(0, Math.min(1, t))
  return Math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy))
}
// Punt→oneindige lijn door a,b.
export function distToLine (p, a, b) {
  const dx = b.x - a.x, dy = b.y - a.y
  const len = Math.hypot(dx, dy)
  if (len < 1e-12) return dist(p, a)
  return Math.abs((p.x - a.x) * dy - (p.y - a.y) * dx) / len
}
// Kleinste hoek (0..180) tussen twee segment-richtingen.
export function angleBetween (a1, a2, b1, b2) {
  const ux = a2.x - a1.x, uy = a2.y - a1.y
  const vx = b2.x - b1.x, vy = b2.y - b1.y
  const lu = Math.hypot(ux, uy), lv = Math.hypot(vx, vy)
  if (lu < 1e-12 || lv < 1e-12) return null
  const c = Math.max(-1, Math.min(1,
    (ux * vx + uy * vy) / (lu * lv)))
  return Math.acos(c) * 180 / Math.PI
}
export function isPerpendicular (s1, s2, tolDeg = 6) {
  const ang = angleBetween(s1.a, s1.b, s2.a, s2.b)
  return ang !== null && Math.abs(ang - 90) <= tolDeg
}
export function isParallel (s1, s2, tolDeg = 6) {
  const ang = angleBetween(s1.a, s1.b, s2.a, s2.b)
  if (ang === null) return false
  const d = Math.min(ang, 180 - ang)
  return d <= tolDeg
}
// WP-23B — oneindige lijn door a,b geknipt op een bounds-rect
// (Liang-Barsky zonder [0,1]-klem). Retourneert {a,b} of null.
export function clipLineToBounds (a, b, bounds) {
  if (!bounds || !fin(bounds.xmin) || !fin(bounds.xmax)
      || !fin(bounds.ymin) || !fin(bounds.ymax)) {
    return { a: { x: a.x, y: a.y }, b: { x: b.x, y: b.y } }
  }
  const dx = b.x - a.x, dy = b.y - a.y
  let t0 = -Infinity, t1 = Infinity
  const clip = (p, q) => {
    if (Math.abs(p) < 1e-12) return q >= 0
    const r = q / p
    if (p < 0) { if (r > t1) return false; if (r > t0) t0 = r }
    else { if (r < t0) return false; if (r < t1) t1 = r }
    return true
  }
  if (!clip(-dx, a.x - bounds.xmin)) return null
  if (!clip(dx, bounds.xmax - a.x)) return null
  if (!clip(-dy, a.y - bounds.ymin)) return null
  if (!clip(dy, bounds.ymax - a.y)) return null
  if (t0 > t1) return null
  return { a: { x: a.x + t0 * dx, y: a.y + t0 * dy },
           b: { x: a.x + t1 * dx, y: a.y + t1 * dy } }
}
// Rechterhoekmarkering: klein vierkant in de hoek tussen twee
//richtingen u,v (unit vectors) vanuit punt c. 4 polygoonpunten.
export function rightAnglePoints (c, u, v, size = 0.6) {
  const su = { x: u.x * size, y: u.y * size }
  const sv = { x: v.x * size, y: v.y * size }
  return [
    { x: c.x, y: c.y },
    { x: c.x + su.x, y: c.y + su.y },
    { x: c.x + su.x + sv.x, y: c.y + su.y + sv.y },
    { x: c.x + sv.x, y: c.y + sv.y },
  ]
}
// Dichtsbijzijnde punt op segment ab voor p; returnt
// {point, t, dist} — dist in dezelfde eenheid als invoer.
export function closestOnSegment (p, a, b) {
  const dx = b.x - a.x, dy = b.y - a.y
  const len2 = dx * dx + dy * dy
  let t = len2 < 1e-12 ? 0
    : ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2
  t = Math.max(0, Math.min(1, t))
  const q = { x: a.x + t * dx, y: a.y + t * dy }
  return { point: q, t, dist: dist(p, q) }
}
//_segment-referentie als {a:{x,y}, b:{x,y}}; punt als {x,y}.
// resolve(ref) → die objecten of null. "@new" wordt door de
// caller afgehandeld (het net-gemaakte element van deze stap).
export function evalGeometryCheck (check, resolve) {
  // resolve(ref) → {x,y} voor punten, {a,b} voor segmenten,
  // of '@new' ahoor ndig aan de caller.
  const kind = check?.kind
  const tol = fin(check?.tol) ? check.tol : 0.5
  const pt = (r) => {
    const v = resolve(r)
    return v && fin(v.x) && fin(v.y) ? v : null
  }
  const sg = (r) => {
    const v = resolve(r)
    return v && v.a && v.b ? v : null
  }
  const pts = (check.points || []).map(pt)
  if (pts.some((p) => !p)) return { ok: false, reason: 'ref' }
  if (kind === 'midpoint' && pts.length === 3) {
    const m = midpoint(pts[1], pts[2])
    const d = dist(pts[0], m)
    const ma = dist(pts[0], pts[1])
    const mb = dist(pts[0], pts[2])
    return { ok: d <= tol,
             info: { d, ma, mb, mid: m } }
  }
  if (kind === 'equidistant' && pts.length === 3) {
    const da = dist(pts[0], pts[1])
    const db = dist(pts[0], pts[2])
    return { ok: Math.abs(da - db) <= tol,
             info: { da, db, diff: Math.abs(da - db) } }
  }
  if ((kind === 'on_segment' || kind === 'not_on_segment')
      && pts.length === 1) {
    // '@new' wordt door de caller-meegedeelde resolve() afgehandeld
    const seg = sg(check.segment)
    if (!seg) return { ok: false, reason: 'ref' }
    const d = distToSegment(pts[0], seg.a, seg.b)
    const ok = kind === 'on_segment' ? d <= tol : d > tol
    return { ok, info: { d } }
  }
  if ((kind === 'perpendicular' || kind === 'parallel')
      && fin(check?.tol_deg)) {
    const s1 = sg(check.segment)
    const s2 = sg(check.segment2)
    if (!s1 || !s2) return { ok: false, reason: 'ref' }
    const fn = kind === 'perpendicular' ? isPerpendicular
      : isParallel
    const ok = fn(s1, s2, check.tol_deg)
    const ang = angleBetween(s1.a, s1.b, s2.a, s2.b)
    return { ok, info: { angle: ang } }
  }
  return { ok: false, reason: 'unknown' }
}
