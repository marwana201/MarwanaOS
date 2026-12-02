// Functie-grafiek helpers (B4): offset-Anker, evaluatie, hitsampling,
// numerieke analyse (nulpunten, as-snĳpunten).
//
// Grafiek-semantiek: y = fn(x - ox) + oy, waarbij (ox, oy) = pts[0]
// (het Anker; legacy-objecten zonder pts → offset 0). Renderer,
// hit-test en analyse gebruiken ALTIJD compileFunc() — één bron.
//
// Analyse-resultaten zijn NUMERIEKE benaderingen (sign-change-scan +
// bisectie). Nooit als exacte algebraïsche oplossingen presenteren.

import { parseExpr } from './expr.js'

// Compileer de grafiek van een function-object.
// Retourneert {f, ox, oy, y(x)} of null bij ongeldige expressie.
export function compileFunc(o) {
  if (!o || o.type !== 'function') return null
  let f
  try { f = parseExpr(o.props?.expr || 'x').f } catch { return null }
  const ox = Number.isFinite(o.pts?.[0]?.x) ? o.pts[0].x : 0
  const oy = Number.isFinite(o.pts?.[0]?.y) ? o.pts[0].y : 0
  return { f, ox, oy, y: (x) => f(x - ox) + oy }
}

// De grafiekwaarde op math-x (of null bij niet-eindig/ongeldig)
export function funcY(c, x) {
  if (!c) return null
  const y = c.y(x)
  return Number.isFinite(y) ? y : null
}

// ---------- hitsampling ----------
// Genereert polylijnen over [x0,x1]: array van runs; elke run is een
// array van {x,y} met eindige y-waarden, gebroken bij niet-eindige y
// (asymptoten). Vergelijkbaar met de renderer-sampling.
export function funcRuns(c, x0, x1, n = 240) {
  const runs = []
  let run = null
  for (let i = 0; i <= n; i++) {
    const x = x0 + (x1 - x0) * (i / n)
    const y = c.y(x)
    if (!Number.isFinite(y)) { run = null; continue }
    if (!run) { run = []; runs.push(run) }
    run.push({ x, y })
  }
  return runs
}

// ---------- numerieke analyse ----------

// Nulpunten van y=fn(x-ox)+oy op [x0,x1]: sign-change-scan met
// bisectie-verfijning. Retourneert [{x, y}] — benaderingen (≈).
// Detecteert géén rakende nulpunten (z-even multipliciteit); die zijn
// numeriek quasi-onvindbaar zonderAdaptive mesh — gedocumenteerde
// beperking. Cap: maxRoots.
export function funcRoots(c, x0, x1, n = 480, maxRoots = 24) {
  if (!c) return []
  const roots = []
  const g = (x) => c.y(x)
  let px = x0, py = g(px)
  const pushRoot = (a, b, fa, fb) => {
    // bisectie tot |b-a| < 1e-7 * scale of 60 iteraties
    let lo = a, hi = b, flo = fa
    for (let i = 0; i < 60; i++) {
      const mid = (lo + hi) / 2, fm = g(mid)
      if (!Number.isFinite(fm)) { lo = mid; continue }
      if (fm === 0) { lo = hi = mid; break }
      if ((flo < 0) === (fm < 0)) { lo = mid; flo = fm } else hi = mid
      if (Math.abs(hi - lo) < 1e-9) break
    }
    const rx = (lo + hi) / 2
    roots.push({ x: rx, y: g(rx) })
  }
  for (let i = 1; i <= n && roots.length < maxRoots; i++) {
    const x = x0 + (x1 - x0) * (i / n)
    const y = g(x)
    const finP = Number.isFinite(py), finY = Number.isFinite(y)
    if (finP && finY) {
      if (py === 0) roots.push({ x: px, y: py })
      else if (py * y < 0) pushRoot(px, x, py, y)
    }
    px = x; py = y
  }
  if (Number.isFinite(py) && py === 0 && roots.length < maxRoots) roots.push({ x: px, y: py })
  // dubbelen consolideren (sign-change + exact-hit kunnen samenvallen)
  const out = []
  for (const r of roots) {
    if (!out.some((q) => Math.abs(q.x - r.x) < 1e-6)) out.push(r)
  }
  return out
}

// Snĳpunt met de y-as (x=0): exacte functiewaarde — numeriek,
// maar géén benadering: de parser-eval is deterministisch.
export function funcYAxisHit(c) {
  if (!c) return null
  const y = c.y(0)
  return Number.isFinite(y) ? { x: 0, y } : null
}
