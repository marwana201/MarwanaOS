import { AnimationRuntime } from '../src/math/animationRuntime.js'
import { AnimationInteractions } from '../src/math/animationInteractions.js'

// WP-22 — drag/predict/choice zonder DOM (MiniRacer heeft geen
// document; de panel-laag is guarded).
const mkSpec = (interactions) => ({
  format: 'MarwanaMathAnimation', schema_version: 1, id: 'ix',
  title_key: 'x', duration_ms: 2000, loop: false,
  scene: {
    coordinate_system: { xmin: -5, xmax: 20, ymin: -5, ymax: 10 },
    parameters: {
      k: { min: 0.3, max: 1.0, value: 0.6, step: 0.01 },
      p: { min: 2, max: 15, value: 6, step: 0.5 },
      ap: { min: 0, max: 15, value: 3.6, step: 0.05, expr: 'k*p' },
    },
    entities: [
      { id: 'apex', type: 'point', visible: true,
        position: { x: 13, y: '{k*p}' } },
    ],
  },
  timeline: [], math: {}, provenance: { source: 'manual' },
  interactions,
})

const mkHooks = (runtime, log) => ({
  state: () => runtime.stateAt(0),
  setParameter: (n, v) => runtime.setParameter(n, v),
  render: () => { log.rendered++ },
  onParams: () => {},
  pause: () => { log.paused++ },
  play: () => { log.played++ },
  seek: (ms) => { log.seeks.push(ms) },
  // identiteits-transforms: canvas-px == wereldcoördinaten
  worldFromScreen: (x, y) => ({ x, y }),
  screenOf: (w) => ({ x: w.x, y: w.y }),
})
const mkLog = () => ({ paused: 0, played: 0, seeks: [], rendered: 0 })

// --- delta-drag: activering, parametrische mapping, clamp ---------
const dragDelta = { id: 'drag1', type: 'drag', target: 'apex',
  param: 'k', axis: 'y', mode: 'delta', scale: '1/p', at_ms: 100 }
const spec1 = mkSpec([dragDelta])
const rt1 = new AnimationRuntime(spec1)
const log1 = mkLog()
const ic1 = new AnimationInteractions(spec1, mkHooks(rt1, log1))

ic1.time = 50
if (ic1.pointerDown(13, 3.6)) throw new Error('drag te vroeg actief')
if (log1.paused !== 0) throw new Error('pause zonder hit')
ic1.time = 150
if (!ic1.pointerDown(13, 3.6)) throw new Error('delta drag hit faalde')
if (log1.paused !== 1) throw new Error('playback niet gepauzeerd')
ic1.pointerMove(13, 4.6)  // Δy=+1 → Δk=+1/p=1/6≈0.1667
const k1 = rt1.parameters.get('k')
const expect = Math.round((0.6 + 1 / 6) * 100) / 100
if (Math.abs(k1 - expect) > 0.011)
  throw new Error(`delta drag fout: k=${k1}, verwacht ~${expect}`)
const ap = rt1.stateAt(0).parameters.ap
if (Math.abs(ap - k1 * 6) > 0.2)
  throw new Error(`afgeleide ap=${ap} ≠ k*p`)
ic1.pointerUp()
// omgekeerde: sleep terug → k daalt weer
ic1.pointerDown(13, 4.6)
ic1.pointerMove(13, 3.6)
if (rt1.parameters.get('k') >= k1)
  throw new Error('omgekeerde drag werkt niet')
ic1.pointerUp()
// clamp: ver buiten bereik sleep → parameter blijft in [min,max]
ic1.pointerDown(13, 3.6)
ic1.pointerMove(13, 100)
if (rt1.parameters.get('k') !== 1.0)
  throw new Error('klamp faalde: k='
    + rt1.parameters.get('k'))
ic1.pointerUp()
// mis-hit: ver van de entity → geen drag
if (ic1.pointerDown(-20, -20)) throw new Error('foute hit')

// --- absolute-drag --------------------------------------------------
const dragAbs = { id: 'dragAbs', type: 'drag', target: 'apex',
  param: 'p', axis: 'x', mode: 'absolute', at_ms: 0 }
const spec2 = mkSpec([dragAbs])
const rt2 = new AnimationRuntime(spec2)
const log2 = mkLog()
const ic2 = new AnimationInteractions(spec2, mkHooks(rt2, log2))
ic2.pointerDown(13, 3.6)
ic2.pointerMove(15, 3.6)   // p = world-x = 15 → clamp op max
if (rt2.parameters.get('p') !== 15)
  throw new Error('absolute drag faalde: p='
    + rt2.parameters.get('p'))
ic2.pointerUp()

// --- predict --------------------------------------------------------
const predDef = { id: 'pred', type: 'predict', at_ms: 500,
  prompt: 'Wat gebeurt er?',
  choices: [
    { id: 'ok', correct: true, label: 'Kleinere gelijke '
      + 'verhoudingen', feedback: 'Klopt',
      effect: { set_param: { k: 0.5 }, seek: 700 } },
    { id: 'nok', label: 'Blijven constant', feedback: 'Nee' },
  ] }
const spec3 = mkSpec([predDef])
const rt3 = new AnimationRuntime(spec3)
const log3 = mkLog()
const ic3 = new AnimationInteractions(spec3, mkHooks(rt3, log3))
ic3.update(400, true)
if (ic3.fired.size !== 0) throw new Error('predict te vroeg')
ic3.update(600, false)  // gepauzeerd voorbij at_ms → GEEN fire
if (ic3.fired.size !== 0)
  throw new Error('predict vuurde tijdens pauze/seek')
ic3.update(600, true)
if (!ic3.fired.has('pred')) throw new Error('predict niet gevuurd')
if (log3.paused !== 1) throw new Error('predict pauzeerde niet')
ic3.update(300, true)  // teruggespoeld → opnieuw vragen
if (ic3.fired.has('pred')) throw new Error('fired niet gereset')
ic3.update(600, true)
// effect-toepassing is DOM-vrij testbaar
ic3.resolved.add('pred')
ic3._applyEffect(predDef.choices[0])
if (rt3.parameters.get('k') !== 0.5)
  throw new Error('set_param effect faalde')
if (log3.seeks[log3.seeks.length - 1] !== 700)
  throw new Error('seek effect faalde')
if (log3.played < 1) throw new Error('play-hook niet aangeroepen')
ic3._applyEffect(predDef.choices[1])  // zonder effect → geen crash

console.log('animation-interactions: passed')
