// Wiskundige transformaties: cartesiëkai ↔ paginacoördinaten.
//
// paginacoördinaten = Quickdraw-page-eenheden (oneindig canvas).
// wiskundekoördinaten = cartesiëkai met y omhoog.
//
//   mathToPage(mx, my) = { x: origin.x + mx * scale.x,
//                          y: origin.y - my * scale.y }
//   pageToMath(px, py) = { x: (px - origin.x) / scale.x,
//                          y: (origin.y - py) / scale.y }
//
// De Quickdraw-camera ($(pagina + cam) * zoom) wordt NIET hierIngemixt:
// objecten leven in paginacoördinaten en de camera werkt er bovenop,
// dus zoomen/pannen verschuift niets — precies zoals bij gewone shapes.

export function mathToPage(mx, my, cfg) {
  const o = cfg.origin, s = cfg.scale
  return { x: o.x + mx * s.x, y: o.y - my * s.y }
}

export function pageToMath(px, py, cfg) {
  const o = cfg.origin, s = cfg.scale
  return { x: (px - o.x) / s.x, y: (o.y - py) / s.y }
}

// Math-bounds van een viewport-rechthoek in paginacoördinaten
// (gebruikt om te bepalen welke rasterlijnen/labels zichtbaar zijn).
export function mathViewportBounds(pMinX, pMinY, pMaxX, pMaxY, cfg) {
  const a = pageToMath(pMinX, pMaxY, cfg) // linker-onder + rechter-boven
  const b = pageToMath(pMaxX, pMinY, cfg)
  return {
    minX: Math.min(a.x, b.x), maxX: Math.max(a.x, b.x),
    minY: Math.min(a.y, b.y), maxY: Math.max(a.y, b.y),
  }
}

// Kleinste "nette" stap >= needed uit de 1-2-5-reeks (1,2,5,10,20,50,…)
export function niceStep(needed) {
  if (!(needed > 0)) return 1
  const pow = Math.pow(10, Math.floor(Math.log10(needed)))
  const f = needed / pow
  const nf = f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10
  return nf * pow
}
