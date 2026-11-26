// MathOverlay — interactielaag voor wiskundige objecten.
// Een transparante canvas boven het Quickdraw-tekenvlak (z-index 25,
// onder .qd-ui z-40).(pointer-events staat UITexcept in insert/select-modus,
// waardoor Quickdraw-traits ongewijzigd blijven.
// Tekent: selectieranden, sleep-preview en lopende invoer (rubberlijn).

import { OBJECT_TYPES, createObject, translateObject, hitTestObject, mathObjects, mutateMath, editablePtIndices, recomputeDerived } from './objects.js'
import { mathToPage, pageToMath, mathViewportBounds } from './transform.js'
import { buildSnapData, snapResolve } from './snap.js'
import { compileFunc, funcY } from './func.js'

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
    this.drag = null    // {ids, lastMath, moved} — whole-object sleep
    this.vdrag = null   // {id, idx, moved} — vertex-sleep (B1)
    this.hover = null
    this._snapCtx = null // {v, data} — snap-kandidaten-cache
    this._snapInd = null // {x, y, label} — actieve snap-indicator (math-coörd.)
    this._pickId = null  // function-id in 'punt op grafiek'-modus (B4)
    this._pickInfo = null // {x, y, fy} — live pick-voorvertoning
    this._pointers = new Set() // actieve pointerIds (multi-touch guard)
    this._activePid = null   // pointerId die de lopende interactie bezit
    this._raf = 0 // geplande render-frame (pointermove-batching)
    this._bind()
  }

  // pointermove komtotted:?malen per seconde binnen; render() bundelen
  // tot één draw per frame. render() leest live state, dus uitgesteld
  // renderen is veilig en visueel identiek.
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
    if (this._raf) { cancelAnimationFrame(this._raf); this._raf = 0 }
    this.canvas.remove()
  }

  // ---------- modi ----------
  setMode(mode, type = null) {
    this.mode = mode
    this.armed = null
    this.drag = null
    this.vdrag = null
    this._snapInd = null
    this._pickId = null
    this._pickInfo = null
    this.selection.clear()
    this.canvas.style.pointerEvents = mode === 'none' ? 'none' : 'auto'
    this.canvas.style.cursor = mode === 'insert' ? 'crosshair' : mode === 'select' ? 'default' : 'none'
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
  // {x,y} (of het origineel) en zet _snapInd voor de indicator.
  // Alt-toets = tijdelijke omkering (snap omzeilen).
  _snapPoint(m, { anchor = null, excludeId = null } = {}) {
    if (!this._snapData()) { this._snapInd = null; return m }
    const cfg = this.hooks.getCfg()
    const ed = this.hooks.getEditor()
    const z = ed?.camera?.z || 1
    const res = snapResolve(m, this._snapCtx.data, {
      tolPx: 10,
      toPx: (dx, dy) => [dx * cfg.scale.x * z, dy * cfg.scale.y * z],
      anchor, excludeId,
    })
    this._snapInd = res ? { x: res.x, y: res.y, label: res.label } : null
    return res ? { x: res.x, y: res.y } : m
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

  _refresh() {
    this.hooks.getEditor()?.requestRender()
    this.render()
    this.hooks.onSceneChanged?.()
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
  _pointerGone(e) {
    this._pointers.delete(e.pointerId)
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
    if (this._pointers.size > 0) return
    this._pointers.add(e.pointerId)
    this._activePid = e.pointerId
    const m = this._toMath(e)
    if (this.mode === 'insert' && this.armed) {
      // snap vóór plaatsing; hoek-stap t.o.v. het vorige ingevoerde punt
      const anchor = this.armed.pts.length ? this.armed.pts[this.armed.pts.length - 1] : null
      const sm = e.altKey ? m : this._snapPoint(m, { anchor })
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
      // ongeluk het hele object verslepen
      const hd = this._handleAt(sx, sy)
      if (hd && page && !hd.obj.locked) {
        mutateMath(page, () => {}) // één snapshot per volledige sleep
        this.vdrag = { id: hd.obj.id, idx: hd.idx, moved: false, last: m }
        this._state()
        return
      }
      // topmost = laatste in array; functie-grafieken via
      // curve-afstand in schermpx (zoom/pan-bewust)
      let hit = null
      for (let i = objs.length - 1; i >= 0; i--) {
        const o = objs[i]
        const ok = hitTestObject(o, m, this._tol()) ||
          (o.type === 'function' && this._hitFunctionPx(o, sx, sy, this._tolPx()))
        if (ok) { hit = o; break }
      }
      if (hit) {
        if (e.shiftKey) {
          this.selection.has(hit.id) ? this.selection.delete(hit.id) : this.selection.add(hit.id)
        } else if (!this.selection.has(hit.id)) {
          this.selection.clear(); this.selection.add(hit.id)
        }
        // sleep-transactie: history-snapshot nu, live vertalen tijdens move
        if (page && !hit.locked) {
          mutateMath(page, () => {}) // push pre-drag snapshot
          this.drag = { last: m, moved: false, ids: [...this.selection] }
        }
      } else if (!e.shiftKey) {
        this.selection.clear()
      }
      this.render()
      this.hooks.onSelectionChange?.()
    }
    this._state()
  }

  _move(e) {
    if (this.mode === 'insert' && this.armed) { this._queueRender(); return }
    if (this.vdrag) {
      let m = this._toMath(e)
      const o = this._objects().find((x) => x.id === this.vdrag.id)
      if (o && !o.locked && o.pts[this.vdrag.idx]) {
        if (!e.altKey) {
          m = this._snapPoint(m, { anchor: this._dragAnchor(o, this.vdrag.idx), excludeId: o.id })
        } else this._snapInd = null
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
      const objs = this._objects()
      for (const id of this.drag.ids) {
        const o = objs.find((x) => x.id === id)
        if (o && !o.locked) translateObject(o, dx, dy)
      }
      this.drag.last = m
      // tijdens sleep: alleen renderen; scene-change/autosave pas bij pointerup
      this.hooks.getEditor()?.requestRender()
      this._queueRender()
      return
    }
    if (this.mode === 'select') {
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
      for (let i = objs.length - 1; i >= 0 && !hit; i--) {
        const o = objs[i]
        if (hitTestObject(o, m, this._tol()) ||
            (o.type === 'function' && this._hitFunctionPx(o, sx, sy, this._tolPx(), 90))) hit = o
      }
      this.hover = hit?.id || null
      this.canvas.style.cursor = hit ? 'move' : 'default'
      this._queueRender()
    }
  }

  _up(e) {
    this._pointers.delete(e.pointerId)
    // pointerup van een níét-actieve contact (tweede vinger/palm)
    // mag een lopende sleep niet beëindigen
    if (this._activePid != null && e.pointerId !== this._activePid) return
    this._activePid = null
    if (this.vdrag) {
      const moved = this.vdrag.moved
      this.vdrag = null
      this._snapInd = null
      if (moved) this.hooks.onSceneChanged?.() // autosave + render
      this._flushRender()
      this._state()
      return
    }
    if (this.drag) {
      this.drag = null
      this.hooks.onSceneChanged?.() // autosave
      this._flushRender()
    }
  }

  // rechtermuisklik op een functiegrafiek → contextmenu via hook
  // (menu zelf leeft in main.js; overlay detecteert alleen de hit)
  _context(e) {
    if (this.mode !== 'select') return
    const { sx, sy } = this._evPos(e)
    const m = this._toMath(e)
    const objs = this._objects()
    let fn = null
    for (let i = objs.length - 1; i >= 0; i--) {
      const o = objs[i]
      if (o.type === 'function' && this._hitFunctionPx(o, sx, sy, this._tolPx() + 4, 200)) { fn = o; break }
      if (hitTestObject(o, m, this._tol())) break // ander object ligt erbovenop
    }
    if (fn) {
      e.preventDefault(); e.stopPropagation()
      this.hooks.onFuncMenu?.(e, fn, m)
    }
  }

  _dbl(e) {
    // dubbelklik op een formule in select-modus → editor openen
    if (this.mode === 'select') {
      const m = this._toMath(e)
      const hit = [...this._objects()].reverse().find((o) => hitTestObject(o, m, this._tol()))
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
    if (this.mode === 'none') return
    // modals (formule-editor, math-prompt, export, les-exit): vang
    // toetsaanslagen niet af — anders blokkeert Escape de dialog en
    // wist Backspace/Delete canvasobjecten tijdens het typen
    if (document.querySelector('.modal-backdrop')) return
    const stop = () => { e.stopImmediatePropagation(); e.preventDefault() }
    if (e.key === 'Escape') {
      if (this._pickId) { this.cancelFuncPick(); stop(); return }
      if (this.mode === 'insert') {
        // polygon met ≥3 punten: Esc = afronden i.p.v. annuleren
        if (this.armed?.type === 'polygon' && this.armed.pts.length >= 3) this._finishInsert()
        else { this.setMode('none'); this.hooks.onSceneChanged?.() }
      } else { this.selection.clear(); this.render(); this.hooks.onSelectionChange?.() }
      this._state()
      stop()
    } else if (e.key === 'Enter' && this.mode === 'insert' && this.armed?.type === 'polygon' && this.armed.pts.length >= 3) {
      this._finishInsert(); stop()
    } else if ((e.key === 'Delete' || e.key === 'Backspace') && this.mode === 'select' && this.selection.size) {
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
    this.setMode('none')
    this.hooks.onSceneChanged?.()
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
    if (this.mode === 'none') return
    const ed = this.hooks.getEditor()
    if (!ed) return
    const cfg = this.hooks.getCfg()
    const col = '#7fb4ff'

    // loopende invoer: punten + rubberlijn
    if (this.mode === 'insert' && this.armed) {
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
        const pts = o.pts.length ? o.pts : (o.type === 'function' ? [] : [])
        if (!pts.length) {
          // function/numberline: marker op eerste pt of nowhere
          if (o.pts[0]) {
            const [x, y] = this._toScreen(o.pts[0])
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
