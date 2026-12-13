// First-class, serializable Whiteboard math object for MarwanaMathAnimation.
import { newId } from '../../../quickdraw/packages/core/src/index.js'
import { AnimationRuntime, AnimationPlayback, assertAnimationSpec } from './animationRuntime.js'
import { CanvasAnimationRenderer } from './animationRenderer.js'
import { mathToPage } from './transform.js'

const sessions = new Map()
export function createAnimationObject (spec, { x = 0, y = 0, width = 8, height = 5, scale = 1, rotation = 0 } = {}) {
  assertAnimationSpec(spec)
  if (![x, y, width, height, scale, rotation].every(Number.isFinite) || width <= 0 || height <= 0 || scale <= 0) throw new Error('Ongeldige animatie-afmetingen')
  return { id: 'm' + newId().slice(1), type: 'animation', visible: true, locked: false, color: null,
    label: '', pts: [{ x, y }], props: { v: 1, spec: JSON.parse(JSON.stringify(spec)), width, height, scale, rotation, speed: 1, position_ms: 0 } }
}
export function animationBounds (o) { const p = o?.pts?.[0]; const q = o?.props; if (!p || !q) return null; const w = q.width * q.scale, h = q.height * q.scale; return { x0: p.x - w / 2, y0: p.y - h / 2, x1: p.x + w / 2, y1: p.y + h / 2 } }
function session (o) { let s = sessions.get(o.id); if (!s) { s = new AnimationPlayback(new AnimationRuntime(o.props.spec), o.props.speed || 1); s.seek(o.props.position_ms || 0); sessions.set(o.id, s) } return s }
export function playAnimationObject (o) { const s = session(o); s.setSpeed(o.props.speed || 1); s.play(); return s }
export function pauseAnimationObject (o) { const s = session(o); s.pause(); o.props.position_ms = s.position; return s }
export function stopAnimationObject (o) { const s = session(o); s.stop(); o.props.position_ms = 0; return s }
export function seekAnimationObject (o, time) { const s = session(o); const state = s.seek(time); o.props.position_ms = s.position; return state }
export function tickAnimationObject (o, elapsed) { const s = session(o); const state = s.tick(elapsed); o.props.position_ms = s.position; return state }
export function animationPlaying (o) { return !!sessions.get(o?.id)?.playing }
export function hasPlayingAnimationObjects (objects = []) { return objects.some((o) => o?.type === 'animation' && sessions.get(o.id)?.playing) }
export function tickAnimationObjects (objects = [], elapsed) { for (const o of objects) if (o?.type === 'animation' && sessions.get(o.id)?.playing) tickAnimationObject(o, elapsed) }
export function disposeAnimationObject (id) { const s = sessions.get(id); if (s) s.dispose(); sessions.delete(id) }
export function disposeAnimationObjects (objects = []) { for (const o of objects) if (o?.type === 'animation') disposeAnimationObject(o.id) }
export function pruneAnimationSessions (objects = []) { const live = new Set(objects.filter((o) => o?.type === 'animation').map((o) => o.id)); for (const id of sessions.keys()) if (!live.has(id)) disposeAnimationObject(id) }
export function renderAnimationObject (ctx, cam, dpr, cfg, o) {
  try {
    const state = session(o).state(); const anchor = o.pts?.[0] || { x: 0, y: 0 }; const factor = o.props.scale || 1
    const move = (p) => ({ x: anchor.x + p.x * factor, y: anchor.y + p.y * factor })
    const entities = new Map([...state.entities].map(([id, raw]) => {
      const e = JSON.parse(JSON.stringify(raw)); if (e.position) e.position = move(e.position); if (Array.isArray(e.points)) e.points = e.points.map(move); if (Number.isFinite(e.radius)) e.radius *= factor; return [id, e]
    }))
    const b = animationBounds(o); const z = cam.z * dpr
    if (b && cfg) { const a = mathToPage(b.x0, b.y0, cfg), c = mathToPage(b.x1, b.y1, cfg); ctx.save(); ctx.beginPath(); ctx.rect((Math.min(a.x, c.x) + cam.x) * z, (Math.min(a.y, c.y) + cam.y) * z, Math.abs(c.x - a.x) * z, Math.abs(c.y - a.y) * z); ctx.clip() }
    new CanvasAnimationRenderer().render(ctx, { ...state, entities }, { cam, dpr, cfg }); if (b && cfg) ctx.restore()
  } catch (e) { console.warn('Animation object skipped:', e?.message || e) }
}
