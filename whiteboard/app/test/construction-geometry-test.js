import { evalGeometryCheck, distToSegment, closestOnSegment, midpoint, dist, angleBetween, isPerpendicular, isParallel, distToLine } from '../src/math/constructionGeometry.js'

// WP-23 — pure geometrie-predicaten (geen DOM).
const A = { x: 2, y: 0 }, B = { x: 18, y: 0 }
const M = midpoint(A, B)
if (M.x !== 10 || M.y !== 0) throw new Error('midpoint fout')
if (Math.abs(dist(A, B) - 16) > 1e-9) throw new Error('dist fout')

// distToSegment: punktop/perpendicular/eindpunt
const s = { a: A, b: B }
if (Math.abs(distToSegment({ x: 10, y: 3 }, A, B) - 3) > 1e-9)
  throw new Error('distToSegment lootrecht fout')
if (Math.abs(distToSegment({ x: 30, y: 0 }, A, B) - 12) > 1e-9)
  throw new Error('distToSegment clamp fout')
if (Math.abs(distToLine({ x: 10, y: 4 }, A, B) - 4) > 1e-9)
  throw new Error('distToLine fout')

// angleBetween / isPerpendicular / isParallel
const vert = { a: { x: 10, y: 0 }, b: { x: 10, y: 5 } }
const diag = { a: { x: 10, y: 0 }, b: { x: 14, y: 4 } }
const ang = angleBetween(s.a, s.b, vert.a, vert.b)
if (Math.abs(ang - 90) > 1e-9) throw new Error('angle 90 fout')
if (!isPerpendicular(s, vert, 6))
  throw new Error('isPerpendicular miste exacte 90°')
if (isPerpendicular(s, diag, 6))
  throw new Error('diag had 90° niet moeten passeren')
if (!isParallel(s, { a: { x: 0, y: 5 }, b: { x: 20, y: 5 } }, 6))
  throw new Error('isParallel miste evenwijdig')

// closestOnSegment
const c = closestOnSegment({ x: 12, y: 6 }, vert.a, vert.b)
// projectie t=1.2 → geklemd op eindpunt (10,5), dist = √5
if (Math.abs(c.point.x - 10) > 1e-9 || Math.abs(c.point.y - 5) > 1e-9
    || Math.abs(c.t - 1) > 1e-9 || Math.abs(c.dist - Math.sqrt(5)) > 1e-6)
  throw new Error('closestOnSegment fout')

// evalGeometryCheck met eenAheadDescribe resolver
const resolve = (r) => ({
  M: { x: 10, y: 0 }, P: { x: 10, y: 3 },
  A: { x: 2, y: 0 }, B: { x: 18, y: 0 },
  segAB: { a: A, b: B },
  segMQ: { a: { x: 10, y: 0 }, b: { x: 10, y: 5 } },
  '@new': { x: 12, y: 2 },
}[r] || null)

let r = evalGeometryCheck(
  { kind: 'midpoint', points: ['P', 'A', 'B'], tol: 0.7 }, resolve)
// P=(10,3): midpoint is (10,0) → d=3 > 0.7
if (r.ok) throw new Error('midpoint had moeten falen')
r = evalGeometryCheck(
  { kind: 'midpoint', points: ['M', 'A', 'B'], tol: 0.7 }, resolve)
if (!r.ok || Math.abs(r.info.ma - 8) > 1e-9)
  throw new Error('midpoint check fout')
r = evalGeometryCheck(
  { kind: 'equidistant', points: ['P', 'A', 'B'], tol: 0.9 }, resolve)
// P=(10,3): PA=sqrt(64+9)=8.54, PB=gelijk → ok
if (!r.ok) throw new Error('equidistant faalde')
r = evalGeometryCheck(
  { kind: 'on_segment', points: ['P'], segment: 'segAB', tol: 0.5 },
  resolve)
if (r.ok) throw new Error('on_segment had moeten falen')
r = evalGeometryCheck(
  { kind: 'not_on_segment', points: ['P'], segment: 'segAB',
    tol: 0.5 }, resolve)
if (!r.ok) throw new Error('not_on_segment faalde')
r = evalGeometryCheck(
  { kind: 'perpendicular', segment: 'segMQ', segment2: 'segAB',
    tol_deg: 6 }, resolve)
if (!r.ok) throw new Error('perpendicular faalde')
r = evalGeometryCheck(
  { kind: 'parallel', segment: 'segMQ', segment2: 'segAB',
    tol_deg: 6 }, resolve)
if (r.ok) throw new Error('parallel had moeten falen')
r = evalGeometryCheck(
  { kind: 'equidistant', points: ['@new', 'A', 'B'], tol: 0.9 },
  resolve)
// '@new'=(12,2): PA=sqrt(100+4)=10.2, PB=sqrt(36+4)=6.3 → fail
if (r.ok) throw new Error("'@new'-ref faalde")
r = evalGeometryCheck({ kind: 'on_segment', points: ['P'],
                        segment: 'segAB' }, resolve)
// tol ontbreekt → default 0.5; P is 3 van AB → fail
if (r.ok) throw new Error('default-tol faalde')

console.log('construction-geometry: passed')
