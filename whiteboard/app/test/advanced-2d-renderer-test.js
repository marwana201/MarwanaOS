import { CanvasAnimationRenderer } from '../src/math/animationRenderer.js'
const calls = []; const ctx = new Proxy({ save () {}, restore () {}, beginPath () {}, arc () {}, fill () {}, stroke () {}, moveTo () {}, lineTo () {}, closePath () {}, fillText () {}, fillRect () {}, strokeRect () {}, rect () {}, clip () {} }, { set (o, k, v) { calls.push(k); o[k] = v; return true } })
const data = new Map([
 ['curve', { id: 'curve', type: 'curve', expression: '1/x', data: { domain: [-4, 4], tangent: { x: 2 }, integral: { from: 1, to: 3 } } }],
 ['param', { id: 'param', type: 'curve', expression: 'sin(x)', data: { x_expression: 'cos(x)', domain: [0, 6.28] } }],
 ['hist', { id: 'hist', type: 'histogram', position: { x: 0, y: 4 }, data: { bins: [2, 5, 3] } }],
 ['matrix', { id: 'matrix', type: 'matrix', position: { x: 2, y: 2 }, data: { values: [[1, 2], [3, 4]] } }],
 ['normal', { id: 'normal', type: 'distribution', data: { kind: 'normal', mean: 0, sd: 1 } }],
 ['trace', { id: 'trace', type: 'area', data: { trace: [{ x: 0, y: 0 }, { x: 2, y: 0 }, { x: 1, y: 1 }] } }],
])
new CanvasAnimationRenderer().render(ctx, { time_ms: 0, entities: data, camera: {} })
if (!calls.includes('strokeStyle') || !calls.includes('fillStyle')) throw new Error('advanced renderer did not draw')
console.log('advanced-2d-renderer: passed')
