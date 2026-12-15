// WP-12 — @param:-tweens: parameters interpoleren over
// duration_ms met easing i.p.v. een stap.
const spec = {
  format: ANIMATION_FORMAT, schema_version: 1, id: 'tween',
  title_key: 'x', duration_ms: 2000, loop: false,
  scene: {
    entities: [{ id: 'p', type: 'point', position: { x: 0, y: 0 } }],
    parameters: {
      k: { min: 0, max: 1, value: 0.2, step: 0.01 },
      d: { min: 0, max: 10, value: 5, step: 0.1, expr: 'k*10' },
    },
  },
  timeline: [
    { at_ms: 500, action: 'set', target: '@param:k',
      to: { value: 0.8 }, duration_ms: 1000,
      interpolation: 'linear' },
    { at_ms: 1500, action: 'set', target: '@param:k',
      to: { value: 0.4 }, duration_ms: 250,
      interpolation: 'ease_in' },
    // "@user" = terug naar de persistent ingestelde waarde
    { at_ms: 1800, action: 'set', target: '@param:k',
      to: { value: '@user' }, duration_ms: 200,
      interpolation: 'linear' },
  ],
  math: {}, provenance: { source: 'manual' },
}
const rt = new AnimationRuntime(spec)

// voor de tween: beginwaarde
let st = rt.stateAt(400)
if (Math.abs(st.parameters.k - 0.2) > 1e-9) throw Error('t0: k != 0.2')

// halverwege de tween (500..1500): lineair 0.2 -> 0.8
st = rt.stateAt(1000)
const mid = st.parameters.k
if (!(mid > 0.45 && mid < 0.55)) throw Error('mid: k=' + mid)
// afgeleide parameter volgt live mee
if (Math.abs(st.parameters.d - mid * 10) > 0.15)
  throw Error('mid: d != k*10 (' + st.parameters.d + ')')

// einde van de tween: exacte eindwaarde
st = rt.stateAt(1500)
if (Math.abs(st.parameters.k - 0.8) > 1e-9) throw Error('end1: k=' + st.parameters.k)

// tween 2 (ease_in = t²): halverwege t=0.5 → ease=0.25 →
// k = 0.8 + (0.4-0.8)*0.25 = 0.7 — merkbaar onder de lineaire 0.6
st = rt.stateAt(1625)
const late = st.parameters.k
if (!(late > 0.68 && late < 0.72)) throw Error('late: k=' + late)
st = rt.stateAt(1750)
if (Math.abs(st.parameters.k - 0.4) > 0.02)
  throw Error('tween2 eind: k=' + st.parameters.k)

// "@user"-tween (1800..2000): halverwege ~0.3, einde = 0.2
st = rt.stateAt(1900)
const back = st.parameters.k
if (!(back > 0.15 && back < 0.45)) throw Error('back-mid: k=' + back)
st = rt.stateAt(2000)
if (Math.abs(st.parameters.k - 0.2) > 0.02)
  throw Error('@user eindwaarde: k=' + st.parameters.k)

// slider-waarde (runtime.parameters) blijft onaangeroerd door
// timeline-tweens — alleen state(), niet de definitie
if (Math.abs(rt.parameters.get('k') - 0.2) > 1e-9)
  throw Error('runtime.parameterslek: ' + rt.parameters.get('k'))

// loop-vrij: na seek(0) opnieuw deterministisch
st = rt.stateAt(0)
if (Math.abs(st.parameters.k - 0.2) > 1e-9) throw Error('reset: k != 0.2')

console.log('param-tween OK')
