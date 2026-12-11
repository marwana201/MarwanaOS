import { AnimationRuntime } from '../src/math/animationRuntime.js'
const spec = { format: 'MarwanaMathAnimation', schema_version: 1, id: 'dyn', title_key: 'dyn', duration_ms: 1000, loop: false,
  scene: { parameters: { t: { min: -2, max: 2, step: .5, value: 0 } }, entities: [
    { id: 'curve', type: 'curve', expression: '{t}*x^2' },
    { id: 'p', type: 'point', data: { depends_on: ['curve'], follow: { kind: 'curve', target: 'curve', parameter: 't' } } },
    { id: 'line', type: 'segment', data: { depends_on: ['p'], point_refs: ['p'] } },
    { id: 'trace', type: 'locus', data: { target: 'p', range: [-2, 2], samples: 12 } },
  ] }, timeline: [{ at_ms: 100, action: 'set', target: '@param:t', to: { value: 1.8 } }], math: {}, provenance: { source: 'manual' } }
const runtime = new AnimationRuntime(spec)
runtime.setParameter('t', 1.74); if (runtime.parameterValues().t !== 1.5) throw new Error('step clamp failed')
const before = runtime.stateAt(0); if (before.entities.get('p').position.y !== 3.375) throw new Error('curve dependency failed')
const after = runtime.stateAt(200); if (after.parameters.t !== 2 || after.entities.get('trace').data.trace.length !== 13) throw new Error('timeline/locus failed')
const cyclic = structuredClone(spec); cyclic.scene.entities[1].data.depends_on = ['line']; try { new AnimationRuntime(cyclic).stateAt(0); throw new Error('cycle accepted') } catch (e) { if (!/Circulaire/.test(e.message)) throw e }
console.log('animation-dynamics: passed')
