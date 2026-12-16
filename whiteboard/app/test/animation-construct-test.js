import { AnimationInteractions } from '../src/math/animationInteractions.js'

// WP-23 — construct-flow zonder DOM: place_point → connect →
// place_on met constraints, feedback, undo en Voltooiing.
const spec = {
  format: 'MarwanaMathAnimation', schema_version: 1, id: 'cx',
  title_key: 'x', duration_ms: 10000, loop: false,
  scene: {
    coordinate_system: { xmin: -4, xmax: 30, ymin: -13, ymax: 13 },
    parameters: {},
    entities: [
      { id: 'A', type: 'point', visible: true,
        position: { x: 2, y: 0 } },
      { id: 'B', type: 'point', visible: true,
        position: { x: 18, y: 0 } },
      { id: 'segAB', type: 'segment', visible: true,
        points: [{ x: 2, y: 0 }, { x: 18, y: 0 }] },
    ],
  },
  timeline: [], math: {}, provenance: { source: 'manual' },
  interactions: [{
    id: 'cx1', type: 'construct', at_ms: 4000,
    prompt: 'Construeer de middellijn',
    bounds: { xmin: 0, xmax: 26, ymin: -9, ymax: 9 },
    reveal: { type: 'perp_bisector', segment: 'segAB' },
    steps: [
      { id: 'M', action: 'place_point',
        instruction: 'Plaats M in het midden van AB',
        check: { kind: 'midpoint', points: ['@new', 'A', 'B'],
                 tol: 0.7 } },
      { id: 'Q', action: 'place_point',
        instruction: 'Plaats Q naast AB',
        check: { kind: 'not_on_segment', points: ['@new'],
                 segment: 'segAB', tol: 0.5 } },
      { id: 'lijn', action: 'connect',
        instruction: 'Verbind M en Q loodrecht',
        must_include: ['M'],
        check: { kind: 'perpendicular', segment: '@new',
                 segment2: 'segAB', tol_deg: 6 } },
      { id: 'R', action: 'place_on', target: 'seg_lijn',
        repeats: 2, snap_tol: 5,
        instruction: 'Klik 2 punten op de lijn',
        check: { kind: 'equidistant', points: ['@new', 'A', 'B'],
                 tol: 0.9 } },
    ],
  }],
}

const entities = new Map(spec.scene.entities.map((e) => [e.id, e]))
const log = { paused: 0, played: 0, rendered: 0, built: [] }
const ic = new AnimationInteractions(spec, {
  state: () => ({ entities, parameters: {} }),
  setParameter: () => {}, render: () => { log.rendered++ },
  onParams: () => {}, pause: () => { log.paused++ },
  play: () => { log.played++ }, seek: () => {},
  worldFromScreen: (x, y) => ({ x, y }),
  screenOf: (w) => ({ x: w.x, y: w.y }),
  syncBuilt: (m) => { log.built.push(m.size) },
})

// Vuur alleen tijdens playback
ic.update(3000, true)
if (ic.construct) throw new Error('construct te vroeg gevuurd')
ic.update(4500, true)
if (!ic.construct) throw new Error('construct niet gestart')
if (log.paused !== 1) throw new Error('construct pauzeerde niet')

// Stap 1: M foutief → feedback, stap blijft
ic.pointerDown(5, 0)
if (ic.construct.stepIndex !== 0)
  throw new Error('foute M geaccepteerd')
if (!/Niet het midden/.test(ic.construct.feedback))
  throw new Error('midpoint-feedback ontbreekt: '
    + ic.construct.feedback)
// M correct (midpoint van A(2,0),B(18,0) = (10,0))
ic.pointerDown(10, 0)
if (ic.construct.stepIndex !== 1)
  throw new Error('M niet geaccepteerd')

// Stap 2: Q op AB → fail; Q erbuiten → ok
ic.pointerDown(12, 0)
if (ic.construct.stepIndex !== 1)
  throw new Error('Q op AB geaccepteerd')
ic.pointerDown(10, 4)
if (ic.construct.stepIndex !== 2)
  throw new Error('Q niet geaccepteerd')

// Stap 3: connect — incorrecte pair, dan M-Q
ic.pointerDown(2, 0)   // A
ic.pointerDown(18, 0)  // B → geen M → must_include faalt
if (ic.construct.stepIndex !== 2)
  throw new Error('connect zonder M gevorderd')
if (!/moet door M lopen/.test(ic.construct.feedback))
  throw new Error('must_include-feedback ontbreekt')
ic.pointerDown(10, 0)  // M
ic.pointerDown(10, 4)  // Q → MQ verticaal ⊥ AB
if (ic.construct.stepIndex !== 3)
  throw new Error('loodrechte connect niet geaccepteerd: '
    + ic.construct.feedback)

// Stap 4: place_on — ver van lijn → snap-fail; op lijn → ok
ic.pointerDown(20, 8)
if (ic.construct.stepIndex !== 3)
  throw new Error('place_on ver van lijn gevorderd')
ic.pointerDown(10, 2)
if ((ic.construct.counts.get('R') || 0) !== 1)
  throw new Error('eerste P niet geteld')
if (ic.construct.stepIndex !== 3)
  throw new Error('te vroeg gevorderd (repeats=2)')
ic.pointerDown(10, 3)
if (ic.construct.stepIndex !== 4 || !ic.construct.done)
  throw new Error('constructie niet voltooid')
if (log.played !== 1) throw new Error('play-hook na voltooiing')
if (!ic.resolved.has('cx1')) throw new Error('niet resolved')

// Ghost-reveal aanwezig in gebuwde entities
const last = [...log.built].pop()
if (!(last > 0)) throw new Error('syncBuilt leverde niets')
const ents = ic._builtEntities()
if (!ents.has('cxg_bisector'))
  throw new Error('ghost-bisector ontbreekt')
const ghost = ents.get('cxg_bisector')
// ghost door midpoint (10,0), loorp  —check: points[0..1]
const g = ghost.points
const gx = (g[0].x + g[1].x) / 2
if (Math.abs(gx - 10) > 1e-6)
  throw new Error('ghost mist midpoint')

// pointer-down na done → géén constructie-routing meer
if (ic.pointerDown(10, 0) === true && ic.construct?.done)
  throw new Error('done-construct vangt nog pointers')

// --- aparte sessie: undo herstelt stap ------------------------------
const spec2 = JSON.parse(JSON.stringify(spec))
spec2.interactions[0].id = 'cx2'
const ent2 = new Map(spec2.scene.entities.map((e) => [e.id, e]))
const ic2 = new AnimationInteractions(spec2, {
  state: () => ({ entities: ent2, parameters: {} }),
  render: () => {}, onParams: () => {},
  worldFromScreen: (x, y) => ({ x, y }),
  screenOf: (w) => ({ x: w.x, y: w.y }),
  syncBuilt: () => {},
})
ic2.update(4500, true)
ic2.pointerDown(10, 0)  // M ok
ic2.pointerDown(10, 4)  // Q ok
ic2.pointerDown(10, 0)  // pending M
ic2.pointerDown(10, 4)  // seg_lijn ok → stap 3
if (ic2.construct.stepIndex !== 3)
  throw new Error('setup undo faalde')
ic2._constructUndo()   // verwijder seg_lijn → terug naar stap 2
if (ic2.construct.stepIndex !== 2)
  throw new Error('undo stap incorrect: ' + ic2.construct.stepIndex)
if (ic2.construct.segs.has('seg_lijn'))
  throw new Error('seg_lijn niet verwijderd')
ic2._constructReset()
if (ic2.construct.stepIndex !== 0 || ic2.construct.points.size !== 0)
  throw new Error('reset faalde')

// ================= WP-23B: discovery-laag ==========================
// Volledige middellijn-spec: split, extend, right-angle, measures
// en draggable onderzoekspunten + predict-begripscontrole.
const specB = {
  format: 'MarwanaMathAnimation', schema_version: 1, id: 'cxb',
  title_key: 'x', duration_ms: 12000, loop: false,
  scene: {
    coordinate_system: { xmin: -4, xmax: 30, ymin: -13, ymax: 13 },
    parameters: {},
    entities: [
      { id: 'A', type: 'point', visible: true,
        position: { x: 2, y: 0 } },
      { id: 'B', type: 'point', visible: true,
        position: { x: 18, y: 0 } },
      { id: 'segAB', type: 'segment', visible: true,
        points: [{ x: 2, y: 0 }, { x: 18, y: 0 }] },
    ],
  },
  timeline: [], math: {}, provenance: { source: 'manual' },
  interactions: [
    { id: 'cxB', type: 'construct', at_ms: 4000,
      prompt: 'Construeer de middellijn',
      bounds: { xmin: 0, xmax: 26, ymin: -9, ymax: 9 },
      reveal: { type: 'perp_bisector', segment: 'segAB' },
      steps: [
        { id: 'M', action: 'place_point',
          instruction: 'Plaats M in het midden',
          show_parts: 'segAB',
          check: { kind: 'midpoint', points: ['@new', 'A', 'B'],
                   tol: 0.7 } },
        { id: 'Q', action: 'place_point',
          instruction: 'Plaats Q naast AB',
          check: { kind: 'not_on_segment', points: ['@new'],
                   segment: 'segAB', tol: 0.5 } },
        { id: 'lijn', action: 'connect',
          instruction: 'Verbind M en Q',
          must_include: ['M'],
          check: { kind: 'perpendicular', segment: '@new',
                   segment2: 'segAB', tol_deg: 6 },
          extend: true, right_angle_at: 'M',
          right_angle_with: 'segAB' },
        { id: 'P', action: 'place_on', target: 'full_seg_lijn',
          repeats: 1, draggable: true, measure: ['A', 'B'],
          instruction: 'Plaats P en sleep hem',
          check: { kind: 'equidistant',
                   points: ['@new', 'A', 'B'], tol: 0.9 } },
        { id: 'R', action: 'place_point', draggable: true,
          measure: ['A', 'B'],
          instruction: 'Plaats R buiten de lijn',
          check: { kind: 'not_on_segment', points: ['@new'],
                   segment: 'full_seg_lijn', tol: 0.5 } },
      ] },
    { id: 'bp', type: 'predict', at_ms: 9500,
      prompt: 'Wat geldt voor PA en PB?',
      choices: [
        { id: 'g', label: 'PA = PB', correct: true,
          feedback: 'Klopt' },
        { id: 'x', label: 'PA > PB', correct: false,
          feedback: 'Kijk nog eens' }] },
  ],
}
const entB = new Map(specB.scene.entities.map((e) => [e.id, e]))
const logB = { played: 0, builtLast: null }
const icB = new AnimationInteractions(specB, {
  state: () => ({ entities: entB, parameters: {} }),
  setParameter: () => {}, render: () => {},
  onParams: () => {}, pause: () => {},
  play: () => { logB.played++ }, seek: () => {},
  worldFromScreen: (x, y) => ({ x, y }),
  screenOf: (w) => ({ x: w.x, y: w.y }),
  bounds: () => ({ xmin: 0, xmax: 26, ymin: -9, ymax: 9 }),
  syncBuilt: (m) => { logB.builtLast = m },
})
icB.update(4500, true)
if (!icB.construct) throw new Error('B: construct niet gestart')

// M → split-AM/MB zichtbaar als eigen entities
icB.pointerDown(10, 0)
let bmap = icB._builtEntities()
if (!bmap.has('cxs_split_M_0') || !bmap.has('cxs_split_M_1'))
  throw new Error('B: AM/MB-split ontbreekt')
const lblSplit = [...bmap.values()].filter(
  (e) => e.type === 'label'
    && /^(MA|MB) = /.test(e.expression || ''))
if (lblSplit.length !== 2)
  throw new Error('B: AM/MB-afstandslabels ontbreken')

// Q + connect → full_seg_lijn + rechthoekmarker
icB.pointerDown(10, 4)
icB.pointerDown(10, 0)
icB.pointerDown(10, 4)
const cB = icB.construct
if (!cB.segs.has('seg_lijn'))
  throw new Error('B: seg_lijn ontbreekt')
if (!cB.segs.has('full_seg_lijn'))
  throw new Error('B: doortrokken lijn ontbreekt')
const full = cB.segs.get('full_seg_lijn')
//   bounds: x=10, y van -9 tot 9
if (Math.abs(full.a.x - 10) > 1e-6
    || Math.abs(full.b.x - 10) > 1e-6
    || full.a.y > full.b.y)
  throw new Error('B: full-lijn niet correct geknipt')
if (!(cB.marks || []).some((m) => m.kind === 'ra'))
  throw new Error('B: rechthoekmarker ontbreekt')
bmap = icB._builtEntities()
if (!bmap.has('cxs_full_seg_lijn'))
  throw new Error('B: full-lijn niet in entities')
if (bmap.get('cxs_full_seg_lijn').style.color !== '#fb923c')
  throw new Error('B: full-lijn niet oranje')
if (![...bmap.keys()].some((k) => k.startsWith('cxm_ra_')))
  throw new Error('B: ra-marker niet gerenderd')

// P op de lijn → measures + draggable-markering
icB.pointerDown(10, 2)
const pP = cB.points.get('P_1')
if (!pP || pP.draggable !== true)
  throw new Error('B: P niet draggable gemarkeerd')
bmap = icB._builtEntities()
if (!bmap.has('cxm_P_1_A') || !bmap.has('cxm_P_1_B'))
  throw new Error('B: PA/PB-afstandslijnen ontbreken')
const lblPA = bmap.get('cxl_cxm_P_1_A')
if (!lblPA || !/^PA = /.test(lblPA.expression || ''))
  throw new Error('B: PA-label ontbreekt: '
    + (lblPA && lblPA.expression))

// R buiten de lijn → measures; constructie done
icB.pointerDown(16, 5)
const pR = cB.points.get('R')
if (!pR || pR.draggable !== true)
  throw new Error('B: R niet draggable')
if (icB.construct.done !== true)
  throw new Error('B: constructie niet voltooid na R')
if (logB.played !== 1) throw new Error('B: play-hook ontbreekt')
bmap = icB._builtEntities()
if (!bmap.has('cxm_R_A') || !bmap.has('cxm_R_B'))
  throw new Error('B: RA/RB-afstandslijnen ontbreken')
if (!bmap.has('cxg_bisector'))
  throw new Error('B: ghost ontbreekt')

// === onderzoekfase (ná done): sleep P over de middellijn ========
// (10,2) → (10,6); daarna uit de lijn trekken → klamt op x=10
icB.pointerDown(10, 2)
icB.pointerMove(10, 6)
icB.pointerUp()
if (Math.abs(pP.y - 6) > 1e-6)
  throw new Error('B: P niet over lijn gesleept: y=' + pP.y)
icB.pointerDown(10, 6)
icB.pointerMove(18, 6)
icB.pointerUp()
if (Math.abs(pP.x - 10) > 1e-6)
  throw new Error('B: P verlaat de lijn: x=' + pP.x)
// afstanden live herberekend: PA=PB=√(64+36)=10
bmap = icB._builtEntities()
const lblPA2 = bmap.get('cxl_cxm_P_1_A')
if (!/PA = 10\.0/.test(lblPA2.expression || ''))
  throw new Error('B: PA niet live bijgewerkt: '
    + lblPA2.expression)
// vrije drag van R binnen bounds
icB.pointerDown(16, 5)
icB.pointerMove(24, 7)
icB.pointerUp()
if (Math.abs(pR.x - 24) > 1e-6 || Math.abs(pR.y - 7) > 1e-6)
  throw new Error('B: R niet vrij gesleept: '
    + pR.x + ',' + pR.y)
// bounds-klamp: buiten xmax=26/ymax=9 → geklemd
icB.pointerDown(24, 7)
icB.pointerMove(40, 20)
icB.pointerUp()
if (pR.x > 26.0001 || pR.y > 9.0001)
  throw new Error('B: R buiten bounds: ' + pR.x + ',' + pR.y)

// predict-begripscontrole vuurt tijdens playback na 9500ms
icB.update(9600, true)
if (!icB.fired.has('bp'))
  throw new Error('B: predict-begrip niet gevuurd')
// en NIET opnieuw na resolved
icB.resolved.add('bp')
icB.update(9700, true)

// undo na done → geweigerd (guard)
const before = cB.stepIndex
icB._constructUndo()
if (cB.stepIndex !== before)
  throw new Error('B: undo na done gevorderd')

console.log('animation-construct: passed')

// ================= WP-23D: snap_exact + reset =======================
// De referentie-snaps: M exact op midpoint, MQ exact loodrecht —
// de getoonde meetwaarden (MA=MB, PA=PB) zijn dan exact gelijk.
const specC = {
  format: 'MarwanaMathAnimation', schema_version: 1, id: 'cxc',
  title_key: 'x', duration_ms: 10000, loop: false,
  scene: {
    coordinate_system: { xmin: -4, xmax: 30, ymin: -13, ymax: 13 },
    parameters: {},
    entities: [
      { id: 'A', type: 'point', visible: true,
        position: { x: 2, y: 0 } },
      { id: 'B', type: 'point', visible: true,
        position: { x: 18, y: 0 } },
      { id: 'segAB', type: 'segment', visible: true,
        points: [{ x: 2, y: 0 }, { x: 18, y: 0 }] },
    ],
  },
  timeline: [], math: {}, provenance: { source: 'manual' },
  interactions: [{
    id: 'cxC', type: 'construct', at_ms: 4000,
    prompt: 'Construeer de middellijn',
    bounds: { xmin: 0, xmax: 26, ymin: -9, ymax: 9 },
    steps: [
      { id: 'M', action: 'place_point',
        instruction: 'Plaats M in het midden',
        snap_exact: true,
        check: { kind: 'midpoint', points: ['@new', 'A', 'B'],
                 tol: 0.7 } },
      { id: 'Q', action: 'place_point',
        instruction: 'Plaats Q naast AB',
        check: { kind: 'not_on_segment', points: ['@new'],
                 segment: 'segAB', tol: 0.5 } },
      { id: 'lijn', action: 'connect',
        instruction: 'Verbind M en Q',
        must_include: ['M'],
        snap_exact: true,
        check: { kind: 'perpendicular', segment: '@new',
                 segment2: 'segAB', tol_deg: 6 },
        extend: true },
    ],
  }],
}
const entC = new Map(specC.scene.entities.map((e) => [e.id, e]))
const builtC = []
const icC = new AnimationInteractions(specC, {
  state: () => ({ entities: entC, parameters: {} }),
  setParameter: () => {}, render: () => {},
  onParams: () => {}, pause: () => {}, play: () => {},
  seek: () => {},
  worldFromScreen: (x, y) => ({ x, y }),
  screenOf: (w) => ({ x: w.x, y: w.y }),
  bounds: () => ({ xmin: 0, xmax: 26, ymin: -9, ymax: 9 }),
  syncBuilt: (m) => { builtC.push(m) },
})
icC.update(4500, true)
// M bij (9.5,0): binnen tol 0.7 van midpoint → snap_exact → (10,0)
icC.pointerDown(9.5, 0)
const pM = icC.construct.points.get('M')
if (!pM) throw new Error('C: M niet geplaatst')
if (Math.abs(pM.x - 10) > 1e-9 || Math.abs(pM.y) > 1e-9)
  throw new Error('C: M niet exact gesnapt: '
    + pM.x + ',' + pM.y)
// Q + scheve maar geldige MQ (5.7° < 6°) → snap exact verticaal
icC.pointerDown(10, 4)
icC.pointerDown(10, 0)
icC.pointerDown(10.4, 4)   // ~5.7° scheef — check slaagt, snap corrigeert
const seg = icC.construct.segs.get('seg_lijn')
const pQ = icC.construct.points.get('Q')
if (!seg || !pQ) throw new Error('C: connect mislukt')
if (Math.abs(seg.b.x - 10) > 1e-9 || Math.abs(pQ.x - 10) > 1e-9)
  throw new Error('C: MQ niet exact loodrecht gesnapt: '
    + seg.b.x + ' / Q.x=' + pQ.x)
// doortrokken lijn loopt exact door x=10
const fullC = icC.construct.segs.get('full_seg_lijn')
if (!fullC || Math.abs(fullC.a.x - 10) > 1e-9)
  throw new Error('C: full-lijn niet op x=10')
// rechthoekhoek exact 90°: hoek MQ met AB = 90
if (icC.construct.done !== true)
  throw new Error('C: constructie niet voltooid')

// === WP-23D reset(): volledige schone herstart ====================
icC.reset()
if (icC.construct !== null) throw new Error('C: reset liet construct')
if (icC.resolved.size !== 0 || icC.fired.size !== 0)
  throw new Error('C: reset leegde resolved/fired niet')
const lastBuilt = builtC[builtC.length - 1]
if (!(lastBuilt instanceof Map) || lastBuilt.size !== 0)
  throw new Error('C: reset leverde geen lege extraEntities')
// na reset kan de constructie opnieuw starten en doorlopen
icC.update(4500, true)
if (!icC.construct) throw new Error('C: construct herstartte niet')
icC.pointerDown(10, 0)
if (icC.construct.stepIndex !== 1)
  throw new Error('C: herstartte constructie stuk')

console.log('animation-construct: passed')
