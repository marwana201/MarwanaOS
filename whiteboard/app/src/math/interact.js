// MathOverlay — interactielaag voor wiskundige objecten.
// Een transparante canvas boven het Quickdraw-tekenvlak (z-index 25,
// onder .qd-ui z-40).(pointer-events staat UITexcept in insert/select-modus,
// waardoor Quickdraw-traits ongewijzigd blijven.
// Tekent: selectieranden, sleep-preview en lopende invoer (rubberlijn).

import { OBJECT_TYPES, createObject, translateObject, hitTestObject, mathObjects, mutateMath, beginMathGesture, commitMathGesture, abortMathGesture, editablePtIndices, recomputeDerived, objectMathBounds, restoreMathObjects, isDerivedObject, resolveDependencies, propagateMath, createConstructObject, solveConstructObject, anchorGeomOf, CONSTRUCT_TYPES } from './objects.js'
import { GEO_STATUS } from './solve.js'
import { resolveAnchors } from './deps.js'
import { clipInfinite } from './objectRender.js'

// G0-C.1: teller voor tests/benchmarks — bewijst dat graph+rep
// één× per gebaar worden opgebouwd en subtree-propagatie per
// pointermove draait zonder full rebuild.
export const geoGestureStats = { builds: 0, propagates: 0 }
import { uniPush, uniUndo, uniRedo } from '../history.js'
import { mathToPage, pageToMath, mathViewportBounds } from './transform.js'
import { buildSnapData, snapResolve } from './snap.js'
import { buildSceneSnapData, snapPageResolve } from '../snap.js'
import { compileFunc, funcY } from './func.js'
import { FONTS, pageBounds, newId } from '../../../quickdraw/packages/core/src/index.js'
import { isEditable } from '../dom.js'
import { marqueeHits } from '../../../quickdraw/packages/core/src/shapes.js'
import { clamp } from '../../../quickdraw/packages/core/src/geometry.js'
import {
  cmapModeEnter, cmapModeExit, cmapDown, cmapMove, cmapUp,
  cmapKey, cmapDbl, cmapContextItems,
  cmapRefs, cmapGestureActive, cmapSelectHit, cmapSelHas, cmapSelToggle,
  cmapSelSet, cmapBeginNodeDrag, cmapBeginResize, cmapMarqueeHits,
  cmapSelSnapshot, cmapSelRestore, cmapSelAssign, cmapSelectAll,
  cmapSelCount, cmapSelNodes, cmapMapsJson,
  cmapDeleteSelection, cmapDuplicateSelection,
} from '../conceptmap/interact.js'
import { restoreConceptMaps, abortConceptGesture } from '../conceptmap/model.js'
import { renderConceptChrome, renderCmapSelection, cmapResizeCursor } from '../conceptmap/render.js'

// tweevinger-camera in overlay-eigen modi (WP-TOUCH-01): dezelfde
// classificatie als de QD-editor — pan (middelpunt-reis) en pinch
// (afstandsverandering) zijn exclusieve, sticky modi; de eerste
// PINCH_CLASSIFY_PX aan évidente beweging beslist. Een pan zoomt
// nooit per ongeluk en een pinch pan niet.
const ZOOM_MIN = 0.05
const ZOOM_MAX = 8
const PINCH_CLASSIFY_PX = 14

export class MathOverlay {
  // hooks: { getEditor(), getPage(), getCfg(), onSceneChanged() }
  constructor(boardEl, hooks) {
    this.board = boardEl
    this.hooks = hooks
    this.canvas = document.createElement('canvas')
    this.canvas.className = 'math-overlay'
    this.canvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;z-index:25;pointer-events:none;touch-action:none'
    boardEl.appendChild(this.canvas)
    this.ctx = this.canvas.getContext('2d')
    this.mode = 'none' // 'none' | 'insert' | 'select'
    this.armed = null   // {type, pts:[math...], need}
    this.selection = new Set()
    this.drag = null    // {ids, lastMath, moved, bounds, centerOff, corr, snapOid}
    this.vdrag = null   // {id, idx, moved} — vertex-sleep (B1)
    this.mdrag = null   // mixed translate (3C.9U3-C): {qIds,mIds,origQ,origM,tok,…}
    this.hover = null
    this._snapCtx = null // {v, data} — math-ruimte snap-cache (insert/vdrag)
    this._snapInd = null // {x, y, label} — actieve snap-indicator (math-coörd.)
    this._snapGuide = null // {v,h} — uitlijningslijnen in PAGINA-coörd. (overlay-only)
    this._snapOid = null  // hysterese: oid van de vorige snap (3C.9S1)
    this._qdSnap = null   // {guide,point,label} — QD-snapvisuals in PAGINA-coörd. (3C.9S2-B)
    this._sceneSnapCtx = null // {v, cv, page, data} — unified scene-cache (3C.9S1)
    this._pickId = null  // function-id in 'punt op grafiek'-modus (B4)
    this._pickInfo = null // {x, y, fy} — live pick-voorvertoning
    this._pointers = new Set() // actieve pointerIds (multi-touch guard)
    this._activePid = null   // pointerId die de lopende interactie bezit
    this._ptrPos = new Map() // pointerId → {x,y} overlay-rel (pinch-paren)
    this._ptrType = new Map() // pointerId → pointerType ('touch'Only pinnet)
    this._pinch = null       // lopende tweevinger-camera-gesture
    this._raf = 0 // geplande render-frame (pointermove-batching)
    // unified select (3C.9U2-A): overlay is enige pointer-eigenaar in
    // select-modus. QD-georiënteerde gebaren worden als synthetische
    // PointerEvents doorgezet naar ed.canvas; lege ruimte = unified
    // marquee over beide domeinen; gemengde selectie blokkeert sleeps.
    this._qdFwd = null   // pointerId van een aan QD overgedragen gebaar
    this._qHold = null   // {id,handle,shift,sx,sy,moved} mixed-selectie quarantine
    this._marquee = null // {additive,active,rect,x0,y0,sx,sy,baseQ,baseM}
    this._prevQdTool = null // QD-tool voor select-modus (wordt hersteld)
    this._geo = null      // G0-C: resolveAnchors-resultaat van lopende drag
    this._bind()
  }

  // pointermove komtotted:?malen per seconde binnen; render() bundelen
  // tot één draw per frame. render() leest live state, dus uitgesteld
  // renderen is veilig en visueel identiek.
  // publeke alias: externe lagen (SnapBridge) vragen een render-frame
  // aan zonder de private queueRender aan te raken
  queueRender() { this._queueRender() }

  _queueRender() {
    if (this._raf) return
    this._raf = requestAnimationFrame(() => { this._raf = 0; this.render() })
  }

  _flushRender() {
    if (this._raf) { cancelAnimationFrame(this._raf); this._raf = 0 }
    this.render()
  }

  _state() { this.hooks.onStateChange?.() }

  _bind() {
    const cv = this.canvas
    cv.addEventListener('pointerdown', (e) => this._down(e))
    cv.addEventListener('pointermove', (e) => this._move(e))
    window.addEventListener('pointerup', (e) => this._up(e))
    window.addEventListener('pointercancel', (e) => this._pointerGone(e))
    cv.addEventListener('contextmenu', (e) => this._context(e))
    cv.addEventListener('dblclick', (e) => this._dbl(e))
    // capture-fase + stopImmediatePropagation: Delete/Esc in math-modus
    // mogen de Quickdraw-editor nooit bereiken
    window.addEventListener('keydown', (e) => this._key(e), true)
  }

  destroy() {
    if (this.mode === 'cmap') cmapModeExit(this)
    if (this._raf) { cancelAnimationFrame(this._raf); this._raf = 0 }
    this.canvas.remove()
  }

  // ---------- modi ----------
  setMode(mode, type = null) {
    // lopende math-drags annuleren + pre-gesture staat herstellen
    // (modustoewijzing mag nooit een half-afgeronde sleep achterlaten)
    this._abortGestures()
    // conceptmap-runtime opruimen bij moduswissel (paginawissel,
    // toolbar, Escape): editor+draf+selectie leven alleen in 'cmap'
    if (this.mode === 'cmap' && mode !== 'cmap') cmapModeExit(this)
    if (mode === 'cmap') cmapModeEnter(this)
    this.mode = mode
    this.armed = null
    this.drag = null
    this.vdrag = null
    this._snapInd = null
    this._snapGuide = null
    this._pickId = null
    this._pickInfo = null
    this._qdFwd = null
    this._qHold = null
    this._marquee = null
    this._geo = null
    this._pinch = null // camera-gesture overleeft een moduswissel niet
    // unified select (3C.9U2-A): select-modus bedient QD shapes via
    // doorzetting — dat vereist QD's eigen 'select'-tool.
    // De vorige tool wordt bij verlaten van de modus hersteld.
    const ed = this.hooks.getEditor?.()
    const canTool = typeof ed?.setTool === 'function'
    if (mode === 'select') {
      if (canTool && ed.tool !== 'select') { this._prevQdTool = ed.tool; ed.setTool('select') }
      else this._prevQdTool = null
    } else if (this._prevQdTool != null && canTool) {
      ed.setTool(this._prevQdTool)
      this._prevQdTool = null
    }
    this.selection.clear()
    // cmap-selectie is net als de math-selectie runtime-state: 'select'
    // en 'cmap' zijn de twee selectiemodi die 'm delen; elke andere
    // modus (insert/none) reset hem zodat er geen onzichtbare
    // selectieranden achterblijven
    if (mode !== 'select' && mode !== 'cmap' && this._cmap) {
      cmapSelAssign(this, null)
    }
    this.canvas.style.pointerEvents = mode === 'none' ? 'none' : 'auto'
    this.canvas.style.cursor = mode === 'insert' ? 'crosshair'
      : (mode === 'select' || mode === 'cmap') ? 'default' : 'none'
    this._flushRender()
    this.hooks.onSelectionChange?.()
    this._state()
  }

  armInsert(type, extra = null) {
    const def = OBJECT_TYPES[type]
    if (!def) return
    this.setMode('insert')
    this.armed = { type, pts: [], need: Math.max(def.clicks, def.minPts || 0), extra }
    this.render()
    this._state()
  }

  // ---------- constructiegeometrie (G0-C) ----------
  // Anker-objecten aanklikken i.p.v. vrije punten plaatsen.
  // armed.construct = {anchors:[id…], viaPoints:bool, cursor:{x,y}}
  armConstruct(type, opts = {}) {
    if (!CONSTRUCT_TYPES.has(type)) return
    this.setMode('insert')
    // G0-D3: branch-optie (alleen angleBisector gebruikt hem);
    // typeLabel maakt de gekozen variant vóór creatie zichtbaar
    const branch = opts.branch === 'external' ? 'external' : null
    const base = OBJECT_TYPES[type]?.label || type
    this.armed = {
      type, construct: true,
      anchors: [], viaPoints: false, cursor: null,
      branch,
      typeLabel: type === 'angleBisector'
        ? `${base} (${branch === 'external' ? 'extern' : 'intern'})`
        : base,
      // G0-D2: linedef-tellers — ldone = voltooide lijndefinities,
      // ptBuf = 0/1/2 punten in de lopende punte-gedefineerde
      // lijn, ptPicked = punt voor perpFoot, keepN = anchors.length
      // na de eerste linedef (terugval bij ongeldig snijpunt)
      ldone: 0, ptBuf: 0, ptPicked: false, keepN: 0,
      // G0-D4: lineCircleIntersection — cirkel stap + branch-pick
      circlePicked: false, pickMode: false,
      need: OBJECT_TYPES[type]?.label || type,
    }
    this._constructHint()
    this.render()
    this._state()
  }

  // hint-tekst voor chip/render — status van het ankerscherm
  _constructHint() {
    const a = this.armed
    if (!a?.construct) return
    const n = a.anchors.length
    if (a.type === 'midpoint' || a.type === 'perpBisector' || a.type === 'lineThrough'
        || a.type === 'angleBisector' || a.type === 'circle3pts'
        || a.type === 'centroid' || a.type === 'incenter' || a.type === 'circumcenter') {
      // G0-D5: lineThrough = 2 punten; circle3pts/G0-D7-centra = 3 punten
      const steps = a.type === 'angleBisector'
        ? ['kies punt A', 'kies hoekpunt V', 'kies punt B']
        : (a.type === 'circle3pts' || a.type === 'centroid' || a.type === 'incenter' || a.type === 'circumcenter')
          ? ['kies punt A', 'kies punt B', 'kies punt C']
          : ['kies punt A', 'kies punt B']
      a.hint = steps[Math.min(n, steps.length - 1)]
    } else if (a.type === 'lineIntersection') {
      // twee lijndefinities (elk: lijn-object of punt+punt)
      if ((a.ldone || 0) === 0) {
        a.hint = (a.ptBuf || 0) === 1
          ? 'kies punt B (einde eerste lijndefinitie)'
          : 'kies eerste lijn of punt A'
      } else if ((a.ptBuf || 0) === 1) {
        a.hint = 'kies punt B (einde tweede lijndefinitie)'
      } else {
        a.hint = 'kies tweede lijn of punt'
      }
    } else if (a.type === 'perpFoot') {
      // eerst het punt, daarna één lijndefinitie
      if (!a.ptPicked) a.hint = 'kies punt P'
      else if ((a.ptBuf || 0) === 1) a.hint = 'kies punt B (lijndefinitie)'
      else if ((a.ldone || 0) === 0) a.hint = 'kies lijn of punt A'
      else a.hint = 'klik om af te ronden'
    } else if (a.type === 'lineCircleIntersection') {
      // G0-D4: lijndefinitie → cirkel → vrije tak-keuze
      if (a.pickMode) a.hint = 'klik bij snijpunt 1 of 2'
      else if ((a.ldone || 0) === 0) {
        a.hint = (a.ptBuf || 0) === 1
          ? 'kies punt B (einde lijndefinitie)'
          : 'kies lijn of punt A'
      } else {
        a.hint = 'kies cirkel'
      }
    } else if (a.type === 'tangentAt') {
      // G0-D6: één cirkel-klik volstaat
      a.hint = 'kies cirkel'
    } else if (a.type === 'tangentFromPoint') {
      // G0-D6: punt → cirkel → vrije tak-keuze (pickMode)
      if (a.pickMode) a.hint = 'klik bij de gewenste raaklijn'
      else if (a.anchors.length === 0) a.hint = 'kies punt P'
      else a.hint = 'kies cirkel'
    } else {
      // parLine/perpLine: linedef (lijn-object of 2 punten) + door-punt
      if (!a.viaPoints && n === 0) a.hint = 'kies lijn of punt A'
      else if (a.viaPoints && n === 1) a.hint = 'kies punt B (lijndefinitie)'
      else if (n === (a.viaPoints ? 2 : 1)) a.hint = 'kies punt P (lijn door P)'
      else a.hint = 'kies punt'
    }
  }

  // Geeft 'point' of 'line' terug als `o` hier als anker mag dienen,
  // anders null. Wiskunde-ruimte-hit via hitTestObject.
  _constructPickKind(o) {
    const g = anchorGeomOf(o)
    return g ? g.kind : null
  }

  // Verwachte anker-soort voor de HUIDIGE stap.
  // points-types (midpoint/perpBisector/angleBisector/lineThrough/
  // circle3pts): altijd 'point'.
  _constructWantKind() {
    const a = this.armed
    if (!a?.construct) return null
    if (a.type === 'midpoint' || a.type === 'perpBisector' || a.type === 'angleBisector'
        || a.type === 'lineThrough' || a.type === 'circle3pts'
        || a.type === 'centroid' || a.type === 'incenter' || a.type === 'circumcenter') return 'point'
    if (a.type === 'lineIntersection') {
      // linedef-stap: lijn-object of punt; halve punte-lijn →
      // alleen nog punt B
      return (a.ptBuf || 0) === 1 ? 'point' : 'any'
    }
    if (a.type === 'perpFoot') {
      if (!a.ptPicked) return 'point'             // eerst het punt
      return (a.ptBuf || 0) === 1 ? 'point' : 'any'
    }
    if (a.type === 'lineCircleIntersection') {
      // G0-D4: linedef-stap (lijn of punt; cirkel wordt in de
      // hit-loop sowieso uitgesloten), dan cirkel, dan vrije pick
      if (a.pickMode) return null
      if ((a.ldone || 0) >= 1) return 'circle'
      return (a.ptBuf || 0) === 1 ? 'point' : 'any'
    }
    if (a.type === 'tangentAt') return 'circle' // G0-D6
    if (a.type === 'tangentFromPoint') {        // G0-D6
      if (a.pickMode) return null
      return a.anchors.length === 0 ? 'point' : 'circle'
    }
    const n = a.anchors.length
    if (!a.viaPoints && n === 0) return 'any'      // lijn-object of punt
    return 'point'                                  // door-punt of 2e linedef-punt
  }

  _constructClick(e) {
    const a = this.armed
    const objs = this._objects()
    const m = this._toMath(e)
    // G0-D4/D6: pickMode = vrije klik die de branch kiest —
    // geen object-hit vereist
    if (a.pickMode && a.type === 'lineCircleIntersection') {
      this._pickCircleBranch(m)
      return
    }
    if (a.pickMode && a.type === 'tangentFromPoint') {
      this._pickTangentBranch(m)
      return
    }
    const { sx, sy } = this._evPos(e)
    const env = this._hitEnv(sx, sy)
    const want = this._constructWantKind()
    // topmost = laatste in array; eerste Treffer in omgekeerde
    // rendervolgorde wint ("wat je ziet is wat je krijgt")
    let hit = null
    for (let i = objs.length - 1; i >= 0; i--) {
      const o = objs[i]
      if (o.visible === false) continue
      const kind = this._constructPickKind(o)
      if (!kind) continue
      if (want === 'point' && kind !== 'point') continue
      if (want === 'line' && kind !== 'line') continue
      if (want === 'circle' && kind !== 'circle') continue
      // G0-D4: een cirkel mag nooit per ongeluk als lijndefinitie-
      // of punt-anker worden geaccepteerd
      if (kind === 'circle' && want !== 'circle') continue
      if (hitTestObject(o, m, this._tol(), env)) { hit = o; break }
    }
    if (!hit) { this.render(); return } // misser: ankers.behouden, opnieuw proberen
    const hitKind = this._constructPickKind(hit)
    // G0-D2: halve punte-lijndef gevolgd door een lijn-object-klik
    // → het losse punt kan geen linedef vormen; laat het vallen en
    // laat de lijn een eigen definitie starten
    if ((a.ptBuf || 0) === 1 && hitKind === 'line') {
      a.anchors.pop()
      a.ptBuf = 0
    }
    a.anchors.push(hit.id)
    // state machine voor parLine/perpLine
    if (a.type === 'parLine' || a.type === 'perpLine') {
      if (hitKind === 'point' && a.anchors.length === 1) {
        a.viaPoints = true // linedef via twee punten i.p.v. lijn-object
      } else if (hitKind === 'line' && a.anchors.length === 1) {
        a.viaPoints = false
      }
    } else if (a.type === 'lineIntersection' || a.type === 'perpFoot') {
      // G0-D2: linedef-tellers — punt-paar of lijn-object telt
      // als één voltooide lijndefinitie
      if (a.type === 'perpFoot' && !a.ptPicked) {
        a.ptPicked = true
      } else if (hitKind === 'line') {
        a.ldone += 1
        a.ptBuf = 0
        if (a.type === 'lineIntersection' && a.ldone === 1) a.keepN = a.anchors.length
      } else {
        a.ptBuf += 1
        if (a.ptBuf === 2) {
          a.ldone += 1
          a.ptBuf = 0
          if (a.type === 'lineIntersection' && a.ldone === 1) a.keepN = a.anchors.length
        }
      }
    } else if (a.type === 'lineCircleIntersection') {
      // G0-D4: één lijndefinitie (lijn-object of punt+punt), dan
      // cirkel → pickMode. Cirkel-klik zonder reële snijpunten →
      // anker terugdraaien, hint, constructieflow blijft actief.
      if (hitKind === 'line') {
        a.ldone += 1
        a.ptBuf = 0
      } else if (hitKind === 'point') {
        a.ptBuf += 1
        if (a.ptBuf === 2) { a.ldone += 1; a.ptBuf = 0 }
      } else if (hitKind === 'circle') {
        a.circlePicked = true
        a.pickMode = true
        const byId = new Map(objs.map((x) => [x.id, x]))
        const r = solveConstructObject({ type: a.type, anchors: a.anchors }, byId)
        if (!r.ok) {
          a.anchors.pop() // cirkel-anker terugdraaien
          a.circlePicked = false
          a.pickMode = false
          a.hint = 'Lijn snijdt cirkel niet — kies een andere cirkel of pas de lijn aan'
          this.render()
          this._state()
          return
        }
        a.hint = 'klik bij snijpunt 1 of 2'
        this.render()
        this._state()
        return
      }
    } else if (a.type === 'tangentFromPoint') {
      // G0-D6: punt (al gepusht) → cirkel → pickMode. Cirkel-klik
      // zonder reële raaklijnen (punt binnen cirkel) → anker
      // terugdraaien, hint, flow blijft actief.
      if (hitKind === 'circle') {
        a.circlePicked = true
        a.pickMode = true
        const byId = new Map(objs.map((x) => [x.id, x]))
        const probe = (br) => solveConstructObject(
          { type: a.type, anchors: a.anchors, props: { branch: br } }, byId)
        const r1 = probe('first'), r2 = probe('second')
        if (!r1.ok || !r2.ok || !r1.pts || !r2.pts) {
          a.anchors.pop() // cirkel-anker terugdraaien
          a.circlePicked = false
          a.pickMode = false
          // G0-D6.4: probe faalt alleen bij dd−r² < −tol → echt
          // binnen de cirkel; op de cirkel is tangentie VALID
          a.hint = 'Geen raaklijnen — punt ligt binnen de cirkel'
          this.render()
          this._state()
          return
        }
        // G0-D6.4: samenvallende takken = tangentie (één uniques
        // raaklijn) — andere hint dan de twee-kandidaten-flow
        const coincident = r1.pts.length >= 2 && r2.pts.length >= 2 &&
          r1.pts.every((p, i) => Math.abs(p.x - r2.pts[i].x) < 1e-9 && Math.abs(p.y - r2.pts[i].y) < 1e-9)
        a.hint = coincident
          ? 'Punt ligt op de cirkel: één unieke raaklijn'
          : 'klik bij de gewenste raaklijn'
        this.render()
        this._state()
        return
      }
      // hitKind 'point' → eerste anker, generiek pad
    }
    const done = (a.type === 'midpoint' || a.type === 'perpBisector' || a.type === 'lineThrough')
      ? a.anchors.length >= 2
      : (a.type === 'angleBisector' || a.type === 'circle3pts'
          || a.type === 'centroid' || a.type === 'incenter' || a.type === 'circumcenter')
        ? a.anchors.length >= 3
        : a.type === 'lineIntersection'
          ? a.ldone >= 2
          : a.type === 'perpFoot'
            ? !!a.ptPicked && a.ldone >= 1
            : a.type === 'tangentAt' // G0-D6: één cirkel-klik volstaat
              ? a.anchors.length >= 1
              : a.type === 'lineCircleIntersection' || a.type === 'tangentFromPoint'
                ? false // afronden gebeurt via pickMode → branch-pick
                : a.anchors.length >= (a.viaPoints ? 3 : 2)
    if (done) this._finishConstruct()
    else { this._constructHint(); this.render() }
    this._state()
  }

  // G0-D4: vrije klik in pickMode — kies de snijpunt-branch die
  // het dichtst bij de klik ligt ('first' = kleinste parameter t,
  // 'second' = grootste). Bij onoplosbare configuratie (intussen
  // versleepd) cirkel-anker terugdraaien en cirkel-stap herhalen.
  _pickCircleBranch(m) {
    const a = this.armed
    const byId = new Map(this._objects().map((x) => [x.id, x]))
    const probe = (br) => solveConstructObject(
      { type: a.type, anchors: a.anchors, props: { branch: br } }, byId)
    const r1 = probe('first'), r2 = probe('second')
    if (!r1.ok || !r2.ok || !r1.pts[0] || !r2.pts[0]) {
      a.anchors.pop()
      a.circlePicked = false
      a.pickMode = false
      a.hint = 'Geen snijpunten (meer) — kies een andere cirkel'
      this.render()
      this._state()
      return
    }
    const d1 = Math.hypot(r1.pts[0].x - m.x, r1.pts[0].y - m.y)
    const d2 = Math.hypot(r2.pts[0].x - m.x, r2.pts[0].y - m.y)
    a.branch = d2 < d1 ? 'second' : 'first'
    this._finishConstruct()
  }

  // G0-D6: vrije klik in pickMode voor tangentFromPoint — kies de
  // raaklijn-waarklijn die het dichtst bij de klik ligt (loodrechte
  // afstand tot de oneindige lijn). Bij onoplosbare configuratie
  // (intussen versleepd) cirkel-anker terugdraaien en cirkel-stap
  // herhalen.
  _pickTangentBranch(m) {
    const a = this.armed
    const byId = new Map(this._objects().map((x) => [x.id, x]))
    const probe = (br) => solveConstructObject(
      { type: a.type, anchors: a.anchors, props: { branch: br } }, byId)
    const r1 = probe('first'), r2 = probe('second')
    const distLine = (r, p) => {
      if (!r.ok || !r.pts || r.pts.length < 2) return Infinity
      const [a0, b0] = r.pts
      const dx = b0.x - a0.x, dy = b0.y - a0.y
      const dd = Math.hypot(dx, dy)
      return dd < 1e-12 ? Infinity : Math.abs(dx * (p.y - a0.y) - dy * (p.x - a0.x)) / dd
    }
    const d1 = distLine(r1, m), d2 = distLine(r2, m)
    if (!isFinite(d1) || !isFinite(d2)) {
      a.anchors.pop()
      a.circlePicked = false
      a.pickMode = false
      a.hint = 'Geen raaklijnen (meer) — kies een andere cirkel of puntrand'
      this.render()
      this._state()
      return
    }
    a.branch = d2 < d1 ? 'second' : 'first'
    this._finishConstruct()
  }

  _finishConstruct() {
    const a = this.armed
    if (!a?.construct) return
    const page = this.hooks.getPage()
    if (!page) { this.setMode('none'); return }
    // G0-D2: snijpunt alleen aanmaken als beide lijnen daadwerkelijk
    // een uniek snijpunt hebben — parallel/samenvallend/ongeldig
    // → korte melding, eerste linedef behouden, constructiemodus
    // blijft actief zodat een andere lijn gekozen kan worden
    if (a.type === 'lineIntersection') {
      const byId = new Map(this._objects().map((o) => [o.id, o]))
      const r = solveConstructObject({ type: a.type, anchors: a.anchors }, byId)
      if (!r.ok) {
        a.anchors.length = a.keepN || 0
        a.ldone = 1
        a.ptBuf = 0
        a.hint = r.status === GEO_STATUS.DEGENERATE
          ? 'Lijnen snijden niet (parallel of samenvallend) — kies een andere lijn'
          : 'Ongeldige lijndefinitie — probeer opnieuw'
        this.render()
        this._state()
        return
      }
    }
    try {
      mutateMath(page, (objs) => {
        objs.push(createConstructObject(a.type, a.anchors,
          a.branch ? { branch: a.branch } : null))
      })
    } catch (err) { console.warn('construct insert failed', err) }
    this._exitInsertMode()
    this.hooks.onSceneChanged?.()
  }

  // G0-C dependency-propagation tijdens live drags: de graph+rep
  // worden één keer per gebaar opgebouwd (anchors veranderen niet
  // tijdens een sleep); per pointermove alleen de geraakte
  // subtree herberekenen.
  _geoBegin() {
    const objs = this._objects()
    this._geo = objs.length ? resolveAnchors(objs) : null
    if (this._geo) geoGestureStats.builds++
  }
  _geoPropagate(changedIds) {
    if (this._geo) { geoGestureStats.propagates++; propagateMath(this._geo, changedIds) }
  }
  _geoClear() { this._geo = null }

  get busy() { return this.mode !== 'none' }

  // ---------- coördinaten ----------
  _evPos(e) {
    const r = this.canvas.getBoundingClientRect()
    return { sx: e.clientX - r.left, sy: e.clientY - r.top }
  }
  _toMath(e) {
    const ed = this.hooks.getEditor()
    const { sx, sy } = this._evPos(e)
    const p = ed.screenToPage(sx, sy)
    return pageToMath(p.x, p.y, this.hooks.getCfg())
  }
  _toScreen(m) {
    const ed = this.hooks.getEditor()
    const p = mathToPage(m.x, m.y, this.hooks.getCfg())
    const s = ed.pageToScreen(p.x, p.y)
    // consistente [x, y]-vorm: pageToScreen returnt {x, y}
    return [s.x, s.y]
  }
  _tol() {
    const cfg = this.hooks.getCfg()
    const z = this.hooks.getEditor().camera.z
    // ~tolPx css-px tolerantie → math-eenheden (min-schaal)
    return this._tolPx() / Math.max(Math.min(cfg.scale.x, cfg.scale.y) * z, 1e-6)
  }

  // touch-vriendelijke toleranties: coarse pointer ⇒ grotere hit-areas
  _coarse() {
    return typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches
  }
  _tolPx() { return this._coarse() ? 14 : 10 }
  _handleHitPx() { return this._coarse() ? 18 : 12 } // ≥14px bij coarse

  // zichtbare math-bounds (zelfde berekening als objectRender)
  _mathViewBounds() {
    const ed = this.hooks.getEditor()
    if (!ed) return null
    const cam = ed.camera
    const w = this.canvas.clientWidth || this.board.clientWidth
    const h = this.canvas.clientHeight || this.board.clientHeight
    const z = cam.z || 1
    return mathViewportBounds(-cam.x, -cam.y, w / z - cam.x, h / z - cam.y, this.hooks.getCfg())
  }

  // Afstand van schermpunt (sx,sy) tot de functiegrafiek in CSS-px.
  // curven worden gesampled over de zichtbare range; coherente
  // breuken bij asymptoten (net als de renderer). Retourneert
  // {d, x, y} van het dichtstbijzijnde curve-punt of null.
  _funcDistPx(o, sx, sy, n = 160) {
    const c = compileFunc(o)
    const mb = this._mathViewBounds()
    if (!c || !mb || mb.maxX <= mb.minX) return null
    const runs = []
    // inline sampling (funcRuns geeft math-punten; hier screen-nodig)
    let run = null
    const H = this.canvas.clientHeight || 600
    for (let i = 0; i <= n; i++) {
      const x = mb.minX + (mb.maxX - mb.minX) * (i / n)
      const y = c.y(x)
      if (!Number.isFinite(y)) { run = null; continue }
      const [px, py] = this._toScreen({ x, y })
      if (run && Math.abs(py - run[run.length - 1][1]) > H * 0.6) run = null // asymptoot-sprong
      if (!run) { run = []; runs.push(run) }
      run.push([px, py, x, y])
    }
    let best = Infinity, bx = null, by = null
    for (const r of runs) {
      for (let i = 1; i < r.length; i++) {
        const [x1, y1, mx1, my1] = r[i - 1], [x2, y2, mx2, my2] = r[i]
        // punt-segment afstand in px
        const dx = x2 - x1, dy = y2 - y1
        const len2 = dx * dx + dy * dy
        let u = len2 ? ((sx - x1) * dx + (sy - y1) * dy) / len2 : 0
        u = Math.min(1, Math.max(0, u))
        const qx = x1 + u * dx, qy = y1 + u * dy
        const d = Math.hypot(sx - qx, sy - qy)
        if (d < best) {
          best = d
          // benaderd curve-punt in math-coördinaten (lineair gepolariseerd)
          bx = mx1 + u * (mx2 - mx1); by = my1 + u * (my2 - my1)
        }
      }
    }
    return best === Infinity ? null : { d: best, x: bx, y: by }
  }

  _hitFunctionPx(o, sx, sy, tolPx, n = 160) {
    const r = this._funcDistPx(o, sx, sy, n)
    return !!r && r.d <= tolPx
  }

  _objects() {
    const page = this.hooks.getPage()
    return page ? mathObjects(page) : []
  }

  // SelectionCoordinator-facing: live cmap-node-selectie als
  // [{mapId,nodeId}] — de coordinator mapped dit op 'c'-refs.
  cmapRefs() { return cmapRefs(this) }

  // ---------- hit-test context ----------
  // env voor hitTestObject: schrmvaste objecten (expressie-tekst) worden
  // exact in CSS-px tested i.p.v. via de tol-schaal-benadering.
  _measureCtx() {
    if (!this._mctx) this._mctx = document.createElement('canvas').getContext('2d')
    return this._mctx
  }
  _textWidth(s) {
    const c = this._measureCtx()
    // zelfde font als objectRender expressie-case (13px, italic serif)
    c.font = `italic 13px ${FONTS.serif || FONTS.sans}`
    return c.measureText(s).width
  }
  _hitEnv(sx, sy) {
    return {
      sx, sy,
      toScreen: (p) => this._toScreen(p),
      tolPx: this._tolPx(),
      measure: (s) => this._textWidth(s),
    }
  }

  // ---------- snapping (B3) ----------
  // Kandidaten zijn gecached per page._contentV; snijpunten zijn de
  // enige dure berekening en die happen één keer per content-wijziging.
  _snapData() {
    const page = this.hooks.getPage()
    if (!page) return null
    const cfg = this.hooks.getCfg()
    if (!cfg.snap) { this._snapCtx = null; return null }
    if (!this._snapCtx || this._snapCtx.v !== page._contentV) {
      this._snapCtx = { v: page._contentV, data: buildSnapData(this._objects(), cfg) }
    }
    return this._snapCtx.data
  }

  // Probeer m op een snap-kandidaat; retourneert de math-positie
  // {x,y} (of het origineel) en zet _snapInd/_snapGuide voor de
  // indicator. Alt = bestaande math-omkering; Ctrl = universele
  // tijdelijke bypass (3C.9S1, conflictvrij — Ctrl is in de
  // Quickdraw-pointerpad onbenut).
  _snapPoint(m, { anchor = null, excludeId = null, bypass = false } = {}) {
    if (bypass || !this._snapData()) {
      this._snapInd = null; this._snapGuide = null; this._snapOid = null
      return m
    }
    const cfg = this.hooks.getCfg()
    const ed = this.hooks.getEditor()
    const z = ed?.camera?.z || 1
    const res = snapResolve(m, this._snapCtx.data, {
      tolPx: this._snapTolPx(),
      toPx: (dx, dy) => [dx * cfg.scale.x * z, dy * cfg.scale.y * z],
      anchor, excludeId, preferOid: this._snapOid,
    })
    if (res) {
      this._snapInd = { x: res.x, y: res.y, label: res.label }
      this._snapGuide = res.guide ? this._mathGuideToPage(res.guide, cfg) : null
      this._snapOid = res.oid || res.oidV || res.oidH || null
    } else {
      this._snapInd = null; this._snapGuide = null; this._snapOid = null
    }
    return res ? { x: res.x, y: res.y } : m
  }

  // snap-tolerantie in CSS-px (cfg.snapTolerance, default 10)
  _snapTolPx() { return this.hooks.getCfg().snapTolerance ?? 10 }

  // math-ruimte guide {v:mathX,h:mathY} → pagina-ruimte voor render
  _mathGuideToPage(g, cfg) {
    const v = g.v != null ? mathToPage(g.v, 0, cfg).x : null
    const h = g.h != null ? mathToPage(0, g.h, cfg).y : null
    return v != null || h != null ? { v, h } : null
  }

  // ---------- unified scene-snapping (3C.9S1) ----------
  // Eén resolver, twee providers in PAGINA-coördinaten. Cache per
  // page._contentV + camera-signature (viewport-afhankelijke bounds
  // verandereme met pan/zoom zonder content-wijziging).
  _sceneSnapData() {
    const page = this.hooks.getPage()
    if (!page) return null
    const cfg = this.hooks.getCfg()
    if (!cfg.snap) { this._sceneSnapCtx = null; return null }
    const ed = this.hooks.getEditor()
    const cam = ed?.camera || { x: 0, y: 0, z: 1 }
    const cv = `${cam.x}|${cam.y}|${cam.z}|${this.canvas.clientWidth}x${this.canvas.clientHeight}`
    if (!this._sceneSnapCtx || this._sceneSnapCtx.v !== page._contentV ||
        this._sceneSnapCtx.cv !== cv || this._sceneSnapCtx.page !== page) {
      this._sceneSnapCtx = {
        v: page._contentV, cv, page,
        data: buildSceneSnapData({ page, editor: ed, cfg, view: this._mathViewBounds() }),
      }
    }
    return this._sceneSnapCtx.data
  }

  // resolve een pagina-positie tegen de scene; zet indicator/guide
  _snapPage(mPage, { excludeIds = null, preferOid = null } = {}) {
    const d = this._sceneSnapData()
    if (!d) { this._snapInd = null; this._snapGuide = null; this._snapOid = null; return null }
    const ed = this.hooks.getEditor()
    const res = snapPageResolve(mPage, d, {
      tolPx: this._snapTolPx(), z: ed?.camera?.z || 1,
      excludeIds, preferOid,
    })
    if (res) {
      this._snapGuide = res.guide && (res.guide.v != null || res.guide.h != null) ? res.guide : null
      const sm = pageToMath(res.x, res.y, this.hooks.getCfg())
      this._snapInd = { x: sm.x, y: sm.y, label: res.label }
      this._snapOid = res.oid || res.oidV || res.oidH || null
      return res
    }
    this._snapInd = null; this._snapGuide = null; this._snapOid = null
    return null
  }

  // sleep-bounds van de gesleepde objecten in pagina-ruimte
  // ({cx,cy} = middelpunt). Zonder movable objecten → null.
  _dragBoundsPage(ids) {
    const page = this.hooks.getPage()
    const cfg = this.hooks.getCfg()
    const view = this._mathViewBounds()
    const objs = this._objects()
    let b = null
    for (const id of ids) {
      const o = objs.find((x) => x.id === id)
      if (!o || o.locked || o.visible === false) continue
      const mb = objectMathBounds(o, { cfg, view })
      if (!mb) continue
      const c1 = mathToPage(mb.x0, mb.y0, cfg)
      const c2 = mathToPage(mb.x1, mb.y1, cfg)
      const x0 = Math.min(c1.x, c2.x), x1 = Math.max(c1.x, c2.x)
      const y0 = Math.min(c1.y, c2.y), y1 = Math.max(c1.y, c2.y)
      if (!Number.isFinite(x0 + y0 + x1 + y1)) continue
      b = b
        ? { x0: Math.min(b.x0, x0), y0: Math.min(b.y0, y0), x1: Math.max(b.x1, x1), y1: Math.max(b.y1, y1) }
        : { x0: x0, y0: y0, x1: x1, y1: y1 }
    }
    return b ? { cx: (b.x0 + b.x1) / 2, cy: (b.y0 + b.y1) / 2 } : null
  }

  // Scene-snap correctie voor whole-object-sleep. Werkt in
  // pagina-ruimte: het bbox-middelpunt van de selectie wordt
  // gesnapt; de correctie wordt als math-delta teruggegeven.
  // drag.corr accumuleert de offset zodra een snap engageert —
  // objecten verspringen niet terug naar de ruwe pointer.
  _dragSnapCorrect(m) {
    const dr = this.drag
    const cfg = this.hooks.getCfg()
    const mp = mathToPage(m.x, m.y, cfg)
    const est = {
      x: mp.x + dr.centerOff.x + dr.corr.x,
      y: mp.y + dr.centerOff.y + dr.corr.y,
    }
    const res = this._snapPage(est, { excludeIds: dr.ids, preferOid: dr.snapOid })
    if (!res) { dr.snapOid = null; return null }
    const ex = res.x - est.x, ey = res.y - est.y
    dr.corr.x += ex; dr.corr.y += ey
    dr.snapOid = this._snapOid
    if (Math.abs(ex) + Math.abs(ey) < 1e-12) return null
    // page-delta → math-delta (y-as geflipt in mathToPage)
    return { dx: ex / cfg.scale.x, dy: -ey / cfg.scale.y }
  }

  // Ankerpunt voor hoek-snapping tijdens vertex-drag:
  // segment-achtigen → het andere endpoint; polygonen/driehoeken →
  // vorige vertex; cirkel-randpunt → centrum; cirkel-midden → geen
  // (translatie); hoek-objecten → het hoekpunt voor beenpunten.
  _dragAnchor(o, idx) {
    const P = o.pts || []
    if (o.type === 'circle') return idx === 1 ? P[0] : null
    if (['segment', 'line', 'ray', 'vector'].includes(o.type) && P[1]) {
      return idx === 0 ? P[1] : P[0]
    }
    if (o.type === 'vectorOrigin') return { x: 0, y: 0 }
    if (['triangle', 'polygon'].includes(o.type) && P.length >= 2) {
      return P[(idx - 1 + P.length) % P.length]
    }
    if (o.type === 'angle') return idx === 0 ? null : P[0]
    return null
  }

  // ---------- mixed translate (3C.9U3-C) ----------
  // Eén gezamenlijke sleep over QD- én math-objecten. De QD-kant
  // loopt via store.beginBatch + een tijdelijke _pushUndo-capture:
  // de composed diff belandt in het 'x'-item, nooit als losse 'q'.
  // Math loopt via beginMathGesture-token (mBefore) + snapshot (mAfter).
  // Geen enkel domein pusht zelfstandig een history-entry.
  _tryStartMdrag(e) {
    const page = this.hooks.getPage?.()
    const ed = this.hooks.getEditor?.()
    const cfg = this.hooks.getCfg?.()
    if (!page || !ed?.store || !cfg) return false
    // refs via de SelectionCoordinator-hook; fallback = zelfde
    // live-berekening (ed.selection + math-overlay.selection)
    let refs = this.hooks.getRefs?.()
    if (!refs) {
      refs = []
      const objs0 = this._objects()
      const mid = new Set(objs0.map((o) => o.id))
      for (const id of ed.selection || []) if (ed.store.has(id)) refs.push({ d: 'q', id })
      for (const id of this.selection) if (mid.has(id)) refs.push({ d: 'm', id })
    }
    const objs = this._objects()
    const omap = new Map(objs.map((o) => [o.id, o]))
    const qIds = [], mIds = []
    for (const r of refs) {
      if (r.d === 'q' && ed.store.has(r.id)) qIds.push(r.id)
      else if (r.d === 'm' && omap.has(r.id)) mIds.push(r.id)
    }
    // cmap-domein (WP-UNIVERSAL-SELECTION-01): live node-referenties;
    // een gemengde sleep vereist ≥2 domeinen met leden
    const cNodes = cmapSelNodes(this)
    const doms = (qIds.length ? 1 : 0) + (mIds.length ? 1 : 0) + (cNodes.length ? 1 : 0)
    if (doms < 2) return false
    // §7: een locked of verborgen object in de selectie blokkeert de
    // GEHELE  sleep — de groep blijft als één stuk intact
    for (const id of mIds) {
      const o = omap.get(id)
      if (!o || o.locked || o.visible === false) return false
    }
    const origQ = new Map()
    for (const id of qIds) {
      const s = ed.store.get(id)
      if (s) origQ.set(id, s)
    }
    if (!origQ.size) return false
    const origM = new Map()
    for (const id of mIds) origM.set(id, JSON.parse(JSON.stringify(omap.get(id))))
    // cmap-originelen: node-objecten muteren live; x0/y0 = pre-drag
    const origC = cNodes.map(({ map, node }) => ({ map, node, x0: node.x, y0: node.y }))
    const cBefore = origC.length ? cmapMapsJson(this) : null
    // union-bounds van de hele selectie in pagina-ruimte
    const view = this._mathViewBounds()
    let b = null
    const eat = (x0, y0, x1, y1) => {
      if (!Number.isFinite(x0 + y0 + x1 + y1)) return
      b = b
        ? { x0: Math.min(b.x0, x0), y0: Math.min(b.y0, y0), x1: Math.max(b.x1, x1), y1: Math.max(b.y1, y1) }
        : { x0, y0, x1, y1 }
    }
    for (const s of origQ.values()) {
      const pb = pageBounds(s)
      if (pb) eat(pb.x, pb.y, pb.x + pb.w, pb.y + pb.h)
    }
    for (const en of origC) eat(en.x0, en.y0, en.x0 + en.node.w, en.y0 + en.node.h)
    for (const orig of origM.values()) {
      const mb = objectMathBounds(orig, { cfg, view })
      if (!mb) continue
      const c1 = mathToPage(mb.x0, mb.y0, cfg)
      const c2 = mathToPage(mb.x1, mb.y1, cfg)
      eat(Math.min(c1.x, c2.x), Math.min(c1.y, c2.y), Math.max(c1.x, c2.x), Math.max(c1.y, c2.y))
    }
    if (!b) return false
    const { sx, sy } = this._evPos(e)
    const pp = ed.screenToPage ? ed.screenToPage(sx, sy) : null
    if (!pp) return false
    // QD-side: batch + capture-patch → composed diff zonder eigen push
    ed.store.beginBatch()
    const origPushUndo = ed.store._pushUndo
    const md = {
      pid: e.pointerId, page, ed, cfg,
      startPage: { x: pp.x, y: pp.y },
      startScreen: { sx, sy },
      moved: false, restored: false,
      qIds, mIds, origQ, origM, origC, cBefore,
      tok: beginMathGesture(page), // {before: mBefore-snap}
      snapData: this._sceneSnapData(), // exact één scene per drag
      excludeIds: [...mIds, ...qIds.map((id) => 'q:' + id)],
      snapOid: null, corr: { x: 0, y: 0 },
      centerOff: { x: (b.x0 + b.x1) / 2 - pp.x, y: (b.y0 + b.y1) / 2 - pp.y },
      origPushUndo, qDiff: null,
    }
    ed.store._pushUndo = (d) => { md.qDiff = d; return true }
    this.mdrag = md
    this._geoBegin()
    return true
  }

  _mdragMove(e) {
    const md = this.mdrag
    if (!md || e.pointerId !== md.pid) return
    const { sx, sy } = this._evPos(e)
    const ed = md.ed
    const pp = ed.screenToPage ? ed.screenToPage(sx, sy) : null
    if (!pp) return
    let dx = pp.x - md.startPage.x
    let dy = pp.y - md.startPage.y
    // sleep-drempel: QD pressing→translate gebruikt 4 CSS-px; dezelfde
    // drempel voor de gemengde sleep (pure klik = geen history-item)
    if (!md.moved && Math.hypot(sx - md.startScreen.sx, sy - md.startScreen.sy) <= 4) return
    md.moved = true
    // Shift-asvergrendeling (zelfde regel als QD _dragTranslate): de
    // dominantste as wint; de snapcorrectie mag de lock niet breken
    const lockY = e.shiftKey && Math.abs(dx) > Math.abs(dy)
    const lockX = e.shiftKey && !lockY
    if (e.shiftKey) Math.abs(dx) > Math.abs(dy) ? (dy = 0) : (dx = 0)
    // unified scene-snap: union-middelpunt in pagina-ruimte. Alt =
    // GP genegeerd (geen copy); Ctrl = universele bypass
    if (md.snapData && !e.ctrlKey) {
      const est = {
        x: pp.x + md.centerOff.x + md.corr.x,
        y: pp.y + md.centerOff.y + md.corr.y,
      }
      const res = snapPageResolve(est, md.snapData, {
        tolPx: this._snapTolPx(), z: ed.camera?.z || 1,
        excludeIds: md.excludeIds, preferOid: md.snapOid,
      })
      if (res) {
        const ex = res.x - est.x, ey = res.y - est.y
        md.corr.x += ex; md.corr.y += ey
        md.snapOid = res.oid || res.oidV || res.oidH || null
        this._snapGuide = res.guide && (res.guide.v != null || res.guide.h != null) ? res.guide : null
        const sm = pageToMath(res.x, res.y, md.cfg)
        this._snapInd = { x: sm.x, y: sm.y, label: res.label }
      } else {
        md.snapOid = null
        this._snapInd = null; this._snapGuide = null
      }
      dx += md.corr.x; dy += md.corr.y
      if (lockY) dy = 0
      else if (lockX) dx = 0
    } else {
      md.snapOid = null
      this._snapInd = null; this._snapGuide = null
    }
    try {
      // QD: elke move uit de originelen — geen cumulatieve drift
      ed.store.transact(() => {
        for (const [id, orig] of md.origQ) {
          if (ed.store.has(id)) ed.store.update(id, { x: orig.x + dx, y: orig.y + dy })
        }
      })
      // Math: pts uit originelen + totale delta (page→math: y geflipt)
      const mdx = dx / md.cfg.scale.x
      const mdy = -dy / md.cfg.scale.y
      const objs = this._objects()
      for (const [id, orig] of md.origM) {
        const o = objs.find((x) => x.id === id)
        if (!o || !Array.isArray(orig.pts)) continue
        o.pts = orig.pts.map((p) => ({ x: p.x, y: p.y }))
        translateObject(o, mdx, mdy)
      }
      // cmap-nodes: directe pagina-positie uit originelen + delta
      // (page-eenheden — zelfde dx/dy als QD)
      for (const en of md.origC || []) {
        en.node.x = en.x0 + dx
        en.node.y = en.y0 + dy
      }
      // G0-C: constructie-subtree herbuiten over de gesleepde ids
      this._geoPropagate(md.mIds)
    } catch (err) {
      console.error('mdrag move mislukt:', err)
      this._mdragAbort(md)
      this.mdrag = null
      this._flushRender()
      this._state()
      return
    }
    md.restored = true // er is efectivo bewogen
    ed.requestRender?.()
    this._queueRender()
  }

  // Herstelt beide domeinen naar de pre-drag staat. De QD-restore
  // wordt in de open batch composed en anschließend weggeslikt —
  // annuleren registreert NOOIT een history-item.
  _mdragAbort(md) {
    if (!md) return
    const page = md.page, ed = md.ed
    try { abortMathGesture(page, md.tok) } catch (err) {
      console.error('mdrag math-restore:', err)
    }
    // cmap-originelen terug — directe coördinaat-herstel, geen
    // history (de geannuleerde sleep pusht nooit een entry)
    for (const en of md.origC || []) {
      try { en.node.x = en.x0; en.node.y = en.y0 } catch { /* node weg */ }
    }
    try {
      ed.store._pushUndo = () => true // slurp: restore-diff nooit pushen
      ed.store.beginBatch()
      ed.store.transact(() => {
        for (const [id, orig] of md.origQ) {
          if (ed.store.has(id)) ed.store.put(orig)
        }
      })
      ed.store.endBatch()
    } catch (err) {
      console.error('mdrag qd-restore:', err)
    } finally {
      ed.store._pushUndo = md.origPushUndo
    }
    this._snapInd = null; this._snapGuide = null
    if (md.moved || md.restored) this.hooks.onSceneChanged?.()
  }

  _mdragUp(e) {
    const md = this.mdrag
    this.mdrag = null
    this._snapInd = null; this._snapGuide = null
    this._geoClear()
    if (!md) return
    const cancelled = e.type === 'pointercancel'
    if (!md.moved || cancelled) {
      this._mdragAbort(md)
      this._flushRender()
      this._state()
      return
    }
    // commit: precies één {t:'x'}-item — composed qd-diff + math snaps
    // (+ cmap-snapshots wanneer cmap-nodes meelsleven)
    try {
      const mAfter = JSON.stringify(this._objects())
      md.ed.store.endBatch() // patched _pushUndo → md.qDiff (compose)
      md.ed.store._pushUndo = md.origPushUndo
      const push = typeof md.page._uniPush === 'function'
        ? (en) => md.page._uniPush(en)
        : (en) => uniPush(md.page, en)
      const pushed = push({
        t: 'x',
        qDiff: md.qDiff || { added: {}, updated: {}, removed: {} },
        mBefore: md.tok.before, mAfter,
        ...(md.origC?.length
          ? { cBefore: md.cBefore, cAfter: cmapMapsJson(this) }
          : {}),
      })
      if (!pushed) console.error('mdrag: uniPush weigerde entry')
    } catch (err) {
      console.error('mdrag commit mislukt:', err)
      try { md.ed.store._pushUndo = md.origPushUndo } catch { /* al hersteld */ }
      this._mdragAbort(md)
    }
    this.hooks.onSceneChanged?.()
    this._flushRender()
    this._state()
  }

  // ---------- mixed duplicate & delete (3C.9U3-D) ----------
  // Zelfde prepare→commit→register-discipline als mdrag: alle clones
  // en snapshots worden eerst volledig voorbereid (kan falen zonder
  // mutatie), de commit loopt in één try met compensatie in beide
  // domeinen, en pas daarna exact één {t:'x'}-item.

  // Geselecteerde ids per domein — zelfde fallback als _tryStartMdrag.
  _mixedIds() {
    const ed = this.hooks.getEditor?.()
    let refs = this.hooks.getRefs?.()
    if (!refs) {
      refs = []
      const objs0 = this._objects()
      const mid = new Set(objs0.map((o) => o.id))
      for (const id of ed?.selection || []) if (ed.store.has(id)) refs.push({ d: 'q', id })
      for (const id of this.selection) if (mid.has(id)) refs.push({ d: 'm', id })
    }
    const objs = this._objects()
    const omap = new Map(objs.map((o) => [o.id, o]))
    const qIds = [], mIds = []
    for (const r of refs) {
      if (r.d === 'q' && ed?.store?.has(r.id)) qIds.push(r.id)
      else if (r.d === 'm' && omap.has(r.id)) mIds.push(r.id)
    }
    // cmap-domein: live nodes uit de runtime-selectie
    const cNodes = cmapSelNodes(this)
    return { ed, qIds, mIds, omap, objs, cNodes }
  }

  // uniPush met page-hook en history.js-fallback (zelfde als _mdragUp)
  _pushX(page, en) {
    return typeof page._uniPush === 'function' ? page._uniPush(en) : uniPush(page, en)
  }

  // Ctrl+A (U3-E §1): alle selecteerbare objecten op de actieve pagina.
  // QD via ed.selectAll() — de bestaande regels (assets mee, geen
  // eigen filter). Math via _syncMathSelection: visible===false valt
  // af, locked mag gewoon (selecteerbaar conform ontgrendelingsmodel).
  // Select-modus wordt geactiveerd zodat de gemengde selectie direct
  // bedienbaar is; herhaald Ctrl+A is idempotent (Set-semantiek,
  // geen dubbele refs). Selectie is transient — géén documentmutatie.
  _selectAllUnified() {
    const page = this.hooks.getPage?.()
    const ed = this.hooks.getEditor?.()
    if (!page || !ed) return false
    if (this.mode !== 'select') this.setMode('select')
    // math-selectie stil eerst: ed.selectAll() vuurt daarna één
    // 'selection'-event waarvan de signature al het eindresultaat
    // bevat — precies één coordinator-'change' per Ctrl+A.
    const ids = []
    for (const o of this._objects()) if (o.visible !== false) ids.push(o.id)
    const next = new Set(ids)
    if (next.size !== this.selection.size || [...next].some((id) => !this.selection.has(id))) {
      this.selection.clear()
      for (const id of next) this.selection.add(id)
    }
    if (typeof ed.selectAll === 'function') ed.selectAll()
    // cmap: álle nodes over álle maps (zelfde "alles"-semantiek)
    cmapSelectAll(this)
    this.render()
    this.hooks.onSelectionChange?.()
    this._state()
    return true
  }

  _mixedDuplicate() {
    const page = this.hooks.getPage?.()
    const cfg = this.hooks.getCfg?.()
    if (!page || !cfg) return false
    const { ed, qIds, mIds, omap, cNodes } = this._mixedIds()
    if (!ed?.store) return false
    // prepare: qd-assets overslaan (upstream duplicateSelection-pariteit),
    // verborgen math nooit dupliceren; locked → unlocked kopie (U3-A.1)
    const qSrc = []
    for (const id of qIds) {
      const s = ed.store.get(id)
      if (s && s.typeName !== 'asset') qSrc.push(s)
    }
    const mSrc = []
    for (const id of mIds) {
      const o = omap.get(id)
      if (o && o.visible !== false) mSrc.push(o)
    }
    // cmap-bronnodes (WP-UNIVERSAL-SELECTION-01); duplicatie zelf
    // gebeurt pas in de commit-fase (direct, zonder eigen entry)
    const cSrc = cNodes || []
    if (!qSrc.length && !mSrc.length && !cSrc.length) return false
    const OFF = 16 // page-eenheden — identiek aan QD duplicateSelection
    let z = ed.store.maxZ()
    const qCopies = qSrc.map((s) => ({ ...s, id: newId(), x: s.x + OFF, y: s.y + OFF, z: ++z }))
    const mCopies = []
    for (const o of mSrc) {
      const c = JSON.parse(JSON.stringify(o))
      c.id = 'm' + newId().slice(1)
      c.locked = false // kopie is een nieuw, unlocked object
      mCopies.push(c)
    }
    // G0-C: anchor-remap — een gedupliceerde constructie die naar
    // een óók-gedupliceerde ouder verwijst, moet naar de kopie
    // wijzen (anders blijft de band met het origineel). IDs die
    // niet gedupliceerd zijn blijven geldig (zelfde ouder).
    const idMap = new Map()
    for (let i = 0; i < mSrc.length; i++) idMap.set(mSrc[i].id, mCopies[i].id)
    for (const c of mCopies) {
      if (Array.isArray(c.anchors) && c.anchors.length) {
        c.anchors = c.anchors.map((a) => idMap.get(a) || a)
      }
    }
    // page-offset → math-eenheden: +y-pagina = -y-wiskunde (y-as omgekeerd)
    const mdx = OFF / cfg.scale.x, mdy = -OFF / cfg.scale.y
    for (const c of mCopies) translateObject(c, mdx, mdy)
    // ---- commit ----
    const mBefore = JSON.stringify(mathObjects(page))
    const cBefore = cSrc.length ? cmapMapsJson(this) : null
    let cCopies = []
    let qDiff = null, ok = true
    const origPush = ed.store._pushUndo
    try {
      ed.store._pushUndo = (d) => { qDiff = d; return true }
      ed.store.transact(() => { for (const c of qCopies) ed.store.put(c) })
      const objs = mathObjects(page)
      for (const c of mCopies) objs.push(c)
      // G0-C: gekopieerde anchors + evt. hernoemde parents opnieuw
      // resolven — pts van constructies zijn solver-output
      resolveDependencies(objs)
      // cmap: directe duplicatie (OFFSET in paginacoördinaten) —
      //Incl. connecties tussen mee-gekopieerde nodes
      if (cSrc.length) {
        cCopies = cmapDuplicateNodesDirect(
          page.extensions?.conceptmap?.maps || [], cSrc, OFF, OFF)
      }
    } catch (err) {
      ok = false
      console.error('mixed duplicate commit mislukt:', err)
    } finally {
      ed.store._pushUndo = origPush
    }
    if (!ok) {
      // compensatie: qd-kopieën weghalen + math-pre-state herstellen
      try {
        ed.store._pushUndo = () => true
        ed.store.transact(() => {
          for (const c of qCopies) if (ed.store.has(c.id)) ed.store.remove([c.id])
        })
      } catch (e2) { console.error('mixed duplicate qd-rollback:', e2) }
      try { ed.store._pushUndo = origPush } catch { /* negeren */ }
      try { restoreMathObjects(page, mBefore) } catch (e3) {
        console.error('mixed duplicate math-rollback:', e3)
      }
      if (cBefore) {
        try { restoreConceptMaps(page, cBefore) } catch (e4) {
          console.error('mixed duplicate cmap-rollback:', e4)
        }
      }
      this._flushRender(); this._state()
      return false
    }
    const mAfter = JSON.stringify(mathObjects(page))
    const pushed = this._pushX(page, {
      t: 'x',
      qDiff: qDiff || { added: {}, updated: {}, removed: {} },
      mBefore, mAfter,
      ...(cSrc.length ? { cBefore, cAfter: cmapMapsJson(this) } : {}),
    })
    if (!pushed) console.error('mixed duplicate: uniPush weigerde entry')
    // na duplicatie:uitsluitend de kopieën als gemengde selectie
    ed.setSelection(qCopies.map((c) => c.id))
    this.selection.clear()
    for (const c of mCopies) this.selection.add(c.id)
    if (cSrc.length) {
      const cm = new Map()
      for (const c of cCopies) {
        const cur = cm.get(c.mapId) || new Set()
        cur.add(c.id); cm.set(c.mapId, cur)
      }
      cmapSelAssign(this, cm)
    } else {
      cmapSelAssign(this, null)
    }
    this.hooks.onSceneChanged?.()
    this._flushRender()
    this.hooks.onSelectionChange?.()
    this._state()
    return true
  }

  _mixedDelete() {
    const page = this.hooks.getPage?.()
    if (!page) return false
    const { ed, qIds, mIds, omap, cNodes } = this._mixedIds()
    if (!ed?.store) return false
    // math: locked en verborgen blijvenALTijd behouden (spec §2)
    const delM = []
    for (const id of mIds) {
      const o = omap.get(id)
      if (o && !o.locked && o.visible !== false) delM.push(id)
    }
    // qd: alle geselecteerde shapes/verwijderbare records gaan mee
    // (assets incluidos — upstream deleteSelection-pariteit)
    const delQ = qIds.filter((id) => ed.store.has(id))
    // cmap: alle geselecteerde nodes gaan mee (geen locked-concept)
    const delC = cNodes || []
    if (!delQ.length && !delM.length && !delC.length) return false // niets verwijderbaars
    // pre-state voor rollback + history
    const mBefore = JSON.stringify(mathObjects(page))
    const cBefore = delC.length ? cmapMapsJson(this) : null
    const qdRecs = new Map()
    for (const id of delQ) { const r = ed.store.get(id); if (r) qdRecs.set(id, r) }
    const delMSet = new Set(delM)
    let qDiff = null, ok = true
    const origPush = ed.store._pushUndo
    try {
      ed.store._pushUndo = (d) => { qDiff = d; return true }
      if (delQ.length) ed.store.remove(delQ)
      const objs = mathObjects(page)
      for (let i = objs.length - 1; i >= 0; i--)
        if (delMSet.has(objs[i].id)) objs.splice(i, 1)
      // G0-C: overgebleven constructies met dangling anchors
      // markeren als missing-parent (buiten mutateMath om)
      resolveDependencies(objs)
      // cmap: directe mutatie zonder eigen history-entry — de
      // composed 'x'-entry draagt cBefore/cAfter
      if (delC.length) {
        cmapRemoveNodesDirect(page.extensions?.conceptmap?.maps || [], delC)
      }
    } catch (err) {
      ok = false
      console.error('mixed delete commit mislukt:', err)
    } finally {
      ed.store._pushUndo = origPush
    }
    if (!ok) {
      try {
        ed.store._pushUndo = () => true
        ed.store.transact(() => { for (const r of qdRecs.values()) ed.store.put(r) })
      } catch (e2) { console.error('mixed delete qd-rollback:', e2) }
      try { ed.store._pushUndo = origPush } catch { /* negeren */ }
      try { restoreMathObjects(page, mBefore) } catch (e3) {
        console.error('mixed delete math-rollback:', e3)
      }
      if (cBefore) {
        try { restoreConceptMaps(page, cBefore) } catch (e4) {
          console.error('mixed delete cmap-rollback:', e4)
        }
      }
      this._flushRender(); this._state()
      return false
    }
    const mAfter = JSON.stringify(mathObjects(page))
    const pushed = this._pushX(page, {
      t: 'x',
      qDiff: qDiff || { added: {}, updated: {}, removed: {} },
      mBefore, mAfter,
      ...(delC.length ? { cBefore, cAfter: cmapMapsJson(this) } : {}),
    })
    if (!pushed) console.error('mixed delete: uniPush weigerde entry')
    // selectie opschonen: qd is volledig weg; math-overlevers (locked)
    // blijven_geselecteerd — de set bevat na delete alleen nog
    // niet-verwijderde ids; cmap-selectie klapt leeg (alle members
    // zijn verwijderd)
    ed.setSelection([])
    for (const id of delM) this.selection.delete(id)
    if (delC.length) cmapSelAssign(this, null)
    this.hooks.onSceneChanged?.()
    this._flushRender()
    this.hooks.onSelectionChange?.()
    this._state()
    return true
  }

  _refresh() {
    this.hooks.getEditor()?.requestRender()
    this.render()
    this.hooks.onSceneChanged?.()
  }

  // ---------- unified select (3C.9U2-A) ----------
  // Gemengde selectie = ten minste één q- én één m-ref in de
  // SelectionCoordinator. Zolang die er is, zijn domein-sleeps
  // geblokkeerd (U3 levert de echte gemengde acties) — klikselectie
  // en marquee blijven gewoon werken.
  _mixedSelection() { return !!this.hooks.isMixedSelection?.() }

  // Leidt een pointer-event door naar de QD-canvas zodat het native
  // editor-pad (handles, pressing→translate, Alt-copy, snap) het
  // gebaar zelf afhandelt. De overlay negeert het gebaar verder —
  // geen dubbele verwerking.
  _forward(e, type) {
    const ed = this.hooks.getEditor?.()
    if (!ed?.canvas) return
    ed.canvas.dispatchEvent(new PointerEvent(type, {
      bubbles: true, cancelable: true,
      pointerId: e.pointerId, pointerType: e.pointerType || 'mouse',
      button: e.button ?? 0, buttons: e.buttons ?? 0,
      clientX: e.clientX, clientY: e.clientY,
      altKey: !!e.altKey, ctrlKey: !!e.ctrlKey, shiftKey: !!e.shiftKey,
      metaKey: !!e.metaKey,
    }))
  }

  // QD-hit in select-modus: objéct of handle onder het pointerpunt.
  // null als er geen QD-interactiebaar is (of tool afgedwaald).
  _qdPick(sx, sy) {
    const ed = this.hooks.getEditor?.()
    if (!ed || ed.tool !== 'select' || typeof ed.hitTest !== 'function') return null
    const p = typeof ed.screenToPage === 'function' ? ed.screenToPage(sx, sy) : null
    if (!p) return null
    const hit = ed.hitTest(p.x, p.y)
    const handle = typeof ed._hitHandle === 'function' ? ed._hitHandle(sx, sy) : null
    return hit || handle ? { hit, handle } : null
  }

  // Math-objecten die de page-rect raken (bounds-intersect;
  // visible:false overgeslagen, locked gewoon meetellend — selecteerbaar
  // conform het ontgrendelingsmodel). Function/numberline zonder
  // view-bounds leveren null op en worden overgeslagen.
  _mathMarqueeHits(rect) {
    const cfg = this.hooks.getCfg?.()
    const view = this._mathViewBounds()
    const out = []
    for (const o of this._objects()) {
      if (o.visible === false) continue
      const mb = objectMathBounds(o, { cfg, view })
      if (!mb) continue
      const c1 = mathToPage(mb.x0, mb.y0, cfg)
      const c2 = mathToPage(mb.x1, mb.y1, cfg)
      const x0 = Math.min(c1.x, c2.x), x1 = Math.max(c1.x, c2.x)
      const y0 = Math.min(c1.y, c2.y), y1 = Math.max(c1.y, c2.y)
      if (x1 >= rect.x && x0 <= rect.x + rect.w && y1 >= rect.y && y0 <= rect.y + rect.h) out.push(o.id)
    }
    return out
  }

  // Gezamenlijke marquee-toepassing: QD via marqueeHits (bestaande
  // graze/intersect-semantiek), math via bounds. Additief = union met
  // de base-selectie; regulier = vervangen.
  _applyMarquee(rect) {
    const ed = this.hooks.getEditor?.()
    const mq = this._marquee
    const qHits = []
    if (typeof ed?.shapesSorted === 'function') {
      for (const sh of ed.shapesSorted()) if (marqueeHits(sh, rect)) qHits.push(sh.id)
    }
    const mHits = this._mathMarqueeHits(rect)
    if (typeof ed?.setSelection === 'function') {
      ed.setSelection(mq.additive ? [...new Set([...mq.baseQ, ...qHits])] : qHits)
    }
    this._syncMathSelection(mq.additive ? [...mq.baseM, ...mHits] : mHits)
    // cmap-nodes:zelfde marquee-semantiek — additief = union met de
    // selectie van vóór de sleep, regulier = vervangen
    const cHits = cmapMarqueeHits(this, rect)
    if (mq.additive) {
      const merged = new Map()
      for (const [k, v] of mq.baseC || []) merged.set(k, new Set(v))
      for (const [k, v] of cHits) {
        const cur = merged.get(k) || new Set()
        for (const id of v) cur.add(id)
        merged.set(k, cur)
      }
      cmapSelAssign(this, merged)
    } else {
      cmapSelAssign(this, cHits)
    }
    this.hooks.onSelectionChange?.()
  }

  // Math-selectie synchroniseren zonder onnodige events
  _syncMathSelection(ids) {
    const next = new Set(ids)
    if (next.size === this.selection.size && [...next].every((id) => this.selection.has(id))) return
    this.selection.clear()
    for (const id of next) this.selection.add(id)
    this.hooks.onSelectionChange?.()
  }

  // ---------- functiegrafiek-helpers (B4) ----------
  // 'Punt op grafiek'-modus: volgende canvas-klik plaatst een
  // punt-object op de curve van de gekozen function. Hover toont
  // live (x; f(x)) via _pickInfo → chip.
  startFuncPick(id) {
    if (this.mode !== 'select') this.setMode('select')
    this._pickId = id
    this._pickInfo = null
    this.canvas.style.cursor = 'crosshair'
    this._state()
  }
  cancelFuncPick() {
    if (!this._pickId && !this._pickInfo) return
    this._pickId = null
    this._pickInfo = null
    if (this.mode === 'select') this.canvas.style.cursor = 'default'
    this._queueRender()
    this._state()
  }
  _pickObject() {
    return this._pickId ? this._objects().find((x) => x.id === this._pickId) || null : null
  }
  // pointercancel ende ook een sleep (blur/palm-loss) — expliciet
  // afhandelen zodat _pointers niet lekt
  // ---------- tweevinger-camera (WP-TOUCH-01) ----------
  // Overlay-eigen modi (select/insert/cmap) zijn pointer-eigenaar: de
  // QD-pinching unreachable. De classificatie spiegelt editor.js:
  // pinch op afstandsdelta, pan op middelpunt-reis — exclusief
  // en sticky na PINCH_CLASSIFY_PX evidente beweging.
  _pinchCandidates() {
    const out = []
    for (const [id, pos] of this._ptrPos) {
      if (this._ptrType.get(id) !== 'touch') continue
      out.push({ id, x: pos.sx, y: pos.sy })
    }
    // deterministische paar-volgorde (3+ contacten ⇒ stabiel paar)
    out.sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
    return out
  }

  _startPinch(cand) {
    const ed = this.hooks.getEditor?.()
    if (!ed?.setCamera) return
    // doorgezette QD-gesture afbreken — twee vingers = camera, geen
    // object-interactie (zelfde als _abortForPinch in de QD-editor)
    if (this._qdFwd != null) {
      try {
        const pos = this._ptrPos.get(this._qdFwd)
        const r = this.canvas.getBoundingClientRect()
        ed.canvas.dispatchEvent(new PointerEvent('pointercancel', {
          bubbles: true, cancelable: true, pointerId: this._qdFwd,
          pointerType: 'touch', button: 0, buttons: 0,
          clientX: r.left + (pos?.x ?? 0), clientY: r.top + (pos?.y ?? 0),
        }))
      } catch { /* synthese faalt → QD sessie valt via eigen cancel */ }
      this._qdFwd = null
    }
    this._qHold = null
    this._marquee = null
    this._activePid = null
    this._abortGestures() // math/cmap-drags terugdraaien
    const [a, b] = cand
    const dist = Math.hypot(a.x - b.x, a.y - b.y) || 1
    const center = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
    this._pinch = {
      ids: cand.map((c) => c.id),
      dist, center,
      cam: { ...ed.camera },
      mode: null, z: ed.camera.z,
      ez: 0, ep: 0, prevDist: null, prevCenter: null,
      anchor: null, pAnchor: null, zAtMode: 0, distAtMode: 0,
    }
  }

  _pinchMove(e) {
    const g = this._pinch
    const ed = this.hooks.getEditor?.()
    if (!g || !ed?.setCamera) { this._pinch = null; return }
    const cand = this._pinchCandidates()
    if (cand.length < 2) return // paar incompleet — wacht op up/herstel
    const [a, b] = cand.slice(0, 2)
    const dist = Math.hypot(a.x - b.x, a.y - b.y) || 1
    const center = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
    // paar-wissel (vinger erbij/eraf bij 3+ contacten): herankeren
    // zodat dist/center niet springen — identiek aan QD editor.js
    const ids = cand.slice(0, 2).map((c) => c.id)
    if (ids[0] !== g.ids[0] || ids[1] !== g.ids[1]) {
      g.ids = ids
      g.prevDist = null
      g.prevCenter = null
      if (g.mode === 'pinch') {
        g.zAtMode = ed.camera.z
        g.distAtMode = dist
        g.anchor = { ...center }
        g.pAnchor = ed.screenToPage(center.x, center.y)
      }
    }
    // classificatie: eerste die PINCH_CLASSIFY_PX evident scoort wint;
    // de verliezer wordt deze sessie niet meer gehonoreerd
    if (g.prevDist != null) {
      g.ez += Math.abs(dist - g.prevDist)
      g.ep += Math.hypot(center.x - g.prevCenter.x, center.y - g.prevCenter.y)
    }
    g.prevDist = dist
    g.prevCenter = center
    if (!g.mode && (g.ez > PINCH_CLASSIFY_PX || g.ep > PINCH_CLASSIFY_PX)) {
      g.mode = g.ez >= g.ep ? 'pinch' : 'pan'
      if (g.mode === 'pinch') {
        // zoom-middelpunt: het pagina-punt onder de vinger-midden
        // blijft pinned — zoom zonder onbedoelde pan
        g.anchor = { ...center }
        g.pAnchor = ed.screenToPage(center.x, center.y)
        g.zAtMode = ed.camera.z
        g.distAtMode = dist
      }
    }
    let z = g.z, cx, cy
    if (g.mode === 'pinch' && g.anchor) {
      const dz = g.distAtMode ? dist / g.distAtMode : 1
      z = clamp(g.zAtMode * dz, ZOOM_MIN, ZOOM_MAX)
      cx = g.anchor.x / z - g.pAnchor.x
      cy = g.anchor.y / z - g.pAnchor.y
    } else {
      // pan/onbeslist: zoom bevroren, het initiële pagina-punt blijft
      // onder het meereizende middelpunt
      const p0 = { x: g.center.x / g.cam.z - g.cam.x, y: g.center.y / g.cam.z - g.cam.y }
      z = g.z
      cx = center.x / z - p0.x
      cy = center.y / z - p0.y
    }
    g.z = z
    ed.setCamera({ z, x: cx, y: cy })
  }

  _pointerGone(e) {
    this._pointers.delete(e.pointerId)
    this._ptrPos.delete(e.pointerId)
    this._ptrType.delete(e.pointerId)
    if (e.pointerId === this._qdFwd) {
      this._qdFwd = null
      this._activePid = null
      this._forward(e, 'pointercancel')
    }
    if (e.type === 'pointercancel') this._up(e)
  }

  // ---------- pointer ----------
  _down(e) {
    if (e.button !== 0) return
    e.stopPropagation(); e.preventDefault()
    // multi-touch guard: alleen de eerste-active pointer mag een
    // interactie starten; extra contacten (tweede vinger, palm)
    // worden genegeerd — voorkomt onbedoelde object-selectie
    if (this._pointers.has(e.pointerId)) return
    // live posities bijhouden voor tweevinger-pair-detectie
    this._ptrPos.set(e.pointerId, this._evPos(e))
    this._ptrType.set(e.pointerId, e.pointerType || 'mouse')
    // tweevinger-camera (WP-TOUCH-01): in overlay-eigen modi is de
    // overlay pointer-eigenaar — twee touch-contacten sturen pan/pinch
    // zelf met dezelfde classificatie als de QD-editor (afstand =
    // pinch, middelpunt = pan; exclusief en sticky). De landing van de
    // tweede vinger wint van een lopende select/drag/marquee.
    const cand = this._pinchCandidates()
    if (cand.length === 2 && !this._pinch) {
      this._pointers.add(e.pointerId)
      this._startPinch(cand)
      return
    }
    if (this._pointers.size > 0) {
      // extra contact (3e vinger/palm): meetellen voor latere
      // pair-wissels, maar geen eigen interactie starten
      this._pointers.add(e.pointerId)
      return
    }
    this._pointers.add(e.pointerId)
    this._activePid = e.pointerId
    // conceptmap-modus: eigen domein — geen math/QD-hit of insert
    if (this.mode === 'cmap') {
      if (cmapDown(this, e)) { this._state(); return }
    }
    const m = this._toMath(e)
    if (this.mode === 'insert' && this.armed) {
      if (this.armed.construct) { this._constructClick(e); return }
      // snap vóór plaatsing; hoek-stap t.o.v. het vorige ingevoerde punt
      const anchor = this.armed.pts.length ? this.armed.pts[this.armed.pts.length - 1] : null
      const sm = this._snapPoint(m, { anchor, bypass: e.altKey || e.ctrlKey })
      this.armed.pts.push({ x: sm.x, y: sm.y })
      const def = OBJECT_TYPES[this.armed.type]
      const need = this.armed.type === 'polygon' ? Infinity : this.armed.need
      if (this.armed.pts.length >= need) {
        this._finishInsert()
      } else {
        this.render()
      }
      this._state()
      return
    }
    if (this.mode === 'select') {
      const objs = this._objects()
      const page = this.hooks.getPage()
      const { sx, sy } = this._evPos(e)
      // 'punt op grafiek'-modus: klik projecteert op de curve
      if (this._pickId) {
        const po = objs.find((x) => x.id === this._pickId)
        const c = po && compileFunc(po)
        const fy = c ? funcY(c, m.x) : null
        if (po && fy !== null) this.hooks.onFuncPick?.(po, { x: m.x, y: fy })
        this._pickId = null
        this._pickInfo = null
        if (this.mode === 'select') this.canvas.style.cursor = 'default'
        this.render()
        this._state()
        return
      }
      // vertex-handle vóór object-hit: een handvat mag nooit per
      // ongeluk het hele object verslepen. Bij een GEMENGDE selectie
      // is vertex-sleep een domein-partiële actie → geblokkeerd (U2).
      const mixed0 = this._mixedSelection()
      const hd = this._handleAt(sx, sy)
      if (hd && page && !hd.obj.locked && !mixed0) {
        // deferred gesture: entry pas bij commit (échte sleep),
        // nooit bij pure klik — geen phantom-undo (U3-B)
        this.vdrag = { id: hd.obj.id, idx: hd.idx, moved: false, last: m, tok: beginMathGesture(page) }
        this._geoBegin()
        this._state()
        return
      }
      // topmost = laatste in array; functie-grafieken via
      // curve-afstand in schermpx (zoom/pan-bewust)
      const env = this._hitEnv(sx, sy)
      let hit = null
      for (let i = objs.length - 1; i >= 0; i--) {
        const o = objs[i]
        const ok = hitTestObject(o, m, this._tol(), env) ||
          (o.type === 'function' && this._hitFunctionPx(o, sx, sy, this._tolPx()))
        if (ok) { hit = o; break }
      }
      if (hit) {
        if (e.shiftKey) {
          this.selection.has(hit.id) ? this.selection.delete(hit.id) : this.selection.add(hit.id)
        } else if (!this.selection.has(hit.id)) {
          this.selection.clear(); this.selection.add(hit.id)
          // unified: klik op nog-niet-geselecteerd math-object klapt de
          // QD-laag mee — de totale selectie wordt single-domain.
          // Her-klik op een reeds geselecteerd object laat de
          // (eventueel gemengde) selectie ongemoeid.
          this.hooks.getEditor()?.setSelection?.([])
        }
        // sleep-transactie: history-snapshot nu, live vertalen tijdens move.
        // Gemengde selectie → geen math-sleep (U3 levert gemengde drag);
        // de zojuist gezette selectie blijft simply bestaan.
        if (page && !hit.locked && !this._mixedSelection()) {
          const dr = { last: m, moved: false, ids: [...this.selection], snapOid: null, tok: beginMathGesture(page) }
          // scene-snap setup (3C.9S1): bbox-middelpunt-offset t.o.v.
          // de pointer + gecumuleerde correctie
          const b = this._dragBoundsPage(dr.ids)
          if (b) {
            const mp = mathToPage(m.x, m.y, this.hooks.getCfg())
            dr.bounds = b
            dr.centerOff = { x: b.cx - mp.x, y: b.cy - mp.y }
            dr.corr = { x: 0, y: 0 }
          }
          this.drag = dr
          this._geoBegin()
        } else if (page && this._mixedSelection() && this.selection.has(hit.id)) {
          // mixed translate (U3-C): klik op een reeds geselecteerd
          // math-object in een gemengde selectie start de gezamenlijke
          // sleep; locked/verborgen in de selectie blokkeert intern
          this._tryStartMdrag(e)
        }
      } else {
        // unified select (3C.9U2-A): geen math-object geraak → de
        // Quickdraw-laag of lege canvasruimte. De QD-tool-afwijking
        // (bv. via.hotkey) wordt hier hersteld zodat doorzetting
        // nooit per ongeluk een teken- of gum-sessie start.
        const ed = this.hooks.getEditor?.()
        if (ed && typeof ed.setTool === 'function' && ed.tool !== 'select') ed.setTool('select')
        // conceptmap-hit (WP-UNIVERSAL-SELECTION-01): cmap staat qua
        // content-objecten bóven math en onder QD-ink; net als math
        // wint het van de QD-laag. Resize-handles zijn selectiemodus-
        // manipulatie; plus/grip blijven 'cmap'-modus-affordances.
        const cm = cmapSelectHit(this, sx, sy)
        if (cm) {
          const pp = ed?.screenToPage ? ed.screenToPage(sx, sy) : null
          if (cm.kind === 'resize' && pp) {
            cmapBeginResize(this, cm.map, cm.node, cm.dir, pp)
            this._state()
            return
          }
          if (cm.kind === 'node' && pp) {
            const had = cmapSelHas(this, cm.map.id, cm.node.id)
            if (e.shiftKey) {
              // Shift = additief togglen over domeinen heen; geen drag
              cmapSelToggle(this, cm.map.id, cm.node.id)
              this.render()
              this.hooks.onSelectionChange?.()
              this._state()
              return
            }
            if (!had) {
              // single-domain-convergentie: klik op een nog niet
              // geselecteerde node klapt de TOTALE selectie erop —
              // zelfde regel als bij math/QD-hits
              this.selection.clear()
              ed?.setSelection?.([])
              cmapSelSet(this, cm.map.id, cm.node.id)
            }
            // gemengde selectie → joint translate (U3-mdag); cmap-only
            // → de native cmap-node-drag (deferred, drempel 4px)
            if (page && this._mixedSelection() && this._tryStartMdrag(e)) {
              this._state()
              return
            }
            cmapBeginNodeDrag(this, sx, sy, pp)
            this.render()
            this.hooks.onSelectionChange?.()
            this._state()
            return
          }
        }
        const qd = this._qdPick(sx, sy)
        if (qd) {
          if (mixed0) {
            // mixed translate (U3-C): geselekteerd QD-object zonder
            // handle in een gemengde selectie → gezamenlijke sleep;
            // anders klik-only quarantine (selectie op pointerup)
            if (qd.hit && !qd.handle && ed?.selection?.has?.(qd.hit.id) &&
                this._tryStartMdrag(e)) {
              this._state()
              return
            }
            this._qHold = { id: qd.hit?.id || null, handle: !!qd.handle, shift: !!e.shiftKey, sx, sy, moved: false }
          } else {
            // single-domein of leeg: sequentie native aan QD overdragen.
            // Gewone klik klapt de totale selectie op het QD-object →
            // math-selectie vooraf wissen (Shift blijft additief).
            this._qdFwd = e.pointerId
            if (!e.shiftKey) this._syncMathSelection([])
            this._forward(e, 'pointerdown')
          }
          this._state()
          return
        }
        // lege ruimte: unified marquee over beide domeinen. Gewone
        // klik wist beide selecties; Shift behoudt ze (additief).
        const pp = ed?.screenToPage ? ed.screenToPage(sx, sy) : null
        if (!e.shiftKey) {
          ed?.setSelection?.([])
          this.selection.clear()
        }
        this._marquee = {
          additive: !!e.shiftKey, active: false, rect: null,
          x0: pp?.x ?? 0, y0: pp?.y ?? 0, sx, sy,
          baseQ: ed?.selection ? [...ed.selection] : [],
          baseM: [...this.selection],
          baseC: cmapSelSnapshot(this),
        }
      }
      this.render()
      this.hooks.onSelectionChange?.()
    }
    this._state()
  }

  _move(e) {
    // live positie voor tweevinger-pair-detectie bij elke contact
    this._ptrPos.set(e.pointerId, this._evPos(e))
    // tweevinger-camera wint van álle object-interacties
    if (this._pinch) { this._pinchMove(e); return }
    // aan QD overgedragen gebaar: events.spiegel naar ed.canvas
    if (e.pointerId === this._qdFwd) { this._forward(e, 'pointermove'); return }
    if (this.mode === 'cmap') { cmapMove(this, e); return }
    // universele select: een lopend cmap-gebaar (node-sleep/resize/
    // connect) in select-modus loopt via dezelfde cmap-machine
    if (this.mode === 'select' && cmapGestureActive(this) &&
        e.pointerId === this._activePid) {
      cmapMove(this, e)
      return
    }
    if (this.mdrag) { this._mdragMove(e); return }
    if (this.mode === 'insert' && this.armed) {
      if (this.armed.construct) this.armed.cursor = this._toMath(e)
      this._queueRender(); return
    }
    if (this.vdrag) {
      let m = this._toMath(e)
      const o = this._objects().find((x) => x.id === this.vdrag.id)
      if (o && !o.locked && o.pts[this.vdrag.idx]) {
        m = this._snapPoint(m, {
          anchor: this._dragAnchor(o, this.vdrag.idx),
          excludeId: o.id, bypass: e.altKey || e.ctrlKey,
        })
        const dx = m.x - this.vdrag.last.x, dy = m.y - this.vdrag.last.y
        if (dx !== 0 || dy !== 0) this.vdrag.moved = true
        if (o.type === 'circle' && this.vdrag.idx === 0) {
          // middelpunt slepen = hele cirkel verplaatsen (straal behouden)
          translateObject(o, dx, dy)
        } else {
          const pt = o.pts[this.vdrag.idx]
          pt.x = m.x; pt.y = m.y
          recomputeDerived(o) // afgeleiden live (r, degrees, componenten…)
        }
        this.vdrag.last = m
        // G0-C: afhankelijke constructies in de subtree herbuiten
        this._geoPropagate([this.vdrag.id])
        this.hooks.getEditor()?.requestRender()
        this._queueRender()
        this._state() // chip toont live coordinaten
      }
      return
    }
    if (this.drag) {
      const m = this._toMath(e)
      const dx = m.x - this.drag.last.x, dy = m.y - this.drag.last.y
      if (Math.abs(dx) + Math.abs(dy) > 1e-9) this.drag.moved = true
      // unified scene-snap: bbox-middelpunt tegen math+QD-kandidaten;
      // Alt = math-legacy bypass, Ctrl = universele tijdelijke bypass
      let mdx = dx, mdy = dy
      if (this.drag.bounds && !e.altKey && !e.ctrlKey) {
        const c = this._dragSnapCorrect(m)
        if (c) { mdx += c.dx; mdy += c.dy }
      } else if (e.altKey || e.ctrlKey) {
        this._snapInd = null; this._snapGuide = null; this._snapOid = null
      }
      const objs = this._objects()
      for (const id of this.drag.ids) {
        const o = objs.find((x) => x.id === id)
        if (o && !o.locked) translateObject(o, mdx, mdy)
      }
      // G0-C: constructie-subtree herbuiten (translateObject slaat
      // afhankelijke objecten zelf over — hun pts zijn solver-output)
      this._geoPropagate(this.drag.ids)
      this.drag.last = m
      // tijdens sleep: alleen renderen; scene-change/autosave pas bij pointerup
      this.hooks.getEditor()?.requestRender()
      this._queueRender()
      return
    }
    if (this.mode === 'select') {
      // unified quarantine (gemengde selectie + QD-hit): slurp movements
      // — geen domein-sleep; alleen de klik op pointerup telt
      if (this._qHold && e.pointerId === this._activePid) {
        const sp = this._evPos(e)
        if (Math.hypot(sp.sx - this._qHold.sx, sp.sy - this._qHold.sy) > 6) this._qHold.moved = true
        return
      }
      // unified marquee: rect bijwerken en beide domeinen hitten
      if (this._marquee && e.pointerId === this._activePid) {
        const ed = this.hooks.getEditor?.()
        const sp = this._evPos(e)
        const p = ed?.screenToPage ? ed.screenToPage(sp.sx, sp.sy) : null
        if (p) {
          if (!this._marquee.active &&
              Math.hypot(sp.sx - this._marquee.sx, sp.sy - this._marquee.sy) > 6) {
            this._marquee.active = true
          }
          if (this._marquee.active) {
            this._marquee.rect = {
              x: Math.min(this._marquee.x0, p.x), y: Math.min(this._marquee.y0, p.y),
              w: Math.abs(p.x - this._marquee.x0), h: Math.abs(p.y - this._marquee.y0),
            }
            this._applyMarquee(this._marquee.rect)
          }
        }
        this._queueRender()
        return
      }
      const m = this._toMath(e)
      const { sx, sy } = this._evPos(e)
      // 'punt op grafiek'-pick: live projectie op de curve
      if (this._pickId) {
        const po = this._pickObject()
        const c = po && compileFunc(po)
        const fy = c ? funcY(c, m.x) : null
        const ni = fy !== null ? { x: m.x, y: fy, fy } : null
        if (!ni || !this._pickInfo ||
            Math.abs(ni.x - this._pickInfo.x) > 1e-9 || Math.abs(ni.y - this._pickInfo.y) > 1e-9) {
          this._pickInfo = ni
          this._state() // chip toont live f(x)
        }
        this._queueRender()
        return
      }
      this._pickInfo = null
      // hover-hit met dezelfde topmost-volgorde als _down (laatste
      // in array = bovenop) — anders wijst de cursor op een ander
      // object dan waar een klik eventually op landt
      let hit = null
      const objs = this._objects()
      const env = this._hitEnv(sx, sy)
      for (let i = objs.length - 1; i >= 0 && !hit; i--) {
        const o = objs[i]
        if (hitTestObject(o, m, this._tol(), env) ||
            (o.type === 'function' && this._hitFunctionPx(o, sx, sy, this._tolPx(), 90))) hit = o
      }
      this.hover = hit?.id || null
      if (hit) {
        this.canvas.style.cursor = 'move'
      } else {
        // cmap-hover in select-modus: node → 'move', resize-handle →
        // richtingscursor; hover-state voedt renderCmapSelection
        const cm = cmapSelectHit(this, sx, sy)
        const cs = this._cmap
        if (cs && cm) {
          cs.hover = cm.kind === 'resize'
            ? { kind: 'resize', mapId: cm.map.id, nodeId: cm.node.id, dir: cm.dir }
            : { kind: 'node', mapId: cm.map.id, nodeId: cm.node.id }
          this.canvas.style.cursor = cm.kind === 'resize'
            ? cmapResizeCursor(cm.dir) : 'move'
        } else if (cs) {
          cs.hover = null
          this.canvas.style.cursor = 'default'
        } else {
          this.canvas.style.cursor = 'default'
        }
      }
      this._queueRender()
    }
  }

  _up(e) {
    this._pointers.delete(e.pointerId)
    this._ptrPos.delete(e.pointerId)
    this._ptrType.delete(e.pointerId)
    // tweevinger-camera: ≥2 touch-kandidaten over? dan loopt het paar
    // door; anders eindigt de gesture — een achtergebleven vinger
    // start géén object-interactie (geen "dode" sleep na pinch)
    if (this._pinch) {
      if (this._pinchCandidates().length >= 2) return
      this._pinch = null
      this._activePid = null
      return
    }
    // doorgezette QD-gesture_beëindigen: spiegel de up naar ed.canvas
    if (e.pointerId === this._qdFwd) {
      this._qdFwd = null
      this._activePid = null
      this._forward(e, 'pointerup')
      return
    }
    // pointerup van een níét-actieve contact (tweede vinger/palm)
    // mag een lopende sleep niet beëindigen
    if (this._activePid != null && e.pointerId !== this._activePid) return
    this._activePid = null
    if (this.mode === 'cmap') {
      cmapUp(this, e)
      this._flushRender()
      this._state()
      return
    }
    // universele select: cmap-gebaar (sleep/resize) committen of
    // annuleren — zelfde pad als in 'cmap'-modus
    if (this.mode === 'select' && cmapGestureActive(this)) {
      cmapUp(this, e)
      this._flushRender()
      this._state()
      return
    }
    // mixed translate (U3-C): commit of annuleren — voor alle
    // andere sessie-types
    if (this.mdrag) { this._mdragUp(e); return }
    // quarantine-afhandeling: klik = toggle/replace op de QD-selectie;
    // een sleep (>6px) werd gesmoord en doet niets
    if (this._qHold) {
      const h = this._qHold
      this._qHold = null
      if (!h.moved && h.id) {
        const ed = this.hooks.getEditor?.()
        if (ed?.setSelection) {
          if (h.shift) {
            const next = new Set(ed.selection)
            next.has(h.id) ? next.delete(h.id) : next.add(h.id)
            ed.setSelection([...next])
          } else {
            ed.setSelection([h.id])
            // unified: gewone klik klapt de totale selectie → math-laag wissen
            this._syncMathSelection([])
          }
        }
      }
      this.render()
      this.hooks.onSelectionChange?.()
      this._state()
      return
    }
    // marquee beëindigd: rect weghalen; selectie staat er al
    if (this._marquee) {
      const wasActive = this._marquee.active
      this._marquee = null
      if (wasActive) { this._flushRender(); this.hooks.onSceneChanged?.() }
      else this._queueRender()
      this._state()
      return
    }
    if (this.vdrag) {
      const vd = this.vdrag
      const moved = vd.moved
      this.vdrag = null
      this._snapInd = null
      this._snapGuide = null
      this._snapOid = null
      // pointercancel = annuleren + herstellen; pointerup = commit
      // (alleen bij échte beweging — pure klik = geen entry)
      const page = this.hooks.getPage?.()
      const aborted = page && vd.tok && e.type === 'pointercancel'
        ? abortMathGesture(page, vd.tok) : false
      if (page && vd.tok && e.type !== 'pointercancel') {
        commitMathGesture(page, vd.tok, moved)
      }
      this._geoClear()
      if (moved || aborted) this.hooks.onSceneChanged?.() // autosave + render
      this._flushRender()
      this._state()
      return
    }
    if (this.drag) {
      const dr = this.drag
      this.drag = null
      this._snapInd = null
      this._snapGuide = null
      this._snapOid = null
      const page = this.hooks.getPage?.()
      const aborted = page && dr.tok && e.type === 'pointercancel'
        ? abortMathGesture(page, dr.tok) : false
      if (page && dr.tok && e.type !== 'pointercancel') {
        commitMathGesture(page, dr.tok, dr.moved)
      }
      this._geoClear()
      if (dr.moved || aborted) this.hooks.onSceneChanged?.() // autosave
      this._flushRender()
    }
  }

  // Annuleert lopende math-drags en herstelt de pre-gesture staat.
  // Gebruikt bij Escape, setMode-wissel en als voorfase van Ctrl+Z/Y:
  // een onafgeronde gesture is nooit een voltooide history-entry
  // (U3-B §6). Retourneert true als er objecten hersteld werden.
  _abortGestures() {
    this._geo = null
    // mixed translate eerst: herstel beide domeinen naar pre-drag
    if (this.mdrag) {
      const md = this.mdrag
      this.mdrag = null
      this._mdragAbort(md)
      this._flushRender()
      this._state()
      return true
    }
    const page = this.hooks.getPage?.()
    if (!page) { this.drag = null; this.vdrag = null; return false }
    let changed = false
    // cmap-gebaar in select-modus (WP-UNIVERSAL-SELECTION-01): node-
    // sleep/resize leven in de cmap-runtime; open token afbreken en
    // posities herstellen zodat Escape/moduswissel geen half-sleep
    // achterlaat. Connect/marquee zijn visueel — gewoon droppen.
    const cs = this._cmap
    if (cs) {
      if (cs.drag) { if (cs.drag.tok) changed = abortConceptGesture(page, cs.drag.tok) || changed; cs.drag = null }
      if (cs.resize) { if (cs.resize.tok) changed = abortConceptGesture(page, cs.resize.tok) || changed; cs.resize = null }
      cs.connect = null
      cs.marquee = null
    }
    if (this.drag?.tok) changed = abortMathGesture(page, this.drag.tok) || changed
    if (this.vdrag?.tok) changed = abortMathGesture(page, this.vdrag.tok) || changed
    this.drag = null
    this.vdrag = null
    this._geo = null
    this._snapInd = null
    this._snapGuide = null
    this._snapOid = null
    if (changed) {
      this.hooks.getEditor()?.requestRender?.()
      this.hooks.onSceneChanged?.()
    }
    return changed
  }

  // rechtermuisklik op een functiegrafiek → contextmenu via hook
  // (menu zelf leeft in main.js; overlay detecteert alleen de hit)
  _context(e) {
    // conceptmap: items leven in conceptmap/interact.js; de
    // ContextMenu-laag opent ze via de onCmapMenu-hook (main.js)
    if (this.mode === 'cmap') {
      e.preventDefault(); e.stopPropagation()
      const items = cmapContextItems(this, e)
      if (items) this.hooks.onCmapMenu?.(e, items)
      return
    }
    if (this.mode !== 'select') return
    const { sx, sy } = this._evPos(e)
    // cmap-node: cmap-contextmenu (kleur/wijzigen/dupliceren/delete);
    // cmapContextItems selecteert de node eerst als dat nog niet zo is
    const cmHit = cmapSelectHit(this, sx, sy)
    if (cmHit?.kind === 'node') {
      e.preventDefault(); e.stopPropagation()
      const items = cmapContextItems(this, e)
      if (items) this.hooks.onCmapMenu?.(e, items)
      return
    }
    const m = this._toMath(e)
    const objs = this._objects()
    const env = this._hitEnv(sx, sy)
    let fn = null, hitObj = null
    for (let i = objs.length - 1; i >= 0; i--) {
      const o = objs[i]
      if (o.type === 'function' && this._hitFunctionPx(o, sx, sy, this._tolPx() + 4, 200)) { fn = o; break }
      if (hitTestObject(o, m, this._tol(), env)) { hitObj = o; break } // ander object ligt erbovenop
    }
    // functiegrafieken (curve én label/doos) houden hun eigen,
    // rijkere menu; overig math-object → generiek objectmenu
    const target = fn || (hitObj?.type === 'function' ? hitObj : null)
    if (target) {
      e.preventDefault(); e.stopPropagation()
      this.hooks.onFuncMenu?.(e, target, m)
    } else if (hitObj) {
      e.preventDefault(); e.stopPropagation()
      this.hooks.onObjectMenu?.(e, hitObj, m)
    }
  }

  _dbl(e) {
    // conceptmap: dubbelklik op een blok → inline teksteditor
    if (this.mode === 'cmap') {
      if (cmapDbl(this, e)) { e.stopPropagation(); e.preventDefault(); this._state() }
      return
    }
    // dubbelklik op een formule in select-modus → editor openen
    if (this.mode === 'select') {
      // cmap-node: inline teksteditor (zelfde als cmap-modus);
      // cmap staat visueel boven math-objecten → cmap wint de hit
      if (cmapDbl(this, e)) {
        e.stopPropagation(); e.preventDefault()
        this._state()
        return
      }
      const m = this._toMath(e)
      const { sx, sy } = this._evPos(e)
      const env = this._hitEnv(sx, sy)
      const hit = [...this._objects()].reverse().find((o) => hitTestObject(o, m, this._tol(), env))
      if (hit?.type === 'formule' && !hit.locked) {
        e.stopPropagation(); e.preventDefault()
        this.hooks.onEditObject?.(hit)
        return
      }
    }
    if (this.mode === 'insert' && this.armed?.type === 'polygon' && this.armed.pts.length >= 3) {
      e.stopPropagation(); e.preventDefault()
      // de twee clicks van de double-click zijn het afrond-p gebaar, geen
      // vertices: verwijder ze (behoud minimum 3 echte punten)
      let popped = 0
      while (this.armed.pts.length > 3 && popped < 2) { this.armed.pts.pop(); popped++ }
      this._finishInsert()
    }
  }

  _key(e) {
    // modals (formule-editor, math-prompt, export, les-exit): vang
    // toetsaanslagen niet af — anders blokkeert Escape de dialog en
    // wist Backspace/Delete canvasobjecten tijdens het typen
    if (document.querySelector('.modal-backdrop')) return
    const stop = () => { e.stopImmediatePropagation(); e.preventDefault() }
    const k = e.key.toLowerCase()
    const meta = e.ctrlKey || e.metaKey
    // bewerkbare context (U3-E): inputs, textarea, select,
    // contentEditable, MathLive én lopende QD-tekstbewerking. De
    // canvas-routers laten bewerkbare toetsen volledig door — native
    // invoer blijft intact en de QD-editingregels (Escape=commit e.d.)
    // blijven leidend. Geen stop/preventDefault: het target houdt
    // controle over zijn eigen events.
    const editable = isEditable(e.target) || !!this.hooks.getEditor?.()?.editing
    // conceptmap-modus: eigen toetsenborddomein (Ctrl+Z/Y unified,
    // Delete, Escape-hiërarchie, Ctrl+A/D). Bewerkbare targets
    // (inline editor, inputs) gaan volledig door.
    if (this.mode === 'cmap' && !editable) {
      if (cmapKey(this, e)) { e.stopImmediatePropagation(); e.preventDefault() }
      return
    }
    // Ctrl+A is universeel (U3-E §1): selecteert beide domeinen in élke
    // modus — óók in 'none'/insert — en activeert select-modus indien
    // nodig. In bewerkbare context = native select-all-tekst.
    if (meta && !e.altKey && !e.shiftKey && k === 'a') {
      if (editable) return
      this._abortGestures()
      this._selectAllUnified()
      stop()
      return
    }
    if (this.mode === 'none') return
    if (editable) return
    // Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y: unified action history (U3-B).
    // Een lopende math-gesture wordt eerst geannuleerd én hersteld;
    // een lopende QD-sessie valt via _cancelSession terug naar zijn
    // eigen cancel-semantiek. Pas daarna de vorige stap.
    if (meta && !e.altKey && (k === 'z' || k === 'y')) {
      this._abortGestures()
      const ed = this.hooks.getEditor?.()
      if (ed?.session) ed._cancelSession?.()
      const page = this.hooks.getPage?.()
      const redo = k === 'y' || e.shiftKey
      if (page && (redo ? uniRedo(page) : uniUndo(page))) {
        this.render()
        this.hooks.onSelectionChange?.()
        this._state()
      }
      stop()
      return
    }
    // Ctrl+D: gemengde of cmap-selectie → duplicate over de domeinen
    // (U3-D + WP-UNIVERSAL-SELECTION-01; cmap-only levert een 'x'-
    // entry met alleen cmap-snaps). Single-domain QD/math laat de
    // toets door naar de native handler.
    if (meta && !e.altKey && k === 'd' && this.mode === 'select' &&
        (this._mixedSelection() || cmapSelCount(this))) {
      this._abortGestures()
      this._mixedDuplicate()
      stop()
      return
    }
    // Escape-hiërarchie (U3-E): de overlay yieldt bij open transient UI
    // (menu/popover/dialog) zodat díe laag de toets krijgt. De QD- en
    // app-escapes closen die lagen al via hun eigen listeners.
    if (e.key === 'Escape') {
      if (this.hooks.hasTransientUI?.()) return
      if (this._pickId) { this.cancelFuncPick(); stop(); return }
      if (this.mode === 'insert') {
        // polygon met ≥3 punten: Esc = afronden i.p.v. annuleren
        if (this.armed?.type === 'polygon' && this.armed.pts.length >= 3) this._finishInsert()
        else { this.setMode('none'); this.hooks.onSceneChanged?.() }
      } else {
        // unified select (3C.9U2-A): Escape wist beide domeinen.
        // Hiërarchie (U3-E §3): een lopende sleep is een eigen laag —
        // annuleer/herstel die éérst; de selectie blijft voor de
        // volgende Escape. QD-sessies herstellen via _cancelSession
        // (zelfde restore-semantiek als de QD-native Escape).
        if (this._abortGestures()) {
          this._flushRender(); this._state(); stop(); return
        }
        const ed0 = this.hooks.getEditor?.()
        if (ed0?.session) {
          ed0._cancelSession?.(true)
          ed0.requestRender?.()
          this.hooks.onSceneChanged?.()
          this._state(); stop(); return
        }
        this.selection.clear()
        this.hooks.getEditor()?.setSelection?.([])
        cmapSelAssign(this, null)
        this.render(); this.hooks.onSelectionChange?.()
      }
      this._state()
      stop()
    } else if (e.key === 'Enter' && this.mode === 'insert' && this.armed?.type === 'polygon' && this.armed.pts.length >= 3) {
      this._finishInsert(); stop()
    } else if ((e.key === 'Delete' || e.key === 'Backspace') && this.mode === 'select' &&
        (this.selection.size || this._mixedSelection() || cmapSelCount(this))) {
      // gemengde selectie: compound delete over alle domeinen (U3-D +
      // cmap); locked/verborgen math blijft behouden, qd+cmap gaan mee
      if (this._mixedSelection()) {
        this._abortGestures()
        this._mixedDelete()
        stop()
        return
      }
      // cmap-only selectie: eigen domain-delete (history 'c'-entry)
      if (cmapSelCount(this) && !this.selection.size) {
        this._abortGestures()
        cmapDeleteSelection(this)
        this._flushRender()
        this._state()
        stop()
        return
      }
      if (this.selection.size) {
        const page = this.hooks.getPage()
        if (page) {
          mutateMath(page, (objs) => {
            for (let i = objs.length - 1; i >= 0; i--)
              if (this.selection.has(objs[i].id)) objs.splice(i, 1)
          })
          this.selection.clear()
          this._refresh()
          this.hooks.onSelectionChange?.()
          this._state()
        }
      }
      stop()
    }
  }

  _finishInsert() {
    const a = this.armed
    if (!a) return
    const def = OBJECT_TYPES[a.type]
    const page = this.hooks.getPage()
    if (!page) { this.setMode('none'); return }
    const extra = { ...a.extra }
    try {
      mutateMath(page, (objs) => {
        const o = createObject(a.type, a.pts, extra)
        if (a.type === 'polygon' && a.pts.length >= 3) { /* pts al gezet */ }
        objs.push(o)
      })
    } catch (err) { console.warn('math insert failed', err) }
    this._exitInsertMode()
    this.hooks.onSceneChanged?.()
  }

  // Insert/construct afronden: land in de QD-gelieerde rustmodus —
  // 'select' wanneer de selecttool actief is (dan is het nieuwe object
  // direct versleepbaar zoals een gewone shape), anders 'none'.
  _exitInsertMode() {
    const ed = this.hooks.getEditor?.()
    this.setMode(ed?.tool === 'select' ? 'select' : 'none')
  }

  // dialog-objecten (function/expressie/numberline/coordinatenpunt)
  // aanmaken via expliciete aanroep van buitenaf
  createViaDialog(type, extra) {
    const page = this.hooks.getPage()
    if (!page) return null
    let o = null
    try {
      mutateMath(page, (objs) => { o = createObject(type, extra.pts || [], extra); objs.push(o) })
    } catch (err) { console.warn('math create failed', err); return null }
    this.hooks.onSceneChanged?.()
    return o
  }

  // Zoekt een vertex-handle van een GSELECTEERD object op schermpositie
  // (sx, sy in css-px t.o.v. de overlay-canvas). Hit-area is groter dan
  // de zichtbare handvat (12px) voor touch/stylus. Retourneert
  // {obj, idx} of null.
  _handleAt(sx, sy) {
    const HIT = this._handleHitPx() // ≥14px bij coarse pointer
    const objs = this._objects()
    for (let i = objs.length - 1; i >= 0; i--) {
      const o = objs[i]
      if (!this.selection.has(o.id)) continue
      for (const idx of editablePtIndices(o)) {
        const p = o.pts[idx]
        if (!p) continue
        const [x, y] = this._toScreen(p)
        if (Math.hypot(sx - x, sy - y) <= HIT) return { obj: o, idx }
      }
    }
    return null
  }

  // ---------- render ----------
  render() {
    const cv = this.canvas
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    const w = cv.clientWidth || this.board.clientWidth
    const h = cv.clientHeight || this.board.clientHeight
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
      cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr)
    }
    const ctx = this.ctx
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, w, h)

    // QD-snap visuals (3C.9S2-B): zet door de SnapBridge, in
    // PAGINA-coördinaten net als _snapGuide — zelfde stijl en overlay-
    // isolation. Moet BOVEN de mode==='none'-return: QD-teken-/sleep-
    // interacties lopen met math-modus 'none'.
    const qv = this._qdSnap
    if (qv) {
      const edq = this.hooks.getEditor()
      const cam = edq?.camera || { x: 0, y: 0, z: 1 }
      const z = cam.z || 1
      const ww = cv.clientWidth || this.board.clientWidth
      const hh = cv.clientHeight || this.board.clientHeight
      ctx.strokeStyle = 'rgba(127,180,255,.35)'
      ctx.lineWidth = 1
      ctx.setLineDash([6, 4])
      if (qv.guide?.v != null) {
        const gx = (qv.guide.v + cam.x) * z
        ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, hh); ctx.stroke()
      }
      if (qv.guide?.h != null) {
        const gy = (qv.guide.h + cam.y) * z
        ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(ww, gy); ctx.stroke()
      }
      ctx.setLineDash([])
      if (qv.point) {
        const sx = (qv.point.x + cam.x) * z
        const sy = (qv.point.y + cam.y) * z
        ctx.strokeStyle = '#7fb4ff'; ctx.lineWidth = 1.4
        ctx.beginPath(); ctx.arc(sx, sy, 7, 0, Math.PI * 2); ctx.stroke()
        ctx.beginPath()
        ctx.moveTo(sx - 10, sy); ctx.lineTo(sx - 4, sy)
        ctx.moveTo(sx + 4, sy); ctx.lineTo(sx + 10, sy)
        ctx.moveTo(sx, sy - 10); ctx.lineTo(sx, sy - 4)
        ctx.moveTo(sx, sy + 4); ctx.lineTo(sx, sy + 10)
        ctx.stroke()
        if (qv.label) {
          ctx.font = '9px system-ui, sans-serif'
          ctx.fillStyle = 'rgba(200,205,215,.85)'
          ctx.textAlign = 'center'; ctx.textBaseline = 'top'
          ctx.fillText(qv.label, sx, sy + 9)
          ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'
        }
      }
    }

    // conceptmap-chrome (selectieranden, plusknoppen, grip,
    // connect-preview, marquee): eigen domein, geen math-tekening
    if (this.mode === 'cmap') {
      renderConceptChrome(ctx, this)
      return
    }

    if (this.mode === 'none') return
    const ed = this.hooks.getEditor()
    if (!ed) return
    const cfg = this.hooks.getCfg()
    const col = '#7fb4ff'

    // unified marquee (3C.9U2-A): één rubberrect over beide domeinen,
    // in overlay-stijl (overlay-only, nooit in export/thumbnails)
    if (this._marquee?.active && this._marquee.rect) {
      const r = this._marquee.rect
      const a = ed.pageToScreen(r.x, r.y)
      const b = ed.pageToScreen(r.x + r.w, r.y + r.h)
      ctx.strokeStyle = 'rgba(127,180,255,.85)'
      ctx.lineWidth = 1
      ctx.setLineDash([5, 4])
      ctx.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y)
      ctx.setLineDash([])
    }

    // cmap-selectie in de universele select-modus (WP-UNIVERSAL-
    // SELECTION-01): selectieranden + resize-handles; plus/grip en
    // connect-preview blijven 'cmap'-modus-eigen
    if (this.mode === 'select') renderCmapSelection(ctx, this)

    // snap-hulplijnen (3C.9S1): subtiele volledige-span assen op de
    // gesnapte uitlijningspositie. Overlay-only — deze canvas komt
    // nooit in PDF-export, thumbnails of het document terecht.
    if (this._snapGuide) {
      const cam = ed.camera, z = cam.z || 1
      const w = cv.clientWidth || this.board.clientWidth
      const h = cv.clientHeight || this.board.clientHeight
      ctx.strokeStyle = 'rgba(127,180,255,.35)'
      ctx.lineWidth = 1
      ctx.setLineDash([6, 4])
      if (this._snapGuide.v != null) {
        const gx = (this._snapGuide.v + cam.x) * z
        ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, h); ctx.stroke()
      }
      if (this._snapGuide.h != null) {
        const gy = (this._snapGuide.h + cam.y) * z
        ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(w, gy); ctx.stroke()
      }
      ctx.setLineDash([])
    }

    // loopende invoer: punten + rubberlijn
    if (this.mode === 'insert' && this.armed) {
      if (this.armed.construct) {
        // G0-C: getoonde ankers als stippen + rubberlijn naar cursor
        const objs = this._objects()
        const omap = new Map(objs.map((x) => [x.id, x]))
        const pts = []
        for (const id of this.armed.anchors) {
          const g = anchorGeomOf(omap.get(id))
          if (g) pts.push(...g.pts)
        }
        ctx.strokeStyle = col; ctx.fillStyle = col
        ctx.lineWidth = 1.5
        const scr = pts.map((p) => this._toScreen(p))
        scr.forEach(([x, y], i) => {
          ctx.beginPath(); ctx.arc(x, y, 4, 0, Math.PI * 2); ctx.fill()
          if (i) { ctx.beginPath(); ctx.moveTo(scr[i - 1][0], scr[i - 1][1]); ctx.lineTo(x, y); ctx.stroke() }
        })
        // cursor-rubberlijn vanuit het laatste ankerpunt
        if (this.armed.cursor && scr.length) {
          const [cx, cy] = this._toScreen(this.armed.cursor)
          const [lx, ly] = scr[scr.length - 1]
          ctx.setLineDash([4, 4])
          ctx.beginPath(); ctx.moveTo(lx, ly); ctx.lineTo(cx, cy); ctx.stroke()
          ctx.setLineDash([])
        }
        // G0-D4: pickMode — beide kandidaat-snijpunten met labels
        // '1' (kleinste t) en '2' (grootste t); bij tangentie
        // samenvallend → één markering
        if (this.armed.pickMode && this.armed.type === 'lineCircleIntersection') {
          const byId = new Map(objs.map((x) => [x.id, x]))
          const probe = (br) => solveConstructObject(
            { type: 'lineCircleIntersection', anchors: this.armed.anchors, props: { branch: br } }, byId)
          const r1 = probe('first'), r2 = probe('second')
          if (r1.ok && r1.pts[0] && r2.ok && r2.pts[0]) {
            const same = Math.hypot(r1.pts[0].x - r2.pts[0].x, r1.pts[0].y - r2.pts[0].y) < 1e-9
            const draw = (p, label) => {
              const [x, y] = this._toScreen(p)
              ctx.strokeStyle = col; ctx.lineWidth = 1.8
              ctx.beginPath(); ctx.arc(x, y, 6.5, 0, Math.PI * 2); ctx.stroke()
              ctx.font = 'bold 11px system-ui, sans-serif'
              ctx.fillStyle = col
              ctx.fillText(label, x + 9, y - 9)
            }
            draw(r1.pts[0], '1')
            if (!same) draw(r2.pts[0], '2')
          }
        }
        // G0-D6: pickMode voor tangentFromPoint — beide kandidaat-
        // raaklijnen als clipped oneindige lijnen met labels 1/2;
        // bij (bijna-)tangentie samenvallend → één markering
        if (this.armed.pickMode && this.armed.type === 'tangentFromPoint') {
          const byId = new Map(objs.map((x) => [x.id, x]))
          const probe = (br) => solveConstructObject(
            { type: 'tangentFromPoint', anchors: this.armed.anchors, props: { branch: br } }, byId)
          const r1 = probe('first'), r2 = probe('second')
          if (r1.ok && r1.pts?.length >= 2 && r2.ok && r2.pts?.length >= 2) {
            const mb = this._mathViewBounds()
            const cfg = this.hooks.getCfg()
            // samenvallend? richtingen parallel én punt op elkaars lijn
            const d1 = { x: r1.pts[1].x - r1.pts[0].x, y: r1.pts[1].y - r1.pts[0].y }
            const d2 = { x: r2.pts[1].x - r2.pts[0].x, y: r2.pts[1].y - r2.pts[0].y }
            const cr = d1.x * d2.y - d1.y * d2.x
            const dd = Math.hypot(d2.x, d2.y) || 1
            const off = Math.abs(d2.x * (r1.pts[0].y - r2.pts[0].y) - d2.y * (r1.pts[0].x - r2.pts[0].x)) / dd
            const same = Math.abs(cr) < 1e-9 && off < 1e-6
            const draw = (r, label) => {
              const clip = clipInfinite(r.pts[0], r.pts[1], false, mb, cfg)
              if (!clip) return
              const [x1, y1] = this._toScreen(clip[0])
              const [x2, y2] = this._toScreen(clip[1])
              ctx.strokeStyle = col; ctx.lineWidth = 1.8
              ctx.setLineDash([6, 4])
              ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke()
              ctx.setLineDash([])
              ctx.font = 'bold 11px system-ui, sans-serif'
              ctx.fillStyle = col
              ctx.fillText(label, (x1 + x2) / 2 + 6, (y1 + y2) / 2 - 6)
            }
            draw(r1, '1')
            if (!same) draw(r2, '2')
          }
        }
        ctx.font = '11px system-ui, sans-serif'
        ctx.fillStyle = 'rgba(200,205,215,.75)'
        ctx.fillText(`Constructie · ${this.armed.typeLabel || OBJECT_TYPES[this.armed.type]?.label || this.armed.type} · ${this.armed.hint || ''} — Esc annuleert`, 14, h - 14)
      } else {
      const scr = this.armed.pts.map((p) => this._toScreen(p))
      ctx.strokeStyle = col; ctx.fillStyle = col
      ctx.lineWidth = 1.5
      scr.forEach(([x, y], i) => {
        ctx.beginPath(); ctx.arc(x, y, 4, 0, Math.PI * 2); ctx.fill()
        if (i) { ctx.beginPath(); ctx.moveTo(scr[i - 1][0], scr[i - 1][1]); ctx.lineTo(x, y); ctx.stroke() }
      })
      // hint-text
      const def = OBJECT_TYPES[this.armed.type]
      ctx.font = '11px system-ui, sans-serif'
      ctx.fillStyle = 'rgba(200,205,215,.75)'
      ctx.fillText(`${def.label}: ${this.armed.pts.length}/${this.armed.need || '∞'} punten — Esc annuleert`, 14, h - 14)
      }
    }

    // selectie: bbox + handles per object
    if (this.mode === 'select' && this.selection.size) {
      const objs = this._objects()
      for (const id of this.selection) {
        const o = objs.find((x) => x.id === id)
        if (!o) continue
        // functiegrafiek: accentcurve over het zichtbare deel i.p.v.
        // bbox (oneindig object — bbox is misleidend)
        if (o.type === 'function') {
          const c = compileFunc(o)
          const mb = this._mathViewBounds()
          if (c && mb && mb.maxX > mb.minX) {
            const H = this.canvas.clientHeight || 600
            ctx.strokeStyle = col; ctx.lineWidth = 1.4
            ctx.setLineDash([5, 4])
            let pen = false, prevSy = null
            const n = 200
            for (let i = 0; i <= n; i++) {
              const x = mb.minX + (mb.maxX - mb.minX) * (i / n)
              const y = c.y(x)
              if (!Number.isFinite(y)) { pen = false; continue }
              const [px2, py2] = this._toScreen({ x, y })
              if (pen && prevSy !== null && Math.abs(py2 - prevSy) > H * 0.6) pen = false // asymptoot
              if (pen) ctx.lineTo(px2, py2); else ctx.moveTo(px2, py2)
              pen = true; prevSy = py2
            }
            ctx.setLineDash([])
          }
          continue
        }
        // formule: bbox uit anker + w/h (in math-eenheden → page → screen)
        if (o.type === 'formule' && o.pts[0] && this.hooks.getCfg) {
          const cfg = this.hooks.getCfg()
          const c = mathToPage(o.pts[0].x, o.pts[0].y, cfg)
          const hw = (o.props.w || 1) * cfg.scale.x / 2
          const hh = (o.props.h || 1) * cfg.scale.y / 2
          const ed = this.hooks.getEditor()
          const corners = [
            ed.pageToScreen(c.x - hw, c.y - hh),
            ed.pageToScreen(c.x + hw, c.y + hh),
          ]
          const xs = corners.map((s) => s[0] ?? s.x), ys = corners.map((s) => s[1] ?? s.y)
          const pad = 6
          const bx = Math.min(...xs) - pad, by = Math.min(...ys) - pad
          ctx.strokeStyle = col; ctx.setLineDash([4, 3]); ctx.lineWidth = 1.2
          ctx.strokeRect(bx, by, Math.max(Math.max(...xs) - Math.min(...xs) + pad * 2, 4), Math.max(Math.max(...ys) - Math.min(...ys) + pad * 2, 4))
          ctx.setLineDash([])
          continue
        }
        // numberline: highlight de horizontale lijn over de viewport
        // (pts-bbox zou alleen het anker tonen — misleidend)
        if (o.type === 'numberline') {
          const P = Array.isArray(o.pts) ? o.pts : []
          const y = P[0] && Number.isFinite(P[0].y) ? P[0].y : 0
          const [, ly] = this._toScreen({ x: 0, y })
          const w = this.canvas.clientWidth || this.board.clientWidth
          ctx.strokeStyle = col; ctx.setLineDash([5, 4]); ctx.lineWidth = 1.4
          ctx.beginPath(); ctx.moveTo(0, ly); ctx.lineTo(w, ly); ctx.stroke()
          ctx.setLineDash([])
          continue
        }
        // expressie: dashed bbox om de gemeten tekst (zelfde font als
        // renderer) — een punt-vierkant zou de echte extent verbergen
        if (o.type === 'expressie') {
          const P = Array.isArray(o.pts) ? o.pts : []
          if (P[0] && o.props?.text) {
            const [ax, ay] = this._toScreen(P[0])
            const tw = this._textWidth(String(o.props.text))
            const pad = 5
            ctx.strokeStyle = col; ctx.setLineDash([4, 3]); ctx.lineWidth = 1.2
            ctx.strokeRect(ax - pad, ay - 12 - pad, tw + pad * 2, 24 + pad * 2)
            ctx.setLineDash([])
          }
          continue
        }
        const P = Array.isArray(o.pts) ? o.pts : []
        const pts = P.length ? P : (o.type === 'function' ? [] : [])
        if (!pts.length) {
          // function: marker op eerste pt of nowhere
          if (P[0]) {
            const [x, y] = this._toScreen(P[0])
            ctx.strokeStyle = col; ctx.strokeRect(x - 6, y - 6, 12, 12)
          }
          continue
        }
        const scr = pts.map((p) => this._toScreen(p))
        const xs = scr.map((s) => s[0]), ys = scr.map((s) => s[1])
        const pad = 6
        const bx = Math.min(...xs) - pad, by = Math.min(...ys) - pad
        const bw = Math.max(...xs) - Math.min(...xs) + pad * 2
        const bh = Math.max(...ys) - Math.min(...ys) + pad * 2
        ctx.strokeStyle = col; ctx.setLineDash([4, 3]); ctx.lineWidth = 1.2
        ctx.strokeRect(bx, by, Math.max(bw, 4), Math.max(bh, 4))
        ctx.setLineDash([])
      }
      // vertex-handles: kleine vierkanten op bewerkbare pts van de
      // geselecteerde objecten (alleen select-modus, boven objectlaag)
      for (const id of this.selection) {
        const o = objs.find((x) => x.id === id)
        if (!o) continue
        for (const idx of editablePtIndices(o)) {
          const p = o.pts[idx]
          if (!p) continue
          const [x, y] = this._toScreen(p)
          const s = 5, hot = this.vdrag && this.vdrag.id === o.id && this.vdrag.idx === idx
          ctx.fillStyle = hot ? '#ffffff' : col
          ctx.strokeStyle = 'rgba(10,12,18,.8)'
          ctx.lineWidth = 1
          ctx.fillRect(x - s / 2, y - s / 2, s, s)
          ctx.strokeRect(x - s / 2, y - s / 2, s, s)
        }
      }
    }
    // 'punt op grafiek'-pick: ghost-punt + f(x)-label
    if (this._pickInfo) {
      const [gx, gy] = this._toScreen(this._pickInfo)
      ctx.strokeStyle = '#8fe6a8'; ctx.fillStyle = '#8fe6a8'
      ctx.lineWidth = 1.4
      ctx.beginPath(); ctx.arc(gx, gy, 6, 0, Math.PI * 2); ctx.stroke()
      ctx.beginPath(); ctx.moveTo(gx - 9, gy); ctx.lineTo(gx + 9, gy)
      ctx.moveTo(gx, gy - 9); ctx.lineTo(gx, gy + 9); ctx.stroke()
      const f = (v) => String(Math.round(v * 100) / 100).replace('.', ',')
      ctx.font = '10px system-ui, sans-serif'
      ctx.fillStyle = 'rgba(200,205,215,.85)'
      ctx.textAlign = 'center'; ctx.textBaseline = 'bottom'
      ctx.fillText(`f(${f(this._pickInfo.x)}) = ${f(this._pickInfo.fy)}`, gx, gy - 10)
      ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'
    }
    // snap-indicator: subtiele ring + type-label op het gesnapte punt
    // (insert én select-modus — altijd boven de objectweergave)
    if (this._snapInd) {
      const [sx2, sy2] = this._toScreen(this._snapInd)
      ctx.strokeStyle = '#7fb4ff'; ctx.lineWidth = 1.4
      ctx.beginPath(); ctx.arc(sx2, sy2, 7, 0, Math.PI * 2); ctx.stroke()
      ctx.beginPath(); ctx.moveTo(sx2 - 10, sy2); ctx.lineTo(sx2 - 4, sy2)
      ctx.moveTo(sx2 + 4, sy2); ctx.lineTo(sx2 + 10, sy2)
      ctx.moveTo(sx2, sy2 - 10); ctx.lineTo(sx2, sy2 - 4)
      ctx.moveTo(sx2, sy2 + 4); ctx.lineTo(sx2, sy2 + 10)
      ctx.stroke()
      ctx.font = '9px system-ui, sans-serif'
      ctx.fillStyle = 'rgba(200,205,215,.85)'
      ctx.textAlign = 'center'; ctx.textBaseline = 'top'
      ctx.fillText(this._snapInd.label || '', sx2, sy2 + 9)
      ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'
    }
    void cfg
  }
}
