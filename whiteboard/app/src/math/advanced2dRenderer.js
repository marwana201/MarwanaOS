// Specialized declarative 2D math adapters. Input is data-only and expressions
// use the existing whitelist parser; no eval/new Function is used here.
import { parseExpr } from './expr.js'

const fin = (n) => typeof n === 'number' && Number.isFinite(n)
const point = (p, h) => h.screen(p)
const range = (d, fallback) => Array.isArray(d) && d.length === 2 && d.every(fin) && d[0] < d[1] ? d : fallback
function line (ctx, pts, close = false) { if (!pts.length) return; ctx.beginPath(); ctx.moveTo(pts[0].x, pts[0].y); for (const p of pts.slice(1)) ctx.lineTo(p.x, p.y); if (close) ctx.closePath() }
function graphRuns (expr, domain, samples = 240) {
  let f; try { f = parseExpr(expr).f } catch { return [] }
  const [a, b] = domain; const runs = []; let run = null; let previous = null
  for (let i = 0; i <= samples; i++) {
    const x = a + (b - a) * i / samples; const y = f(x)
    // Split discontinuities and asymptotic jumps: never join across a pole.
    if (!fin(y) || (previous && Math.abs(y - previous.y) > Math.max(50, Math.abs(y) * .75))) { run = null; previous = null; continue }
    if (!run) { run = []; runs.push(run) }; run.push({ x, y }); previous = { x, y }
  }
  return runs
}
function parametricRuns (xExpr, yExpr, domain, samples = 240) {
  let fx, fy; try { fx = parseExpr(xExpr).f; fy = parseExpr(yExpr).f } catch { return [] }
  const [a, b] = domain; const run = []
  for (let i = 0; i <= samples; i++) { const t = a + (b - a) * i / samples; const x = fx(t), y = fy(t); if (fin(x) && fin(y)) run.push({ x, y }) }
  return run.length > 1 ? [run] : []
}
function drawArrow (ctx, a, b, dpr) { ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke(); const v = Math.atan2(b.y - a.y, b.x - a.x); const l = 8 * dpr; ctx.beginPath(); ctx.moveTo(b.x, b.y); ctx.lineTo(b.x - l * Math.cos(v - .45), b.y - l * Math.sin(v - .45)); ctx.moveTo(b.x, b.y); ctx.lineTo(b.x - l * Math.cos(v + .45), b.y - l * Math.sin(v + .45)); ctx.stroke() }

export function renderAdvanced2D (ctx, e, h) {
  const data = e.data || {}; const dpr = h.dpr; const pts = (e.points || (e.position ? [e.position] : [])).map((p) => point(p, h))
  if (e.type === 'curve' && typeof e.expression === 'string') {
    const domain = range(data.domain, [-10, 10]); const runs = typeof data.x_expression === 'string' ? parametricRuns(data.x_expression, e.expression, domain, Math.min(800, Math.max(40, data.samples || 240))) : graphRuns(e.expression, domain, Math.min(800, Math.max(40, data.samples || 240)))
    for (const run of runs) { line(ctx, run.map((p) => point(p, h))); ctx.stroke() }
    if (data.tangent && fin(data.tangent.x)) { let f; try { f = parseExpr(e.expression).f } catch {} if (f) { const x = data.tangent.x, eps = 1e-4 * Math.max(1, Math.abs(x)), y = f(x), slope = (f(x + eps) - f(x - eps)) / (2 * eps); if (fin(y) && fin(slope)) { const r = data.tangent.span || 2; const a = point({ x: x - r, y: y - slope * r }, h); const b = point({ x: x + r, y: y + slope * r }, h); ctx.save(); ctx.globalAlpha = .7; drawArrow(ctx, a, b, dpr); ctx.restore() } } }
    if (data.integral && fin(data.integral.from) && fin(data.integral.to)) { const [lo, hi] = [data.integral.from, data.integral.to].sort((a, b) => a - b); const samples = 80; let f; try { f = parseExpr(e.expression).f } catch {} if (f) { const area = [{ x: lo, y: 0 }]; for (let i = 0; i <= samples; i++) { const x = lo + (hi - lo) * i / samples; const y = f(x); if (!fin(y)) return true; area.push({ x, y }) } area.push({ x: hi, y: 0 }); ctx.save(); ctx.globalAlpha = .18; line(ctx, area.map((p) => point(p, h)), true); ctx.fill(); ctx.restore() } }
    return true
  }
  if (e.type === 'vector' || e.type === 'arrow') { if (pts.length >= 2) drawArrow(ctx, pts[0], pts[1], dpr); return true }
  if (e.type === 'matrix' && Array.isArray(data.values)) { const p = pts[0] || { x: 16, y: 24 }; const rows = data.values.slice(0, 12); const cell = 24 * dpr; ctx.font = `${14 * dpr}px system-ui`; ctx.textAlign = 'center'; rows.forEach((row, r) => (row || []).slice(0, 12).forEach((v, c) => ctx.fillText(String(v), p.x + (c + .5) * cell, p.y + (r + 1) * cell))); ctx.strokeRect(p.x, p.y + 4 * dpr, Math.max(1, ...rows.map((r) => r?.length || 0)) * cell, rows.length * cell + 6 * dpr); ctx.textAlign = 'start'; return true }
  if (e.type === 'histogram' && Array.isArray(data.bins)) { const p = pts[0] || { x: 16, y: 180 }; const values = data.bins.slice(0, 80).map(Number).filter(fin); const max = Math.max(1, ...values); const w = (data.width || 6) * 24 * dpr / Math.max(1, values.length); values.forEach((v, i) => { const hgt = (data.height || 3) * 24 * dpr * v / max; ctx.fillRect(p.x + i * w, p.y - hgt, Math.max(1, w - dpr), hgt) }); return true }
  if (e.type === 'distribution' && data.kind === 'normal') { const mean = fin(data.mean) ? data.mean : 0; const sd = fin(data.sd) && data.sd > 0 ? data.sd : 1; const runs = []; for (let i = 0; i <= 180; i++) { const x = mean - 4 * sd + 8 * sd * i / 180; const y = Math.exp(-.5 * ((x - mean) / sd) ** 2) / (sd * Math.sqrt(2 * Math.PI)); runs.push(point({ x, y }, h)) } line(ctx, runs); ctx.stroke(); return true }
  if ((e.type === 'area' || e.type === 'surface' || e.type === 'locus') && Array.isArray(data.trace) && data.trace.length >= 2) { line(ctx, data.trace.map((p) => point(p, h)), e.type !== 'locus'); if (e.type !== 'locus') { ctx.save(); ctx.globalAlpha = .16; ctx.fill(); ctx.restore() } ctx.stroke(); return true }
  if (e.type === 'axes') { const p = e.position || { x: 0, y: 0 }; const l = (data.length || 3); drawArrow(ctx, point({ x: p.x - l, y: p.y }, h), point({ x: p.x + l, y: p.y }, h), dpr); drawArrow(ctx, point({ x: p.x, y: p.y - l }, h), point({ x: p.x, y: p.y + l }, h), dpr); return true }
  return false
}
