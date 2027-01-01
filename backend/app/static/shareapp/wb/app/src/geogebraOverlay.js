// GeoGebra-overlay voor de read-only share-viewer (WP-SHARE-*).
//
// Kopie van renderGeoOverlay uit whiteboard/app/src/geogebra.js —
// puur canvas-tekening (titel + badge), zonder editor-/host-afhankelijkheden.
// De preview zelf is een gewoon image-shape dat Quickdraw al rendert;
// deze overlay voegt alleen de didactische markering toe.

// items: [{ entry, shape }] — entry extensions.geogebra.objects,
// shape is het bijbehorende QD-image-shape-record (x/y/props.w/h).
export function renderGeoOverlay(ctx, cam, W, H, dpr, items) {
  if (!Array.isArray(items) || !items.length || !(cam.z > 0)) return
  const z = cam.z * dpr
  const devX = (p) => (p + cam.x) * z
  const devY = (p) => (p + cam.y) * z
  ctx.save()
  for (const { entry, shape } of items) {
    if (!shape) continue
    const x = devX(shape.x), y = devY(shape.y)
    const w = shape.props.w * z, h = shape.props.h * z
    if (x + w < 0 || y + h < 0 || x > W || y > H) continue
    // titel onder het object
    const label = entry.title || entry.name || ''
    if (label) {
      ctx.font = `${Math.max(10, 11 * dpr)}px "Segoe UI", sans-serif`
      ctx.fillStyle = 'rgba(46,42,59,0.55)'
      ctx.fillText(label, x, y + h + 14 * dpr)
    }
    // badge linksonder: ∠ GeoGebra / missing-waarschuwing
    const badge = entry.missing ? '∠ !' : '∠ GeoGebra'
    ctx.font = `600 ${Math.max(9, 10 * dpr)}px "Segoe UI", sans-serif`
    const bw = ctx.measureText(badge).width + 12 * dpr
    const bh = 16 * dpr
    const bx = x + 4 * dpr, by = y + h - bh - 4 * dpr
    ctx.fillStyle = entry.missing ? 'rgba(190,60,60,0.88)' : 'rgba(105,82,200,0.82)'
    ctx.beginPath()
    ctx.roundRect(bx, by, bw, bh, 4 * dpr)
    ctx.fill()
    ctx.fillStyle = '#fff'
    ctx.fillText(badge, bx + 6 * dpr, by + bh - 4 * dpr)
    if (entry.missing) {
      // damaged/missing: diagonal + waaslaag
      ctx.fillStyle = 'rgba(255,255,255,0.45)'
      ctx.fillRect(x, y, w, h)
      ctx.strokeStyle = 'rgba(190,60,60,0.7)'
      ctx.lineWidth = Math.max(1, 1.5 * dpr)
      ctx.setLineDash([5 * dpr, 4 * dpr])
      ctx.strokeRect(x + 1, y + 1, w - 2, h - 2)
      ctx.setLineDash([])
    }
  }
  ctx.restore()
}
