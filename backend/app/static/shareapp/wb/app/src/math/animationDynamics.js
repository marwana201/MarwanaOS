// Declarative parameter/dependency resolver for 2D animation scenes.
import { parseExpr } from './expr.js'
const fin = (n) => typeof n === 'number' && Number.isFinite(n)
const clone = (x) => JSON.parse(JSON.stringify(x))
export function normalizeParameters (raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw) || Object.keys(raw).length > 64) throw new Error('Ongeldige parameters')
  const out = new Map()
  for (const [name, d] of Object.entries(raw)) { if (!d || ![d.min, d.max, d.value].every(fin) || d.min > d.max || d.value < d.min || d.value > d.max || !fin(d.step ?? 0) || (d.step ?? 0) < 0) throw new Error(`Ongeldige parameter: ${name}`); out.set(name, d.value) }
  return out
}
export function clampParameter (definition, value) { if (!fin(value)) throw new Error('Parameterwaarde moet eindig zijn'); const v = Math.max(definition.min, Math.min(definition.max, value)); const snapped = definition.step > 0 ? definition.min + Math.round((v - definition.min) / definition.step) * definition.step : v; return Math.round(snapped * 1e6) / 1e6 }
// --- parameter-binding syntax -------------------------------------
// "{a}" / "{-a}" / "{a+b}" als volledige string is een numerieke
// binding: parameter-namen worden gesubstitueerd en de expressie
// veilig geevalueerd. "a = {a}" is tekst-interpolatie.
const WHOLE_BINDING = /^\{([^{}]{1,200})\}$/
export function evalBindingExpr (src, params) {
  const names = [...params.keys()].sort((x, y) => y.length - x.length)
  let s = src
  for (const n of names) s = s.replace(new RegExp(`\\b${n}\\b`, 'g'), String(params.get(n)))
  try { const v = parseExpr(s).f(0); return fin(v) ? v : undefined } catch { return undefined }
}
// Herbereken afgeleide parameters (definities met "expr") net zo
// lang tot de waarden stabiliseren (max 4 passes voor ketens).
export function applyDerivedParameters (definitions, params) {
  for (let pass = 0; pass < 4; pass++) {
    let changed = false
    for (const [name, d] of Object.entries(definitions || {})) {
      if (typeof d?.expr !== 'string' || !d.expr.trim()) continue
      const v = evalBindingExpr(d.expr, params)
      if (v === undefined) continue
      const next = clampParameter(d, Math.round(v * 100) / 100)
      if (params.get(name) !== next) { params.set(name, next); changed = true }
    }
    if (!changed) break
  }
}
export function dependencyOrder (entities) {
  const byId = new Map(entities); const visiting = new Set(); const done = new Set(); const order = []
  const visit = (id) => { if (done.has(id)) return; if (visiting.has(id)) throw new Error(`Circulaire afhankelijkheid: ${id}`); visiting.add(id); const e = byId.get(id); const d = e?.data || {}; const refs = [...(d.depends_on || []), ...(d.point_refs || []), d.follow?.target].filter(Boolean); for (const ref of refs) { if (!byId.has(ref)) throw new Error(`Onbekende afhankelijkheid: ${ref}`); visit(ref) } visiting.delete(id); done.add(id); order.push(id) }
  for (const id of byId.keys()) visit(id); return order
}
function bind (value, params) { if (typeof value === 'string') { const whole = WHOLE_BINDING.exec(value); if (whole) { const v = evalBindingExpr(whole[1], params); if (v !== undefined) return v } return value.replace(/\{([A-Za-z][A-Za-z0-9_]*)\}/g, (_, n) => String(params.get(n) ?? `{${n}}`)) } if (Array.isArray(value)) return value.map((x) => bind(x, params)); if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, bind(v, params)])); return value }
function curvePoint (curve, t) { try { const expr = bind(curve.expression, curve._params); const f = parseExpr(expr).f; return { x: t, y: f(t) } } catch { return null } }
export function resolveDynamicScene (entities, parameters) {
  const out = new Map([...entities].map(([id, e]) => [id, bind(clone(e), parameters)])); for (const e of out.values()) e._params = parameters
  for (const id of dependencyOrder(out)) { const e = out.get(id); const d = e.data || {}; if (Array.isArray(d.point_refs)) { const refs = d.point_refs.map((x) => out.get(x)?.position).filter(Boolean); if (refs.length) e.points = refs.map(clone) }
    if (d.follow?.kind === 'curve') { const curve = out.get(d.follow.target); const value = fin(d.follow.value) ? d.follow.value : parameters.get(d.follow.parameter); const p = curve && fin(value) ? curvePoint(curve, value) : null; if (p && fin(p.y)) e.position = p }
    if ((e.type === 'locus' || d.trace?.target) && (d.target || d.trace?.target) && Array.isArray(d.range || d.trace?.range)) { const target = out.get(d.target || d.trace.target); const [a, b] = d.range || d.trace.range; const n = Math.min(240, Math.max(2, d.samples || d.trace.samples || 80)); if (target?.data?.follow?.kind === 'curve' && fin(a) && fin(b)) { const curve = out.get(target.data.follow.target); const points = []; for (let i = 0; i <= n; i++) { const p = curve && curvePoint(curve, a + (b - a) * i / n); if (p && fin(p.y)) points.push(p) } e.data = { ...d, trace: points } } }
    delete e._params }
  return out
}
