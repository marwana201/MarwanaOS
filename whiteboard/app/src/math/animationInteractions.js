// WP-22 — declaratieve animatie-interacties: drag / predict / choice.
//
// Dit is de preview-laag bovenop AnimationRuntime. De
// whiteboard-runtime (animationObject.js) negeert het
// `interactions`-veld — documenteerde beperking. Alles in een spec
// is declaratieve JSON: geen callbacks, geen eval, geen code.
//
// drag:     {type:'drag', target:'entity-id', param:'p', axis:'y',
//            mode:'absolute'|'delta', scale: 1 | 'expr', at_ms?}
//           absolute → param = wereldcoördinaat op de as
//           delta     → param = startParam + Δwereld · scale
// predict:  {type:'predict', at_ms, prompt, choices:[{id,label,
//            correct,feedback,effect:{set_param,seek}}]}
// choice:   idem, maar zonder verplicht correct-antwoord
// didactische metadata (purpose, student_action,
// expected_discovery, feedback_strategy, success_criteria,
// common_misconceptions) is optioneel in de spec en wordt door de
// Python-gates beoordeeld.
import { evalBindingExpr } from './animationDynamics.js'
import { evalGeometryCheck, distToSegment, closestOnSegment, midpoint, dist, clipLineToBounds, rightAnglePoints } from './constructionGeometry.js'

const fin = (n) => typeof n === 'number' && Number.isFinite(n)
const HIT_PX = 24
const SNAP_PX = 30
const POINT_SNAP_PX = 24

export class AnimationInteractions {
  // hooks: { state, setParameter, render, onParams, pause, seek,
  //          worldFromScreen, screenOf, bindPointer?, panel? }
  constructor (spec, hooks = {}) {
    this.spec = spec || {}
    this.defs = (Array.isArray(spec?.interactions) ? spec.interactions : [])
      .filter((d) => d && typeof d === 'object')
    this.hooks = hooks
    this.drag = null
    this.hoverId = null
    this.resolved = new Set()
    this.fired = new Set()
    this.construct = null
    this.cDrag = null
    this._lastBuilt = null
    this.time = 0
    this.panelEl = null
    this.panelKind = null
    this.canvas = hooks.canvas || null
    if (this.canvas && typeof this.canvas.addEventListener === 'function') {
      this._down = (e) => this._pointer(e, 'down')
      this._move = (e) => this._pointer(e, 'move')
      this._up = () => this.pointerUp()
      this.canvas.addEventListener('pointerdown', this._down)
      this.canvas.addEventListener('pointermove', this._move)
      window.addEventListener('pointermove', this._move)
      window.addEventListener('pointerup', this._up)
      this.canvas.style.touchAction = 'none'
    }
  }

  // --- coördinaten -------------------------------------------------
  _screen (world) { return this.hooks.screenOf ? this.hooks.screenOf(world) : null }
  _world (sx, sy) {
    return this.hooks.worldFromScreen
      ? this.hooks.worldFromScreen(sx, sy) : null
  }
  _paramMap () {
    const st = this.hooks.state?.()
    const params = st?.parameters || {}
    return new Map(Object.entries(params).map(([k, v]) => [k, v]))
  }

  // --- drag ---------------------------------------------------------
  _dragDefs () {
    return this.defs.filter((d) => d.type === 'drag'
      && (!fin(d.at_ms) || this.time >= d.at_ms))
  }
  _hit (sx, sy) {
    const st = this.hooks.state?.()
    let best = null, bestDist = HIT_PX
    for (const d of this._dragDefs()) {
      const e = st?.entities?.get?.(d.target)
      if (!e || e.visible === false) continue
      const p = e.position || e.points?.[0]
      if (!p || !fin(p.x) || !fin(p.y)) continue
      const s = this._screen(p)
      if (!s) continue
      const dist = Math.hypot(s.x - sx, s.y - sy)
      if (dist <= bestDist) { bestDist = dist; best = d }
    }
    return best
  }
  _pointer (e, kind) {
    const rect = this.canvas.getBoundingClientRect()
    const sx = e.clientX - rect.left
    const sy = e.clientY - rect.top
    // canvas backstore vs css-pixels: renderer werkt in canvas-px
    const scaleX = this.canvas.width / Math.max(1, rect.width)
    const scaleY = this.canvas.height / Math.max(1, rect.height)
    const cx = sx * scaleX, cy = sy * scaleY
    if (kind === 'down') this.pointerDown(cx, cy)
    else if (kind === 'move') this.pointerMove(cx, cy)
  }
  pointerDown (cx, cy) {
    // WP-23/23B: een lopende constructie vangt canvas-pointers
    // af. Ná 'done' blijven alleen draggable onderzoekspunten
    // grijpbaar; alle andere pointers vallen door naar
    // drag/predict/choice.
    if (this.construct) {
      const r = this._constructPointer(cx, cy)
      if (r !== false) return true
    }
    const d = this._hit(cx, cy)
    if (!d) { this._setCursor(null); return false }
    const st = this.hooks.state?.()
    const params = st?.parameters || {}
    const startParam = params[d.param]
    if (!fin(startParam)) return false
    const w = this._world(cx, cy)
    if (!w) return false
    // delta-schaal is declaratief: getal of expr-string die met de
    // huidige parameters evalueert (bijv. "1/p").
    let scale = 1
    if (d.mode === 'delta') {
      if (typeof d.scale === 'string' && d.scale.trim()) {
        const v = evalBindingExpr(d.scale, this._paramMap())
        scale = fin(v) ? v : 1
      } else if (fin(d.scale)) scale = d.scale
    }
    this.drag = { def: d, startWorld: { x: w.x, y: w.y },
                  startParam, scale }
    this.hooks.pause?.()          // interactie pauzeert playback
    this._setCursor('grabbing')
    return true
  }
  pointerMove (cx, cy) {
    if (this.cDrag) return this._cDragMove(cx, cy)
    if (!this.drag) {
      let id = null
      if (this.construct && this.construct.done
          && this._cDragHit(this.construct, cx, cy)) {
        id = '__cpoint__'
      } else {
        const d = this._hit(cx, cy)
        id = d ? (d.id || d.target) : null
      }
      if (id !== this.hoverId) { this.hoverId = id; this._setCursor(id ? 'grab' : null) }
      return false
    }
    const { def, startWorld, startParam, scale } = this.drag
    const w = this._world(cx, cy)
    if (!w || !fin(w[def.axis || 'y'])) return true
    const axis = def.axis || 'y'
    const value = def.mode === 'delta'
      ? startParam + (w[axis] - startWorld[axis]) * scale
      : w[axis]
    try {
      this.hooks.setParameter?.(def.param, value)
      this.hooks.render?.()
      this.hooks.onParams?.()
    } catch { /* ongeldig — negeer */ }
    return true
  }
  pointerUp () {
    this.cDrag = null
    if (!this.drag) return
    this.drag = null
    this.hooks.render?.()
    this.hooks.onParams?.()
    this._setCursor(this.hoverId ? 'grab' : null)
  }
  _setCursor (c) { if (this.canvas) this.canvas.style.cursor = c || '' }

  // --- predict / choice --------------------------------------------
  // Vuren gebeurt alleen tijdens Lopende playback: een seek of
  // gepauzeerde sprong mag geen panel forceren (anders verschijnt
  // een stale panel dat later het echte moment "steelt").
  update (timeMs, playing = true) {
    this.time = fin(timeMs) ? timeMs : 0
    for (const d of this.defs) {
      if (d.type !== 'predict' && d.type !== 'choice'
          && d.type !== 'construct'
          && d.type !== 'class_question') continue
      const at = d.at_ms
      if (this.time < at - 50) this.fired.delete(d.id)  // teruggespoeld → opnieuw vragen
      if (this.fired.has(d.id) || this.resolved.has(d.id)) continue
      if (playing && this.time >= at) this._fire(d)
    }
  }
  _fire (d) {
    this.fired.add(d.id)
    this.hooks.pause?.()
    if (d.type === 'construct') this._startConstruct(d)
    else if (d.type === 'class_question') this._showClassPanel(d)
    else this._showPanel(d)
  }
  // WP-23E — class_question: een KLASSIKALE vraag. De docent
  // stelt hem mondeling aan de klas; de animatie pauzeert en
  // wacht tot de docent op 'Verder' drukt. Geen keuzes, geen
  // individuele invoer — dat unterscheidt hem van predict/
  // choice. Zonder prompt is het een zuivere pauze voor de
  // docent (didactische denkpauze).
  _showClassPanel (d) {
    this._closePanel()
    const doc = this.hooks.document || (typeof document !== 'undefined' ? document : null)
    if (!doc) return null
    const el = doc.createElement('div')
    el.className = 'math-interaction-panel math-class-question'
    el.style.cssText = 'position:fixed;left:50%;bottom:18px;transform:translateX(-50%);'
      + 'max-width:min(560px,92vw);background:#0f1a2e;border:1px solid #33507e;'
      + 'border-radius:14px;padding:14px 16px;color:#e6eefc;font:14px/1.45 system-ui,sans-serif;'
      + 'box-shadow:0 8px 30px rgba(0,0,0,.5);z-index:60'
    if (d.prompt) {
      const q = doc.createElement('div')
      q.style.cssText = 'font-weight:600;margin-bottom:8px'
      q.textContent = d.prompt
      el.appendChild(q)
    }
    if (d.note) {
      const n = doc.createElement('div')
      n.style.cssText = 'margin-bottom:10px;color:#8aa4c8;font-size:12px'
      n.textContent = d.note
      el.appendChild(n)
    }
    const row = doc.createElement('div')
    row.style.cssText = 'display:flex;gap:8px'
    const go = doc.createElement('button')
    go.type = 'button'; go.textContent = 'Verder ▸'
    go.style.cssText = 'background:#1d3355;border:1px solid #44649c;color:#dbeafe;'
      + 'border-radius:9px;padding:8px 14px;font:inherit;cursor:pointer'
    go.addEventListener('click', () => this._classContinue(d, el))
    row.appendChild(go)
    el.appendChild(row)
    doc.body.appendChild(el)
    this.panelEl = el
    this.panelKind = 'class'
    return el
  }
  // DOM-vrij deel — testbaar zonder browser.
  _classContinue (d, panel) {
    this.resolved.add(d.id)
    this._closePanel()
    this.hooks.play?.()
  }
  _showPanel (d) {
    this._closePanel()
    const doc = this.hooks.document || (typeof document !== 'undefined' ? document : null)
    if (!doc) return
    const el = doc.createElement('div')
    el.className = 'math-interaction-panel'
    el.style.cssText = 'position:fixed;left:50%;bottom:18px;transform:translateX(-50%);'
      + 'max-width:min(560px,92vw);background:#0f1a2e;border:1px solid #33507e;'
      + 'border-radius:14px;padding:14px 16px;color:#e6eefc;font:14px/1.45 system-ui,sans-serif;'
      + 'box-shadow:0 8px 30px rgba(0,0,0,.5);z-index:60'
    const q = doc.createElement('div')
    q.style.cssText = 'font-weight:600;margin-bottom:10px'
    q.textContent = d.prompt || ''
    el.appendChild(q)
    const row = doc.createElement('div')
    row.style.cssText = 'display:flex;flex-wrap:wrap;gap:8px'
    for (const c of d.choices || []) {
      const b = doc.createElement('button')
      b.type = 'button'
      b.textContent = c.label || c.id
      b.style.cssText = 'background:#1d3355;border:1px solid #44649c;color:#dbeafe;'
        + 'border-radius:9px;padding:8px 12px;font:inherit;cursor:pointer'
      b.addEventListener('click', () => this._answer(d, c, el))
      row.appendChild(b)
    }
    el.appendChild(row)
    doc.body.appendChild(el)
    this.panelEl = el
    this.panelKind = 'qa'
  }
  _answer (d, choice, panel) {
    this.resolved.add(d.id)
    this._applyEffect(choice)
    const doc = panel.ownerDocument
    panel.querySelectorAll('button').forEach((b) => { b.disabled = true })
    const fb = doc.createElement('div')
    fb.style.cssText = 'margin-top:10px;color:#9fd0a8;font-weight:600'
    fb.textContent = choice.feedback
      || (choice.correct === true ? '✓' : choice.correct === false ? '✗' : 'Begrepen.')
    panel.appendChild(fb)
    const close = doc.createElement('button')
    close.type = 'button'; close.textContent = 'Sluiten ×'
    close.style.cssText = 'margin-top:8px;background:none;border:none;color:#8aa4c8;cursor:pointer;font:inherit'
    close.addEventListener('click', () => this._closePanel())
    panel.appendChild(close)
    // feedback blijft even staan, sluit na 6s automatisch
    if (typeof clearTimeout === 'function') clearTimeout(this._fbTimer)
    if (typeof setTimeout === 'function')
      this._fbTimer = setTimeout(() => this._closePanel(), 6000)
  }
  // Keuze-effecten — DOM-vrij zodat ze in tests zonder browser
  // valideerbaar zijn. Parameters eerst, dan seek: de staat na
  // de sprong gebruikt de gekozen parameterwaarden.
  _applyEffect (choice) {
    const fx = choice?.effect || {}
    if (fx.set_param && typeof fx.set_param === 'object') {
      for (const [name, value] of Object.entries(fx.set_param)) {
        try { this.hooks.setParameter?.(name, value) } catch { /* negeren */ }
      }
    }
    this.hooks.render?.()
    this.hooks.onParams?.()
    if (Number.isFinite(fx.seek)) this.hooks.seek?.(fx.seek)
    this.hooks.render?.()
    this.hooks.onParams?.()
    this.hooks.play?.()   // hervat de lesflow na de feedback
  }
  // WP-23F — docente-initiated seek (playhead, prev/next,
  // scene-chip, of een host-seek): een open transient panel
  // (predict/choice/class_question) is dan stale — de docent is
  // bewust naar een ander moment gesprongen. Sluit het paneel;
  // de interaction-state (fired/resolved) blijft, dus bij
  // terugseek vóór at_ms her-activeert update() hem opnieuw.
  // De construct-panel blijft bewust open: die is stap-gebonden,
  // niet moment-gebonden. Effect-seeks (choice-effect) lopen via
  // hooks.seek direct en raken dit pad niet — de feedback blijft.
  dismissPanel () {
    if (this.panelKind === 'qa' || this.panelKind === 'class')
      this._closePanel()
  }
  _closePanel () {
    if (typeof clearTimeout === 'function') clearTimeout(this._fbTimer)
    this.panelEl?.remove?.()
    this.panelEl = null
    this.panelKind = null
  }
  // === WP-23: constructie-interacties ==============================
  // Declaratief: {type:'construct', at_ms, prompt, bounds,
  //   steps:[{id,action:'place_point'|'connect'|'place_on',
  //           instruction,label?,check?,feedback?,repeats?,
  //           must_include?,target?,snap_tol?}],
  //   reveal?}
  // Elementen leven in sessie-state en worden als extraEntities
  // gerenderd — geen spec-mutatie, geen code.
  _startConstruct (d) {
    this.construct = {
      def: d, stepIndex: 0,
      points: new Map(),          // naam → {x,y,step}
      segs: new Map(),            // id  → {a,b,step}
      counts: new Map(),          // stap-id → geslaagde herhalingen
      pending: null,              // connect: gekozen eerste punt
      lastCreated: null,          // '@new'-ref voor checks
      history: [],                // {kind,id,step}
      marks: [],                  // WP-23B: rechthoekmarkers e.d.
      feedback: '', feedbackOk: true,
    }
    this._syncBuilt()
    this._renderConstructPanel()
  }
  _curStep () {
    const c = this.construct
    return c ? (c.def.steps || [])[c.stepIndex] || null : null
  }
  _bounds () {
    const b = this.construct?.def?.bounds
    return (b && fin(b.xmin) && fin(b.xmax) && fin(b.ymin)
            && fin(b.ymax)) ? b : null
  }
  _clampBounds (w) {
    const b = this._bounds()
    if (!b) return w
    return { x: Math.min(b.xmax, Math.max(b.xmin, w.x)),
             y: Math.min(b.ymax, Math.max(b.ymin, w.y)) }
  }
  // Ref → {x,y} of {a,b}: '@new', student-elementen, spec-entiteiten.
  _resolveRef (ref, c) {
    if (ref === '@new') return c.lastCreated || null
    const p = c.points.get(ref)
    if (p) return { x: p.x, y: p.y }
    const s = c.segs.get(ref)
    if (s) return { a: s.a, b: s.b }
    const e = this.hooks.state?.()?.entities?.get?.(ref)
    if (!e) return null
    if (e.type === 'point' && e.position) {
      return { x: e.position.x, y: e.position.y }
    }
    const q = e.points
    if (Array.isArray(q) && q.length >= 2
        && fin(q[0]?.x) && fin(q[1]?.x)) {
      return { a: { x: q[0].x, y: q[0].y },
               b: { x: q[1].x, y: q[1].y } }
    }
    return null
  }
  _evalStepCheck (step, newEl, c) {
    if (!step?.check || typeof step.check !== 'object') {
      return { ok: true, info: {} }
    }
    c.lastCreated = newEl || null
    const res = evalGeometryCheck(step.check, (r) => this._resolveRef(r, c))
    return res.ok === true ? res : { ok: false,
      info: res.info || {}, reason: res.reason }
  }
  _fmt (v) { return fin(v) ? v.toFixed(1) : '—' }
  // Feedback: spec-tekst of deterministische default met meetwaarden.
  _stepFeedback (step, ok, info) {
    const f = step.feedback || {}
    if (ok) return f.success || 'Correct — je kunt doorgaan.'
    if (typeof f.fail === 'string' && f.fail.trim()) {
      return f.fail.replaceAll('{d}', this._fmt(info?.d))
        .replaceAll('{ma}', this._fmt(info?.ma))
        .replaceAll('{mb}', this._fmt(info?.mb))
        .replaceAll('{da}', this._fmt(info?.da))
        .replaceAll('{db}', this._fmt(info?.db))
        .replaceAll('{angle}', this._fmt(info?.angle))
    }
    // defaults per kind — nooit alleen rood/groen
    const k = step.check?.kind
    if (k === 'midpoint')
      return `Niet het midden: MA = ${this._fmt(info?.ma)}, `
        + `MB = ${this._fmt(info?.mb)}.`
    if (k === 'equidistant')
      return `Afstanden zijn nog niet gelijk: `
        + `${this._fmt(info?.da)} vs ${this._fmt(info?.db)}.`
    if (k === 'on_segment' || k === 'not_on_segment')
      return `Afstand tot de lijn is ${this._fmt(info?.d)}.`
    if (k === 'perpendicular' || k === 'parallel')
      return `Hoek met de referentie is ${this._fmt(info?.angle)}° `
        + `(gewenst ${k === 'perpendicular' ? '90°' : '0°/180°'}).`
    return 'Dat klopt nog niet — probeer opnieuw.'
  }
  // ---:pointerafhandeling------------------------------------------
  _constructPointer (cx, cy) {
    const c = this.construct
    const w = this._world(cx, cy)
    if (!c || !w) return true
    if (c.done) {
      // WP-23B: na voltooiing zijn draggable onderzoekspunten
      // grijpbaar; alle andere pointers blijven vrij voor
      // drag/predict/choice.
      const hit = this._cDragHit(c, cx, cy)
      if (hit) {
        this.cDrag = { pid: hit.id, onLine: hit.p.onLine || null }
        this._setCursor('grabbing')
        return true
      }
      return false
    }
    const step = this._curStep()
    if (!step) return true
    if (step.action === 'place_point') return this._cPlacePoint(c, step, w)
    if (step.action === 'place_on') return this._cPlaceOn(c, step, w, cx, cy)
    if (step.action === 'connect') return this._cConnect(c, step, cx, cy)
    return true
  }
  _cDragHit (c, cx, cy) {
    let best = null, bd = POINT_SNAP_PX
    for (const [id, p] of c.points) {
      if (id === '__ghost_seg__' || p.draggable !== true) continue
      const s = this._screen({ x: p.x, y: p.y })
      if (!s) continue
      const d = Math.hypot(s.x - cx, s.y - cy)
      if (d <= bd) { bd = d; best = { id, p } }
    }
    return best
  }
  _cDragMove (cx, cy) {
    const c = this.construct, d = this.cDrag
    const w = this._world(cx, cy)
    const p = c && d ? c.points.get(d.pid) : null
    if (!w || !p) { this.cDrag = null; return true }
    let pos = this._clampBounds(w)
    // place_on-punten glijden over hun doellijn; vrije punten
    // blijven binnen de constructie-bounds.
    if (d.onLine && d.onLine.a && d.onLine.b) {
      pos = closestOnSegment(pos, d.onLine.a, d.onLine.b).point
    }
    p.x = pos.x; p.y = pos.y
    this._syncBuilt()
    this.hooks.render?.()
    return true
  }
  // WP-23B: declaratieve visuele/meta-eigenschappen van een
  // stap → punt. measure/split draggable.onLine bepalen wat er
  // ná plaatsing zichtbaar en manipuleerbaar is.
  _pointMeta (pt, step) {
    pt.mname = step.id
    if (Array.isArray(step.measure) && step.measure.length)
      pt.measure = step.measure.slice(0, 3)
    if (typeof step.show_parts === 'string' && step.show_parts)
      pt.split = step.show_parts
    if (step.draggable === true) {
      pt.draggable = true
      pt.onLine = null
    }
  }
  _cPlacePoint (c, step, w) {
    const p = this._clampBounds(w)
    const id = step.id
    c.points.set(id, { x: p.x, y: p.y, step: c.stepIndex })
    this._pointMeta(c.points.get(id), step)
    c.history.push({ kind: 'point', id, step: c.stepIndex })
    const r = this._evalStepCheck(step, { x: p.x, y: p.y }, c)
    c.feedback = this._stepFeedback(step, r.ok, r.info)
    c.feedbackOk = r.ok
    if (r.ok) {
      c.lastCreated = { x: p.x, y: p.y }
      // WP-23D snap_exact: bij een geslaagde midpoint-check
      // SNAPT het punt exact op het midden — anders toont de
      // AM/MB-split valselijk ongelijke waarden (MA=7.5, MB=8.5)
      // terwijl de constructie "klopt".
      if (step.snap_exact === true) this._snapPointExact(c, step, r.info)
    }
    this._syncBuilt()
    this._renderConstructPanel()
    this.hooks.render?.()
    if (r.ok) this._advanceConstruct()
    return true
  }
  _cPlaceOn (c, step, w, cx, cy) {
    // Doel-segment: '@new'-onafhankelijk — target is entity-id of
    // 'seg_<vorige stap>'.
    const target = this._resolveRef(step.target, c)
    if (!target || !target.a || !target.b) {
      c.feedback = 'Doellijn niet gevonden.'
      this._renderConstructPanel()
      return true
    }
    const q = closestOnSegment(w, target.a, target.b)
    const sc = this._screen(w)
    const snapPx = fin(step.snap_tol) ? step.snap_tol : SNAP_PX
    if (!sc) return true
    const sq = this._screen(q.point)
    if (!sq || Math.hypot(sq.x - sc.x, sq.y - sc.y) > snapPx) {
      c.feedback = 'Klik dichter bij de doellijn.'
      c.feedbackOk = false
      this._renderConstructPanel()
      return true
    }
    const n = (c.counts.get(step.id) || 0) + 1
    const pid = `${step.id}_${n}`
    c.points.set(pid, { x: q.point.x, y: q.point.y,
                       step: c.stepIndex })
    const pt = c.points.get(pid)
    this._pointMeta(pt, step)
    // place_on + draggable: punt glijdt over de doellijn zelf.
    if (step.draggable === true && target.a && target.b) {
      pt.onLine = { a: { x: target.a.x, y: target.a.y },
                    b: { x: target.b.x, y: target.b.y } }
    }
    const r = this._evalStepCheck(step, { x: q.point.x, y: q.point.y }, c)
    c.feedback = this._stepFeedback(step, r.ok, r.info)
    c.feedbackOk = r.ok
    c.history.push({ kind: 'point', id: pid, step: c.stepIndex })
    if (r.ok) {
      c.counts.set(step.id, n)
      const need = fin(step.repeats) ? step.repeats : 1
      if (n >= need) this._advanceConstruct()
    }
    this._syncBuilt()
    this._renderConstructPanel()
    this.hooks.render?.()
    return true
  }
  _cConnectCandidates (c) {
    // Punten waar een verbindingslijn tussen mag lopen:
    // spec-punt-entiteiten + student-punten.
    const out = []
    const st = this.hooks.state?.()
    st?.entities?.forEach?.((e, id) => {
      if (e.type === 'point' && e.position
          && fin(e.position.x)) {
        out.push({ id, pos: e.position })
      }
    })
    for (const [id, p] of c.points) out.push({ id, pos: p })
    return out
  }
  _cPickPoint (c, cx, cy) {
    let best = null, bd = POINT_SNAP_PX
    for (const cand of this._cConnectCandidates(c)) {
      const s = this._screen(cand.pos)
      if (!s) continue
      const d = Math.hypot(s.x - cx, s.y - cy)
      if (d <= bd) { bd = d; best = cand }
    }
    return best
  }
  _cConnect (c, step, cx, cy) {
    const pick = this._cPickPoint(c, cx, cy)
    if (!pick) {
      c.feedback = 'Klik op een punt — verbind twee bestaande punten.'
      c.feedbackOk = false
      this._renderConstructPanel()
      return true
    }
    if (!c.pending) {
      c.pending = pick
      c.feedback = `Eerste punt: ${pick.id}. Kies nu een tweede punt.`
      c.feedbackOk = true
      this._renderConstructPanel()
      return true
    }
    if (pick.id === c.pending.id) {
      c.feedback = 'Kies een ánder punt — een punt verbind je niet met zichzelf.'
      c.feedbackOk = false
      this._renderConstructPanel()
      return true
    }
    const sid = `seg_${step.id}`
    const pendingId = c.pending.id
    const a = this._resolveRef(pendingId, c)
    const b = this._resolveRef(pick.id, c)
    if (!a || !b) { c.pending = null; return true }
    const seg = { a: { x: a.x, y: a.y }, b: { x: b.x, y: b.y },
                  step: c.stepIndex,
                  // WP-23D: endpoint-ids voor snap_exact — het
                  // student-punt dat na een succes-snap
                  // meebewijst moet meebewegen.
                  ends: { a: pendingId, b: pick.id } }
    // must_include: vereiste eindpunten (bijv. M voor de middellijn)
    const need = Array.isArray(step.must_include) ? step.must_include : []
    const ids = [c.pending.id, pick.id]
    const missing = need.filter((r) => !ids.includes(r))
    c.segs.set(sid, seg)
    c.history.push({ kind: 'seg', id: sid, step: c.stepIndex })
    c.pending = null
    const r = missing.length
      ? { ok: false, info: {}, reason: 'must_include' }
      : this._evalStepCheck(step, { a: seg.a, b: seg.b }, c)
    c.feedback = missing.length
      ? `De lijn moet door ${missing.join(', ')} lopen — pas de puntenkeuze aan.`
      : this._stepFeedback(step, r.ok, r.info)
    c.feedbackOk = r.ok
    // WP-23C: afgeleide visuals (doortrokken lijn, rechthoek)
    // MOETEN er vóór de paint zijn — playback is gepauzeerd,
    // dus zonder render() blijft het canvas stale tot de
    // volgende pointer-actie..extend/angle/selectie dan pas
    // sync+render, daarna pas advance.
    if (r.ok) {
      // WP-23D snap_exact: vóór extend/right_angle — de
      // doortrokken lijn en marker gebruiken de gecorrigeerde
      // (exact loodrechte) geometrie.
      if (step.snap_exact === true) this._snapSegExact(c, step, sid)
      if (step.extend === true) this._extendSeg(c, sid, c.segs.get(sid))
      if (typeof step.right_angle_at === 'string'
          && typeof step.right_angle_with === 'string') {
        this._addRightAngle(c, step, sid)
      }
    }
    this._syncBuilt()
    this._renderConstructPanel()
    this.hooks.render?.()
    if (r.ok) this._advanceConstruct()
    return true
  }
  // 'extend': de getekende verbindingslijn oneindig doortrekken
  // (geknipt op bounds) als eigen seg 'full_<sid>' — dessa kan
  // daarna target zijn voor place_on.
  _extendSeg (c, sid, seg) {
    const b = this.hooks.bounds?.() || this._bounds()
    const clip = clipLineToBounds(seg.a, seg.b, b)
    if (!clip) return
    const fid = `full_${sid}`
    c.segs.set(fid, { a: clip.a, b: clip.b,
                      step: c.stepIndex, role: 'full' })
    c.history.push({ kind: 'seg', id: fid, step: c.stepIndex })
  }
  _dirFrom (c0, p1) {
    const dx = p1.x - c0.x, dy = p1.y - c0.y
    const l = Math.hypot(dx, dy)
    return l > 1e-9 ? { x: dx / l, y: dy / l } : null
  }
  // 'right_angle_at'/'right_angle_with': klein vierkantje in het
  // snijpunt van de nieuwe seg en een reeds bestaande seg.
  _addRightAngle (c, step, sid) {
    const s = c.segs.get(sid)
    const other = this._resolveRef(step.right_angle_with, c)
    const cp = this._resolveRef(step.right_angle_at, c)
    if (!s || !other || !other.a || !other.b || !cp) return
    // De hoek zit in het snijpunt — het punt mag óók in het
    // midden van een segment liggen (M is midpoint van AB).
    const onSeg = (g) => distToSegment(cp, g.a, g.b) < 0.05
    if (!onSeg(s) || !onSeg(other)) return
    const far = (g) => dist(cp, g.a) >= dist(cp, g.b) ? g.a : g.b
    const u = this._dirFrom(cp, far(other))
    const v = this._dirFrom(cp, far(s))
    if (!u || !v) return
    c.marks.push({ kind: 'ra', step: c.stepIndex,
                   points: rightAnglePoints(cp, u, v, 0.55) })
    c.history.push({ kind: 'mark',
                     id: `ra_${c.marks.length}`, step: c.stepIndex })
  }
  // WP-23D snap_exact — decimal-correctie: een tolerante check
  // (midpoint ±0.7, loodrecht ±6°) mag slagen, maar de getoonde
  // constructie moet wiskundig exact zijn. Op succes snapt het
  // element naar de canonieke oplossing van de check:
  //   place_point+midpoint  → punt exact op midpoint(A,B)
  //   connect+perpendicular → segment exact loodrecht op de
  //                           referentie, scharnierend op het
  //                           endpoint dat op de referentie ligt
  _snapPointExact (c, step, info) {
    const id = step.id
    const pt = c.points.get(id)
    if (!pt || !info || !info.mid) return
    pt.x = info.mid.x; pt.y = info.mid.y
    c.lastCreated = { x: pt.x, y: pt.y }
  }
  _snapSegExact (c, step, sid) {
    const chk = step.check || {}
    if (chk.kind !== 'perpendicular') return
    const s = c.segs.get(sid)
    const ref = this._resolveRef(chk.segment2, c)
    if (!s || !ref || !ref.a || !ref.b) return
    // Scharnier = endpoint dat op de referentielijn ligt (M op AB).
    const dA = distToSegment(s.a, ref.a, ref.b)
    const dB = distToSegment(s.b, ref.a, ref.b)
    const cornerIsA = dA <= dB
    const corner = cornerIsA ? s.a : s.b
    const other = cornerIsA ? s.b : s.a
    const rdx = ref.b.x - ref.a.x, rdy = ref.b.y - ref.a.y
    const rl = Math.hypot(rdx, rdy)
    const ol = Math.hypot(other.x - corner.x, other.y - corner.y)
    if (rl < 1e-9 || ol < 1e-9) return
    let px = -rdy / rl, py = rdx / rl
    // Behoud de-zijde: draai 180° als nodig.
    if (px * (other.x - corner.x) + py * (other.y - corner.y) < 0) {
      px = -px; py = -py
    }
    const snapped = { x: corner.x + px * ol,
                      y: corner.y + py * ol }
    if (cornerIsA) { s.a = { x: corner.x, y: corner.y }; s.b = snapped }
    else { s.b = { x: corner.x, y: corner.y }; s.a = snapped }
    // Het student-punt dat de vrije kant vastlegt meebewegen.
    const endId = s.ends ? (cornerIsA ? s.ends.b : s.ends.a) : null
    const pt = endId ? c.points.get(endId) : null
    if (pt) { pt.x = snapped.x; pt.y = snapped.y }
  }
  _advanceConstruct () {
    const c = this.construct
    if (!c) return
    c.stepIndex += 1
    c.pending = null
    const steps = c.def.steps || []
    if (c.stepIndex >= steps.length) this._completeConstruct()
    else {
      this._renderConstructPanel()
      this._syncBuilt()
      // WP-23C: playback is gepauzeerd — elke constructiestaat-
      // wijziging moet expliciet gepaint worden.
      this.hooks.render?.()
    }
  }
  _completeConstruct () {
    const c = this.construct
    const d = c.def
    this.resolved.add(d.id)
    c.done = true   // pointer-routing stopt; panel blijft voor feedback
    // Optionele reveal: ghost van de echte constructie ter vergelijking.
    if (d.reveal && typeof d.reveal === 'object') {
      const ghost = this._buildReveal(d.reveal, c)
      if (ghost) c.points.set('__ghost_seg__', ghost)
    }
    this._syncBuilt()
    c.feedback = d.success_feedback
      || 'Constructie gelukt — je hebt de eigenschap zelf ontdekt.'
    c.feedbackOk = true
    this._renderConstructPanel()
    this.hooks.render?.()
    this.hooks.play?.()   // hervat playback na voltooiing
  }
  _buildReveal (rev, c) {
    // Alleen 'perp_bisector' is gevalideerd; segment-ref vereist.
    const s = this._resolveRef(rev.segment, c)
    if (!s || !s.a || !s.b) return null
    const m = midpoint(s.a, s.b)
    const dx = s.b.x - s.a.x, dy = s.b.y - s.a.y
    const len = Math.hypot(dx, dy)
    if (len < 1e-9) return null
    // Richting loodrecht, gelijke lengte als AB, gecentreerd op M.
    const ux = -dy / len, uy = dx / len
    const half = len * 0.75
    return { a: { x: m.x - ux * half, y: m.y - uy * half,
                  step: -1, _seg: true },
             b: { x: m.x + ux * half, y: m.y + uy * half,
                  step: -1, _seg: true } }
  }
  // Student-elementen → entity-dict voor de renderer.
  // WP-23B: naast de letterlijke student-primitieven komen hier
  // de afgeleide visuals bij — doortrokken lijn ('full'),
  ///am/mb-splitsing, afstandslijnen+labels (measure) en
  // rechthoekmarkers. Alles wordt elke sync opnieuw uit de
  // sessiestaat berekend → live correct tijdens drag.
  _builtEntities () {
    const c = this.construct
    const map = new Map()
    if (!c) return map
    const safe = (s) => String(s).replace(/[^A-Za-z0-9_]/g, '_')
    const segEnt = (eid, a, b, color, w) => map.set(eid, {
      id: eid, type: 'segment', visible: true,
      points: [{ x: a.x, y: a.y }, { x: b.x, y: b.y }],
      style: { color, lineWidth: w } })
    const lblEnt = (eid, x, y, text, color, size) => map.set(eid, {
      id: eid, type: 'label', visible: true,
      position: { x, y }, expression: String(text),
      style: { color, fontSize: size } })
    for (const [id, p] of c.points) {
      if (id === '__ghost_seg__') continue
      const eid = `cxp_${safe(id)}`
      map.set(eid, { id: eid, type: 'point', visible: true,
        position: { x: p.x, y: p.y },
        style: { color: '#fbbf24', radius: 5 } })
      lblEnt(`cxl_${eid}`, p.x + 0.45, p.y - 0.45,
             p.mname || id, '#fde68a', 14)
    }
    for (const [id, s] of c.segs) {
      const eid = `cxs_${safe(id)}`
      const full = s.role === 'full'
      segEnt(eid, s.a, s.b,
            full ? '#fb923c' : '#7aa2ff', full ? 3 : 2.5)
    }
    for (const [id, p] of c.points) {
      if (id === '__ghost_seg__') continue
      if (typeof p.split === 'string' && p.split) {
        this._emitSplit(map, c, id, p, safe, segEnt, lblEnt)
      }
      if (Array.isArray(p.measure) && p.measure.length) {
        this._emitMeasures(map, c, id, p, safe, segEnt, lblEnt)
      }
    }
    for (const [i, m] of (c.marks || []).entries()) {
      if (m.kind === 'ra' && Array.isArray(m.points)
          && m.points.length >= 3) {
        map.set(`cxm_ra_${i}`, { id: `cxm_ra_${i}`,
          type: 'polygon', visible: true, points: m.points,
          style: { color: '#f472b6', lineWidth: 1.5 } })
      }
    }
    // Ghost-reveal als eigen segment (translucent).
    const g = c.points.get('__ghost_seg__')
    if (g && g.a && g.b) {
      map.set('cxg_bisector', { id: 'cxg_bisector', type: 'segment',
        visible: true,
        points: [{ x: g.a.x, y: g.a.y }, { x: g.b.x, y: g.b.y }],
        style: { color: '#34d399', lineWidth: 1.5 } })
    }
    return map
  }
  // 'split': punt splitst een bestaand segment visueel in twee
  // delen (bv. M op AB → AM en MB) met afstandslabels.
  _emitSplit (map, c, id, p, safe, segEnt, lblEnt) {
    const s = this._resolveRef(p.split, c)
    if (!s || !s.a || !s.b) return
    const name = p.mname || id
    ;[s.a, s.b].forEach((e, i) => {
      const eid = `cxs_split_${safe(id)}_${i}`
      segEnt(eid, p, e, '#2dd4bf', 3)
      const en = this._pointNameAt(e, c, id) || '?'
      lblEnt(`cxl_${eid}`, (p.x + e.x) / 2, (p.y + e.y) / 2 - 0.35,
             `${name}${en} = ${this._fmt(dist(p, e))}`,
             '#5eead4', 12)
    })
  }
  // 'measure': live afstandslijnen + labels naar 1-3 refs —
  // herberekend bij elke sync, dus correct tijdens drag.
  _emitMeasures (map, c, id, p, safe, segEnt, lblEnt) {
    const name = p.mname || id
    const cols = ['#a78bfa', '#34d399', '#f472b6']
    p.measure.forEach((ref, i) => {
      const t = this._resolveRef(ref, c)
      if (!t) return
      let tp = null
      if (t.a && t.b) tp = closestOnSegment(p, t.a, t.b).point
      else if (fin(t.x)) tp = t
      if (!tp) return
      const eid = `cxm_${safe(id)}_${safe(ref)}`
      segEnt(eid, p, tp, cols[i % cols.length], 1.5)
      const rn = String(ref).replace(/^@/, '') || '?'
      lblEnt(`cxl_${eid}`, (p.x + tp.x) / 2 + 0.3,
             (p.y + tp.y) / 2 - 0.3,
             `${name}${rn} = ${this._fmt(dist(p, tp))}`,
             cols[i % cols.length], 12)
    })
  }
  // Naam van een punt op positie pos (student of spec-entity) —
  // voor labels als 'AM = 8.0'.
  _pointNameAt (pos, c, selfId) {
    for (const [id, p] of c.points) {
      if (id === selfId || id === '__ghost_seg__') continue
      if (Math.hypot(p.x - pos.x, p.y - pos.y) < 0.05) {
        return p.mname || id
      }
    }
    const st = this.hooks.state?.()
    let found = null
    st?.entities?.forEach?.((e, id) => {
      if (found || e.type !== 'point' || !e.position) return
      if (Math.hypot(e.position.x - pos.x,
                     e.position.y - pos.y) < 0.05) found = id
    })
    return found
  }
  _syncBuilt () {
    const map = this._builtEntities()
    this._lastBuilt = map
    this.hooks.syncBuilt?.(map)
  }
  // ---:panel --------------------------------------------------------
  _renderConstructPanel () {
    const c = this.construct
    this._closePanel()
    const doc = this.hooks.document || (typeof document !== 'undefined' ? document : null)
    if (!c || !doc) return
    const d = c.def
    const steps = d.steps || []
    const el = doc.createElement('div')
    el.className = 'math-interaction-panel math-construct-panel'
    el.style.cssText = 'position:fixed;left:50%;bottom:18px;transform:translateX(-50%);'
      + 'max-width:min(560px,92vw);background:#0f1a2e;border:1px solid #33507e;'
      + 'border-radius:14px;padding:14px 16px;color:#e6eefc;font:14px/1.45 system-ui,sans-serif;'
      + 'box-shadow:0 8px 30px rgba(0,0,0,.5);z-index:60'
    const head = doc.createElement('div')
    head.style.cssText = 'display:flex;justify-content:space-between;gap:12px;align-items:baseline'
    const title = doc.createElement('div')
    title.style.cssText = 'font-weight:600'
    title.textContent = d.prompt || 'Constructie'
    const prog = doc.createElement('div')
    prog.style.cssText = 'color:#8aa4c8;font-size:12px;white-space:nowrap'
    prog.textContent = `Stap ${Math.min(c.stepIndex + 1, steps.length)}/${steps.length}`
    head.appendChild(title); head.appendChild(prog)
    el.appendChild(head)
    const step = this._curStep()
    const instr = doc.createElement('div')
    instr.style.cssText = 'margin:8px 0;color:#cfe0ff'
    instr.textContent = step
      ? (step.instruction || step.label || '')
      : (d.success_feedback || 'Klaar — jeconstructie klopt.')
    el.appendChild(instr)
    if (c.feedback) {
      const fb = doc.createElement('div')
      fb.style.cssText = 'margin:6px 0;font-weight:600;'
        + (c.feedbackOk ? 'color:#9fd0a8' : 'color:#f0b8a8')
      fb.textContent = c.feedback
      el.appendChild(fb)
    }
    const row = doc.createElement('div')
    row.style.cssText = 'display:flex;gap:8px;margin-top:8px'
    const undo = doc.createElement('button')
    undo.type = 'button'; undo.textContent = '↶ Ongedaan'
    undo.style.cssText = 'background:#1d3355;border:1px solid #44649c;color:#dbeafe;'
      + 'border-radius:9px;padding:6px 10px;font:inherit;cursor:pointer'
    undo.addEventListener('click', () => this._constructUndo())
    const reset = doc.createElement('button')
    reset.type = 'button'; reset.textContent = 'Reset'
    reset.style.cssText = undo.style.cssText
    reset.addEventListener('click', () => this._constructReset())
    const close = doc.createElement('button')
    close.type = 'button'; close.textContent = 'Sluiten ×'
    close.style.cssText = 'margin-left:auto;background:none;border:none;'
      + 'color:#8aa4c8;cursor:pointer;font:inherit'
    close.addEventListener('click', () => this._closePanel())
    row.append(undo, reset, close)
    el.appendChild(row)
    doc.body.appendChild(el)
    this.panelEl = el
    this.panelKind = 'construct'
  }
  _constructUndo () {
    const c = this.construct
    if (!c || c.done || !c.history.length)
      { this._renderConstructPanel(); return }
    // Ga terug naar de stap van het laatste element: verwijder alle
    // elementen van die stap en latere stappen, zet stapIndex terug.
    const last = c.history[c.history.length - 1]
    const targetStep = last.step
    for (const [id, p] of [...c.points]) {
      const st = (typeof p.step === 'number') ? p.step : -1
      if (st >= targetStep) c.points.delete(id)
    }
    for (const [id, s] of [...c.segs]) {
      const st = (typeof s.step === 'number') ? s.step : -1
      if (st >= targetStep) c.segs.delete(id)
    }
    c.history = c.history.filter((h) => h.step < targetStep)
    c.marks = (c.marks || []).filter((m) => m.step < targetStep)
    c.counts.clear()
    c.stepIndex = targetStep
    c.pending = null
    c.feedback = ''
    this._syncBuilt()
    this._renderConstructPanel()
    this.hooks.render?.()
  }
  _constructReset () {
    const c = this.construct
    if (!c || c.done) return
    c.stepIndex = 0
    c.points.clear(); c.segs.clear()
    c.marks = []
    c.counts.clear(); c.history.length = 0
    c.pending = null; c.feedback = ''; c.feedbackOk = true
    c.lastCreated = null
    this._syncBuilt()
    this._renderConstructPanel()
    this.hooks.render?.()
  }
  // WP-23D — volledige replay-reset: alle interactie-status
  // (constructie, drag, predict/choice-antwoorden, panels,
  // extraEntities) terug naar de schone beginsituatie. De
  // spec zelf wordt nooit gemuteerd; parameters resets de
  // preview-store via runtime.resetParameters().
  reset () {
    this.drag = null
    this.cDrag = null
    this.hoverId = null
    this.resolved.clear()
    this.fired.clear()
    this.construct = null
    this._lastBuilt = null
    this._closePanel()
    this._syncBuilt()
    this._setCursor(null)
  }
  dispose () {
    this._closePanel()
    this.construct = null
    this._syncBuilt()
    if (this.canvas) {
      this.canvas.removeEventListener?.('pointerdown', this._down)
      this.canvas.removeEventListener?.('pointermove', this._move)
      window.removeEventListener?.('pointermove', this._move)
      window.removeEventListener?.('pointerup', this._up)
      this._setCursor(null)
    }
    this.drag = null
    this.cDrag = null
  }
}
