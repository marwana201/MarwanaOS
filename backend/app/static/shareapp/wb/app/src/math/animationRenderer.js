// Canvas adapter for AnimationRuntime states. Uses math coordinates when cfg exists.
import { mathToPage } from './transform.js'
import { renderAdvanced2D } from './advanced2dRenderer.js'

const color = (e) => e.style?.color || (e.highlighted ? '#60a5fa' : '#dbeafe')
const pos = (p, cfg) => cfg ? mathToPage(p.x, p.y, cfg) : p
export class CanvasAnimationRenderer {
  render (ctx, state, { cam = { x: 0, y: 0, z: 1 }, dpr = 1, cfg = null } = {}) {
    const z = cam.z * dpr; const screen = (p) => { const q = pos(p, cfg); return { x: (q.x + cam.x) * z, y: (q.y + cam.y) * z } }
    ctx.save(); ctx.lineCap = 'round'; ctx.lineJoin = 'round'
    for (const e of state.entities.values()) {
      if (e.visible === false) continue
      const c = color(e); ctx.strokeStyle = c; ctx.fillStyle = c; ctx.lineWidth = (e.style?.lineWidth || 2) * dpr
      const pts = (e.points || (e.position ? [e.position] : [])).map((p) => screen(p))
      if (renderAdvanced2D(ctx, e, { dpr, screen })) continue
      if (e.type === 'point' && pts[0]) { ctx.beginPath(); ctx.arc(pts[0].x, pts[0].y, 4 * dpr, 0, Math.PI * 2); ctx.fill() }
      else if (['segment', 'line', 'vector', 'arrow'].includes(e.type) && pts.length >= 2) { ctx.beginPath(); ctx.moveTo(pts[0].x, pts[0].y); ctx.lineTo(pts[1].x, pts[1].y); ctx.stroke() }
      else if (e.type === 'circle' && pts[0] && finite(e.radius)) { ctx.beginPath(); ctx.arc(pts[0].x, pts[0].y, e.radius * z, 0, Math.PI * 2); ctx.stroke() }
      else if (['polygon', 'area', 'surface', 'plane'].includes(e.type) && pts.length >= 3) { ctx.beginPath(); ctx.moveTo(pts[0].x, pts[0].y); for (const p of pts.slice(1)) ctx.lineTo(p.x, p.y); ctx.closePath(); ctx.globalAlpha = .18; ctx.fill(); ctx.globalAlpha = 1; ctx.stroke() }
      else if (['label', 'formula', 'matrix'].includes(e.type) && (e.text || e.text_key || e.expression)) { const p = pts[0] || { x: 12, y: 20 }; ctx.font = `${14 * dpr}px system-ui`; ctx.fillText(e.text || e.text_key || e.expression, p.x, p.y) }
      else if (['curve', 'histogram', 'distribution', 'solid', 'axes'].includes(e.type)) { const p = pts[0] || { x: 12, y: 20 }; ctx.font = `${12 * dpr}px system-ui`; ctx.fillText(e.expression || e.type, p.x, p.y) }
    }
    ctx.restore()
  }
}
const finite = (n) => typeof n === 'number' && Number.isFinite(n)
