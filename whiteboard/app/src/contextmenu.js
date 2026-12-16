// Contextmenu (WP-WB-CONTEXT-MENU) — één centrale, contextgevoelige
// rechtermuisknopcontroller voor het whiteboard. MarwanaOS-stijl:
// Elegant Floating Glass, compacte items, Lucide-achtige tekens,
// sneltoetsen rechts uitgelijnd, submenu's achterwege gelaten.
//
// Architectuur:
//   - ContextMenu: pure DOM/laag — open(x,y,items), close(), clamp
//     binnen viewport, Escape + klik-buiten sluiten, geen listeners
//     lekken (cleanup in close()).
//   - buildBoardItems(app, e): menu-opbouw voor rechtermuisklik op
//     het bord (leeg canvas / QD-shapes). Mutaties lopen via de
//     bestaande editor/store/selBar/imageTools — geen parallelle
//     bedieningslaag.
//   - buildMathItems(app, o): menu voor math-objecten; wordt vanuit
//     interact.js via de onObjectMenu-hook aangeroepen (functies
//     behouden hun rijkere _openFuncMenu-pad).

import { hitShape } from '../../quickdraw/packages/core/src/index.js'
import { mathConfig } from './math/index.js'
import { animationPlaying } from './math/animationObject.js'
import { geoEntry, geoOpenStudio, geoOpenLive } from './geogebra.js'
import { t } from './i18n.js'

// ---------- DOM-laag ----------
export class ContextMenu {
  constructor() {
    this.el = null
    this._closers = []
  }

  get isOpen() { return !!this.el }

  /** items: [{cap}|{sep}|{label,key,icon,run,disabled,danger,title}] */
  open(x, y, items) {
    this.close()
    const el = document.createElement('div')
    el.className = 'wb-ctx'
    el.setAttribute('role', 'menu')
    for (const it of items) {
      if (it.sep) {
        el.appendChild(Object.assign(document.createElement('div'), { className: 'wb-ctx-sep' }))
        continue
      }
      if (it.cap) {
        const c = document.createElement('div')
        c.className = 'wb-ctx-cap'
        c.textContent = it.cap
        el.appendChild(c)
        continue
      }
      const b = document.createElement('button')
      b.type = 'button'
      b.className = 'wb-ctx-item' + (it.danger ? ' danger' : '') + (it.disabled ? ' disabled' : '')
      b.setAttribute('role', 'menuitem')
      b.disabled = !!it.disabled
      if (it.title) b.title = it.title
      const ic = document.createElement('span')
      ic.className = 'wb-ctx-ic'
      if (it.swatch) {
        // kleurstaaltje (conceptmap-kleuren): gekleurde dot i.p.v. icoon
        ic.textContent = ''
        ic.style.cssText = `display:inline-block;width:10px;height:10px;border-radius:50%;background:${it.swatch};border:1px solid rgba(128,128,128,.4);margin:0 2px;vertical-align:middle`
      } else {
        ic.textContent = it.icon || ''
      }
      const lb = document.createElement('span')
      lb.className = 'wb-ctx-lb'
      lb.textContent = it.label
      b.append(ic, lb)
      if (it.key) {
        const k = document.createElement('span')
        k.className = 'wb-ctx-key'
        k.textContent = it.key
        b.appendChild(k)
      }
      if (!it.disabled && it.run) {
        b.addEventListener('click', () => { const fn = it.run; this.close(); fn() })
      }
      el.appendChild(b)
    }
    document.body.appendChild(el)
    // binnen het scherm houden (viewport-clamp, alle zoom/DPI)
    const r = el.getBoundingClientRect()
    const vw = window.innerWidth, vh = window.innerHeight
    el.style.left = Math.max(8, Math.min(x, vw - r.width - 8)) + 'px'
    el.style.top = Math.max(8, Math.min(y, vh - r.height - 8)) + 'px'
    this.el = el
    const onDown = (e) => { if (!el.contains(e.target)) this.close() }
    const onKey = (e) => {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); this.close() }
    }
    // pas na deze tick listeners zetten: de pointerdown die het menu
    // zelf opent mag het niet direct weer sluiten
    setTimeout(() => {
      document.addEventListener('pointerdown', onDown, true)
      document.addEventListener('keydown', onKey, true)
    }, 0)
    this._closers = [
      [document, 'pointerdown', onDown, true],
      [document, 'keydown', onKey, true],
    ]
    return el
  }

  close() {
    if (this.el) this.el.remove()
    this.el = null
    for (const [node, ev, fn, cap] of this._closers) node.removeEventListener(ev, fn, cap)
    this._closers = []
  }
}

// ---------- menu-opbouw ----------
const cap = (key) => ({ cap: t(key) })
const sep = () => ({ sep: true })
const itm = (key, run, opts = {}) => ({ label: t(key), run, ...opts })
const itmRaw = (label, run, opts = {}) => ({ label, run, ...opts })

/** Rechtermuisklik op het bord: empty canvas of QD-shape(s). */
export function buildBoardItems(app, e) {
  const ed = app.qd?.editor
  const board = app.boardEl
  if (!ed || !board) return null
  const r = board.getBoundingClientRect()
  const sx = e.clientX - r.left
  const sy = e.clientY - r.top
  const p = ed.screenToPage(sx, sy)
  const hit = hitAny(ed, p.x, p.y)

  if (hit) {
    app._ctxSelectShape(ed, hit, e)
    const sel = [...ed.selection]
      .map((id) => ed.store.get(id))
      .filter(Boolean)
    if (sel.length <= 1) return singleItems(app, ed, sel[0] || hit)
    return multiItems(app, ed, sel)
  }
  // leeg canvas: selectie wissen (shift = additive, consistent met QD)
  if (!e.shiftKey) ed.setSelection([])
  return canvasItems(app, ed, e)
}

/** hitTest inclusief vergrendelde shapes (die zijn uit de hitTest
 * -gezuiverd maar moeten via het menu ontgrendeld kunnen worden). */
function hitAny(ed, px, py) {
  const tol = 8 / (ed.camera?.z || 1)
  const list = ed.shapesSorted()
  for (let i = list.length - 1; i >= 0; i--) {
    if (hitShape(list[i], px, py, tol, ed.store)) return list[i]
  }
  return null
}

// ---------- leeg canvas ----------
function canvasItems(app, ed, e) {
  const st = ed.store
  const { w, h } = ed.viewSize()
  const items = [
    cap('whiteboard.ctx.group_edit'),
    itm('whiteboard.ctx.paste', () => ed.pasteFromClipboard(), { key: 'Ctrl+V' }),
    itm('whiteboard.ctx.undo', () => st.undo(), { key: 'Ctrl+Z', disabled: !st.canUndo }),
    itm('whiteboard.ctx.redo', () => st.redo(), { key: 'Ctrl+Y', disabled: !st.canRedo }),
    itm('whiteboard.ctx.select_all', () => ed.selectAll(), { key: 'Ctrl+A' }),
    sep(),
    cap('whiteboard.ctx.group_insert'),
    itm('whiteboard.ctx.text', () => ed.setTool('text'), { key: 'T' }),
    itm('whiteboard.ctx.image', () => ed.pickImage?.()),
    itm('whiteboard.ctx.formula', () => app._insertItem('formule')),
    itm('whiteboard.ctx.graph', () => app._insertItem('function')),
    itm('whiteboard.ctx.geo', () => app._openMathHub(cursorAnchor(e))),
    itm('whiteboard.ctx.line', () => ed.setTool('line'), { key: 'L' }),
    itm('whiteboard.ctx.arrow', () => ed.setTool('arrow'), { key: 'A' }),
    itm('whiteboard.ctx.draw', () => ed.setTool('draw'), { key: 'D' }),
    sep(),
    cap('whiteboard.ctx.group_view'),
    itm('whiteboard.ctx.zoom_in', () => ed.zoomAt(w / 2, h / 2, 1.25, { animate: 140 }), { key: '+' }),
    itm('whiteboard.ctx.zoom_out', () => ed.zoomAt(w / 2, h / 2, 0.8, { animate: 140 }), { key: '−' }),
    itm('whiteboard.ctx.zoom_fit', () => ed.fitContent({ animate: 220 }), { key: 'Shift+1' }),
    (() => {
      const on = mathConfig(app.active || {}).showGrid
      return itm(on ? 'whiteboard.ctx.grid_off' : 'whiteboard.ctx.grid_on',
        () => app._setMath({ showGrid: !on }))
    })(),
  ]
  return items
}

// ---------- één object ----------
function singleItems(app, ed, s) {
  const locked = !!s.props?.locked
  if (locked) {
    // vergrendeld: alleen ontgrendelen (+ kopiëren is read-only veilig)
    return [
      cap('whiteboard.ctx.group_object'),
      itm('whiteboard.ctx.copy', () => ed.copySelection(), { key: 'Ctrl+C' }),
      sep(),
      itm('whiteboard.ctx.unlock', () => app.selBar?._toggleLock()),
    ]
  }
  const items = [
    cap('whiteboard.ctx.group_edit'),
    itm('whiteboard.ctx.cut', () => ed.copySelection().then(() => ed.deleteSelection()), { key: 'Ctrl+X' }),
    itm('whiteboard.ctx.copy', () => ed.copySelection(), { key: 'Ctrl+C' }),
    itm('whiteboard.ctx.duplicate', () => ed.duplicateSelection(), { key: 'Ctrl+D' }),
    itm('whiteboard.ctx.delete', () => ed.deleteSelection(), { key: 'Del', danger: true }),
    sep(),
    cap('whiteboard.ctx.group_object'),
    itm('whiteboard.ctx.lock', () => app.selBar?._toggleLock()),
    itm('whiteboard.ctx.to_front', () => ed.bringToFront(), { key: ']' }),
    itm('whiteboard.ctx.to_back', () => ed.sendToBack(), { key: '[' }),
    itm('whiteboard.ctx.forward', () => stepZ(ed, +1)),
    itm('whiteboard.ctx.backward', () => stepZ(ed, -1)),
  ]
  // typespecifiek — alleen wat het type echt ondersteunt
  if (s.type === 'text' || s.type === 'note') {
    items.push(sep(), cap('whiteboard.ctx.group_type'),
      itm('whiteboard.ctx.edit_text', () => ed._startTextEdit(s.id, 'text'), { key: 'Enter' }))
  } else if (s.type === 'image') {
    // WP-GEOGEBRA-02: een aan GeoGebra gekoppelde preview is een
    // sync-geactiveerde asset — bewerken (crop/rotate) zou de
    // canonieke .ggb-verhouding breken. Toon i.p.v. de Studio-open.
    const geo = geoEntry(app.active, s.id)
    if (geo?.fileId) {
      items.push(sep(), cap('whiteboard.geo.group'),
        itmRaw(t('whiteboard.geo.open_studio'),
          () => geoOpenStudio(geo.fileId).then((ok) => {
            if (!ok) app._geoStatus?.(t('whiteboard.geo.studio_unreachable'), 5000)
          })),
        // WP-GEOGEBRA-03: optionele live-modus — Studio dockt naast
        // het whiteboard; preview-sync is identiek aan regulier gebruik.
        itmRaw(t('whiteboard.geo.open_live'),
          () => geoOpenLive(app, geo.fileId).then((ok) => {
            if (!ok) app._geoStatus?.(t('whiteboard.geo.studio_unreachable'), 5000)
          })))
    } else {
      const act = (k) => () => { app.imageTools?.sync(); app.imageTools?._act(k) }
      items.push(sep(), cap('whiteboard.ctx.group_type'),
        itmRaw(t('whiteboard.images.crop'), act('crop')),
        itmRaw(t('whiteboard.images.rotate'), act('rot')),
        itmRaw(t('whiteboard.images.flip_h'), act('flipH')),
        itmRaw(t('whiteboard.images.flip_v'), act('flipV')),
        itmRaw(t('whiteboard.images.replace'), act('replace')))
    }
  }
  return items
}

// ---------- meervoudige selectie ----------
function multiItems(app, ed, shapes) {
  const unlocked = shapes.filter((s) => !s.props?.locked)
  const allLocked = unlocked.length === 0
  const nFree = unlocked.length
  const alignKey = ALIGN_KEYS
  const items = [
    cap('whiteboard.ctx.group_edit'),
    itm('whiteboard.ctx.copy', () => ed.copySelection(), { key: 'Ctrl+C' }),
    itm('whiteboard.ctx.cut', () => ed.copySelection().then(() => ed.deleteSelection()), {
      key: 'Ctrl+X', disabled: allLocked,
      title: allLocked ? t('whiteboard.ctx.all_locked') : undefined,
    }),
    itm('whiteboard.ctx.duplicate', () => ed.duplicateSelection(), { key: 'Ctrl+D' }),
    itm('whiteboard.ctx.delete', () => ed.deleteSelection(), { key: 'Del', danger: true, disabled: allLocked }),
    sep(),
    cap('whiteboard.ctx.group_object'),
    itm(allLocked ? 'whiteboard.ctx.unlock' : 'whiteboard.ctx.lock', () => app.selBar?._toggleLock()),
    sep(),
    cap('whiteboard.ctx.group_align'),
    ...alignKey.map(([mode, key]) => itm(key,
      () => app.selBar?._align(mode), { disabled: nFree < 2 })),
    itm('whiteboard.sel.distribute_h', () => app.selBar?._distribute('h'), { disabled: nFree < 3 }),
    itm('whiteboard.sel.distribute_v', () => app.selBar?._distribute('v'), { disabled: nFree < 3 }),
    sep(),
    cap('whiteboard.ctx.group_order'),
    itm('whiteboard.ctx.to_front', () => ed.bringToFront(), { key: ']', disabled: allLocked }),
    itm('whiteboard.ctx.to_back', () => ed.sendToBack(), { key: '[', disabled: allLocked }),
    itm('whiteboard.ctx.forward', () => stepZ(ed, +1), { disabled: allLocked }),
    itm('whiteboard.ctx.backward', () => stepZ(ed, -1), { disabled: allLocked }),
  ]
  return items
}

const ALIGN_KEYS = [
  ['left', 'whiteboard.sel.align_left'],
  ['cx', 'whiteboard.sel.align_cx'],
  ['right', 'whiteboard.sel.align_right'],
  ['top', 'whiteboard.sel.align_top'],
  ['cy', 'whiteboard.sel.align_cy'],
  ['bottom', 'whiteboard.sel.align_bottom'],
]

/** Één niveau in de stapel: verwisselt de z-volgorde met de dichtstbij-
 *  zijnde niet-geselecteerde buur; nadien z normaliseren (één undo). */
function stepZ(ed, dir) {
  const selIds = new Set([...ed.selection]
    .filter((id) => { const s = ed.store.get(id); return s && !s.props?.locked }))
  const arr = ed.shapesSorted().slice()
  const isSel = (s) => selIds.has(s.id)
  if (dir > 0) {
    // naar voren = hoger in de stapel = later in de gesorteerde array
    for (let i = arr.length - 1; i >= 0; i--) {
      if (!isSel(arr[i])) continue
      let j = i
      while (j < arr.length - 1 && !isSel(arr[j + 1])) j++
      if (j > i) { const [s] = arr.splice(i, 1); arr.splice(j, 0, s) }
    }
  } else {
    for (let i = 0; i < arr.length; i++) {
      if (!isSel(arr[i])) continue
      let j = i
      while (j > 0 && !isSel(arr[j - 1])) j--
      if (j < i) { const [s] = arr.splice(i, 1); arr.splice(j, 0, s) }
    }
  }
  ed.store.beginBatch()
  arr.forEach((s, i) => { const z = i + 1; if (s.z !== z) ed.store.update(s.id, { z }) })
  ed.store.endBatch()
}

/** Anker-element op de cursor voor popovers die getBoundingClientRect
 *  verwachten (math-hub, instellingen). */
function cursorAnchor(e) {
  const r = { left: e.clientX, top: e.clientY, right: e.clientX, bottom: e.clientY, width: 0, height: 0 }
  return { getBoundingClientRect: () => r }
}

// ---------- math-objecten ----------
/** Rechtermuisklik op een math-object (via interact.js onObjectMenu).
 *  Selecteert het object conform selectieregels en bouwt het menu. */
export function openMathObjectMenu(app, e, o) {
  const mo = app.mathOverlay
  if (!mo || !o) return
  // selectie: rechtsklikken op een ander object selecteert dat ene
  // object; binnen een bestaande selectie blijft die intact
  if (!mo.selection.has(o.id)) {
    mo.selection.clear()
    mo.selection.add(o.id)
    mo._refresh?.()
    app._renderMathProps?.()
    app.selCoord?.notify?.()
  }
  const locked = !!o.locked
  const visible = o.visible !== false
  const items = [
    cap('whiteboard.ctx.group_edit'),
    ...(o.type === 'formule' ? [itm('whiteboard.ctx.edit_formula', () => app._editFormula(o))] : []),
    ...(o.type === 'animation' ? [
      itm(animationPlaying(o) ? 'whiteboard.ctx.anim_pause' : 'whiteboard.ctx.anim_play',
        () => animationPlaying(o) ? app.pauseAnimation(o.id) : app.playAnimation(o.id)),
      itm('whiteboard.ctx.anim_stop', () => app.stopAnimation(o.id)),
      itm('whiteboard.ctx.anim_present', () => app.presentAnimation(o.id)),
    ] : []),
    itm('whiteboard.ctx.properties', () => {
      app._renderMathProps?.()
      document.querySelector('#math-props')?.scrollIntoView?.({ block: 'nearest' })
    }),
    itm('whiteboard.ctx.duplicate', () => app._mathDuplicate(o)),
    itm('whiteboard.ctx.delete', () => {
      mo.selection.clear(); mo.selection.add(o.id)
      app._mathDeleteSelected()
    }, { danger: true, disabled: locked, title: locked ? t('whiteboard.ctx.all_locked') : undefined }),
    sep(),
    cap('whiteboard.ctx.group_object'),
    itm(locked ? 'whiteboard.ctx.unlock' : 'whiteboard.ctx.lock',
      () => app._editMathObject(o.id, (m) => { m.locked = !locked })),
    itm(visible ? 'whiteboard.ctx.hide' : 'whiteboard.ctx.show',
      () => app._editMathObject(o.id, (m) => { m.visible = !visible })),
  ]
  app.ctxMenu.open(e.clientX, e.clientY, items)
}
