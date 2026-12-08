// Math-configuratiemodel + defaults + pattern-samenwerking.
//
// Configuratie leeft in page.extensions.math — gescheiden van de
// Quickdraw-store. Oude documenten zonder extensions krijgen de defaults
// (coördinatenstelsel uit) via mathConfig().

import { patternInfo } from '../backgrounds.js'

export const MATH_VERSION = 1

export const MATH_DEFAULTS = {
  enabled: false,
  showGrid: true,
  showAxesX: true,
  showAxesY: true,
  // origin = paginapositie van wiskundige (0,0); scale = pagina-px per
  // wiskundige eenheid (altijd > 0); gridStep = wiskundige eenheden
  // tussen rasterlijnen
  origin: { x: 0, y: 0 },
  scale: { x: 48, y: 48 },
  gridStep: 1,
  snap: false, // B3: snapping staat standaard uit
  snapTolerance: 10, // 3C.9S1: snap-afstand in CSS-px (zoom-invariant)
  // as-maatvoering: alles 0/false = automatisch. Stap = label/tick-afstand
  // in wiskundige eenheden (0 → niceStep obv zoom); extent = aslengte in
  // wiskundige eenheden vanaf de origin (0 →hele viewport, meebewegend
  // met zoomen). positiveOnly tekent alleen de +helft van de assen.
  positiveOnly: false,
  axisStepX: 0, axisStepY: 0,
  axisExtentX: 0, axisExtentY: 0,
}

const num = (v, d) => (Number.isFinite(v) ? v : d)

// Gecombineerde, gevalideerde config voor een pagina.
// Opslag: page.extensions.math.cfg (v2). Legacy v1-plaatste de
// configuratie direct op extensions.math — die wordt nog gelezen.
// objects/history leven als siblings van cfg en worden nooit aangeraakt.
export function mathConfig(page) {
  const bag = page?.extensions?.math
  const m = bag?.cfg || bag || {}
  const d = MATH_DEFAULTS
  return {
    enabled: !!m.enabled,
    showGrid: m.showGrid !== false,
    showAxesX: m.showAxesX !== false,
    showAxesY: m.showAxesY !== false,
    origin: {
      x: num(m.origin?.x, d.origin.x),
      y: num(m.origin?.y, d.origin.y),
    },
    scale: {
      x: Math.max(1, num(m.scale?.x, d.scale.x)),
      y: Math.max(1, num(m.scale?.y, d.scale.y)),
    },
    gridStep: Math.max(0.001, num(m.gridStep, d.gridStep)),
    snap: !!m.snap,
    snapTolerance: Math.min(32, Math.max(4, num(m.snapTolerance, d.snapTolerance))),
    positiveOnly: !!m.positiveOnly,
    axisStepX: Math.max(0, num(m.axisStepX, 0)),
    axisStepY: Math.max(0, num(m.axisStepY, 0)),
    axisExtentX: Math.max(0, num(m.axisExtentX, 0)),
    axisExtentY: Math.max(0, num(m.axisExtentY, 0)),
  }
}

// Legt een (partiële) config vast op de pagina;(CONFIG levjt in .cfg,
// objects/history blijven onaangeroerd).
export function setMathConfig(page, patch) {
  const ext = page.extensions || (page.extensions = {})
  const bag = ext.math && typeof ext.math === 'object' ? ext.math : (ext.math = {})
  const cur = mathConfig(page)
  const next = {
    enabled: patch.enabled ?? cur.enabled,
    showGrid: patch.showGrid ?? cur.showGrid,
    showAxesX: patch.showAxesX ?? cur.showAxesX,
    showAxesY: patch.showAxesY ?? cur.showAxesY,
    origin: { ...cur.origin, ...(patch.origin || {}) },
    scale: { ...cur.scale, ...(patch.scale || {}) },
    gridStep: patch.gridStep ?? cur.gridStep,
    snap: patch.snap ?? cur.snap,
    snapTolerance: patch.snapTolerance ?? cur.snapTolerance,
    positiveOnly: patch.positiveOnly ?? cur.positiveOnly,
    axisStepX: patch.axisStepX ?? cur.axisStepX,
    axisStepY: patch.axisStepY ?? cur.axisStepY,
    axisExtentX: patch.axisExtentX ?? cur.axisExtentX,
    axisExtentY: patch.axisExtentY ?? cur.axisExtentY,
  }
  // opschonen: scale/gridStep valideren
  next.scale.x = Math.max(1, num(next.scale.x, 48))
  next.scale.y = Math.max(1, num(next.scale.y, 48))
  next.gridStep = Math.max(0.001, num(next.gridStep, 1))
  next.snapTolerance = Math.min(32, Math.max(4, num(next.snapTolerance, 10)))
  next.axisStepX = Math.max(0, num(next.axisStepX, 0))
  next.axisStepY = Math.max(0, num(next.axisStepY, 0))
  next.axisExtentX = Math.max(0, num(next.axisExtentX, 0))
  next.axisExtentY = Math.max(0, num(next.axisExtentY, 0))
  bag.cfg = { v: MATH_VERSION, ...next }
  return bag.cfg
}

// Welke achtergrondpatronen botsen met een actief coördinatenstelsel?
// grid-achtige patronen worden underdrukt als het math-raster aanstaat;
// assen-achtige patronen als math-assen aanstaan. De uitkomende patronen
// worden in main/thumbnails/export als 'blank' behandeld.
export function patternConflicts(patternId, cfg) {
  if (!cfg?.enabled) return false
  const kind = patternInfo(patternId || 'blank').kind
  if (cfg.showGrid && ['grid', 'dots', 'iso'].includes(kind)) return true
  if ((cfg.showAxesX || cfg.showAxesY) && ['axes', 'axes-num', 'numline'].includes(kind)) return true
  return false
}
