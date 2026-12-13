import { AnimationRuntime, AnimationPlayback } from '../src/math/animationRuntime.js'
// ANIMATION_05 — parametrische spec: a/b bewerkbaar, c/a2/b2/c2 afgeleid.
const spec = { format: 'MarwanaMathAnimation', schema_version: 1, id: 'pyth', title_key: 'pyth', duration_ms: 9000, loop: false,
  scene: { coordinate_system: { xmin: -24, xmax: 44, ymin: -24, ymax: 50 },
    parameters: {
      a: { min: 1, max: 20, value: 5, step: 0.5 },
      b: { min: 1, max: 20, value: 12, step: 0.5 },
      c: { min: 0, max: 30, value: 13, step: 0.01, expr: 'sqrt(a*a+b*b)' },
      a2: { min: 0, max: 400, value: 25, step: 0.25, expr: 'a*a' },
      b2: { min: 0, max: 400, value: 144, step: 0.25, expr: 'b*b' },
      c2: { min: 0, max: 800, value: 169, step: 0.25, expr: 'a*a+b*b' },
    },
    entities: [
      { id: 'tri', type: 'polygon', points: [{ x: 0, y: 0 }, { x: 0, y: '{a}' }, { x: '{b}', y: 0 }], visible: true },
      { id: 'sq_c', type: 'polygon', points: [{ x: 0, y: '{a}' }, { x: '{b}', y: 0 }, { x: '{a+b}', y: '{b}' }, { x: '{a}', y: '{a+b}' }], visible: true },
      { id: 'lab_c', type: 'label', position: { x: '{(a+2*b)/2+1}', y: '{b/2+2}' }, expression: 'c = {c}', visible: true },
      { id: 'formula', type: 'formula', position: { x: '{0.35*b}', y: '{a+b+6}' }, expression: 'a² + b² = c²  →  {a2} + {b2} = {c2}', visible: true },
    ] },
  timeline: [{ at_ms: 100, action: 'highlight', target: 'sq_c' }], math: {}, provenance: { source: 'manual' } }

const runtime = new AnimationRuntime(spec)
// initiële afgeleide waarden kloppen
let vals = runtime.parameterValues()
if (vals.c !== 13 || vals.a2 !== 25 || vals.c2 !== 169) throw new Error(`init derived failed: ${JSON.stringify(vals)}`)
// stateAt resolved bindings numeriek
let st = runtime.stateAt(0)
if (st.entities.get('tri').points[1].y !== 5) throw new Error('binding {a} failed')
if (st.entities.get('sq_c').points[2].x !== 17) throw new Error('binding {a+b} failed')
if (st.entities.get('lab_c').expression !== 'c = 13') throw new Error('label interp failed: ' + st.entities.get('lab_c').expression)
// setParameter propagueert door de hele keten
runtime.setParameter('a', 6); runtime.setParameter('b', 8)
vals = runtime.parameterValues()
if (vals.c !== 10 || vals.a2 !== 36 || vals.c2 !== 100) throw new Error(`derived recompute failed: ${JSON.stringify(vals)}`)
st = runtime.stateAt(0)
const tri = st.entities.get('tri').points
if (tri[1].y !== 6 || tri[2].x !== 8) throw new Error('geometry did not follow parameters')
const sq = st.entities.get('sq_c').points
const side = Math.hypot(sq[1].x - sq[0].x, sq[1].y - sq[0].y)
if (Math.abs(side - 10) > 1e-6) throw new Error('sq_c side != c')
if (st.entities.get('lab_c').expression !== 'c = 10') throw new Error('label not live')
if (!st.entities.get('formula').expression.includes('36 + 64 = 100')) throw new Error('formula not live')
// afgeleide parameters zijn readonly
try { runtime.setParameter('c', 99); throw new Error('derived param accepted') } catch (e) { if (!/afgeleid/.test(e.message)) throw e }
try { runtime.setParameter('nope', 1); throw new Error('unknown param accepted') } catch (e) { if (!/Onbekende/.test(e.message)) throw e }
// clamp + stap-grid
runtime.setParameter('a', 99)
if (runtime.parameterValues().a !== 20) throw new Error('max clamp failed')
runtime.setParameter('a', 5.3) // step 0.5 → 5.5
if (runtime.parameterValues().a !== 5.5) throw new Error('step snap failed: ' + runtime.parameterValues().a)
// niet-gehele waarden: c = sqrt(5.5²+8²) = 9.71 (b staat op 8)
const expectC = Math.round(Math.sqrt(5.5 * 5.5 + 8 * 8) * 100) / 100
if (Math.abs(runtime.parameterValues().c - expectC) > 1e-6) throw new Error('non-integer c failed: ' + runtime.parameterValues().c)
// snelle opeenvolgende wijzigingen blijven consistent
for (const v of [3, 7, 4, 20, 1]) runtime.setParameter('a', v)
if (runtime.parameterValues().a !== 1) throw new Error('rapid sequence failed')
// playback-positie blijft bij parameterwissel
const pb = new AnimationPlayback(runtime, 1)
pb.seek(4500)
const posBefore = pb.position
runtime.setParameter('b', 9)
const st2 = pb.state()
if (st2.time_ms !== posBefore) throw new Error('playback position lost')
if (st2.entities.get('tri').points[2].x !== 9) throw new Error('playback state not re-resolved')
// timeline @param events werken nog steeds
const tl = structuredClone(spec)
tl.timeline.push({ at_ms: 200, action: 'set', target: '@param:a', to: { value: 8 } })
const rt2 = new AnimationRuntime(tl)
if (rt2.stateAt(100).parameters.a !== 5) throw new Error('pre-event param wrong')
if (rt2.stateAt(300).parameters.a !== 8) throw new Error('@param timeline failed')
if (rt2.stateAt(300).parameters.c !== 14.42) throw new Error('derived after @param failed: ' + rt2.stateAt(300).parameters.c)
console.log('animation-parameters: passed')
