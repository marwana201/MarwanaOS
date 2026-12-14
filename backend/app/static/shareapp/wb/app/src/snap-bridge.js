// SnapBridge (3C.9S2-B) — app-side brug tussen de Quickdraw-editor en
// de unified scene-snap-engine (snap.js). Wordt per editor geïnjecteerd
// als `editor.snap`; Quickdraw kent geen app-imports (dependency
// injection — upstream blijft generiek).
//
// Contract (wordt door editor.js-hooks aangeroepen):
//   resolve(pagePt, { exclude, bypass, shiftAngle }) → snap-resultaat
//     of null. exclude = raw shape-id's (worden 'q:'-geprefixd).
//     bypass = Ctrl tijdens de handeling → altijd null.
//     shiftAngle = {origin} → verwerp snaps die de 15°-beperking
//     om origine breken (Shift wint bij conflicten).
//   end() → gesture/history/cache + visuals wissen. Idempotent.
//
// Gesture-cache: scene-data wordt MAXIMAAL één keer per
// editor.session gebouwd (plus camera-/paginawissel). Gedurende een
// handeling bewegen alleen de sessie-objecten — die zijn via
// excludeIds toch uitgesloten als doel, dus bevroren data blijft
// correct. Dit voorkomt een rebuild per pointermove (_contentV
// bumpt bij elke store-transact tijdens een drag).

import { buildSceneSnapData, snapPageResolve } from './snap.js'
import { mathViewportBounds } from './math/transform.js'
import { patternInfo } from './backgrounds.js'

// patronen met een vierkant, isotroop raster in paginacoördinaten
const GRID_KINDS = new Set(['grid', 'dots'])

export class SnapBridge {
  constructor({ getPage, getEditor, getCfg, getDocSettings, onVisuals } = {}) {
    this._getPage = getPage
    this._getEditor = getEditor
    this._getCfg = getCfg
    this._getDocSettings = getDocSettings || (() => null)
    this._onVisuals = onVisuals || (() => {})
    this._cache = null // {sess, cv, page, data, oid}
    this.builds = 0 // diagnostiek: aantal scene-builds (tests/perf)
  }

  // Effectief rasterpatroon van de zichtbare pagina: page-level
  // background wint, doc-settings.grid is de fallback (zelfde regel
  // als Page.effectivePattern in de render-laag).
  _bgPattern(page) {
    if (typeof page?.effectivePattern === 'function') {
      return page.effectivePattern(this._getDocSettings?.()?.grid ?? null)
    }
    return page?.background?.pattern
  }

  // rasterstap van de zichtbare pagina-achtergrond; isotroop.
  // null → geen raster-snapping (blank/axes/iso/numline).
  // Spacing-keten: page.background.spacing → doc gridSpacing →
  // patron-default (identiek aan _bgFor in main.js).
  _bgGridStep(page) {
    const bg = page?.background
    const info = patternInfo(this._bgPattern(page))
    if (!GRID_KINDS.has(info.kind)) return null
    const docSp = this._getDocSettings?.()?.gridSpacing
    const s = Number.isFinite(bg?.spacing) && bg.spacing > 0 ? bg.spacing
      : Number.isFinite(docSp) && docSp > 0 ? docSp : info.spacing
    return s > 0 ? { x: s, y: s } : null
  }

  // math-view bounds (voor function/numberline-bounds) uit de
  // editor-viewport in paginacoördinaten
  _mathView(ed, cfg) {
    const vp = ed.viewportPageBounds?.()
    if (!vp) return null
    return mathViewportBounds(vp.x, vp.y, vp.x + vp.w, vp.y + vp.h, cfg)
  }

  resolve(pt, opts = {}) {
    const ed = this._getEditor?.()
    const page = this._getPage?.()
    const cfg = this._getCfg?.()
    if (!ed || !page || !cfg || !pt) return this._miss()
    if (opts.bypass) return this._miss()
    // Snap-gate (integratie-fix): voorheen blokkeerde cfg.snap===false
    // (math-config, default uit) álle QD-snapping. Nu:
    //   opts.always        → lijn-objecten (line/arrow create, handles,
    //                        translate van alleen-lijnen): ALTIJD aan.
    //   cfg.snap !== false → bestaande magnetische instelling (object-
    //                        uitlijning,(math-config).
    //   grid/dots-raster actief → object-snapping volg het zichtbare
    //                        raster, onafhankelijk van de setting.
    const bgGs = this._bgGridStep(page)
    const snapOn = cfg.snap !== false || bgGs != null
    if (!opts.always && !snapOn) return this._miss()
    const cam = ed.camera || { x: 0, y: 0, z: 1 }
    const z = cam.z || 1
    // viewport-afmetingen in de key (3C.9S3-B, B2): view-afhankelijke
    // kandidaten (numberline zonder expliciet bereik) veranderen bij
    // resize zonder camera-wijziging — net als in interact.js
    const vs = ed.viewSize?.() || { w: 0, h: 0 }
    const cv = `${cam.x}|${cam.y}|${cam.z}|${vs.w}x${vs.h}`
    if (!this._cache || this._cache.sess !== ed.session ||
        this._cache.cv !== cv || this._cache.page !== page) {
      const data = buildSceneSnapData({ page, editor: ed, cfg, view: this._mathView(ed, cfg) })
      if (data) {
        if (bgGs) {
          // het zichtbare raster wint van de math gridStep-config
          data.gs = bgGs
        } else if (data.gs) {
          // mathConfig clamp gridStep op ≥0.001 → pagina-stap kan
          // sub-pixel zijn; een raster dat <4 schermpx bedraapt is
          // onzichtbaar en mag geen 'grid'-snap produiten
          const g = typeof data.gs === 'object' ? data.gs : { x: data.gs, y: data.gs }
          const stepPx = Math.min(g.x || 0, g.y || 0) * (cam.z || 1)
          if (!(stepPx >= 4)) data.gs = 0
        }
      }
      this._cache = { sess: ed.session, cv, page, data, oid: null }
      this.builds++
    }
    if (!this._cache.data) return this._miss()
    const excludeIds = (opts.exclude || []).map((id) => 'q:' + id)
    const res = snapPageResolve(pt, this._cache.data, {
      tolPx: cfg.snapTolerance ?? 10,
      z,
      excludeIds,
      preferOid: this._cache.oid,
    })
    if (!res) { this._cache.oid = null; return this._miss() }
    // Shift-15°-compatibiliteit (alleen voor callers die dat
    // meegeven): een snap die de opgelegde hoekbeperking rond origin
    // breekt wordt verworpen — Shift wint, punt valt terug op de
    // door de caller offered geometrie.
    if (opts.shiftAngle && !this._angleOk(res, opts.shiftAngle.origin, z, cfg)) {
      this._cache.oid = null
      return this._miss()
    }
    this._cache.oid = res.oid || res.oidV || res.oidH || null
    this._onVisuals({
      guide: res.guide && (res.guide.v != null || res.guide.h != null) ? res.guide : null,
      point: { x: res.x, y: res.y },
      label: res.label || null,
    })
    return res
  }

  // tangent deviation van de gesnapte vector t.o.v. de 15°-grid,
  // omgerekend naar paginacoördinaten — zelfde criterium als
  // snapResolve pass 4.
  _angleOk(res, origin, z, cfg) {
    const vx = res.x - origin.x, vy = res.y - origin.y
    const len = Math.hypot(vx, vy)
    const tolPage = (cfg.snapTolerance ?? 10) / Math.max(z, 1e-6)
    if (len <= 4 / Math.max(z, 1e-6)) return true
    const step = Math.PI / 12
    const ang = Math.atan2(vy, vx)
    const snapped = Math.round(ang / step) * step
    let diff = snapped - ang
    while (diff > Math.PI) diff -= 2 * Math.PI
    while (diff < -Math.PI) diff += 2 * Math.PI
    return Math.abs(diff) * len <= tolPage * 0.8
  }

  _miss() {
    this._onVisuals(null)
    return null
  }

  // gesture-einde: cache + hysterese + visuals wissen. Wordt
  // aangeroepen door editor.js bij pointerup/cancel/Escape/destroy.
  end() {
    this._cache = null
    this._onVisuals(null)
  }
}
