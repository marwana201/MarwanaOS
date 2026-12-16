// Declarative MarwanaMathAnimation runtime. No network, AI, eval or DOM.
export const ANIMATION_FORMAT = 'MarwanaMathAnimation'
export const ANIMATION_SCHEMA_VERSION = 1
import { normalizeParameters, clampParameter, resolveDynamicScene, applyDerivedParameters } from './animationDynamics.js'
export const ANIMATION_TYPES = new Set(['point', 'segment', 'line', 'circle', 'polygon', 'curve', 'slider', 'locus', 'label', 'formula', 'vector', 'area', 'axes', 'surface', 'solid', 'matrix', 'histogram', 'distribution', 'arrow', 'plane'])
export const ANIMATION_ACTIONS = new Set(['show', 'hide', 'create', 'remove', 'move', 'morph', 'set', 'highlight', 'unhighlight', 'camera'])
export const ANIMATION_INTERPOLATIONS = new Set(['linear', 'ease_in', 'ease_out', 'ease_in_out', 'step'])

const clone = (x) => JSON.parse(JSON.stringify(x))
const finite = (n) => typeof n === 'number' && Number.isFinite(n)

// Defensive runtime guard. Python remains authoritative for storage validation.
export function assertAnimationSpec (spec) {
  if (!spec || typeof spec !== 'object' || spec.format !== ANIMATION_FORMAT || spec.schema_version !== ANIMATION_SCHEMA_VERSION) throw new Error('Ongeldige MarwanaMathAnimation-specificatie')
  if (!Number.isInteger(spec.duration_ms) || spec.duration_ms <= 0 || !Array.isArray(spec.scene?.entities) || !Array.isArray(spec.timeline)) throw new Error('Ongeldige animatiestructuur')
  normalizeParameters(spec.scene.parameters || {})
  const ids = new Set()
  for (const entity of spec.scene.entities) {
    if (!entity || !ANIMATION_TYPES.has(entity.type) || typeof entity.id !== 'string' || ids.has(entity.id)) throw new Error('Onbekend of dubbel animatieobject')
    ids.add(entity.id)
  }
  let previous = 0
  for (const event of spec.timeline) {
    if (!event || !ANIMATION_ACTIONS.has(event.action) || !Number.isInteger(event.at_ms) || event.at_ms < previous || event.at_ms > spec.duration_ms) throw new Error('Ongeldig timeline-event')
    if (typeof event.target === 'string' && event.target.startsWith('@param:') && !(event.target.slice(7) in (spec.scene.parameters || {}))) throw new Error('Onbekende parameter')
    if (event.action !== 'camera' && !(typeof event.target === 'string' && event.target.startsWith('@param:')) && !ids.has(event.target)) throw new Error('Onbekend animatiedoel')
    if (event.interpolation && !ANIMATION_INTERPOLATIONS.has(event.interpolation)) throw new Error('Onbekende interpolatie')
    previous = event.at_ms
  }
  return spec
}

export function ease (kind, t) {
  t = Math.max(0, Math.min(1, t))
  if (kind === 'step') return t >= 1 ? 1 : 0
  if (kind === 'ease_in') return t * t
  if (kind === 'ease_out') return 1 - (1 - t) ** 2
  if (kind === 'ease_in_out') return t < .5 ? 2 * t * t : 1 - ((-2 * t + 2) ** 2) / 2
  return t
}

export function blend (before, after, t) {
  if (finite(before) && finite(after)) return before + (after - before) * t
  if (before && after && typeof before === 'object' && !Array.isArray(before) && !Array.isArray(after)) {
    const out = clone(before)
    for (const [key, value] of Object.entries(after)) out[key] = key in before ? blend(before[key], value, t) : clone(value)
    return out
  }
  return t >= 1 ? clone(after) : clone(before)
}

export class AnimationObjectRegistry {
  constructor () { this.adapters = new Map() }
  register (type, adapter = (x) => clone(x)) {
    if (!ANIMATION_TYPES.has(type) || this.adapters.has(type)) throw new Error(`Ongeldig of dubbel adaptertype: ${type}`)
    this.adapters.set(type, adapter)
  }
  normalize (entity) {
    const adapter = this.adapters.get(entity.type)
    if (!adapter) throw new Error(`Geen adapter voor ${entity.type}`)
    return adapter(clone(entity))
  }
}

export const defaultAnimationRegistry = new AnimationObjectRegistry()
for (const type of ANIMATION_TYPES) defaultAnimationRegistry.register(type)

export class AnimationRuntime {
  constructor (spec, registry = defaultAnimationRegistry) {
    this.spec = clone(assertAnimationSpec(spec)); this.registry = registry
    this.duration = spec.duration_ms; this.loop = !!spec.loop
    this.parameterDefinitions = clone(spec.scene.parameters || {})
    this.parameters = normalizeParameters(spec.scene.parameters || {})
    applyDerivedParameters(this.parameterDefinitions, this.parameters)
    this.initial = new Map(spec.scene.entities.map((e) => [e.id, registry.normalize(e)]))
  }
  normalizeTime (time) {
    if (!finite(time)) throw new Error('Tijd moet eindig zijn')
    const t = Math.max(0, Math.trunc(time)); return this.loop ? t % this.duration : Math.min(t, this.duration)
  }
  setParameter (name, value) { if (!this.parameters.has(name)) throw new Error(`Onbekende parameter: ${name}`); if (typeof this.parameterDefinitions[name]?.expr === 'string' && this.parameterDefinitions[name].expr.trim()) throw new Error(`Parameter ${name} is afgeleid en niet bewerkbaar`); this.parameters.set(name, clampParameter(this.parameterDefinitions[name], value)); applyDerivedParameters(this.parameterDefinitions, this.parameters); return this.parameters.get(name) }
  // WP-23D: volledige replay-reset — alle parameters (en de
  // daaruit afgeleide waarden) terug naar de spec-defaults.
  resetParameters () { this.parameters = normalizeParameters(this.parameterDefinitions); applyDerivedParameters(this.parameterDefinitions, this.parameters); return this.parameterValues() }
  parameterValues () { return Object.fromEntries(this.parameters) }
  stateAt (time) {
    const now = this.normalizeTime(time); const entities = new Map([...this.initial].map(([id, e]) => [id, clone(e)])); const camera = {}; const parameters = new Map(this.parameters)
    for (const event of this.spec.timeline) {
      if (event.at_ms > now) break
      if (typeof event.target === 'string' && event.target.startsWith('@param:')) { const name = event.target.slice(7); if (event.action === 'set' || event.action === 'morph') { const def = this.parameterDefinitions[name]; const rawTo = event.to?.value ?? event.to; const toV = rawTo === '@user' ? this.parameters.get(name) : clampParameter(def, rawTo); const dur = event.duration_ms || 0; const end = event.at_ms + dur; if (dur > 0 && now < end) { const from = parameters.has(name) ? parameters.get(name) : toV; const t = ease(event.interpolation || 'linear', (now - event.at_ms) / dur); parameters.set(name, clampParameter(def, from + (toV - from) * t)) } else parameters.set(name, toV) } continue }
      const target = event.action === 'camera' ? camera : entities.get(event.target)
      const end = event.at_ms + (event.duration_ms || 0)
      if (event.action === 'show' || event.action === 'create') target.visible = true
      else if (event.action === 'hide' || event.action === 'remove') target.visible = false
      else if (event.action === 'highlight') target.highlighted = true
      else if (event.action === 'unhighlight') target.highlighted = false
      else if (['move', 'morph', 'set', 'camera'].includes(event.action)) Object.assign(target, now >= end || end === event.at_ms ? clone(event.to || {}) : blend(target, event.to || {}, ease(event.interpolation || 'linear', (now - event.at_ms) / (end - event.at_ms))))
    }
    applyDerivedParameters(this.parameterDefinitions, parameters)
    return { time_ms: now, entities: resolveDynamicScene(entities, parameters), camera, parameters: Object.fromEntries(parameters) }
  }
}

export class AnimationPlayback {
  constructor (runtime, speed = 1) { this.runtime = runtime; this.position = 0; this.playing = false; this.setSpeed(speed); this._raf = 0; this._last = 0 }
  setSpeed (speed) { if (!finite(speed) || speed <= 0 || speed > 16) throw new Error('Snelheid moet tussen 0 en 16 liggen'); this.speed = speed }
  play () { this.playing = true }
  pause () { this.playing = false }
  stop () { this.pause(); this.position = 0 }
  seek (time) { this.position = this.runtime.normalizeTime(time); return this.state() }
  tick (elapsed) { if (this.playing) this.position = this.runtime.normalizeTime(this.position + elapsed * this.speed); return this.state() }
  state () { return this.runtime.stateAt(this.position) }
  startRAF (onFrame) { if (this._raf) return; this.play(); const frame = (now) => { if (!this._last) this._last = now; const state = this.tick(now - this._last); this._last = now; onFrame(state); if (this.playing) this._raf = requestAnimationFrame(frame); else this._raf = 0 }; this._raf = requestAnimationFrame(frame) }
  dispose () { if (this._raf) cancelAnimationFrame(this._raf); this._raf = 0; this._last = 0; this.pause() }
}
