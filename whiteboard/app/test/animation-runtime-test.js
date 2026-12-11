import { AnimationRuntime, AnimationPlayback, ANIMATION_FORMAT } from '../src/math/animationRuntime.js'
import { CanvasAnimationRenderer } from '../src/math/animationRenderer.js'

const spec = { format: ANIMATION_FORMAT, schema_version: 1, id: 'conformance', title_key: 'x', duration_ms: 1000, loop: false, scene: { entities: [{ id: 'p', type: 'point', position: { x: 0, y: 0 } }, { id: 'm', type: 'matrix', data: { values: [[1, 2], [3, 4]] } }] }, timeline: [{ at_ms: 100, action: 'move', target: 'p', duration_ms: 400, to: { position: { x: 10, y: 4 } } }], math: {}, provenance: { source: 'manual' } }
const runtime = new AnimationRuntime(spec)
const state = runtime.stateAt(300)
if (state.entities.get('p').position.x !== 5 || state.entities.get('m').data.values[1][1] !== 4) throw new Error('timeline/render state failed')
const player = new AnimationPlayback(runtime, 2); player.play(); player.tick(150); if (player.state().entities.get('p').position.x !== 5) throw new Error('playback failed'); player.dispose()
const calls = []; const ctx = new Proxy({ save () {}, restore () {}, beginPath () {}, arc () {}, fill () {}, stroke () {}, moveTo () {}, lineTo () {}, closePath () {}, fillText () {} }, { set (target, key, value) { calls.push(key); target[key] = value; return true } })
const entities = new Map(['point', 'segment', 'line', 'circle', 'polygon', 'curve', 'label', 'formula', 'vector', 'area', 'axes', 'surface', 'solid', 'matrix', 'histogram', 'distribution', 'arrow', 'plane'].map((type, i) => [type, { id: type, type, visible: true, position: { x: i, y: 0 }, points: [{ x: i, y: 0 }, { x: i + 1, y: 1 }, { x: i + 2, y: 0 }], radius: 1, text: type }]))
new CanvasAnimationRenderer().render(ctx, { time_ms: 0, entities, camera: {} })
if (!calls.includes('strokeStyle') || !calls.includes('fillStyle')) throw new Error('canvas adapter failed')
console.log('animation-runtime: passed')
