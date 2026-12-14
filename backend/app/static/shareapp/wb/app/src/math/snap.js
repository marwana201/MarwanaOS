// Snap-systeem voor wiskundige objecten (B3).
//
// Snap verandert de WERKELIJKE math-coördinaten — geen visuele illusie.
// Alle-afstanden worden in SCHERMpixels vergeleken (via toPx), zodat
// anisotrope schaling (scale.x ≠ scale.y) en zoom correct meedoen.
//
// Soorten (prioriteit van sterk naar zwak):
//   point/center/mid/cross — exacte geometrische punten
//   axis                  — horizontale/verticale uitlijning
//   grid                  — rasterpunten (cfg.gridStep)
//   angle                 — 15°-stappen rond een anker (alleen bij drag)
//
// Geen constraint-solver: snap is een eenmalige coördinaatcorrectie
// tijdens pointer-interactie. Er wordt niets.Persistent aan objecten
// vastgelegd — snap is pure invoerhjulpmiddel.

const MAX_SEG_OBJECTS = 40 // bovengrens snijpunt-berekeningen
const MAX_AXIS_REFS = 2000 // bovengrens uitlijn-referenties (3C.9S1: unified scene)
const MAX_PTS = 800        // bovengrens objectpunt-kandidaten

// ---------- kandidatenverzameling (gecacheerd per content-versie) ----------

// Bouw de snap-kandidaten voor een pagina. objects = mathObjects(page).
// Returnt {pts, xs, gs}: pts = objectpunten/middens/centra,
// xs = snijpunten van segment-achtige objecten, gs = rasterstap.
export function buildSnapData(objects, cfg) {
  const pts = []
  const segs = []
  for (const o of objects || []) {
    if (o.visible === false || !Array.isArray(o.pts)) continue
    const oid = o.id
    if (pts.length >= MAX_PTS) break
    for (const p of o.pts) {
      if (p && Number.isFinite(p.x) && Number.isFinite(p.y)) {
        pts.push({ x: p.x, y: p.y, kind: 'point', prio: 0, oid })
      }
    }
    const fin = (p) => p && Number.isFinite(p.x) && Number.isFinite(p.y)
    if (o.type === 'circle' && fin(o.pts[0])) {
      pts.push({ x: o.pts[0].x, y: o.pts[0].y, kind: 'center', prio: 0, oid })
    }
    if (['segment', 'vector', 'vectorOrigin'].includes(o.type) && fin(o.pts[0]) && fin(o.pts[1])) {
      // echte middens alleen voor eindige segmenten (line/ray zijn oneindig)
      pts.push({
        x: (o.pts[0].x + o.pts[1].x) / 2,
        y: (o.pts[0].y + o.pts[1].y) / 2,
        kind: 'mid', prio: 1, oid,
      })
      segs.push(o)
    }
  }
  // snijpunten: begrensd aantal paren (O(n²) maar n≤40 → ≤780 pares)
  const xs = []
  const list = segs.slice(0, MAX_SEG_OBJECTS)
  for (let i = 0; i < list.length; i++) {
    for (let j = i + 1; j < list.length; j++) {
      const hit = segSeg(list[i].pts[0], list[i].pts[1], list[j].pts[0], list[j].pts[1])
      // oid = eerste segment: excludeId filtert zo snijpunten van het
      // zelfde object tijdens vertex-drag (de Schnitte zijn toch al
      // pre-drag posities uit de cache)
      if (hit) xs.push({ x: hit.x, y: hit.y, kind: 'cross', prio: 0, oid: list[i].id })
    }
  }
  return { pts, xs, gs: cfg?.gridStep > 0 ? cfg.gridStep : 0 }
}

// Segment-segment snijpunt (eindpunten inclusief). Retourneert null bij
// parallel/leeg; bij overlappende collineaire segmenten:null (gelden
// niet als uniek snijpunt —documenteerde beperking).
function segSeg(a, b, c, d) {
  const rx = b.x - a.x, ry = b.y - a.y
  const sx = d.x - c.x, sy = d.y - c.y
  const den = rx * sy - ry * sx
  if (Math.abs(den) < 1e-12) return null
  const t = ((c.x - a.x) * sy - (c.y - a.y) * sx) / den
  const u = ((c.x - a.x) * ry - (c.y - a.y) * rx) / den
  if (t < -1e-9 || t > 1 + 1e-9 || u < -1e-9 || u > 1 + 1e-9) return null
  return { x: a.x + t * rx, y: a.y + t * ry }
}

// ---------- resolutie ----------

// Probeer m op een snap-kandidaat te zetten.
// opts: { tolPx, toPx(dx,dy)->[px,py], anchor:{x,y}|null,
//         excludeId, excludeIds:[ids], preferOid, angleStep (rad) }
// data: { pts, xs, gs } — gs mag een getal zijn (isotroop) of
//       {x,y} voor anisotrope rasterstappen; data.axes =
//       {v:[{x,oid}], h:[{y,oid}]} optionele expliciete
//       uitlijningslijnen (objectranden/middens, 3C.9S1).
// Retourneert {x, y, kind, label, oid?, guide?} of null. Snap is
// finalist: de aangeroepen code beslist of hij de positie gebruikt.
// guide = {v,h}: gesnapte uitlijningslijn(en) in data-ruimte
// (alleen bij axis-snaps) — voor overlay-hulplijnen.
// preferOid = hysterese: bij nagenoeg gelijke afstand wint de
// kandidaat van het object dat de vorige snap gaf (voorkomt
// snap-doel-wisseling/trillingen bijclusterende kandidaten).
export function snapResolve(m, data, opts = {}) {
  if (!data || !m) return null
  const tolPx = opts.tolPx ?? 10
  const toPx = opts.toPx || ((dx, dy) => [dx, dy])
  const excludeId = opts.excludeId || null
  const excludeIds = opts.excludeIds || null
  const prefer = opts.preferOid || null
  const skip = (oid) => (excludeId && oid === excludeId) ||
    (excludeIds && excludeIds.includes(oid))
  const px = (c) => {
    const [qx, qy] = toPx(c.x - m.x, c.y - m.y)
    return Math.hypot(qx, qy)
  }

  // --- pass 1: exacte geometrische punten (point/center/mid/cross) ---
  // preferOid-hysterese: de prefer-kandidaat wint als zijn afstand
  // ≤ beste afstand + 0.6px (onafhankelijk van evaluatievolgorde —
  // voorkomt snap-doel-wisseling/trillingen bij clusteredrd닝).
  let best = null, bestD = Infinity
  let pref = null, prefD = Infinity
  const consider = (c) => {
    if (skip(c.oid)) return
    const d = px(c)
    if (d > tolPx) return
    if (c.oid === prefer && d < prefD) { prefD = d; pref = c }
    if (d < bestD - 1e-9 || bestD === Infinity) { bestD = d; best = c }
  }
  for (const c of data.pts) consider(c)
  for (const c of data.xs) consider(c)
  if (pref && prefD <= bestD + 0.6) best = pref
  if (best) return { x: best.x, y: best.y, kind: best.kind, label: KIND_LABEL[best.kind], oid: best.oid }

  // --- pass 2: horizontale/verticale uitlijning (per as onafhankelijk) ---
  // Met data.axes voeden expliciete lijnposities de passes; zonder
  // axes (legacy math-pad) fungeren de punt-coördinaten als refs.
  let bx = null, by = null, bdx = Infinity, bdy = Infinity
  let box = null, boy = null
  let prefV = null, prefVD = Infinity, prefVO = null
  let prefH = null, prefHD = Infinity, prefHO = null
  const considerV = (x, oid) => {
    const [ddx] = toPx(x - m.x, 0)
    const ax = Math.abs(ddx)
    if (ax > tolPx) return
    if (oid === prefer && ax < prefVD) { prefVD = ax; prefV = x; prefVO = oid }
    if (bdx === Infinity || ax < bdx - 1e-9) { bdx = ax; bx = x; box = oid }
  }
  const considerH = (y, oid) => {
    const [, ddy] = toPx(0, y - m.y)
    const ay = Math.abs(ddy)
    if (ay > tolPx) return
    if (oid === prefer && ay < prefHD) { prefHD = ay; prefH = y; prefHO = oid }
    if (bdy === Infinity || ay < bdy - 1e-9) { bdy = ay; by = y; boy = oid }
  }
  if (data.axes) {
    for (const r of data.axes.v || []) { if (!skip(r.oid)) considerV(r.x, r.oid) }
    for (const r of data.axes.h || []) { if (!skip(r.oid)) considerH(r.y, r.oid) }
  } else {
    const refs = []
    for (const c of data.pts) {
      if (skip(c.oid)) continue
      refs.push(c)
      if (refs.length >= MAX_AXIS_REFS) break
    }
    for (const r of refs) { considerV(r.x, r.oid); considerH(r.y, r.oid) }
  }
  // hysterese per as: prefer-lijn wint bij nagenoeg gelijke afstand
  if (prefV != null && prefVD <= bdx + 0.6) { bx = prefV; bdx = prefVD; box = prefVO }
  if (prefH != null && prefHD <= bdy + 0.6) { by = prefH; bdy = prefHD; boy = prefHO }
  if (bx != null || by != null) {
    const kind = bx != null && by != null ? 'axisXY' : bx != null ? 'axisX' : 'axisY'
    return {
      x: bx ?? m.x, y: by ?? m.y, kind, label: KIND_LABEL[kind],
      oidV: box, oidH: boy,
      guide: { v: bx, h: by },
    }
  }

  // --- pass 3: rasterpunten (gs: getal of {x,y} anisotroop) ---
  const gs = data.gs
  const gx = typeof gs === 'object' && gs ? gs.x : gs
  const gy = typeof gs === 'object' && gs ? gs.y : gs
  if (gx > 0 || gy > 0) {
    const g = {
      x: gx > 0 ? Math.round(m.x / gx) * gx : m.x,
      y: gy > 0 ? Math.round(m.y / gy) * gy : m.y,
      kind: 'grid',
    }
    if (px(g) <= tolPx) return { x: g.x, y: g.y, kind: 'grid', label: KIND_LABEL.grid }
  }

  // --- pass 4: hoekstappen (alleen met anker; 15° dekt 45°/90°) ---
  if (opts.anchor) {
    const a = opts.anchor
    const vx = m.x - a.x, vy = m.y - a.y
    const [pxv, pyv] = toPx(vx, vy)
    const rPx = Math.hypot(pxv, pyv)
    if (rPx > 4) {
      const ang = Math.atan2(vy, vx)
      const step = opts.angleStep ?? (15 * Math.PI / 180)
      const snapped = Math.round(ang / step) * step
      let diff = snapped - ang
      while (diff > Math.PI) diff -= 2 * Math.PI
      while (diff < -Math.PI) diff += 2 * Math.PI
      // tangentiale afwijking in px moet binnen tolerantie vallen
      if (Math.abs(diff) * rPx <= tolPx * 0.8) {
        const c = Math.cos(diff), s = Math.sin(diff)
        return {
          x: a.x + vx * c - vy * s,
          y: a.y + vx * s + vy * c,
          kind: 'angle', label: KIND_LABEL.angle,
        }
      }
    }
  }
  return null
}

export const KIND_LABEL = {
  point: 'punt', center: 'centrum', mid: 'midden', cross: 'snijpunt',
  corner: 'hoekpunt',
  axisX: 'verticaal', axisY: 'horizontaal', axisXY: 'h/v',
  grid: 'raster', angle: 'hoek',
}
