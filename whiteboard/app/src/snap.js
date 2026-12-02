// Unified scene-snapping (3C.9S1) — één resolver (math/snap.js),
// twee providers: math-objecten én Quickdraw-shapes, genormaliseerd
// naar PAGINA-coördinaten. Pagina→scherm is uniform (camera.z), dus
// alle snapshot-afstanden zijn echte CSS-px; math-anisotropie zit al
// in mathToPage gebakken (x*sx, y*sy + y-flip) — geen dubbele engine.
//
// Providers:
//   math — buildSnapData (punten/snijd/raster) + objectMathBounds-randen
//          en -middens als expliciete uitlijningslijnen (axes).
//          'function' is viewport-gebonden → geen randtargets.
//   qd   — pageBounds-randen/midden + bbox-hoeken + center +
//          line/arrow-eindpunten (rotatiecorrect).
//
// oid-conventie: math-objecten houden hun kale id; Quickdraw-kant
// gebruikt 'q:'+shape.id zodat excludeIds van beide domeinen botsen
// loze domeinen.

import { buildSnapData, snapResolve } from './math/snap.js'
import { mathToPage } from './math/transform.js'
import { mathObjects, objectMathBounds } from './math/objects.js'
import { pageBounds, localBounds } from '../../quickdraw/packages/core/src/index.js'
import { rotWith } from '../../quickdraw/packages/core/src/geometry.js'

// Candidate-limieten gelden PER provider: mathSceneCandidates en
// qdSceneCandidates capen elk apart, waarna buildSceneSnapData de
// twee lijsten concateneert. Effectieve totals: pts ≤ 2800,
// axes ≤ ~6400, xs ≤ 780 (math-segmenten, MAX_SEG_OBJECTS=40).
// De resolver scant lineair — deze budgets houden resolve
// onder ~0.1ms (3C.9S3-B).
const MAX_QD_SHAPES = 400
const MAX_SCENE_PTS = 1400
const MAX_SCENE_AXES = 2000

// ---------- providers ----------

// Math-objecten: eigen snap-data (math-ruimte) → page-transformatie,
// plus bbox-rand/midden-assen. gs (gridStep) is anisotroop in page-ruimte.
function mathSceneCandidates(objects, cfg, view) {
  const d = buildSnapData(objects || [], cfg)
  const T = (x, y) => mathToPage(x, y, cfg)
  const pts = []
  const axesV = []
  const axesH = []
  const pushPt = (c) => {
    if (pts.length >= MAX_SCENE_PTS) return
    const q = T(c.x, c.y)
    if (!Number.isFinite(q.x + q.y)) return
    const p = { ...c, x: q.x, y: q.y }
    pts.push(p)
    // legacy pass-2-semantiek: elk punt levert een x- én y-ref
    if (axesV.length < MAX_SCENE_AXES) axesV.push({ x: q.x, oid: c.oid, kind: c.kind })
    if (axesH.length < MAX_SCENE_AXES) axesH.push({ y: q.y, oid: c.oid, kind: c.kind })
  }
  for (const c of d.pts) pushPt(c)
  for (const c of d.xs) pushPt(c)
  // object-bounds → rand-/midden-uitlijningen. visible:false telt
  // niet mee (consistent met objectMathBounds-consumers); locked
  // objecten blijven wél geldige doelen (je mag ertegenaan snappen).
  for (const o of objects || []) {
    if (!o || o.visible === false || o.type === 'function') continue
    const mb = objectMathBounds(o, { cfg, view })
    if (!mb) continue
    const oid = o.id
    for (const X of [mb.x0, (mb.x0 + mb.x1) / 2, mb.x1]) {
      const q = T(X, 0)
      if (Number.isFinite(q.x) && axesV.length < MAX_SCENE_AXES)
        axesV.push({ x: q.x, oid, kind: 'edge' })
    }
    for (const Y of [mb.y0, (mb.y0 + mb.y1) / 2, mb.y1]) {
      const q = T(0, Y)
      if (Number.isFinite(q.y) && axesH.length < MAX_SCENE_AXES)
        axesH.push({ y: q.y, oid, kind: 'edge' })
    }
    // bbox-hoeken als randpunten (pass-1 targets)
    for (const [X, Y] of [[mb.x0, mb.y0], [mb.x1, mb.y0], [mb.x1, mb.y1], [mb.x0, mb.y1]]) {
      const q = T(X, Y)
      if (pts.length < MAX_SCENE_PTS && Number.isFinite(q.x + q.y))
        pts.push({ x: q.x, y: q.y, kind: 'corner', prio: 1, oid })
    }
  }
  const xs = []
  for (const c of d.xs) {
    const q = T(c.x, c.y)
    if (Number.isFinite(q.x + q.y)) xs.push({ ...c, x: q.x, y: q.y })
  }
  const gs = d.gs > 0 ? { x: d.gs * cfg.scale.x, y: d.gs * cfg.scale.y } : 0
  return { pts, xs, axes: { v: axesV, h: axesH }, gs }
}

// Quickdraw-shapes: AABB-randen/midden als assen, centrum + bbox-
// hoeken als punten, line/arrow-eindpunten exact (rotatiecorrect
// via hetzelfde centrum dat pageBounds gebruikt).
function qdSceneCandidates(shapes) {
  const pts = []
  const axesV = []
  const axesH = []
  const list = (shapes || []).slice(0, MAX_QD_SHAPES)
  const pushPt = (x, y, kind, prio, oid) => {
    if (pts.length < MAX_SCENE_PTS && Number.isFinite(x + y))
      pts.push({ x, y, kind, prio, oid })
  }
  for (const s of list) {
    if (!s || s.typeName === 'asset') continue
    const b = pageBounds(s)
    // horizontale/verticale lines hebben een degeneraat bbox-beneen
    // (w=0 of h=0) — die zijn wél geldige Targets; alleen een
    // volledig punt-achtige bbox overslaan
    if (!b || ![b.x, b.y, b.w, b.h].every(Number.isFinite) ||
        (b.w === 0 && b.h === 0)) continue
    const oid = 'q:' + s.id
    const x0 = b.x, x1 = b.x + b.w, y0 = b.y, y1 = b.y + b.h
    const mx = (x0 + x1) / 2, my = (y0 + y1) / 2
    if (axesV.length < MAX_SCENE_AXES) {
      axesV.push({ x: x0, oid, kind: 'qedge' }, { x: mx, oid, kind: 'qmid' }, { x: x1, oid, kind: 'qedge' })
      axesH.push({ y: y0, oid, kind: 'qedge' }, { y: my, oid, kind: 'qmid' }, { y: y1, oid, kind: 'qedge' })
    }
    pushPt(mx, my, 'center', 1, oid)
    pushPt(x0, y0, 'corner', 1, oid)
    pushPt(x1, y0, 'corner', 1, oid)
    pushPt(x1, y1, 'corner', 1, oid)
    pushPt(x0, y1, 'corner', 1, oid)
    // lijn-eindpunten: exacte pass-1 targets
    if ((s.type === 'line' || s.type === 'arrow') && s.props) {
      const p = s.props
      if (Number.isFinite(p.dx) && Number.isFinite(p.dy) && (p.dx !== 0 || p.dy !== 0)) {
        let a = { x: s.x, y: s.y }, c = { x: s.x + p.dx, y: s.y + p.dy }
        if (s.rot) {
          const lb = localBounds(s)
          const cx = s.x + lb.x + lb.w / 2, cy = s.y + lb.y + lb.h / 2
          a = rotWith(a.x, a.y, cx, cy, s.rot)
          c = rotWith(c.x, c.y, cx, cy, s.rot)
        }
        pushPt(a.x, a.y, 'point', 0, oid)
        pushPt(c.x, c.y, 'point', 0, oid)
      }
    }
  }
  return { pts, axes: { v: axesV, h: axesH } }
}

// ---------- publics ----------

// Bouw de unified scene-kandidaten voor een pagina. objects/cfg/view
// komen van de math-laag; editor = Quickdraw-editor (optioneel —
// zonder editor zijn er alleen math-kandidaten). Resultaat is
// PAGINA-ruimte; cache de caller per page._contentV + camera.
export function buildSceneSnapData({ page, editor, cfg, view = null }) {
  if (!page || !cfg) return null
  // 3C.9S3-B (B1): coördinatenstelsel uit → de math-renderer toont de
  // objecten niet, dus ze mogen ook geen snapdoelen zijn (anders
  // snapt QD naar onzichtbare geometrie). gs (math-gridStep) hoort bij
  // hetzelfde coördinatenstelsel en valt mee weg; Quickdraw-kandidaten
  // en het achtergrondraster (bridge-side) blijven ongewijzigd.
  const math = cfg.enabled
    ? mathSceneCandidates(mathObjects(page), cfg, view)
    : { pts: [], xs: [], axes: { v: [], h: [] }, gs: 0 }
  const qd = qdSceneCandidates(editor?.store?.shapes?.() || [])
  return {
    space: 'page',
    pts: math.pts.concat(qd.pts),
    xs: math.xs,
    axes: {
      v: math.axes.v.concat(qd.axes.v),
      h: math.axes.h.concat(qd.axes.h),
    },
    gs: math.gs,
  }
}

// Los een pagina-positie op tegen de scene-kandidaten. m = {x,y} in
// pagina-eenheden; tolPx in CSS-px; z = camera.z (pagina→scherm is
// uniform). excludeIds: object-id's (math-schoon of 'q:…') die niet
// meetellen als doel. preferOid: hysterese tegen snap-wisseling.
// Retourneert snapResolve-resultaat (page-ruimte + guide) of null.
export function snapPageResolve(m, data, opts = {}) {
  if (!data || !m) return null
  const z = opts.z > 0 ? opts.z : 1
  return snapResolve(m, data, {
    tolPx: opts.tolPx ?? 10,
    toPx: (dx, dy) => [dx * z, dy * z],
    excludeId: opts.excludeId || null,
    excludeIds: opts.excludeIds || null,
    preferOid: opts.preferOid || null,
  })
}
